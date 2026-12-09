"""Ein schmaler WebDAV-Client für das WebDAV von IServ.

Nur, was :class:`app.ablage.WebdavDatei` braucht: Eigenschaften lesen
(PROPFIND), Dateien holen und ablegen (GET, PUT), kopieren und verschieben
(COPY, MOVE), sperren (LOCK, UNLOCK), Ordner anlegen (MKCOL). Gemessen ist das
Verhalten von IServ in ``docs/roadmap.md`` („WebDAV statt Netzlaufwerk“) mit
``tools/webdav_probe.py``; die Tests laufen gegen einen lokalen wsgidav.

Zwei Dinge gelten für jede Anfrage:

* **Keine Weiterleitungen.** ``requests`` könnte die Zugangsdaten sonst an ein
  anderes Ziel schicken; eine Weiterleitung heißt hier: falsche Adresse.
* **401 und 403 heißen „Anmeldung falsch“ - außer beim Schreiben.** IServ
  beantwortet ein falsches Passwort mit 403, auf alles, auch OPTIONS (gemessen
  2026-12-08). Ein 403 auf eine schreibende Anfrage (PUT, MOVE, LOCK, MKCOL …)
  kann aber auch heißen: in diesem Ordner keine Schreibrechte, etwa in einem
  Gruppenordner. Dann fragt der Client einmal lesend an der Basis nach; geht
  das durch, ist es :class:`KeineSchreibrechte`, sonst :class:`AnmeldungAbgelehnt`.
"""
from __future__ import annotations

import threading
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote, unquote, urlsplit

import requests

from .excel import ExcelFehlt

D = "{DAV:}"
ZEITGRENZE = 30.0

# Woran andere Dashboards (und dieses) die eigene WebDAV-Sperre erkennen. Steht
# im ``<owner>`` jeder Sperre und kommt per ``lockdiscovery`` zurück.
SPERR_BESITZER = "SBA Dashboard"
# Excel für Mac über Finder-WebDAV sperrt mit diesem Besitzer (gemessen
# 2026-12-04): kein Name, nur die Herkunft.
APPLE_BESITZER = "http://www.apple.com/webdav_fs/"

_PROPFIND = (
    b'<?xml version="1.0" encoding="utf-8"?>'
    b'<d:propfind xmlns:d="DAV:"><d:prop>'
    b"<d:resourcetype/><d:getlastmodified/><d:getcontentlength/><d:lockdiscovery/>"
    b"</d:prop></d:propfind>"
)

_LOCKINFO = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:lockinfo xmlns:d="DAV:">'
    "<d:lockscope><d:exclusive/></d:lockscope>"
    "<d:locktype><d:write/></d:locktype>"
    f"<d:owner>{SPERR_BESITZER}</d:owner>"
    "</d:lockinfo>"
).encode()

_XML = {"Content-Type": "application/xml; charset=utf-8"}

# Anfragen, die nichts verändern: ein 403 darauf heißt immer „Anmeldung falsch“.
_LESEND = frozenset({"GET", "HEAD", "OPTIONS", "PROPFIND"})

# Die Ordnerlisten eines Seitenaufrufs (Sparplan 2026-12-09, Schritt 5). Die
# Startseite fragte denselben Ordner bis zu viermal ab - Mappe finden,
# Änderungszeit, "in Excel offen?", "von wem?" -, bei rund 0,25 s je Anfrage
# am IServ. Gilt nur innerhalb von :func:`eine_liste_je_aufruf` (eine Anfrage
# an das Dashboard, ``app/main.py``); jede schreibende WebDAV-Anfrage leert
# den Speicher, und wer eine frische Liste braucht (vor dem Sperren und
# Schreiben, beim Warten auf eine fehlende Mappe), fragt mit ``frisch=True``.
_listen: ContextVar[dict[tuple[int, str], dict[str, Eintrag] | None] | None] = (
    ContextVar("sba_webdav_listen", default=None))


@contextmanager
def eine_liste_je_aufruf() -> Iterator[None]:
    """Innerhalb dieses Blocks wird jeder Ordner höchstens einmal gelistet."""
    marke = _listen.set({})
    try:
        yield
    finally:
        _listen.reset(marke)


def ohne_listenspeicher() -> None:
    """Für einen Thread, der den Kontext einer Anfrage erbt, aber länger lebt
    (der Abruf, ``app/refresh.py``): er listet immer frisch."""
    _listen.set(None)


def basis_fuer(domain: str) -> str:
    """Die WebDAV-Adresse von IServ zu einer Domain: ``https://<domain>/webdav/``."""
    return f"https://{domain.strip().strip('/')}/webdav/"


class AnmeldungAbgelehnt(RuntimeError):
    """IServ nimmt Benutzername oder Passwort nicht an - HTTP 401."""


class KeineSchreibrechte(RuntimeError):
    """Die Anmeldung gilt, aber IServ lässt hier nicht schreiben - HTTP 403."""


class NichtErreichbar(ExcelFehlt):
    """IServ antwortet nicht oder nicht verwertbar - wie eine fehlende Mappe 503."""


@dataclass(frozen=True)
class Eintrag:
    """Eine Datei oder ein Ordner aus einer PROPFIND-Antwort."""

    name: str
    ist_ordner: bool
    geaendert: datetime | None
    groesse: int | None
    sperr_besitzer: tuple[str, ...] = ()

    @property
    def mtime(self) -> float | None:
        return self.geaendert.timestamp() if self.geaendert else None


@dataclass(frozen=True)
class Sperre:
    """Eine eigene WebDAV-Sperre: das Token und die URL, für die es gilt."""

    url: str
    token: str
    # LOCK mit 201 statt 200: die Datei gab es nicht, der LOCK hat sie leer
    # angelegt. IServ tut das (gemessen 2026-12-08, Phase 2), wsgidav auch.
    angelegt: bool = False

    @property
    def if_kopf(self) -> str:
        """Getaggte If-Liste: das Token gilt nur für diese URL.

        Ohne Tag prüft der Server das Token beim MOVE auch an der Quelle (der
        Nachbardatei) und lehnt ab - gemessen am IServ 2026-12-03.
        """
        return f"<{self.url}> (<{self.token}>)"


@dataclass
class Verbindung:
    """Eine Basisadresse mit Anmeldung, z. B. ``https://schule.de/webdav/``.

    Das Passwort steht nicht in ``repr`` und in keiner Meldung: es geht nur
    über ``requests`` (Basic-Auth) an genau diese Adresse.
    """

    basis: str
    benutzer: str
    passwort: str = field(repr=False)
    zeitgrenze: float = ZEITGRENZE
    _sitzung: requests.Session | None = field(default=None, init=False, repr=False)
    _schloss: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        self.basis = self.basis.rstrip("/") + "/"
        teile = urlsplit(self.basis)
        if teile.scheme not in ("https", "http") or not teile.netloc:
            raise ValueError(f"Keine WebDAV-Adresse: {self.basis!r}")

    @property
    def sitzung(self) -> requests.Session:
        with self._schloss:
            if self._sitzung is None:
                sitzung = requests.Session()
                sitzung.auth = (self.benutzer, self.passwort)
                sitzung.headers["User-Agent"] = "sba-dashboard"
                self._sitzung = sitzung
            return self._sitzung

    def url(self, pfad: str) -> str:
        """Die volle URL zu einem Pfad unter der Basis, Ordner mit ``/`` am Ende."""
        teil = quote(pfad.strip("/"), safe="/")
        if teil and pfad.endswith("/"):
            teil += "/"
        return self.basis + teil

    def anfrage(self, methode: str, pfad: str, *, erwartet: tuple[int, ...] = (),
                headers: dict[str, str] | None = None,
                data: bytes | None = None) -> requests.Response:
        """Eine Anfrage; Anmeldung falsch → :class:`AnmeldungAbgelehnt`, schreiben
        verboten → :class:`KeineSchreibrechte`, Netz weg → :class:`NichtErreichbar`.
        Mit ``erwartet`` ist jeder andere Status ebenfalls :class:`NichtErreichbar`."""
        if methode not in _LESEND and (gemerkt := _listen.get()) is not None:
            gemerkt.clear()
        antwort = self._schicke(methode, pfad, headers=headers, data=data)
        if antwort.status_code == 403 and methode not in _LESEND and self._anmeldung_gilt():
            raise KeineSchreibrechte(
                f"IServ lässt in {self._ordner_von(pfad)} nicht schreiben (keine "
                "Schreibrechte). Bitte einen Ordner wählen, in dem dieses Konto Dateien "
                "ändern darf, oder in IServ die Rechte der Gruppe prüfen."
            )
        if antwort.status_code in (401, 403):
            raise AnmeldungAbgelehnt(
                "IServ nimmt die Anmeldung nicht an: Benutzername oder Passwort falsch."
            )
        if erwartet and antwort.status_code not in erwartet:
            raise NichtErreichbar(
                f"IServ hat {methode} auf {pfad} mit HTTP {antwort.status_code} beantwortet."
            )
        return antwort

    def _schicke(self, methode: str, pfad: str, *, headers: dict[str, str] | None = None,
                 data: bytes | None = None) -> requests.Response:
        try:
            return self.sitzung.request(
                methode, self.url(pfad), headers=headers, data=data,
                timeout=self.zeitgrenze, allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise NichtErreichbar(
                f"IServ ist gerade nicht erreichbar ({type(exc).__name__}). "
                "Bitte die Netzverbindung prüfen und es erneut versuchen."
            ) from exc

    def _anmeldung_gilt(self) -> bool:
        """Nach einem 403 beim Schreiben: nimmt IServ die Anmeldung zum Lesen an?

        Kostet eine Anfrage, aber nur im Fehlerfall. Bei falschem Passwort
        antwortet IServ hier nach etwa 2 s mit 403 (gemessen 2026-12-08).
        """
        antwort = self._schicke("PROPFIND", "", data=_PROPFIND,
                                headers={"Depth": "0", **_XML})
        return antwort.status_code == 207

    @staticmethod
    def _ordner_von(pfad: str) -> str:
        """Der Ordner, in dem geschrieben werden sollte, für die Meldung.

        Bei einer Datei ihr Ordner, bei MKCOL (``…/neu/``) der Ordner darüber.
        """
        ordner = [t for t in pfad.strip("/").split("/") if t][:-1]
        return f"„{'/'.join(ordner)}“" if ordner else "diesem Ordner"

    # ── Lesen ────────────────────────────────────────────────────────────────

    def eigenschaften(self, pfad: str, tiefe: str = "0") -> list[Eintrag] | None:
        """PROPFIND; ``None``, wenn es den Pfad nicht gibt (404)."""
        antwort = self.anfrage("PROPFIND", pfad, data=_PROPFIND,
                               headers={"Depth": tiefe, **_XML}, erwartet=(207, 404))
        if antwort.status_code == 404:
            return None
        return lies_multistatus(antwort.content)

    def eintrag(self, pfad: str) -> Eintrag | None:
        eintraege = self.eigenschaften(pfad, "0")
        return eintraege[0] if eintraege else None

    def liste(self, ordner: str, *, frisch: bool = False) -> dict[str, Eintrag] | None:
        """Der Inhalt eines Ordners nach Namen (ohne den Ordner selbst).

        Innerhalb von :func:`eine_liste_je_aufruf` nur einmal je Ordner, außer
        mit ``frisch``.
        """
        gemerkt = _listen.get()
        schluessel = (id(self), ordner.strip("/"))
        if gemerkt is not None and not frisch and schluessel in gemerkt:
            liste = gemerkt[schluessel]
            return None if liste is None else dict(liste)
        eintraege = self.eigenschaften(ordner.rstrip("/") + "/", "1")
        liste = None if eintraege is None else {e.name: e for e in eintraege[1:]}
        if gemerkt is not None:
            gemerkt[schluessel] = liste
        return None if liste is None else dict(liste)

    def hole(self, pfad: str) -> bytes | None:
        """GET; ``None`` bei 404."""
        antwort = self.anfrage("GET", pfad, erwartet=(200, 404))
        return None if antwort.status_code == 404 else antwort.content

    # ── Schreiben ────────────────────────────────────────────────────────────

    def sperre(self, pfad: str, *, sekunden: int = 60) -> Sperre | None:
        """LOCK; ``None``, wenn schon jemand sperrt (423)."""
        antwort = self.anfrage("LOCK", pfad, data=_LOCKINFO,
                               headers={"Timeout": f"Second-{sekunden}", "Depth": "0", **_XML},
                               erwartet=(200, 201, 423))
        if antwort.status_code == 423:
            return None
        token = antwort.headers.get("Lock-Token", "").strip().strip("<>")
        if not token:
            raise NichtErreichbar(f"IServ hat {pfad} gesperrt, aber kein Sperr-Token geschickt.")
        return Sperre(url=self.url(pfad), token=token, angelegt=antwort.status_code == 201)

    def entsperre(self, pfad: str, sperre: Sperre) -> None:
        """UNLOCK; Fehler zählen nicht - die Sperre läuft ohnehin ab."""
        try:
            self.anfrage("UNLOCK", pfad, headers={"Lock-Token": f"<{sperre.token}>"})
        except (NichtErreichbar, AnmeldungAbgelehnt, KeineSchreibrechte):
            pass

    def lege_ab(self, pfad: str, inhalt: bytes, *, nur_neu: bool = False,
                sperre: Sperre | None = None) -> int:
        """PUT mit ``Content-Length`` (``requests`` setzt sie bei ``bytes``).

        Finder-WebDAV lädt ohne Länge hoch, und am 2026-12-04 blieb danach eine
        0-Byte-Mappe zurück. Deshalb hier nie ein Datenstrom, immer ``bytes``.
        """
        headers = {"Content-Type": "application/octet-stream"}
        if nur_neu:
            headers["If-None-Match"] = "*"
        if sperre is not None:
            headers["If"] = sperre.if_kopf
        return self.anfrage("PUT", pfad, data=inhalt, headers=headers).status_code

    def kopiere(self, quelle: str, ziel: str) -> int:
        return self.anfrage("COPY", quelle, headers={
            "Destination": self.url(ziel), "Overwrite": "F"}).status_code

    def verschiebe(self, quelle: str, ziel: str, *, sperre: Sperre | None = None) -> int:
        headers = {"Destination": self.url(ziel), "Overwrite": "T"}
        if sperre is not None:
            headers["If"] = sperre.if_kopf
        return self.anfrage("MOVE", quelle, headers=headers).status_code

    def loesche(self, pfad: str) -> int:
        return self.anfrage("DELETE", pfad).status_code

    def lege_ordner_an(self, pfad: str) -> None:
        """MKCOL; einen vorhandenen Ordner (405) lässt es stehen."""
        self.anfrage("MKCOL", pfad.rstrip("/") + "/", erwartet=(201, 405))


def _datum(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return parsedate_to_datetime(text.strip())
    except (TypeError, ValueError):
        return None


def lies_multistatus(roh: bytes) -> list[Eintrag]:
    """Die Einträge einer 207-Antwort, in der Reihenfolge des Servers.

    Der erste Eintrag ist bei ``Depth: 1`` der Ordner selbst. Namen kommen
    URL-dekodiert zurück; IServ liefert Umlaute als NFC (gemessen).
    """
    eintraege: list[Eintrag] = []
    for resp in ET.fromstring(roh).iter(f"{D}response"):
        href = unquote(urlsplit(resp.findtext(f"{D}href") or "").path)
        name = href.rstrip("/").rsplit("/", 1)[-1]
        props: dict[str, ET.Element] = {}
        for propstat in resp.iter(f"{D}propstat"):
            if " 200" not in (propstat.findtext(f"{D}status") or ""):
                continue
            prop = propstat.find(f"{D}prop")
            if prop is not None:
                for kind in prop:
                    props[kind.tag] = kind
        typ = props.get(f"{D}resourcetype")
        laenge_el = props.get(f"{D}getcontentlength")
        laenge = (laenge_el.text or "").strip() if laenge_el is not None else ""
        besitzer: list[str] = []
        sperren = props.get(f"{D}lockdiscovery")
        if sperren is not None:
            for aktiv in sperren.iter(f"{D}activelock"):
                owner = aktiv.find(f"{D}owner")
                text = " ".join(owner.itertext()).strip() if owner is not None else ""
                besitzer.append(text)
        mod_el = props.get(f"{D}getlastmodified")
        eintraege.append(Eintrag(
            name=name,
            ist_ordner=typ is not None and typ.find(f"{D}collection") is not None,
            geaendert=_datum(mod_el.text if mod_el is not None else None),
            groesse=int(laenge) if laenge.isdigit() else None,
            sperr_besitzer=tuple(besitzer),
        ))
    return eintraege
