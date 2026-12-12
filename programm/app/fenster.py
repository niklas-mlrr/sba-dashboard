"""Das Programmfenster: Domain, anmelden, Ordner wählen, Seite öffnen, beenden.

## Warum es das gibt

Bis 2026-09-10 bestand die Bedienung aus einem Konsolenfenster und einem
Browser-Tab. Wer den Tab versehentlich schloss, hatte keinen bedienbaren Weg
mehr, den Server zu beenden - nur noch "das schwarze Fenster zuklappen", was auf
dem Schul-Laptop niemand als Beenden erkennt. Seit 2026-12-11 geht die Konsole
gar nicht mehr auf (``pythonw.exe``, siehe ``app/start.py``); das Fenster ist
damit das einzige Bedienelement.

## Wie es mit dem Server redet: über HTTP, wie der Browser

Das Fenster fasst **keine** internen Objekte der Anwendung an - es stellt
dieselben HTTP-Anfragen an ``127.0.0.1``, die auch die Seite stellt. Das hat drei
Gründe, und der dritte ist der wichtigste:

1. Die Prüfungen und die deutschen Fehlertexte liegen damit weiter an genau einer
   Stelle (``app/api/``, ``app/fehler.py``) und nicht ein zweites Mal hier.
2. Der Server läuft in einem anderen Thread (siehe ``app/start.py``); ein
   Aufruf über HTTP braucht dafür keine Absprache.
3. Die Logik ist ohne tkinter prüfbar: :class:`Fenstersteuerung` kennt nur eine
   URL und gibt Texte zurück. ``tests/test_fenster.py`` hängt sie an einen
   ``TestClient`` und braucht keinen Bildschirm - auf dem Entwicklungsrechner
   gibt es keinen, und in der CI auch nicht.

Benutzt wird ``urllib.request`` aus der Standardbibliothek und nicht
``requests``. ``requests`` ist hier keine direkte Abhängigkeit (es kommt über die
Geschwister-Repos mit), und ``requirements.txt`` ist erzeugt und wird in der CI
gegen ``uv export`` geprüft - eine neue Laufzeitabhängigkeit für fünf POSTs wäre
der teuerste aller Wege.

## Das Passwort

Es geht vom Eingabefeld direkt in die Anfrage und wird danach im Feld **und** in
seiner ``StringVar`` überschrieben. Gehalten wird es nur im Server-Prozess, im
IServ-Client (für eine spätere Neuanmeldung) und in der WebDAV-Verbindung (für
die Mappen im IServ); warum das
unvermeidlich ist und was das Zeitschloss daran ändert, steht in
``app/sitzung.py``.
"""
from __future__ import annotations

import json
import queue
import threading
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Generic, TypeVar
from urllib.parse import quote

if TYPE_CHECKING:
    from .aktualisierung import Auftrag

T = TypeVar("T")

ZEITGRENZE = 30.0  # Sekunden. Die Anmeldung geht über IServ ins Netz.
STATUS_TAKT_MS = 15_000  # Wie oft die Statuszeile nachfragt.
START_TAKT_MS = 100  # Wie oft das Fenster beim Start nach dem Server sieht.


class FensterFehler(RuntimeError):
    """Eine Anfrage ans eigene Backend ist gescheitert - mit Klartext für die Zeile."""


class Rueckfrage(FensterFehler):
    """Der Server will erst eine Antwort: Soll der Ordner der des Dashboards werden?

    ``str(exc)`` ist die Frage. Mit „Ja“ wird derselbe Ordner mit
    ``kennzeichnen=True`` noch einmal geschickt.
    """


@dataclass(frozen=True)
class Antwort:
    """Eine HTTP-Antwort, soweit das Fenster sie braucht."""

    status: int
    koerper: dict[str, Any]

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def fehlertext(self) -> str:
        """Der Klartext des Servers - oder ein eigener, wenn er keinen schickte.

        Jede Fehlerantwort des Dashboards hat die Form
        ``{"fehler": "<deutscher Klartext>"}`` (``app/fehler.py``). Dass dieses
        Feld fehlt, wäre ein Fehler im Server; die Zeile darf deswegen trotzdem
        nicht leer bleiben.
        """
        text = self.koerper.get("fehler")
        if isinstance(text, str) and text.strip():
            return text
        return f"Unerwartete Antwort des Servers (Status {self.status})."


def _anfrage(url: str, methode: str, koerper: dict[str, Any] | None) -> Antwort:
    """Eine JSON-Anfrage an die eigene Adresse. Wirft nur :class:`FensterFehler`."""
    daten = json.dumps(koerper).encode("utf-8") if koerper is not None else None
    anfrage = urllib.request.Request(url, data=daten, method=methode)
    if daten is not None:
        anfrage.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(anfrage, timeout=ZEITGRENZE) as antwort:
            roh = antwort.read()
            status = antwort.status
    except urllib.error.HTTPError as exc:
        # Eine Fehlerantwort ist keine Ausnahme, sondern die Auskunft selbst:
        # 401 "bitte anmelden", 400 "Ordner nicht gefunden". Der Körper steht
        # am HTTPError und wird hier genauso gelesen wie eine 200er-Antwort.
        roh = exc.read()
        status = exc.code
    except urllib.error.URLError as exc:
        raise FensterFehler(
            f"Der Server im Hintergrund antwortet nicht ({exc.reason}). "
            "Bitte das Programm beenden und neu starten."
        ) from exc
    except OSError as exc:
        raise FensterFehler(f"Verbindung zum Server im Hintergrund gestört: {exc}") from exc

    try:
        geparst = json.loads(roh.decode("utf-8")) if roh else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        geparst = {}
    return Antwort(status=status, koerper=geparst if isinstance(geparst, dict) else {})


class Fenstersteuerung:
    """Alles, was das Fenster tut - ohne eine Zeile tkinter.

    ``anfrage`` ist einsetzbar, damit die Tests einen ``TestClient`` einhängen
    können statt einen echten Server zu starten.
    """

    def __init__(
        self,
        url: str,
        *,
        anfrage: Callable[[str, str, dict[str, Any] | None], Antwort] = _anfrage,
        browser_oeffnen: Callable[[str], Any] = webbrowser.open,
        seite_nach_anmeldung: bool = False,
    ) -> None:
        self.url = url.rstrip("/") + "/"
        self._anfrage = anfrage
        self._browser_oeffnen = browser_oeffnen
        self._seite_nach_anmeldung = seite_nach_anmeldung
        # Ob die Seite in diesem Lauf schon aufging, per Knopf oder nach der
        # Anmeldung. Eine Neuanmeldung nach dem Zeitschloss soll keinen zweiten
        # Tab neben den ersten legen.
        self.seite_geoeffnet = False

    def _ruf(self, pfad: str, methode: str = "GET",
             koerper: dict[str, Any] | None = None) -> Antwort:
        return self._anfrage(self.url + pfad.lstrip("/"), methode, koerper)

    # ── Anmeldung ────────────────────────────────────────────────────────────

    def anmelden(self, benutzer: str, passwort: str) -> str:
        """Meldet an. Gibt die Zeile zurück, die das Fenster anzeigt.

        Prüft die leeren Felder selbst, obwohl der Server das auch täte: ein
        Klick auf "Anmelden" mit leeren Feldern soll nicht erst eine Anfrage
        auslösen, deren Antwort dasselbe sagt.

        Die Seite öffnet erst :meth:`seite_nach_anmeldung_oeffnen`: das Fenster
        ruft es, sobald nach der Anmeldung nichts mehr einzurichten ist.
        """
        if not benutzer.strip() or not passwort:
            raise FensterFehler("Bitte IServ-Benutzername und Passwort eingeben.")
        antwort = self._ruf(
            "api/anmeldung", "POST", {"benutzer": benutzer.strip(), "passwort": passwort},
        )
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return self.anmeldezeile(antwort.koerper)

    def abmelden(self) -> str:
        antwort = self._ruf("api/anmeldung", "DELETE")
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return "Abgemeldet."

    def anmeldestatus(self) -> dict[str, Any]:
        antwort = self._ruf("api/anmeldung")
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return antwort.koerper

    @staticmethod
    def anmeldezeile(status: dict[str, Any]) -> str:
        """Wer angemeldet ist - die Zeile über "Abmelden"."""
        if not status.get("angemeldet"):
            return "Nicht angemeldet."
        return f"Angemeldet als {status.get('benutzer') or 'unbekannt'}"

    @staticmethod
    def restzeile(status: dict[str, Any]) -> str:
        """Wann die Anmeldung verfällt, oder leer, wenn der Server es nicht sagt.

        Die Restzeit wird in Minuten **aufgerundet** angezeigt: "verfällt in
        0 Minuten" wäre für 20 Sekunden Restzeit die unfreundlichste aller
        wahren Aussagen.
        """
        rest = status.get("verfaellt_in")
        if not status.get("angemeldet") or not isinstance(rest, (int, float)):
            return ""
        minuten = max(1, -(-int(rest) // 60))
        return f"Verfällt in {minuten} Minuten ohne Benutzung."

    # ── Einstellungen ────────────────────────────────────────────────────────

    def einstellungen(self) -> dict[str, Any]:
        antwort = self._ruf("api/einstellungen")
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return antwort.koerper

    @staticmethod
    def einrichtungsschritt(einstellungen: dict[str, Any]) -> str | None:
        """Was noch fehlt: ``"domain"``, ``"ordner"``, ``"kennung"`` oder nichts.

        ``"kennung"``: ein Ordner ist eingestellt, trägt aber keine Kennungsdatei
        (eingestellt vor 2026-12-09, oder jemand hat sie gelöscht).
        """
        schritt = einstellungen.get("einrichtung")
        return schritt if schritt in ("domain", "ordner", "kennung") else None

    def _speichere(self, koerper: dict[str, Any]) -> dict[str, Any]:
        antwort = self._ruf("api/einstellungen", "POST", koerper)
        frage = antwort.koerper.get("frage")
        if antwort.status == 409 and isinstance(frage, str) and frage:
            raise Rueckfrage(frage)
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return antwort.koerper

    @staticmethod
    def _gespeichert(koerper: dict[str, Any]) -> str:
        """Die Zeile nach dem Wählen: "Gespeichert." und, falls nötig, der Hinweis.

        Die gefundene Bestandsmappe nennt das Fenster nicht: sie ist eine Datei
        unter mehreren im Ordner und nicht das, worum es im Dashboard geht.
        Taugt sie nicht, steht das im Hinweis.
        """
        hinweis = koerper.get("hinweis")
        return f"Gespeichert. {hinweis}" if hinweis else "Gespeichert."

    def speichere_domain(self, server: str) -> str:
        """Speichert die IServ-Domain der Schule."""
        if not server.strip():
            raise FensterFehler("Bitte die IServ-Domain der Schule eingeben.")
        self._speichere({"server": server.strip()})
        return f"Gespeichert. Server: {server.strip()}"

    def speichere_lokalen_ordner(self, ordner: str, *, kennzeichnen: bool = False) -> str:
        """Ein Ordner auf diesem Rechner (Netzlaufwerk). Gibt die Zeile mit der Mappe zurück.

        Trägt er noch keine Kennungsdatei, kommt :class:`Rueckfrage`; mit
        ``kennzeichnen`` wird er zum Ordner des Dashboards.
        """
        if not ordner.strip():
            raise FensterFehler("Bitte einen Ordner wählen.")
        return self._gespeichert(self._speichere(
            {"ordner": ordner.strip(), "kennzeichnen": kennzeichnen}))

    def waehle_iserv_ordner(self, pfad: str, *, kennzeichnen: bool = False) -> str:
        """Ein Ordner im IServ - sonst wie :meth:`speichere_lokalen_ordner`."""
        return self._gespeichert(self._speichere(
            {"webdav_ordner": pfad, "kennzeichnen": kennzeichnen}))

    def iserv_ordner(self, pfad: str = "") -> dict[str, Any]:
        """Die Unterordner eines IServ-Ordners für den Ordnerbrowser."""
        antwort = self._ruf(f"api/webdav/ordner?pfad={quote(pfad, safe='')}")
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return antwort.koerper

    def lege_iserv_ordner_an(self, pfad: str, name: str) -> str:
        """Legt ``name`` in ``pfad`` an und gibt den Pfad des neuen Ordners zurück."""
        if not name.strip():
            raise FensterFehler("Bitte einen Namen für den neuen Ordner eingeben.")
        antwort = self._ruf("api/webdav/ordner", "POST", {"pfad": pfad, "name": name.strip()})
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return str(antwort.koerper.get("pfad") or f"{pfad}/{name.strip()}")

    @staticmethod
    def ortzeile(einstellungen: dict[str, Any]) -> str:
        """Wo gespeichert wird: der IServ-Ordner oder der Ordner auf dem Rechner."""
        webdav = einstellungen.get("webdav_ordner")
        if isinstance(webdav, str) and webdav:
            return f"IServ › {webdav}"
        ordner = einstellungen.get("ordner")
        if isinstance(ordner, str) and ordner:
            return ordner
        return "— nicht eingestellt"

    @staticmethod
    def ordnerhinweis(einstellungen: dict[str, Any]) -> str:
        """Was unter dem Ordner steht: leer, solange mit ihm alles stimmt."""
        if einstellungen.get("gekennzeichnet") is False:
            return "Der Ordner ist noch nicht als Ordner des Dashboards gekennzeichnet."
        return ""

    # ── Seite und Beenden ────────────────────────────────────────────────────

    def seite_oeffnen(self) -> None:
        self._browser_oeffnen(self.url)
        self.seite_geoeffnet = True

    def seite_nach_anmeldung_oeffnen(self) -> bool:
        """Öffnet die Seite nach der Anmeldung, falls gewünscht und noch nicht offen.

        Mit ``seite_nach_anmeldung`` kommt beim Start zuerst nur das Fenster,
        damit die Seite nicht vor der Anmeldung aufgeht und dort ein Abruf
        scheitert. Öffnet sich nach der Anmeldung der Ordnerdialog, ruft das
        Fenster dies erst nach dem Speichern des Ordners - sonst ginge die
        Seite ohne Ordner auf. Gibt zurück, ob die Seite jetzt aufging.
        """
        if not self._seite_nach_anmeldung or self.seite_geoeffnet:
            return False
        self.seite_oeffnen()
        return True

    def beenden(self) -> str:
        """Fährt den Server herunter.

        Eine abgebrochene Verbindung ist hier **Erfolg**: der Server kann
        heruntergefahren sein, bevor er die Antwort noch losgeschickt hat. Die
        Oberfläche auf der Seite behandelt das genauso (``app/static/app.js``).
        """
        try:
            antwort = self._ruf("api/beenden", "POST")
        except FensterFehler:
            return "Das Dashboard wurde beendet."
        if not antwort.ok:
            raise FensterFehler(antwort.fehlertext)
        return "Das Dashboard wurde beendet."


class Startlauf:
    """Fährt den Server in einem Nebenthread hoch und hält das Ergebnis bereit.

    Ohne tkinter, damit die Übergabe zwischen den Threads prüfbar bleibt: das
    Fenster fragt :meth:`ergebnis` in seinem Takt ab, statt dass der Nebenthread
    selbst in Tk hineinruft.
    """

    def __init__(self, hochfahren: Callable[[], str]) -> None:
        self._ablage: queue.Queue[str | FensterFehler] = queue.Queue(maxsize=1)
        self._thread = threading.Thread(target=self._lauf, args=(hochfahren,),
                                        name="sba-start", daemon=True)
        self._thread.start()

    def _lauf(self, hochfahren: Callable[[], str]) -> None:
        try:
            self._ablage.put(hochfahren())
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - jeder Fehler wird zur Zeile
            text = str(exc).strip() or f"Unerwarteter Fehler beim Start ({type(exc).__name__})."
            self._ablage.put(FensterFehler(text))

    def ergebnis(self) -> str | FensterFehler | None:
        """Die Adresse, der Fehler - oder ``None``, solange der Start noch läuft."""
        try:
            return self._ablage.get_nowait()
        except queue.Empty:
            return None

    def warte(self, zeitgrenze: float | None = None) -> None:
        self._thread.join(zeitgrenze)


@dataclass(frozen=True)
class Erledigt(Generic[T]):
    """Das Ende einer :class:`Hintergrund`-Aufgabe: ihr Wert oder ihr Fehler."""

    wert: T | None
    fehler: Exception | None


class Hintergrund(Generic[T]):
    """Eine langsame Aufgabe (Netz, Git) neben dem Fenster, wie :class:`Startlauf`.

    Die Aufgabe bekommt eine Funktion, mit der sie Zwischenstände meldet; das
    Fenster holt Meldungen und Ergebnis in seinem Takt ab, denn Tk darf nur
    der Hauptthread anfassen.
    """

    def __init__(self, aufgabe: Callable[[Callable[[str], None]], T]) -> None:
        self._ablage: queue.Queue[Erledigt[T]] = queue.Queue(maxsize=1)
        self._meldungen: queue.Queue[str] = queue.Queue()
        self._thread = threading.Thread(target=self._lauf, args=(aufgabe,),
                                        name="sba-hintergrund", daemon=True)
        self._thread.start()

    def _lauf(self, aufgabe: Callable[[Callable[[str], None]], T]) -> None:
        try:
            self._ablage.put(Erledigt(aufgabe(self._meldungen.put), None))
        except Exception as exc:  # noqa: BLE001 - jeder Fehler wird zur Zeile
            self._ablage.put(Erledigt(None, exc))

    def meldungen(self) -> list[str]:
        """Die Zwischenstände seit dem letzten Aufruf."""
        gesammelt: list[str] = []
        while True:
            try:
                gesammelt.append(self._meldungen.get_nowait())
            except queue.Empty:
                return gesammelt

    def ergebnis(self) -> Erledigt[T] | None:
        """``None``, solange die Aufgabe läuft."""
        try:
            return self._ablage.get_nowait()
        except queue.Empty:
            return None

    def warte(self, zeitgrenze: float | None = None) -> None:
        self._thread.join(zeitgrenze)


HINWEIS_FESTSTELLTASTE = "Die Feststelltaste ist aktiviert."
_TK_LOCK = 0x2  # Bit "Lock" in event.state, auf allen Plattformen von Tk


def _feststelltaste_windows() -> bool:
    # Die Abfrage steht hinter der Plattformprüfung, damit mypy ``windll`` nur
    # dort prüft, wo es das gibt - ohne ``type: ignore``, das je nach
    # Plattform mal nötig und mal "unused" wäre.
    import sys

    if sys.platform != "win32":
        return False
    import ctypes

    vk_capital = 0x14
    return bool(ctypes.windll.user32.GetKeyState(vk_capital) & 1)


def feststelltaste_an(zustand: int | str) -> bool:
    """Ob die Feststelltaste eingerastet ist; ``zustand`` ist ``event.state`` von Tk.

    Unter Windows fragt das System selbst: ``event.state`` ist beim Druck auf die
    Feststelltaste noch der Stand davor, und ein ``<FocusIn>`` trägt gar keinen
    (Tk liefert dann ``"??"``). Das Fenster soll den Hinweis aber schon zeigen,
    wenn man ins Passwortfeld klickt, bevor ein Zeichen getippt ist.
    Anderswo (nur Entwicklung) genügt das Bit aus dem Ereignis.
    """
    import sys

    if sys.platform == "win32":
        return _feststelltaste_windows()
    try:
        return bool(int(zustand) & _TK_LOCK)
    except (TypeError, ValueError):
        return False


# ── Die Tk-Hülle ──────────────────────────────────────────────────────────────
#
# Ab hier beginnt der Teil, der einen Bildschirm braucht. Er enthält bewusst
# keine Entscheidung mehr, nur Widgets und Weiterleitungen an die Steuerung
# oben - was er anzeigt, steht dort und ist dort geprüft.

def tkinter_verfuegbar() -> tuple[bool, str]:
    """Ob ein Fenster gebaut werden kann, und wenn nicht: warum nicht.

    Zwei Gründe kommen vor. Auf einem Linux-Rechner ohne Bildschirm (dem
    Entwicklungs-VPS, der CI) fehlt ``DISPLAY``; auf einem Python ohne Tk-Bindung
    scheitert der Import. Beides ist kein Fehler, sondern der Fall
    "dann eben ohne Fenster" - ``app/start.py`` macht daraus einen Hinweis.
    """
    import os
    import sys

    try:
        import tkinter  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - auch ein ImportError im C-Teil zählt
        return False, f"tkinter ist in diesem Python nicht verfügbar ({exc})."
    if sys.platform not in ("win32", "darwin") and not os.environ.get("DISPLAY"):
        return False, "Kein Bildschirm gefunden (DISPLAY ist nicht gesetzt)."
    return True, ""


def starte(hochfahren: Callable[[], str], *, version: str = "",
           seite_nach_anmeldung: bool = True,
           programmordner: Path | None = None) -> Auftrag | None:
    """Baut das Fenster und gibt erst zurück, wenn es geschlossen wurde.

    Das Fenster steht sofort und zeigt "Das Programm startet", während
    ``hochfahren`` im Nebenthread den Server aufbaut; es gibt die Adresse des
    lauschenden Servers zurück oder wirft mit Klartext. Erst danach werden die
    Knöpfe bedienbar.

    Muss auf dem **Hauptthread** laufen (Tk-Vorgabe); der Server läuft deshalb
    im Nebenthread, siehe ``app/start.py``.

    Mit ``programmordner`` (nur im Produktivmodus, ``app/aktualisierung.py``)
    gibt es „Auf Updates prüfen“. Zurück kommt dann womöglich ein Auftrag: das
    Fenster wurde für ein Update geschlossen, und ``app/start.py`` startet den
    Helfer, der austauscht und neu startet.
    """
    from ._fenster_tk import Hauptfenster

    fenster = Hauptfenster(version=version, programmordner=programmordner)
    start = Startlauf(hochfahren)

    # Tk darf nur vom Hauptthread aus angefasst werden. Der Nebenthread legt
    # sein Ergebnis deshalb nur ab, und das Fenster holt es im eigenen Takt.
    def _pruefe() -> None:
        ergebnis = start.ergebnis()
        if ergebnis is None:
            fenster.wurzel.after(START_TAKT_MS, _pruefe)
        elif isinstance(ergebnis, str):
            fenster.bereit(Fenstersteuerung(ergebnis, seite_nach_anmeldung=seite_nach_anmeldung))
        else:
            fenster.startfehler(str(ergebnis))

    fenster.wurzel.after(START_TAKT_MS, _pruefe)
    fenster.laufen()
    return fenster.neustart
