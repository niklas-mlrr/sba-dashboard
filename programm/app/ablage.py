"""Die Ablage: wo eine Mappe liegt und wie man sie liest, sperrt und speichert.

Eine Mappe liegt entweder unter einem Dateipfad (Netzlaufwerk oder lokal) oder
im WebDAV von IServ (``webdav_ordner`` in den Einstellungen, seit 2026-12-08;
``docs/roadmap.md``, „WebDAV statt Netzlaufwerk“). Damit nicht jede Stelle,
die eine Mappe anfasst, zwei Wege kennen muss, geht alles über eine
:class:`Datei`:

* ``gibt_es`` / ``zustand``: vorhanden? Änderungszeit für die Versionsprüfung.
* ``lade``: frisch laden, mit Formeln oder nur den Werten.
* ``sperren``: der Lese-Ändere-Speichere-Zug unter einem Schloss.
* ``speichere`` / ``lege_an``: atomar ersetzen (mit Backup) bzw. neu anlegen.
* ``geoeffnet`` / ``geoeffnet_von``: ist die Mappe gerade in Excel offen?
* ``cache_anker``: der Pfad, nach dem sich der Sidecar-Cache richtet.

Welche Datei gemeint ist, steht unten: mit eingestelltem Ordner (dem
Hauptordner, erkannt an ``sba-dashboard.json``) im Jahresordner wie
``2026-2027``, ohne ihn nach der Kandidatenliste (``app/settings.py``).

:class:`PfadDatei` ruft genau die Funktionen aus ``app/excel.py`` auf, die
vorher direkt benutzt wurden - am Verhalten ändert sich nichts.
:class:`WebdavDatei` liest und schreibt dieselbe Mappe über das WebDAV von
IServ (``app/webdav.py``); den Ablauf beim Speichern begründet
``docs/roadmap.md``, Umbauplan Schritt 2.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, datetime
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from openpyxl import Workbook, load_workbook

from .dateien import schreibe_atomar
from .excel import (
    Dateizustand,
    ExcelFehlt,
    Gesperrt,
    Konflikt,
    _benutzer_aus_sperrdatei,
    arbeitsmappe_sperren,
    lade_mappe,
    speichere_mappe,
    sperr_benutzer,
    sperrdatei,
    sperrtext,
)
from .paths import lokaler_cache_ordner
from .settings import KENNUNGSDATEI, EinstellungsFehler, jahresordner_name, waehle_mappe
from .webdav import APPLE_BESITZER, SPERR_BESITZER, Eintrag, Sperre, Verbindung

if TYPE_CHECKING:
    from .settings import Einstellungen


@runtime_checkable
class Datei(Protocol):
    """Eine Mappe, egal wo sie liegt."""

    @property
    def name(self) -> str:
        """Der Dateiname ohne Ordner."""
        ...

    @property
    def ort(self) -> str:
        """Wo die Datei liegt, zum Anzeigen (voller Pfad oder Adresse)."""
        ...

    @property
    def cache_anker(self) -> Path:
        """Pfad, nach dem ``app/cache.py`` den Ort des Sidecar-Caches bestimmt."""
        ...

    def gibt_es(self) -> bool: ...

    def zustand(self) -> Dateizustand: ...

    def lade(self, *, nur_werte: bool = False) -> Workbook: ...

    def sperren(self) -> AbstractContextManager[None]: ...

    def speichere(self, wb: Workbook, *, backups_behalten: int) -> str | None:
        """Atomar ersetzen; gibt den Namen des Backups zurück (oder None)."""
        ...

    def lege_an(self, wb: Workbook) -> None: ...

    def geoeffnet(self) -> bool: ...

    def geoeffnet_von(self) -> str | None: ...


@dataclass(frozen=True)
class PfadDatei:
    """Eine Mappe unter einem Dateipfad - das heutige Verhalten."""

    pfad: Path

    def __str__(self) -> str:
        return str(self.pfad)

    @property
    def name(self) -> str:
        return self.pfad.name

    @property
    def ort(self) -> str:
        return str(self.pfad)

    @property
    def cache_anker(self) -> Path:
        return self.pfad

    def gibt_es(self) -> bool:
        return self.pfad.is_file()

    def zustand(self) -> Dateizustand:
        return Dateizustand.von(self.pfad)

    def lade(self, *, nur_werte: bool = False) -> Workbook:
        if not nur_werte:
            return lade_mappe(self.pfad)
        if not self.pfad.is_file():
            raise ExcelFehlt(f"Excel-Datei nicht gefunden: {self.pfad}")
        return load_workbook(str(self.pfad), data_only=True)

    def sperren(self) -> AbstractContextManager[None]:
        return arbeitsmappe_sperren(self.pfad)

    def speichere(self, wb: Workbook, *, backups_behalten: int) -> str | None:
        backup = speichere_mappe(wb, self.pfad, backups_behalten=backups_behalten)
        return backup.name if backup else None

    def lege_an(self, wb: Workbook) -> None:
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        wb.save(str(self.pfad))

    def geoeffnet(self) -> bool:
        return sperrdatei(self.pfad) is not None

    def geoeffnet_von(self) -> str | None:
        return sperr_benutzer(self.pfad)


# ── WebDAV ───────────────────────────────────────────────────────────────────

_webdav_schloesser_guard = threading.Lock()
_webdav_schloesser: dict[str, threading.Lock] = {}


def _webdav_schloss(url: str) -> threading.Lock:
    """Das Schloss dieses Prozesses für eine Mappe: Threads nacheinander."""
    with _webdav_schloesser_guard:
        return _webdav_schloesser.setdefault(url, threading.Lock())


def _ist_dashboard(besitzer: str) -> bool:
    return SPERR_BESITZER in besitzer


def _als_bytes(wb: Workbook) -> bytes:
    puffer = BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def _name_aus_libreoffice(roh: bytes) -> str | None:
    """``.~lock.<Mappe>#``: "Name,Benutzer,Rechner,Zeit,Profil;" - der Name zuerst."""
    felder = roh.decode("utf-8", "replace").split(",")
    for feld in felder[:2]:
        if feld.strip() and feld.strip().isprintable():
            return feld.strip()
    return None


@dataclass(eq=False)
class WebdavDatei:
    """Eine Mappe im WebDAV von IServ, z. B. ``Files/Bestand 2026.xlsx``.

    Was IServ nicht leistet, ersetzt der Ablauf (gemessen 2026-12-03 bis
    2026-12-08, ``docs/roadmap.md``):

    * **Kein ETag:** Versionsstand ist ``getlastmodified``, sekundengenau.
    * **Die WebDAV-Sperre sieht Excel über SMB nicht**, und Excel über SMB
      sieht sie nicht. Verlässlich ist nur die ``~$``-Datei; vor jedem
      Schreiben wird deshalb nach ihr gesehen. Die eigene Sperre schützt gegen
      ein zweites Dashboard und gegen Excel über ein WebDAV-Laufwerk.
    * **Die Mappe kann für ein paar Sekunden fehlen**, während Excel am Mac
      über Finder-WebDAV speichert. Fehlt sie, wird gewartet und neu
      gelesen - nie gesperrt (ein LOCK auf eine fehlende Datei darf eine
      leere anlegen) und nie neu angelegt.
    * **0 Byte ist nie Erfolg:** jede hochgeladene Datei wird nachgemessen.
    """

    verbindung: Verbindung
    pfad: str
    # Wie lange auf eine Mappe gewartet wird, die gerade fehlt (Finder ersetzt
    # sie gemessen ~5 s lang), und in welchem Takt nachgesehen wird.
    warte_fehlend: float = 10.0
    takt: float = 1.0
    # Wie lange ein anderes Dashboard die Mappe sperren darf, bevor 423 kommt -
    # dieselbe Wartezeit wie ``arbeitsmappe_sperren`` im Pfadbetrieb.
    warte_dashboard: float = 30.0
    _sperre: Sperre | None = field(default=None, init=False, repr=False)
    _erwartet: float | None = field(default=None, init=False, repr=False)
    _im_zug: bool = field(default=False, init=False, repr=False)
    # Der Eintrag der Mappe, wie ihn dieser Zug zuletzt gesehen hat: nach dem
    # LOCK aus der Ordnerliste, nach dem Speichern aus dem PROPFIND auf die neue
    # Fassung. ``gibt_es`` und ``zustand`` antworten im Zug daraus, statt den
    # Ordner Millisekunden später noch einmal zu listen (Sparplan 2026-12-09,
    # Schritte 1 und 2). Die ``~$``-Prüfung vor dem Hochladen listet weiter frisch.
    _gemerkt: Eintrag | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        self.pfad = self.pfad.strip("/")
        if not self.pfad or self.pfad.endswith((".", "/")):
            raise ValueError(f"Kein Dateipfad: {self.pfad!r}")

    def __str__(self) -> str:
        return self.ort

    @property
    def name(self) -> str:
        return self.pfad.rsplit("/", 1)[-1]

    @property
    def ordner(self) -> str:
        return self.pfad.rsplit("/", 1)[0] if "/" in self.pfad else ""

    @property
    def url(self) -> str:
        return self.verbindung.url(self.pfad)

    @property
    def ort(self) -> str:
        return self.verbindung.basis + self.pfad

    @property
    def cache_anker(self) -> Path:
        """Der Cache liegt bei WebDAV nur auf diesem Rechner, je Adresse ein Ordner."""
        digest = hashlib.sha256(self.url.encode("utf-8")).hexdigest()[:16]
        anker = lokaler_cache_ordner() / "webdav" / digest / self.name
        anker.parent.mkdir(parents=True, exist_ok=True)
        return anker

    # ── Lesen ────────────────────────────────────────────────────────────────

    def _liste(self, *, frisch: bool = False) -> dict[str, Eintrag]:
        liste = self.verbindung.liste(self.ordner, frisch=frisch)
        if liste is None:
            raise ExcelFehlt(f"Ordner nicht gefunden: {self.verbindung.basis}{self.ordner}")
        return liste

    def _sperrdateien(self) -> tuple[str, str]:
        return f"~${self.name}", f".~lock.{self.name}#"

    def _liste_mit_mappe(self, *, warten: bool = True,
                         frisch: bool = False) -> tuple[dict[str, Eintrag], Eintrag | None]:
        """Ordnerliste und Eintrag der Mappe; fehlt sie, kurz warten.

        Ohne ``warten`` nur dann, wenn eine ``~$``-Datei zeigt, dass Excel die
        Mappe offen hat - dann ist ein Fehlen ein Speichern, kein Löschen.
        Nach dem ersten Blick wird immer frisch gelistet: eine gemerkte Liste
        zeigte die fehlende Mappe bis zum Ende der Wartezeit.
        """
        ende = time.monotonic() + self.warte_fehlend
        while True:
            liste = self._liste(frisch=frisch)
            eintrag = liste.get(self.name)
            if eintrag is not None:
                return liste, eintrag
            offen = any(n in liste for n in self._sperrdateien())
            if not (warten or offen) or time.monotonic() >= ende:
                return liste, None
            time.sleep(self.takt)
            frisch = True

    def _gemerkt_im_zug(self) -> Eintrag | None:
        return self._gemerkt if self._im_zug else None

    def gibt_es(self) -> bool:
        """Fehlt schon der Ordner, gibt es die Datei nicht - wie bei :class:`PfadDatei`.

        Ein Jahresordner entsteht erst mit der ersten Datei darin
        (:meth:`lege_an`); bis dahin ist sein Fehlen kein Fehler, sondern der
        Zustand vor dem Anlegen (Entscheidung 2026-12-09).
        """
        if self._gemerkt_im_zug() is not None:
            return True
        liste = self.verbindung.liste(self.ordner)
        if liste is None:
            return False
        if self.name in liste:
            return True
        if not any(n in liste for n in self._sperrdateien()):
            return False
        # Fehlt sie, aber Excel hat sie offen (~$ daneben): kurz abwarten.
        return self._liste_mit_mappe(warten=False)[1] is not None

    def zustand(self) -> Dateizustand:
        eintrag = self._gemerkt_im_zug() or self._liste_mit_mappe()[1]
        if eintrag is None:
            raise ExcelFehlt(f"Excel-Datei nicht gefunden: {self.ort}")
        if eintrag.mtime is None:
            raise ExcelFehlt(f"IServ nennt für {self.ort} keine Änderungszeit.")
        return Dateizustand(pfad=PurePosixPath(self.pfad), mtime=eintrag.mtime,
                            geaendert=datetime.fromtimestamp(eintrag.mtime))

    def lade(self, *, nur_werte: bool = False) -> Workbook:
        """GET; fehlt die Mappe (404) oder ist sie leer, einmal nach kurzer Zeit neu."""
        ende = time.monotonic() + self.warte_fehlend
        while True:
            roh = self.verbindung.hole(self.pfad)
            if roh or time.monotonic() >= ende:
                break
            time.sleep(self.takt)
        if roh is None:
            raise ExcelFehlt(f"Excel-Datei nicht gefunden: {self.ort}")
        if not roh:
            raise ExcelFehlt(f"Die Excel-Datei ist leer (0 Byte): {self.ort}. "
                             "Die letzte gute Fassung liegt im Ordner backups.")
        return load_workbook(BytesIO(roh), data_only=nur_werte)

    # ── Geöffnet? ────────────────────────────────────────────────────────────

    def _fremde_sperren(self, eintrag: Eintrag | None) -> list[str]:
        if eintrag is None:
            return []
        return [b for b in eintrag.sperr_besitzer if not _ist_dashboard(b)]

    def _wer(self, liste: dict[str, Eintrag]) -> str | None:
        """Wer die Mappe offen hat: ``~$``-Name, sonst Besitzer der WebDAV-Sperre.

        Excel über ein Windows-WebDAV-Laufwerk lässt die ``~$``-Datei leer, nennt
        aber den IServ-Benutzer als Sperrbesitzer; Finder am Mac nennt nur sich.
        """
        excel, libreoffice = self._sperrdateien()
        for sperrname, lesen in ((excel, _benutzer_aus_sperrdatei),
                                 (libreoffice, _name_aus_libreoffice)):
            if sperrname in liste:
                roh = self.verbindung.hole(f"{self.ordner}/{sperrname}") or b""
                name = lesen(roh[:4096])
                if name:
                    return name
        for besitzer in self._fremde_sperren(liste.get(self.name)):
            if besitzer == APPLE_BESITZER:
                return "jemandem an einem Mac"
            if besitzer:
                return besitzer
        return None

    def _ist_offen(self, liste: dict[str, Eintrag]) -> bool:
        return (any(n in liste for n in self._sperrdateien())
                or bool(self._fremde_sperren(liste.get(self.name))))

    def geoeffnet(self) -> bool:
        return self._ist_offen(self._liste())

    def geoeffnet_von(self) -> str | None:
        liste = self._liste()
        return self._wer(liste) if self._ist_offen(liste) else None

    def _pruefe_nicht_offen(self, liste: dict[str, Eintrag]) -> None:
        """Gesperrt, sobald ``~$``/``.~lock`` daneben liegt (Excel über SMB)."""
        if any(n in liste for n in self._sperrdateien()):
            wer = self._wer(liste)
            raise Gesperrt(sperrtext(wer), wer)

    # ── Sperren und Speichern ────────────────────────────────────────────────

    def _hole_sperre(self) -> None:
        """LOCK, eingerahmt von zwei Blicken in den Ordner (Umbauplan Schritt 2)."""
        ende = time.monotonic() + self.warte_dashboard
        # Der erste Blick darf die Liste nehmen, die dieselbe Anfrage eben beim
        # Suchen der Mappe geholt hat (``bestandsmappe``); maßgeblich ist der
        # Blick nach dem LOCK, und der ist immer frisch. Jeder weitere Durchlauf
        # (Warten auf ein anderes Dashboard) listet frisch.
        frisch = False
        while True:
            liste, eintrag = self._liste_mit_mappe(frisch=frisch)
            frisch = True
            if eintrag is None:
                # Nicht sperren: ein LOCK auf die fehlende Datei könnte eine
                # leere anlegen (RFC 4918 erlaubt es, wsgidav tut es).
                raise ExcelFehlt(f"Excel-Datei nicht gefunden: {self.ort}")
            self._pruefe_nicht_offen(liste)
            sperre = self.verbindung.sperre(self.pfad)
            if sperre is None:
                besitzer = eintrag.sperr_besitzer or ("",)
                if all(_ist_dashboard(b) for b in besitzer) and any(besitzer):
                    if time.monotonic() < ende:
                        time.sleep(self.takt)
                        continue
                    raise Gesperrt("Ein anderes SBA Dashboard bearbeitet die Datei noch. "
                                   "Bitte erneut versuchen.")
                wer = self._wer(self._liste(frisch=True))
                raise Gesperrt(sperrtext(wer), wer)

            if sperre.angelegt:
                # Zwischen Blick und LOCK verschwunden (Finder ersetzt sie
                # gerade), und der LOCK hat an ihrer Stelle eine leere Datei
                # angelegt. Die eigene leere Datei wieder entfernen - aber nur,
                # solange sie leer ist -, dann warten und von vorn.
                self.verbindung.entsperre(self.pfad, sperre)
                angelegt = self.verbindung.eintrag(self.pfad)
                if angelegt is not None and not angelegt.groesse:
                    self.verbindung.loesche(self.pfad)
                if time.monotonic() < ende:
                    time.sleep(self.takt)
                    continue
                raise ExcelFehlt(f"Excel-Datei nicht gefunden: {self.ort}")

            liste = self._liste(frisch=True)
            eintrag = liste.get(self.name)
            if eintrag is None or not eintrag.groesse:
                # Fehlt nach dem LOCK oder ist leer: wird gerade ersetzt.
                # Freigeben, warten, von vorn.
                self.verbindung.entsperre(self.pfad, sperre)
                if time.monotonic() < ende:
                    time.sleep(self.takt)
                    continue
                if eintrag is None:
                    raise ExcelFehlt(f"Excel-Datei nicht gefunden: {self.ort}")
                raise ExcelFehlt(f"Die Excel-Datei ist leer (0 Byte): {self.ort}. "
                                 "Die letzte gute Fassung liegt im Ordner backups.")
            try:
                self._pruefe_nicht_offen(liste)
            except Gesperrt:
                self.verbindung.entsperre(self.pfad, sperre)
                raise
            self._sperre = sperre
            self._erwartet = eintrag.mtime
            self._gemerkt = eintrag
            return

    @contextmanager
    def _zug(self) -> Iterator[None]:
        schloss = _webdav_schloss(self.url)
        if not schloss.acquire(timeout=self.warte_dashboard):
            raise Gesperrt("Ein anderer Dashboard-Schreibvorgang bearbeitet die Datei noch. "
                           "Bitte erneut versuchen.")
        try:
            self._hole_sperre()
            self._im_zug = True
            yield
        finally:
            self._im_zug = False
            if self._sperre is not None:
                self.verbindung.entsperre(self.pfad, self._sperre)
            self._sperre = None
            self._erwartet = None
            self._gemerkt = None
            schloss.release()

    def sperren(self) -> AbstractContextManager[None]:
        return self._zug()

    def _sichere(self, liste: dict[str, Eintrag]) -> str:
        """COPY nach ``backups/<Name>.<Zeit>.xlsx`` wie ``atomic_save_workbook``.

        ``liste`` ist die frische Ordnerliste von eben: zeigt sie ``backups``
        schon als Ordner, entfällt das MKCOL (Sparplan 2026-12-09, Schritt 3).
        """
        ordner = f"{self.ordner}/backups" if self.ordner else "backups"
        vorhanden = liste.get("backups")
        if vorhanden is None or not vorhanden.ist_ordner:
            self.verbindung.lege_ordner_an(ordner)
        stamm, punkt, endung = self.name.rpartition(".")
        if not punkt:
            stamm, endung = self.name, ""
        zeit = datetime.now().strftime("%Y%m%d-%H%M%S")
        endung = f".{endung}" if endung else ""
        for zaehler in range(100):
            zusatz = f"-{zaehler}" if zaehler else ""
            name = f"{stamm}.{zeit}{zusatz}{endung}"
            status = self.verbindung.kopiere(self.pfad, f"{ordner}/{name}")
            if status in (201, 204):
                return name
            if status != 412:
                raise Gesperrt(f"Die Sicherung ließ sich nicht anlegen (HTTP {status}). "
                               "Die bisherige Fassung ist unverändert.")
        raise Gesperrt("Die Sicherung ließ sich nicht anlegen. "
                       "Die bisherige Fassung ist unverändert.")

    def _kuerze_backups(self, behalten: int) -> None:
        """Wie ``kuerze_backups``: die ältesten ``.xlsx`` im Ordner backups löschen."""
        if behalten < 0:
            return
        ordner = f"{self.ordner}/backups" if self.ordner else "backups"
        liste = self.verbindung.liste(ordner) or {}
        dateien = [e for e in liste.values() if not e.ist_ordner and e.name.endswith(".xlsx")]
        dateien.sort(key=lambda e: e.mtime or 0.0, reverse=True)
        for eintrag in dateien[behalten:]:
            self.verbindung.loesche(f"{ordner}/{eintrag.name}")

    def _lade_hoch(self, inhalt: bytes, ziel: str, *, alt: float | None) -> None:
        """PUT in eine Nachbardatei, nachmessen, dann per MOVE an ``ziel``.

        Scheitert ein Schritt, wird die Nachbardatei gelöscht; die Mappe selbst
        ist bis zum MOVE unberührt.

        ``alt`` ist die Änderungszeit der Fassung, die ersetzt wird. Trägt die
        neue dieselbe Sekunde, wird nach einer Sekunde noch einmal hochgeladen:
        sonst sähe ein Dashboard, das die alte Fassung geladen hat, keinen
        Unterschied und überschriebe die neue (``getlastmodified`` ist der
        einzige Versionsstand, den IServ hergibt).
        """
        stamm = self.name.rpartition(".")[0] or self.name
        nachbar = f"{self.ordner}/.{stamm}.sba-{uuid.uuid4().hex[:8]}.tmp".lstrip("/")
        try:
            for versuch in range(3):
                status = self.verbindung.lege_ab(nachbar, inhalt)
                if status not in (200, 201, 204):
                    raise Gesperrt(f"Die Datei ließ sich nicht hochladen (HTTP {status}). "
                                   "Die bisherige Fassung ist unverändert.")
                angekommen = self.verbindung.eintrag(nachbar)
                if angekommen is None or angekommen.groesse != len(inhalt):
                    groesse = "nichts" if angekommen is None else f"{angekommen.groesse} Byte"
                    raise Gesperrt(f"Beim Hochladen kam {groesse} statt {len(inhalt)} Byte "
                                   "an. Die bisherige Fassung ist unverändert.")
                if alt is None or angekommen.mtime != alt or versuch == 2:
                    break
                time.sleep(1.0)
            status = self.verbindung.verschiebe(nachbar, ziel, sperre=self._sperre)
            if status not in (201, 204):
                raise Gesperrt(f"Die Datei ließ sich nicht ersetzen (HTTP {status}). "
                               "Die bisherige Fassung ist unverändert.")
        except BaseException:
            try:
                self.verbindung.loesche(nachbar)
            except Exception:  # noqa: BLE001 - Aufräumen darf den eigentlichen Fehler nicht verdecken
                pass
            raise

    def speichere(self, wb: Workbook, *, backups_behalten: int) -> str | None:
        """Sichern und atomar ersetzen - immer unter der eigenen WebDAV-Sperre."""
        if not self._im_zug:
            with self.sperren():
                return self.speichere(wb, backups_behalten=backups_behalten)
        inhalt = _als_bytes(wb)
        if self._sperre is None:
            # Zweites Speichern im selben Zug: der MOVE davor hat die Sperre
            # aufgehoben (am IServ gemessen). Neu sperren, Stand muss passen.
            erwartet = self._erwartet
            self._hole_sperre()
            if self._erwartet != erwartet:
                raise Konflikt("Die Datei wurde inzwischen an anderer Stelle geändert. "
                               "Bitte die Seite neu laden.", self._erwartet or 0.0)
        liste = self._liste(frisch=True)
        self._pruefe_nicht_offen(liste)
        eintrag = liste.get(self.name)
        if eintrag is None or eintrag.mtime != self._erwartet:
            raise Konflikt(
                "Die Datei wurde inzwischen an anderer Stelle geändert. Bitte die Seite "
                "neu laden und die Änderung erneut eintragen.",
                (eintrag.mtime if eintrag else None) or 0.0,
            )
        self._gemerkt = None
        backup = self._sichere(liste)
        self._lade_hoch(inhalt, self.pfad, alt=self._erwartet)
        # Der MOVE hebt die Sperre auf (am IServ gemessen; wsgidav beantwortet
        # ein UNLOCK danach mit 409). Bis 2026-12-09 kam trotzdem eins - eine
        # Anfrage für nichts (Sparplan Schritt 4). Ließe ein Server sie doch
        # stehen, liefe sie nach 60 s ab; ein anderes Dashboard wartet so lange
        # (``warte_dashboard``) oder meldet "bitte erneut versuchen".
        self._sperre = None
        neu = self.verbindung.eintrag(self.pfad)
        self._erwartet = neu.mtime if neu else None
        self._gemerkt = neu
        self._kuerze_backups(backups_behalten)
        return backup

    def _lege_ordner_an(self) -> None:
        """Fehlende Ordner auf dem Weg zur Mappe anlegen, vorhandene nie anfassen."""
        teile = [t for t in self.ordner.split("/") if t]
        fehlend: list[str] = []
        while teile and self.verbindung.eintrag("/".join(teile) + "/") is None:
            fehlend.insert(0, "/".join(teile))
            teile.pop()
        for ordner in fehlend:
            self.verbindung.lege_ordner_an(ordner)

    def lege_an(self, wb: Workbook) -> None:
        """Neu anlegen - nie über eine Datei, die es inzwischen gibt."""
        self._lege_ordner_an()
        inhalt = _als_bytes(wb)
        status = self.verbindung.lege_ab(self.pfad, inhalt, nur_neu=True)
        if status == 412:
            raise Konflikt("Die Datei ist inzwischen an anderer Stelle angelegt worden. "
                           "Bitte die Seite neu laden.", 0.0)
        if status not in (200, 201, 204):
            raise Gesperrt(f"Die Datei ließ sich nicht anlegen (HTTP {status}).")
        angekommen = self.verbindung.eintrag(self.pfad)
        if angekommen is None or angekommen.groesse != len(inhalt):
            raise Gesperrt("Die neue Datei kam nicht vollständig an. Bitte erneut versuchen.")


def als_datei(ziel: Path | Datei) -> Datei:
    """Ein Pfad wird zur :class:`PfadDatei`; eine Datei bleibt, was sie ist."""
    return PfadDatei(ziel) if isinstance(ziel, Path) else ziel


# ── Die Dateien des eingestellten Ordners ────────────────────────────────────
# Hier und nicht in ``app/settings.py``: die Einstellungen bleiben frei von
# openpyxl und Netz und kennen nur Pfade und Namen; welche Ablage daraus wird,
# entscheidet diese Datei.


class Zugang(Protocol):
    """Woher die WebDAV-Verbindung kommt - die Anmeldung (``app/sitzung.py``)."""

    def verbindung(self) -> Verbindung: ...


# Die Anmeldung der laufenden Anfrage. Gesetzt von ``app/main.py`` (eine
# ASGI-Middleware je Anfrage) und vom Abruf-Thread (``app/refresh.py``), damit
# nicht jede Funktion zwischen Route und Mappe die Anmeldung durchreichen muss.
# Ohne Zugang (Kommandozeile, Tests ohne App) gibt es nur den Pfadbetrieb.
zugang: ContextVar[Zugang | None] = ContextVar("sba_zugang", default=None)


def _verbindung() -> Verbindung:
    """Die WebDAV-Verbindung; ohne Anmeldung :class:`app.sitzung.NichtAngemeldet`."""
    aktuell = zugang.get()
    if aktuell is None:
        from .sitzung import NichtAngemeldet

        raise NichtAngemeldet(
            "Die Mappen liegen im IServ. Bitte im Programmfenster anmelden."
        )
    return aktuell.verbindung()


def _datei_fuer(pfad: Path) -> Datei:
    """Aus einem Pfad der Einstellungen wird eine Datei (Pfadbetrieb).

    Die Tests ersetzen diese Funktion, um dieselben API-Abläufe gegen wsgidav
    laufen zu lassen (``tests/conftest.py``, Marke ``beide_ablagen``).
    """
    return PfadDatei(pfad)


# ── Der Hauptordner ──────────────────────────────────────────────────────────
# Ein eingestellter Ordner ist der Hauptordner des Dashboards: erkannt an der
# Kennungsdatei, darunter ein Ordner je Schuljahr (``app/settings.py``,
# Modul-Docstring). Auf der Platte und im WebDAV dieselben Schritte, deshalb
# eine kleine Hülle mit zwei Fassungen.


class OhneKennung(EinstellungsFehler):
    """Der eingestellte Ordner trägt (noch) keine Kennungsdatei."""


class Hauptordner(Protocol):
    @property
    def ort(self) -> str:
        """Zum Anzeigen: Pfad oder Adresse des Ordners."""
        ...

    @property
    def schluessel(self) -> str:
        """Eindeutig je Ordner, auch zwischen zwei IServ (für den Kennungsspeicher)."""
        ...

    def gibt_es(self) -> bool: ...

    def kennung_roh(self) -> bytes | None:
        """Der Inhalt der Kennungsdatei, ``None`` ohne sie."""
        ...

    def schreibe_kennung(self, inhalt: bytes) -> None: ...

    def eintraege(self, unterordner: str = "") -> list[tuple[str, float, bool]] | None:
        """Name, Änderungszeit, Ordner? - direkt in ``unterordner``; ``None``, wenn es ihn nicht gibt."""
        ...

    def datei(self, unterordner: str, name: str) -> Datei: ...


@dataclass(frozen=True)
class PfadHauptordner:
    pfad: Path

    @property
    def ort(self) -> str:
        return str(self.pfad)

    @property
    def schluessel(self) -> str:
        return f"pfad:{self.pfad}"

    def gibt_es(self) -> bool:
        return self.pfad.is_dir()

    def kennung_roh(self) -> bytes | None:
        try:
            return (self.pfad / KENNUNGSDATEI).read_bytes()
        except FileNotFoundError:
            if not self.pfad.is_dir():
                # Nicht "noch nicht gekennzeichnet": der Ordner selbst fehlt,
                # meist ein nicht verbundenes Netzlaufwerk.
                raise ExcelFehlt(f"Der Ordner ist nicht erreichbar: {self.pfad}") from None
            return None
        except OSError as exc:
            # Netzlaufwerk weg: dasselbe wie eine verschwundene Mappe.
            raise ExcelFehlt(f"Der Ordner ist nicht erreichbar: {self.pfad} ({exc})") from exc

    def schreibe_kennung(self, inhalt: bytes) -> None:
        schreibe_atomar(self.pfad / KENNUNGSDATEI, inhalt.decode("utf-8"))

    def eintraege(self, unterordner: str = "") -> list[tuple[str, float, bool]] | None:
        ordner = self.pfad / unterordner if unterordner else self.pfad
        try:
            kinder = list(ordner.iterdir())
        except OSError:
            return None
        ergebnis = []
        for kind in kinder:
            try:
                ergebnis.append((kind.name, kind.stat().st_mtime, kind.is_dir()))
            except OSError:
                continue
        return ergebnis

    def datei(self, unterordner: str, name: str) -> Datei:
        return _datei_fuer(self.pfad / unterordner / name)


@dataclass(frozen=True)
class WebdavHauptordner:
    verbindung: Verbindung
    ordner: str

    @property
    def ort(self) -> str:
        return self.verbindung.basis + self.ordner

    @property
    def schluessel(self) -> str:
        return f"webdav:{self.verbindung.basis}{self.ordner}"

    def gibt_es(self) -> bool:
        eintrag = self.verbindung.eintrag(self.ordner + "/")
        return eintrag is not None and eintrag.ist_ordner

    def kennung_roh(self) -> bytes | None:
        return self.verbindung.hole(f"{self.ordner}/{KENNUNGSDATEI}")

    def schreibe_kennung(self, inhalt: bytes) -> None:
        status = self.verbindung.lege_ab(f"{self.ordner}/{KENNUNGSDATEI}", inhalt)
        if status not in (200, 201, 204):
            raise Gesperrt(f"Die Kennungsdatei ließ sich nicht anlegen (HTTP {status}).")

    def eintraege(self, unterordner: str = "") -> list[tuple[str, float, bool]] | None:
        pfad = f"{self.ordner}/{unterordner}" if unterordner else self.ordner
        liste = self.verbindung.liste(pfad)
        if liste is None:
            return None
        return [(e.name, e.mtime or 0.0, e.ist_ordner) for e in liste.values()]

    def datei(self, unterordner: str, name: str) -> Datei:
        return WebdavDatei(self.verbindung, f"{self.ordner}/{unterordner}/{name}")


def hauptordner(einstellungen: Einstellungen) -> Hauptordner | None:
    """Der eingestellte Ordner, oder ``None`` ohne (dann gelten die Kandidaten)."""
    if einstellungen.webdav_ordner is not None:
        return WebdavHauptordner(_verbindung(), einstellungen.webdav_ordner)
    if einstellungen.excel_ordner is not None:
        return PfadHauptordner(einstellungen.excel_ordner)
    return None


# Die Kennungsdatei wird bei fast jeder Anfrage gebraucht (sie trägt die
# Backupzahl), ändert sich aber selten und nur von Hand. Deshalb gemerkt, je
# Ordner für eine Minute: eine Änderung wirkt spätestens dann. Was das
# Programm selbst schreibt, trägt es sofort ein (:func:`kennzeichne`).
_KENNUNG_GUELTIG_S = 60.0
_kennungen_guard = threading.Lock()
_kennungen: dict[str, tuple[float, dict | None]] = {}


def vergiss_kennungen() -> None:
    """Den Kennungsspeicher leeren (Tests, Wechsel des Ordners)."""
    with _kennungen_guard:
        _kennungen.clear()


def _lies_kennung(ordner: Hauptordner) -> dict | None:
    with _kennungen_guard:
        gemerkt = _kennungen.get(ordner.schluessel)
    if gemerkt is not None and time.monotonic() - gemerkt[0] < _KENNUNG_GUELTIG_S:
        return gemerkt[1]
    roh = ordner.kennung_roh()
    inhalt: dict | None = None
    if roh is not None:
        try:
            inhalt = json.loads(roh.decode("utf-8-sig")) if roh.strip() else {}
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise EinstellungsFehler(
                f"{KENNUNGSDATEI} in {ordner.ort} ist kein gültiges JSON: {exc}. Bitte "
                "die Datei berichtigen (oder löschen und den Ordner im Programmfenster "
                "neu wählen)."
            ) from exc
        if not isinstance(inhalt, dict):
            raise EinstellungsFehler(
                f"{KENNUNGSDATEI} in {ordner.ort} muss ein JSON-Objekt sein.")
    with _kennungen_guard:
        _kennungen[ordner.schluessel] = (time.monotonic(), inhalt)
    return inhalt


def kennung(einstellungen: Einstellungen) -> dict | None:
    """Der Inhalt der Kennungsdatei des Hauptordners; ``None`` ohne sie oder ohne Ordner."""
    ordner = hauptordner(einstellungen)
    return None if ordner is None else _lies_kennung(ordner)


def mit_kennung(einstellungen: Einstellungen) -> Einstellungen:
    """Die Einstellungen mit den gemeinsamen Werten aus der Kennungsdatei.

    Kommt das Programm gerade nicht an den Ordner (keine Anmeldung, IServ
    oder Netzlaufwerk weg), bleibt es bei den Werten des Rechners: an die
    Mappen kommt es dann ebenso wenig, also wird mit ihnen nichts gespeichert.
    Eine kaputte Kennungsdatei ist dagegen ein Fehler, der angezeigt wird.
    """
    if not einstellungen.mit_hauptordner:
        return einstellungen
    try:
        inhalt = kennung(einstellungen)
    except EinstellungsFehler:
        raise
    except Exception:  # noqa: BLE001 - nicht erreichbar heißt: Werte des Rechners
        return einstellungen
    if inhalt is None:
        return einstellungen
    ordner = hauptordner(einstellungen)
    quelle = f"{KENNUNGSDATEI} in {ordner.ort}" if ordner else KENNUNGSDATEI
    return einstellungen.mit_kennung(inhalt, quelle)


def kennzeichne(ordner: Hauptordner, einstellungen: Einstellungen) -> None:
    """Legt die Kennungsdatei mit den Werten dieses Rechners an.

    Nur, wenn es noch keine gibt: eine vorhandene trägt die Werte, die schon
    für alle gelten, und die soll dieser Rechner nicht überschreiben.
    """
    if kennung_frisch(ordner) is not None:
        return
    inhalt = einstellungen.kennung_inhalt()
    ordner.schreibe_kennung(
        (json.dumps(inhalt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    with _kennungen_guard:
        _kennungen[ordner.schluessel] = (time.monotonic(), inhalt)


def kennung_frisch(ordner: Hauptordner) -> dict | None:
    with _kennungen_guard:
        _kennungen.pop(ordner.schluessel, None)
    return _lies_kennung(ordner)


def _mit_kennung_gepruefter_ordner(einstellungen: Einstellungen) -> Hauptordner | None:
    """Der Hauptordner - aber nur, wenn er gekennzeichnet ist; sonst :class:`OhneKennung`."""
    ordner = hauptordner(einstellungen)
    if ordner is None:
        return None
    if _lies_kennung(ordner) is None:
        raise OhneKennung(
            f"Der Ordner {ordner.ort} ist noch nicht als Ordner des Dashboards "
            f"gekennzeichnet (es fehlt die Datei {KENNUNGSDATEI}). Bitte im Programmfenster "
            "unter „Einstellungen“ den Ordner noch einmal wählen und die Frage mit „Ja“ "
            "beantworten."
        )
    return ordner


# Welches Schuljahr Bestand und Mehrjahresbände meinen: das laufende in IServ
# (``app/main.py`` setzt die Quelle je Anfrage, aus Anmeldung und
# ``AppZustand.schuljahr``). Liefert sie nichts (nicht angemeldet, IServ nicht
# erreichbar, keine App), gilt das Schuljahr nach dem Kalender.
schuljahr_quelle: ContextVar[Callable[[], str | None] | None] = ContextVar(
    "sba_schuljahr_quelle", default=None)


def kalender_schuljahr(heute: date) -> str:
    """Das Schuljahr nach dem Kalender: ab dem 1. August das neue (NSchG § 28)."""
    jahr = heute.year if heute.month >= 8 else heute.year - 1
    return f"{jahr}/{jahr + 1}"


def laufendes_schuljahr() -> str:
    """Das Schuljahr, in dessen Ordner Bestand und Mehrjahresbände liegen."""
    quelle = schuljahr_quelle.get()
    if quelle is not None:
        try:
            kennung_ = quelle()
        except Exception:  # noqa: BLE001 - IServ nicht erreichbar: der Kalender
            kennung_ = None
        if kennung_:
            return kennung_
    return kalender_schuljahr(date.today())


def bestandsmappe(einstellungen: Einstellungen) -> Datei | None:
    """Die Bestandsmappe - oder None, solange keine gefunden wird.

    Mit Hauptordner im Ordner des laufenden Schuljahrs, nach der Regel aus
    :func:`app.settings.waehle_mappe` (ohne Planung und Mehrjahresbände).
    """
    ordner = _mit_kennung_gepruefter_ordner(einstellungen)
    if ordner is not None:
        jahr = jahresordner_name(laufendes_schuljahr())
        eintraege = ordner.eintraege(jahr) or []
        name = waehle_mappe([(n, m) for n, m, ist_ordner in eintraege if not ist_ordner],
                            einstellungen.ist_andere_mappe)
        return ordner.datei(jahr, name) if name else None
    pfad = einstellungen.excel_pfad()
    return _datei_fuer(pfad) if pfad else None


def mehrjahresbaende_datei(einstellungen: Einstellungen,
                           schuljahr: str | None = None) -> Datei | None:
    """Die Mehrjahresbände-Übersicht, auch wenn es sie noch nicht gibt.

    Mit Hauptordner im Ordner von ``schuljahr`` (sonst des laufenden): je
    Schuljahr eine Übersicht, die es mit dem Vorjahr vergleicht.
    """
    ordner = _mit_kennung_gepruefter_ordner(einstellungen)
    if ordner is not None:
        kennung_ = schuljahr or laufendes_schuljahr()
        return ordner.datei(jahresordner_name(kennung_),
                            einstellungen.mehrjahresbaende_name(kennung_))
    pfad = einstellungen.mehrjahresbaende_pfad()
    return _datei_fuer(pfad) if pfad else None


def buchplanung_datei(einstellungen: Einstellungen, schuljahr: str) -> Datei | None:
    """Die Planungsdatei dieses Schuljahrs, auch wenn es sie noch nicht gibt."""
    ordner = _mit_kennung_gepruefter_ordner(einstellungen)
    if ordner is not None:
        return ordner.datei(jahresordner_name(schuljahr), einstellungen.buchplanung_name(schuljahr))
    pfad = einstellungen.buchplanung_pfad(schuljahr)
    return _datei_fuer(pfad) if pfad else None


def lose_dateien(einstellungen: Einstellungen) -> list[str]:
    """Excel-Dateien direkt im Hauptordner statt in einem Jahresordner.

    Das Programm liest sie nicht (Entscheidung 2026-12-09: alte Dateien werden
    nicht angefasst); die Startseite nennt sie, damit sie jemand einsortiert.
    """
    ordner = hauptordner(einstellungen)
    if ordner is None:
        return []
    eintraege = ordner.eintraege() or []
    return sorted(n for n, _, ist_ordner in eintraege
                  if not ist_ordner and n.lower().endswith(".xlsx") and not n.startswith("~$"))


def ablageort(einstellungen: Einstellungen) -> str | None:
    """Wo die Mappen liegen, zum Anzeigen - ohne ins Netz zu gehen."""
    if einstellungen.webdav_ordner is not None:
        from .webdav import basis_fuer

        return basis_fuer(einstellungen.iserv_domain) + einstellungen.webdav_ordner
    return str(einstellungen.excel_ordner) if einstellungen.excel_ordner else None
