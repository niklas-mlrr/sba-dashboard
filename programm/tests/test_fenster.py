"""Das Programmfenster, geprüft ohne Bildschirm.

Möglich ist das, weil die Logik in ``Fenstersteuerung`` steckt und dort nur eine
URL kennt (Begründung im Modul-Docstring von ``app/fenster.py``). Hier hängt sie
an einem ``TestClient`` - damit läuft jeder Weg, den ein Knopf nimmt, gegen die
echten Routen, ohne dass ein Fenster gebaut wird.

Die Tests, die wirklich ein ``Tk()`` bauen, stehen am Ende und werden überall
übersprungen, wo es keinen Bildschirm gibt (lokal: ``xvfb-run -a uv run pytest``).
"""
from __future__ import annotations

import shutil
import socket
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.fenster import (
    Antwort,
    FensterFehler,
    Fenstersteuerung,
    Rueckfrage,
    Startlauf,
    tkinter_verfuegbar,
)
from app.settings import KENNUNGSDATEI
from bestand.core.testing import FakeClient
from conftest import TEST_BASIS_URL, TEST_BENUTZER, TEST_PASSWORT, baut_fenster


def _ueber_testclient(client: TestClient):
    """Dieselben Anfragen, nur ohne Netz - die Einsatzstelle aus dem Konstruktor."""
    def anfrage(url: str, methode: str, koerper: dict[str, Any] | None) -> Antwort:
        antwort = client.request(methode, url, json=koerper)
        try:
            geparst = antwort.json()
        except ValueError:
            geparst = {}
        return Antwort(status=antwort.status_code,
                       koerper=geparst if isinstance(geparst, dict) else {})
    return anfrage


@pytest.fixture()
def geoeffnet() -> list[str]:
    return []


@pytest.fixture()
def steuerung(client: TestClient, geoeffnet: list[str]) -> Fenstersteuerung:
    client.app.state.client_factory = FakeClient
    return Fenstersteuerung(
        TEST_BASIS_URL, anfrage=_ueber_testclient(client), browser_oeffnen=geoeffnet.append,
    )


# ── Anmelden und abmelden ─────────────────────────────────────────────────────

def test_anmelden_gibt_den_namen_zurueck(steuerung: Fenstersteuerung):
    zeile = steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert zeile == f"Angemeldet als {TEST_BENUTZER}"
    status = steuerung.anmeldestatus()
    assert status["angemeldet"] is True
    assert "30 Minuten" in steuerung.restzeile(status)


def test_leere_felder_loesen_keine_anfrage_aus(client: TestClient, geoeffnet: list[str]):
    """Der Klick mit leeren Feldern soll nicht erst über den Server gehen."""
    gerufen: list[str] = []

    def zaehlend(url: str, methode: str, koerper: Any) -> Antwort:
        gerufen.append(url)
        return Antwort(status=200, koerper={})

    steuerung = Fenstersteuerung(TEST_BASIS_URL, anfrage=zaehlend,
                                 browser_oeffnen=geoeffnet.append)
    for benutzer, passwort in [("", TEST_PASSWORT), ("   ", TEST_PASSWORT),
                               (TEST_BENUTZER, "")]:
        with pytest.raises(FensterFehler, match="Benutzername und Passwort"):
            steuerung.anmelden(benutzer, passwort)
    assert gerufen == []


def test_falsche_zugangsdaten_zeigen_den_satz_des_servers(client: TestClient,
                                                          steuerung: Fenstersteuerung):
    from ausleihe.exceptions import AuthError

    class _Falsch:
        def __init__(self, *args: object) -> None:
            pass

        def login(self) -> None:
            raise AuthError("401")

    client.app.state.client_factory = _Falsch
    with pytest.raises(FensterFehler, match="Zugangsdaten stimmen nicht"):
        steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert steuerung.anmeldestatus()["angemeldet"] is False


def test_abmelden_beendet_die_anmeldung(steuerung: Fenstersteuerung):
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert steuerung.abmelden() == "Abgemeldet."
    assert steuerung.anmeldestatus()["angemeldet"] is False


def test_ohne_anmeldung_scheitert_der_abruf_mit_dem_hinweis_aufs_fenster(client: TestClient):
    """Die Kette, auf die es ankommt: kein Fenster-Login -> 401 mit Anleitung."""
    antwort = client.post("/api/refresh")
    assert antwort.status_code == 401
    assert "im Programmfenster anmelden" in antwort.json()["fehler"]


def test_nach_dem_anmelden_startet_der_abruf_ohne_zugangsdaten(steuerung: Fenstersteuerung,
                                                               client: TestClient):
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    antwort = client.post("/api/refresh")
    assert antwort.status_code == 202, antwort.text


# ── Anmeldezeile und Restzeit ─────────────────────────────────────────────────

@pytest.mark.parametrize("status,name,rest", [
    ({"angemeldet": False, "verfaellt_in": 1800}, "Nicht angemeldet.", ""),
    ({"angemeldet": True, "benutzer": "b.lehrer", "verfaellt_in": 1800},
     "Angemeldet als b.lehrer", "Verfällt in 30 Minuten ohne Benutzung."),
    # Aufgerundet: "0 Minuten" wäre für zwanzig Sekunden die unfreundlichste
    # aller wahren Aussagen.
    ({"angemeldet": True, "benutzer": "b.lehrer", "verfaellt_in": 20},
     "Angemeldet als b.lehrer", "Verfällt in 1 Minuten ohne Benutzung."),
    ({"angemeldet": True, "benutzer": "b.lehrer", "verfaellt_in": 61},
     "Angemeldet als b.lehrer", "Verfällt in 2 Minuten ohne Benutzung."),
    ({"angemeldet": True, "benutzer": "b.lehrer"}, "Angemeldet als b.lehrer", ""),
    ({"angemeldet": True}, "Angemeldet als unbekannt", ""),
])
def test_anmeldezeile_und_restzeile(status: dict, name: str, rest: str):
    assert Fenstersteuerung.anmeldezeile(status) == name
    assert Fenstersteuerung.restzeile(status) == rest


# ── Einstellungen ─────────────────────────────────────────────────────────────

def test_einstellungen_kommen_vorbelegt_zurueck(steuerung: Fenstersteuerung,
                                                workbook_path: Path):
    werte = steuerung.einstellungen()
    assert werte["server"] == "beispiel-schule.de"
    assert werte["ordner"] is None          # noch nichts eingestellt
    assert werte["mappe"] == str(workbook_path)
    assert steuerung.mappenzeile(werte) == str(workbook_path)


def test_die_domain_wird_gespeichert(steuerung: Fenstersteuerung):
    assert steuerung.speichere_domain("neu-schule.de") == "Gespeichert. Server: neu-schule.de"
    assert steuerung.einstellungen()["server"] == "neu-schule.de"
    with pytest.raises(FensterFehler, match="Domain"):
        steuerung.speichere_domain("   ")


def test_ein_lokaler_ordner_von_frueher_wird_weiter_angezeigt(
        steuerung: Fenstersteuerung, client: TestClient, workbook_path: Path, tmp_path: Path):
    """Wählen lässt er sich im Fenster nicht mehr, anzeigen muss es ihn trotzdem."""
    ordner = tmp_path / "Buchausleihe"
    (ordner / "2026-2027").mkdir(parents=True)
    (ordner / KENNUNGSDATEI).write_text("{}", encoding="utf-8")
    mappe = ordner / "2026-2027" / workbook_path.name
    shutil.copy(workbook_path, mappe)
    assert client.post("/api/einstellungen", json={"ordner": str(ordner)}).status_code == 200

    werte = steuerung.einstellungen()
    assert steuerung.ortzeile(werte) == str(ordner)
    assert steuerung.mappenzeile(werte) == str(mappe)


def test_ein_lokaler_ordner_ohne_kennung_kommt_als_rueckfrage(steuerung: Fenstersteuerung,
                                                              tmp_path: Path):
    """Die 409 mit ``frage`` wird zur :class:`Rueckfrage` - für jeden Ordner gleich."""
    leer = tmp_path / "leer"
    leer.mkdir()
    with pytest.raises(Rueckfrage, match="Soll er dafür benutzt werden"):
        steuerung._speichere({"ordner": str(leer), "kennzeichnen": False})
    assert steuerung.einstellungen()["ordner"] is None
    steuerung._speichere({"ordner": str(leer), "kennzeichnen": True})
    assert (leer / KENNUNGSDATEI).is_file()
    werte = steuerung.einstellungen()
    assert werte["ordner"] == str(leer) and werte["gekennzeichnet"] is True
    assert steuerung.mappenzeile(werte) == "noch keine im Ordner des laufenden Schuljahrs"


def test_die_mappenzeile_nennt_die_geprueften_pfade_wenn_nichts_gefunden_wurde():
    zeile = Fenstersteuerung.mappenzeile({"mappe": None, "geprueft": ["N:\\a.xlsx", "X:\\b.xlsx"]})
    assert "keine gefunden" in zeile
    assert "N:\\a.xlsx" in zeile and "X:\\b.xlsx" in zeile


# ── Seite öffnen und beenden ──────────────────────────────────────────────────

def test_seite_oeffnen_ruft_den_browser_mit_der_eigenen_adresse(steuerung: Fenstersteuerung,
                                                                geoeffnet: list[str]):
    steuerung.seite_oeffnen()
    assert geoeffnet == ["http://127.0.0.1/"]


def test_die_erste_anmeldung_oeffnet_die_seite_genau_einmal(client: TestClient,
                                                           geoeffnet: list[str]):
    client.app.state.client_factory = FakeClient
    steuerung = Fenstersteuerung(TEST_BASIS_URL, anfrage=_ueber_testclient(client),
                                 browser_oeffnen=geoeffnet.append, seite_nach_anmeldung=True)
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert geoeffnet == ["http://127.0.0.1/"]

    # Neuanmeldung, etwa nach dem Zeitschloss: kein zweiter Tab.
    steuerung.abmelden()
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert geoeffnet == ["http://127.0.0.1/"]


def test_nach_dem_knopf_oeffnet_die_anmeldung_keine_zweite_seite(client: TestClient,
                                                                 geoeffnet: list[str]):
    client.app.state.client_factory = FakeClient
    steuerung = Fenstersteuerung(TEST_BASIS_URL, anfrage=_ueber_testclient(client),
                                 browser_oeffnen=geoeffnet.append, seite_nach_anmeldung=True)
    steuerung.seite_oeffnen()
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert geoeffnet == ["http://127.0.0.1/"]


def test_gescheiterte_anmeldung_oeffnet_keine_seite(client: TestClient, geoeffnet: list[str]):
    from ausleihe.exceptions import AuthError

    class _Falsch:
        def __init__(self, *args: object) -> None:
            pass

        def login(self) -> None:
            raise AuthError("401")

    client.app.state.client_factory = _Falsch
    steuerung = Fenstersteuerung(TEST_BASIS_URL, anfrage=_ueber_testclient(client),
                                 browser_oeffnen=geoeffnet.append, seite_nach_anmeldung=True)
    with pytest.raises(FensterFehler):
        steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert geoeffnet == []


def test_ohne_schalter_oeffnet_die_anmeldung_keine_seite(steuerung: Fenstersteuerung,
                                                         geoeffnet: list[str]):
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert geoeffnet == []


def test_startlauf_liefert_die_adresse_erst_wenn_der_server_steht():
    import threading

    los = threading.Event()

    def hochfahren() -> str:
        los.wait(5)
        return "http://127.0.0.1:18765/"

    start = Startlauf(hochfahren)
    assert start.ergebnis() is None      # das Fenster zeigt weiter "startet"
    los.set()
    start.warte(5)
    assert start.ergebnis() == "http://127.0.0.1:18765/"


@pytest.mark.parametrize("fehler", [RuntimeError("Konfiguration ist unbrauchbar: x"),
                                    SystemExit("Die Ports 1 bis 2 sind alle belegt.")])
def test_startlauf_macht_jeden_startfehler_zur_zeile(fehler: BaseException):
    def hochfahren() -> str:
        raise fehler

    start = Startlauf(hochfahren)
    start.warte(5)
    ergebnis = start.ergebnis()
    assert isinstance(ergebnis, FensterFehler)
    assert str(ergebnis) == str(fehler)


def test_startlauf_ohne_fehlertext_meldet_trotzdem_etwas():
    def hochfahren() -> str:
        raise ValueError()

    start = Startlauf(hochfahren)
    start.warte(5)
    assert "ValueError" in str(start.ergebnis())


def test_beenden_setzt_das_abschaltsignal(steuerung: Fenstersteuerung, client: TestClient):
    class _Server:
        should_exit = False

    server = _Server()
    client.app.state.server = server
    try:
        assert "beendet" in steuerung.beenden()
        assert server.should_exit is True
    finally:
        client.app.state.server = None


def test_ein_abbruch_beim_beenden_gilt_als_erfolg(client: TestClient, geoeffnet: list[str]):
    """Der Server kann abschalten, bevor er antwortet - genau wie auf der Seite."""
    def abgebrochen(url: str, methode: str, koerper: Any) -> Antwort:
        raise FensterFehler("Der Server antwortet nicht.")

    steuerung = Fenstersteuerung(TEST_BASIS_URL, anfrage=abgebrochen,
                                 browser_oeffnen=geoeffnet.append)
    assert "beendet" in steuerung.beenden()


# ── Die echte HTTP-Schicht ────────────────────────────────────────────────────

def test_ein_toter_server_wird_zu_einem_deutschen_satz():
    """Der Pfad über ``urllib``, den die Einsatzstelle sonst ersetzt."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]   # gebunden und sofort wieder frei: niemand hört

    steuerung = Fenstersteuerung(f"http://127.0.0.1:{port}")
    with pytest.raises(FensterFehler, match="antwortet nicht"):
        steuerung.anmeldestatus()


def test_eine_antwort_ohne_fehlerfeld_bleibt_nicht_stumm():
    """Jede Fehlerantwort des Dashboards hat ein ``fehler``-Feld - fast sicher."""
    assert "Status 500" in Antwort(status=500, koerper={}).fehlertext
    assert Antwort(status=400, koerper={"fehler": "  "}).fehlertext.startswith("Unerwartete")
    assert Antwort(status=400, koerper={"fehler": "Klartext"}).fehlertext == "Klartext"


# ── Mit Bildschirm ────────────────────────────────────────────────────────────

def test_tkinter_verfuegbar_nennt_einen_grund_wenn_es_nicht_geht(monkeypatch):
    """Ohne DISPLAY ist das kein Fehler, sondern "dann eben ohne Fenster"."""
    if sys.platform in ("win32", "darwin"):
        pytest.skip("Auf Windows und macOS gibt es kein DISPLAY.")
    monkeypatch.delenv("DISPLAY", raising=False)
    moeglich, grund = tkinter_verfuegbar()
    assert moeglich is False
    assert "Bildschirm" in grund


def _schliesse(fenster: Any) -> None:
    if fenster._timer is not None:
        fenster.wurzel.after_cancel(fenster._timer)
    fenster.wurzel.destroy()


@baut_fenster
def test_das_fenster_zeigt_abgemeldet_die_anmeldeseite_und_danach_den_namen(
        steuerung: Fenstersteuerung):
    """Der Weg durchs Fenster: anmelden, Name statt Felder, abmelden."""
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(steuerung, version="9.9.9")
    try:
        assert fenster._seite is fenster._anmeldeseite
        assert "beispiel-schule.de" in fenster._zeile_server.cget("text")

        fenster._benutzer.set(TEST_BENUTZER)
        fenster._passwort.set(TEST_PASSWORT)
        fenster._anmelden()

        assert fenster._passwort.get() == ""       # sofort überschrieben
        assert fenster._seite is fenster._sitzungsseite
        assert fenster._zeile_angemeldet.cget("text") == f"Angemeldet als {TEST_BENUTZER}"
        assert "Minuten" in fenster._zeile_restzeit.cget("text")
        assert fenster._zeile_ordner.cget("text")  # der eingestellte Ort, sonst "nicht eingestellt"

        fenster._abmelden()
        assert fenster._seite is fenster._anmeldeseite
        assert fenster._zeile_meldung.cget("text") == "Abgemeldet."
    finally:
        _schliesse(fenster)


@baut_fenster
def test_die_domain_laesst_sich_auf_der_anmeldeseite_aendern(steuerung: Fenstersteuerung):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(steuerung)
    try:
        fenster._zeige_domainseite(erststart=False)
        assert fenster._seite is fenster._domainseite
        assert fenster._knopf_domain_zurueck.winfo_manager() == "grid"

        fenster._server.set("verworfen.de")
        fenster._domain_zurueck()
        assert fenster._seite is fenster._anmeldeseite
        assert fenster._server.get() == "beispiel-schule.de"

        fenster._zeige_domainseite(erststart=False)
        fenster._server.set("neu-schule.de")
        fenster._speichere_domain()
        assert fenster._seite is fenster._anmeldeseite
        assert "neu-schule.de" in fenster._zeile_server.cget("text")
    finally:
        _schliesse(fenster)


@baut_fenster
def test_eine_abgelaufene_anmeldung_fuehrt_zurueck_zur_anmeldeseite(
        steuerung: Fenstersteuerung, client: TestClient):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(steuerung)
    try:
        fenster._benutzer.set(TEST_BENUTZER)
        fenster._passwort.set(TEST_PASSWORT)
        fenster._anmelden()
        assert fenster._seite is fenster._sitzungsseite

        client.delete("/api/anmeldung")             # wie das Zeitschloss
        fenster._aktualisiere_status()
        assert fenster._seite is fenster._anmeldeseite
        assert "abgelaufen" in fenster._zeile_meldung.cget("text")
    finally:
        _schliesse(fenster)


@baut_fenster
def test_das_fenster_steht_vor_dem_server_und_wird_erst_danach_bedienbar(
        steuerung: Fenstersteuerung):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(version="9.9.9")
    try:
        assert fenster._seite is fenster._startseite
        assert "startet" in fenster._zeile_start.cget("text")
        assert str(fenster._knopf_beenden.cget("state")) == "normal"

        fenster.bereit(steuerung)
        assert fenster._ladetimer is None
        assert fenster._seite is fenster._anmeldeseite
        assert "beispiel-schule.de" in fenster._zeile_server.cget("text")
    finally:
        _schliesse(fenster)


@baut_fenster
def test_ein_startfehler_bleibt_im_fenster_stehen():
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster()
    try:
        fenster.startfehler("Die Ports 1 bis 2 sind alle belegt.")
        assert fenster._ladetimer is None
        assert "nicht starten" in fenster._zeile_start.cget("text")
        assert "belegt" in fenster._zeile_meldung.cget("text")
        assert fenster._seite is fenster._startseite
        assert str(fenster._knopf_beenden.cget("state")) == "normal"
    finally:
        fenster.wurzel.destroy()
