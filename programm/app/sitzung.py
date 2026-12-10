"""Die Anmeldung als Zustand - der einzige Ort, an dem Zugangsdaten liegen.

Bis 2026-09-10 fragte der Abruf-Dialog im Browser bei **jedem** Abruf erneut
nach Benutzername und Passwort, und das Passwort überlebte die eine Anfrage
nicht. Seit es ein Programmfenster gibt, meldet man sich dort **einmal** an; die
Anmeldung hält, bis sie verfällt, abgemeldet oder das Programm beendet wird.

## Warum das Passwort dabei im Speicher bleibt

Es lässt sich nicht vermeiden. ``AusleiheClient`` hält das Passwort selbst
(``ausleihe/client.py``) und **braucht** es weiter: läuft die IServ-Sitzung ab,
meldet er sich bei einem 401 selbsttätig neu an. Einen angemeldeten Client ohne
Passwort gibt es also nicht - "nur die Sitzung halten" wäre eine Zusage, die
diese Klasse nicht einhalten könnte.

Was sie stattdessen zusagt, und was die Tests in ``tests/test_sitzung.py``
festhalten:

* **Zwei Besitzer, eine Lebensdauer.** Das Passwort liegt im Client-Objekt und
  in der WebDAV-``Verbindung`` (``app/webdav.py``), über die die Mappen im
  IServ gelesen und gespeichert werden (seit 2026-12-08). Beide entstehen bei
  derselben Anmeldung und fallen gemeinsam weg - beim Abmelden wie beim
  Zeitschloss. Sonst liegt es nirgends: nicht in einem Feld dieser Klasse,
  nicht im ``AppZustand``, nicht im Fortschrittszustand des Abrufs, nicht in
  einer Antwort und nicht im Log.
* **Nie auf der Platte.** Anders als Server und Ordner (die in der
  Benutzerkonfiguration landen, siehe ``app/settings.py``) wird hiervon nichts
  gespeichert.
* **Ein Zeitschloss.** Nach :data:`ABLAUF_SEKUNDEN` ohne Benutzung werden
  Client und Verbindung verworfen. Benutzung ist ein Abruf, ein Entscheid in
  der Änderungsliste und jeder Zugriff auf eine Mappe im WebDAV. Das ist der
  einzige wirksame Hebel auf die Liegezeit: er verkürzt sie von "bis der
  Laptop abends zuklappt" auf die tatsächliche Arbeitsphase.

Was **nicht** zugesagt wird, und zwar bewusst nicht: dass das Passwort nach dem
Verwerfen aus dem Speicher verschwunden *ist*. Python-Strings sind
unveränderlich; sie lassen sich nicht überschreiben. ``abmelden`` macht sie
unerreichbar, mehr kann es nicht - und ein ``bytearray``-Umweg, der danach
aussieht, als könnte er mehr, wäre schlimmer als diese Zeile hier.
"""
from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from typing import Any

from .refresh import AusleiheProtokoll, ClientFabrik, melde_an
from .settings import Einstellungen, EinstellungsFehler
from .webdav import Verbindung, basis_fuer

VerbindungsFabrik = Callable[[str, str, str], Verbindung]


def webdav_verbindung(domain: str, benutzer: str, passwort: str) -> Verbindung:
    """Die Verbindung zum WebDAV der Schule, mit derselben Anmeldung wie der Abruf."""
    return Verbindung(basis_fuer(domain), benutzer, passwort)

# Dreißig Minuten ohne Benutzung. Lang genug, dass eine Arbeitsphase nicht
# unterbrochen wird, kurz genug, dass ein vergessenes Fenster über Nacht kein
# Passwort mehr hält.
ABLAUF_SEKUNDEN = 30 * 60

# Nur für den Handtest auf einem echten Rechner (docs/schul-laptop-test.md):
# das Zeitschloss ist sonst nicht in vertretbarer Zeit zu beobachten. In den
# automatischen Tests wird stattdessen die Zeitquelle eingesetzt.
_UMGEBUNGSSCHLUESSEL = "SBA_ANMELDUNG_ABLAUF"


class NichtAngemeldet(RuntimeError):
    """Es wurde noch keine Anmeldung vorgenommen - führt zu HTTP 401."""


class Abgelaufen(RuntimeError):
    """Die Anmeldung ist verfallen - führt ebenfalls zu HTTP 401."""


def _ablauf_aus_umgebung() -> int:
    roh = os.environ.get(_UMGEBUNGSSCHLUESSEL)
    if roh is None:
        return ABLAUF_SEKUNDEN
    try:
        wert = int(roh)
    except ValueError:
        return ABLAUF_SEKUNDEN
    return wert if wert > 0 else ABLAUF_SEKUNDEN


class Anmeldung:
    """Die IServ-Anmeldung einer Dashboard-Instanz.

    Eine je Anwendung (``AppZustand.anmeldung``), wie ``RefreshManager`` - zwei
    gestartete Fenster und jeder Test haben damit ihre eigene, und keine sieht
    die andere.

    ``zeit`` ist einsetzbar, damit ``tests/test_sitzung.py`` das Zeitschloss
    ohne ``sleep`` prüfen kann; produktiv ist es ``time.monotonic``, das im
    Gegensatz zu ``time.time`` keine Zeitumstellung mitmacht.
    """

    def __init__(
        self,
        *,
        ablauf_sekunden: int | None = None,
        zeit: Callable[[], float] = time.monotonic,
        verbindungs_fabrik: VerbindungsFabrik = webdav_verbindung,
    ) -> None:
        self._lock = threading.Lock()
        self._zeit = zeit
        self._ablauf = ablauf_sekunden if ablauf_sekunden is not None else _ablauf_aus_umgebung()
        # Einsetzbar, damit die Tests gegen einen lokalen wsgidav laufen statt
        # gegen https://<domain>/webdav/.
        self._verbindungs_fabrik = verbindungs_fabrik
        self._client: AusleiheProtokoll | None = None
        self._verbindung: Verbindung | None = None
        self._benutzer: str | None = None
        self._zuletzt = 0.0

    # ── Anmelden und Abmelden ────────────────────────────────────────────────

    def anmelden(
        self,
        einstellungen: Einstellungen,
        benutzer: str,
        passwort: str,
        *,
        client_factory: ClientFabrik | None = None,
    ) -> None:
        """Meldet bei IServ an und behält den Client. Fehler fliegen durch.

        Die Anmeldung passiert **vor** dem Lock: sie geht ins Netz und dauert
        eine knappe Sekunde: währenddessen soll ``status()`` aus dem
        Fenster-Timer nicht blockieren. Schlägt sie fehl, bleibt eine
        bestehende Anmeldung unangetastet - ein Tippfehler im zweiten Versuch
        wirft niemanden aus einer laufenden Sitzung.
        """
        if not einstellungen.iserv_domain:
            raise EinstellungsFehler(
                "Es ist noch keine IServ-Domain eingestellt. Bitte zuerst die Domain "
                "der Schule eingeben."
            )
        client = melde_an(
            einstellungen.iserv_domain, benutzer, passwort, client_factory=client_factory,
        )
        # Baut nur das Objekt, geht nicht ins Netz: eine falsche Anmeldung hat
        # der Abruf-Client eben schon abgewiesen.
        verbindung = self._verbindungs_fabrik(einstellungen.iserv_domain, benutzer, passwort)
        with self._lock:
            self._client = client
            self._verbindung = verbindung
            self._benutzer = benutzer
            self._zuletzt = self._zeit()

    def abmelden(self) -> None:
        """Verwirft Client und Verbindung - die beiden Besitzer des Passworts."""
        with self._lock:
            self._verwerfe()

    def _verwerfe(self) -> None:
        """Nur unter Lock."""
        self._client = None
        self._verbindung = None
        self._benutzer = None
        self._zuletzt = 0.0

    # ── Benutzung ────────────────────────────────────────────────────────────

    def client(self) -> AusleiheProtokoll:
        """Der angemeldete Client, und setzt dabei das Zeitschloss zurück.

        Ein bereits laufender Abruf hält seine **eigene** Referenz auf den
        Client (``RefreshManager.starte`` bekommt ihn als Parameter). Verfällt
        die Anmeldung mitten in einem langen Lauf, wird ihm deshalb nichts
        entzogen - er läuft zu Ende, und erst der *nächste* Abruf verlangt eine
        neue Anmeldung. Das ist der Grund, warum hier kein Wächter gegen einen
        laufenden Abruf nötig ist.
        """
        with self._lock:
            return self._benutze()

    def verbindung(self) -> Verbindung:
        """Die WebDAV-Verbindung der Anmeldung; zählt als Benutzung.

        Jeder Zugriff auf eine Mappe im WebDAV geht hierüber
        (``app/ablage.py``). Wer am Dashboard arbeitet, ohne abzurufen, soll
        nach dreißig Minuten nicht plötzlich vor einer leeren Seite stehen.
        """
        with self._lock:
            self._benutze()
            assert self._verbindung is not None
            return self._verbindung

    def benutzer(self) -> str:
        """Wer angemeldet ist - das Kürzel, mit dem ein Antrag entschieden wird.

        Zählt als Benutzung wie :meth:`client`: wer die Änderungsliste
        durchgeht, arbeitet an der Mappe, und soll nicht nach dreißig Minuten
        mitten im Entscheiden hinausfliegen.
        """
        with self._lock:
            self._benutze()
            assert self._benutzer is not None
            return self._benutzer

    def _benutze(self) -> AusleiheProtokoll:
        """Prüft die Anmeldung und setzt das Zeitschloss zurück. Nur unter Lock."""
        client = self._client
        if client is None:
            raise NichtAngemeldet(
                "Nicht bei IServ angemeldet. Bitte im Programmfenster anmelden."
            )
        if self._verfallen():
            self._verwerfe()
            raise Abgelaufen(
                f"Die Anmeldung ist nach {self._ablauf // 60} Minuten ohne Benutzung "
                "abgelaufen. Bitte im Programmfenster erneut anmelden."
            )
        self._zuletzt = self._zeit()
        return client

    def status(self) -> dict[str, Any]:
        """Was das Fenster anzeigt. Enthält den Benutzernamen, nie das Passwort.

        Fragt **nicht** als Benutzung: der Fenster-Timer ruft das alle paar
        Sekunden auf, und ein offenes Fenster ist keine Arbeit an der Mappe.
        Würde ``status`` das Zeitschloss zurücksetzen, liefe es nie ab.
        """
        with self._lock:
            if self._client is not None and self._verfallen():
                self._verwerfe()
            angemeldet = self._client is not None
            return {
                "angemeldet": angemeldet,
                "benutzer": self._benutzer,
                "verfaellt_in": (
                    max(0, round(self._zuletzt + self._ablauf - self._zeit()))
                    if angemeldet else None
                ),
                "ablauf_sekunden": self._ablauf,
            }

    def _verfallen(self) -> bool:
        """Nur unter gehaltenem Lock aufrufen."""
        return self._zeit() - self._zuletzt >= self._ablauf

    def __repr__(self) -> str:
        """Ohne den Client - sein ``repr`` zeigt je nach Fassung Attribute.

        ``tests/test_refresh.py`` prüft, dass das Passwort in keinem Zustand
        des Programms auftaucht; ein voreiliges ``repr`` des Clients wäre genau
        der Weg, auf dem es das eines Tages doch täte.
        """
        zustand = "angemeldet" if self._client is not None else "abgemeldet"
        return f"<Anmeldung {zustand} benutzer={self._benutzer!r}>"
