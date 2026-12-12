"""Das Programmfenster, geprüft ohne Bildschirm.

Möglich ist das, weil die Logik in ``Fenstersteuerung`` steckt und dort nur eine
URL kennt (Begründung im Modul-Docstring von ``app/fenster.py``). Hier hängt sie
an einem ``TestClient`` - damit läuft jeder Weg, den ein Knopf nimmt, gegen die
echten Routen, ohne dass ein Fenster gebaut wird.

Die Tests, die wirklich ein ``Tk()`` bauen, stehen am Ende und werden überall
übersprungen, wo es keinen Bildschirm gibt (lokal: ``xvfb-run -a uv run pytest``).
"""
from __future__ import annotations

import gc
import shutil
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import aktualisierung
from app.fenster import (
    Antwort,
    FensterFehler,
    Fenstersteuerung,
    Hintergrund,
    Rueckfrage,
    Startlauf,
    feststelltaste_an,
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
    assert steuerung.ordnerhinweis(werte) == ""


def test_die_domain_wird_gespeichert(steuerung: Fenstersteuerung):
    assert steuerung.speichere_domain("neu-schule.de") == "Gespeichert. Server: neu-schule.de"
    assert steuerung.einstellungen()["server"] == "neu-schule.de"
    with pytest.raises(FensterFehler, match="Domain"):
        steuerung.speichere_domain("   ")


def test_speichern_nennt_die_bestandsmappe_nicht(steuerung: Fenstersteuerung,
                                                 workbook_path: Path, tmp_path: Path):
    """Das Dashboard dreht sich nicht um den Bestand; das Fenster zeigt nur den Ordner."""
    ordner = tmp_path / "Buchausleihe"
    (ordner / "2026-2027").mkdir(parents=True)
    (ordner / KENNUNGSDATEI).write_text("{}", encoding="utf-8")
    mappe = ordner / "2026-2027" / workbook_path.name
    shutil.copy(workbook_path, mappe)
    zeile = steuerung.speichere_lokalen_ordner(str(ordner))
    assert zeile == "Gespeichert."

    werte = steuerung.einstellungen()
    assert werte["ordner"] == str(ordner)
    assert steuerung.ortzeile(werte) == str(ordner)
    assert steuerung.ordnerhinweis(werte) == ""


def test_ein_ordner_ohne_kennung_wird_erst_nach_rueckfrage_gespeichert(
        steuerung: Fenstersteuerung, tmp_path: Path):
    leer = tmp_path / "leer"
    leer.mkdir()
    with pytest.raises(Rueckfrage, match="Soll er dafür benutzt werden"):
        steuerung.speichere_lokalen_ordner(str(leer))
    assert steuerung.einstellungen()["ordner"] is None
    with pytest.raises(FensterFehler, match="Ordner wählen"):
        steuerung.speichere_lokalen_ordner("  ")
    assert steuerung.speichere_lokalen_ordner(str(leer), kennzeichnen=True) == "Gespeichert."
    assert (leer / KENNUNGSDATEI).is_file()
    werte = steuerung.einstellungen()
    assert werte["ordner"] == str(leer) and werte["gekennzeichnet"] is True
    # Eine fehlende Bestandsmappe ist kein Hinweis wert: der Ordner stimmt.
    assert steuerung.ordnerhinweis(werte) == ""


def test_der_ordnerhinweis_nennt_nur_einen_ungekennzeichneten_ordner():
    assert "nicht als Ordner des Dashboards" in Fenstersteuerung.ordnerhinweis(
        {"ordner": "N:\\Buchausleihe", "gekennzeichnet": False})
    assert Fenstersteuerung.ordnerhinweis({"mappe": None, "geprueft": ["N:\\a.xlsx"]}) == ""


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
    assert geoeffnet == []          # das entscheidet das Fenster, nach dem Ordnerdialog
    assert steuerung.seite_nach_anmeldung_oeffnen() is True
    assert geoeffnet == ["http://127.0.0.1/"]

    # Neuanmeldung, etwa nach dem Zeitschloss: kein zweiter Tab.
    steuerung.abmelden()
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert steuerung.seite_nach_anmeldung_oeffnen() is False
    assert geoeffnet == ["http://127.0.0.1/"]


def test_nach_dem_knopf_oeffnet_die_anmeldung_keine_zweite_seite(client: TestClient,
                                                                 geoeffnet: list[str]):
    client.app.state.client_factory = FakeClient
    steuerung = Fenstersteuerung(TEST_BASIS_URL, anfrage=_ueber_testclient(client),
                                 browser_oeffnen=geoeffnet.append, seite_nach_anmeldung=True)
    steuerung.seite_oeffnen()
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert steuerung.seite_nach_anmeldung_oeffnen() is False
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
    assert steuerung.seite_nach_anmeldung_oeffnen() is False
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


@pytest.mark.parametrize(("zustand", "an"), [
    (0, False), (0x2, True), (0x2 | 0x4, True), (0x4, False), ("??", False), ("6", True),
])
def test_die_feststelltaste_kommt_ausserhalb_von_windows_aus_dem_ereignis(
        monkeypatch, zustand: int | str, an: bool):
    monkeypatch.setattr(sys, "platform", "linux")
    assert feststelltaste_an(zustand) is an


@pytest.mark.parametrize("an", [True, False])
def test_unter_windows_fragt_die_feststelltaste_das_system(monkeypatch, an: bool):
    """Auch ein ``<FocusIn>`` ohne Zustand ("??") zeigt den echten Stand."""
    import app.fenster as fenster_modul

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(fenster_modul, "_feststelltaste_windows", lambda: an)
    assert feststelltaste_an("??") is an


@pytest.mark.skipif(sys.platform != "win32", reason="GetKeyState gibt es nur unter Windows.")
def test_die_windows_abfrage_laeuft_ohne_fehler():
    import app.fenster as fenster_modul

    assert isinstance(fenster_modul._feststelltaste_windows(), bool)


def _schliesse(fenster: Any) -> None:
    if fenster._timer is not None:
        fenster.wurzel.after_cancel(fenster._timer)
    # Gesammelt wird hier, auf dem Hauptthread - sonst sammelt irgendein
    # späterer Thread die Tk-Variablen ein, und Tk beschwert sich.
    fenster.wurzel.destroy()
    gc.collect()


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


@pytest.fixture()
def oeffnende_steuerung(client: TestClient, geoeffnet: list[str]) -> Fenstersteuerung:
    """Wie beim Programmstart: die Anmeldung soll die Seite öffnen."""
    client.app.state.client_factory = FakeClient
    return Fenstersteuerung(TEST_BASIS_URL, anfrage=_ueber_testclient(client),
                            browser_oeffnen=geoeffnet.append, seite_nach_anmeldung=True)


@baut_fenster
def test_ohne_ordnerdialog_oeffnet_die_anmeldung_die_seite_sofort(
        oeffnende_steuerung: Fenstersteuerung, geoeffnet: list[str]):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(oeffnende_steuerung)
    try:
        fenster._benutzer.set(TEST_BENUTZER)
        fenster._passwort.set(TEST_PASSWORT)
        fenster._anmelden()
        assert geoeffnet == ["http://127.0.0.1/"]
        assert "im Browser geöffnet" in fenster._zeile_meldung.cget("text")
    finally:
        _schliesse(fenster)


@baut_fenster
@pytest.mark.parametrize("schritt", ["ordner", "kennung"])
def test_mit_ordnerdialog_oeffnet_die_seite_erst_nach_dem_speichern(
        oeffnende_steuerung: Fenstersteuerung, geoeffnet: list[str],
        monkeypatch: pytest.MonkeyPatch, schritt: str):
    """Fragt das Fenster nach der Anmeldung den Ordner ab, wartet die Seite darauf."""
    pytest.importorskip("tkinter")
    from app import _fenster_tk
    from app._fenster_tk import Hauptfenster

    dialoge: list[Any] = []

    class _Dialog:
        def __init__(self, _eltern: Any, _steuerung: Any, gewaehlt: Any, **_: Any) -> None:
            dialoge.append(gewaehlt)

    monkeypatch.setattr(_fenster_tk, "IservOrdnerDialog", _Dialog)
    monkeypatch.setattr(oeffnende_steuerung, "einrichtungsschritt", lambda _werte: schritt)
    fenster = Hauptfenster(oeffnende_steuerung)
    try:
        fenster._werte["webdav_ordner"] = "Groups/x"
        monkeypatch.setattr(fenster, "_lade_einstellungen", lambda: None)
        fenster._benutzer.set(TEST_BENUTZER)
        fenster._passwort.set(TEST_PASSWORT)
        fenster._anmelden()
        assert len(dialoge) == 1
        assert geoeffnet == []                  # der Dialog ist noch offen

        dialoge[0]("Gespeichert.")              # der Ordner ist eingestellt
        assert geoeffnet == ["http://127.0.0.1/"]
        assert fenster._zeile_meldung.cget("text") == (
            "Gespeichert. Die Seite wurde im Browser geöffnet.")

        # Später über "Ordner wählen…" gewählt: kein zweiter Tab.
        fenster._waehle_iserv_ordner()
        dialoge[1]("Gespeichert.")
        assert geoeffnet == ["http://127.0.0.1/"]
        assert fenster._zeile_meldung.cget("text") == "Gespeichert."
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
def test_das_passwortfeld_zeigt_die_feststelltaste_nur_solange_sie_an_ist(
        steuerung: Fenstersteuerung, monkeypatch):
    pytest.importorskip("tkinter")
    import app.fenster as fenster_modul
    from app._fenster_tk import Hauptfenster

    eingerastet = False
    monkeypatch.setattr(fenster_modul, "_feststelltaste_windows", lambda: eingerastet)

    class Ereignis:
        def __init__(self, state: object) -> None:
            self.state = state

    fenster = Hauptfenster(steuerung)
    try:
        zeile = fenster._zeile_feststelltaste
        assert zeile.cget("text") == "Die Feststelltaste ist aktiviert."
        assert not zeile.grid_info()

        eingerastet = True
        fenster._pruefe_feststelltaste(Ereignis(0x2))
        assert zeile.grid_info()

        eingerastet = False
        fenster._pruefe_feststelltaste(Ereignis(0))
        assert not zeile.grid_info()

        eingerastet = True
        fenster._pruefe_feststelltaste(Ereignis(0x2))
        fenster._feld_passwort.event_generate("<FocusOut>")
        assert not zeile.grid_info()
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


# ── Updates ──────────────────────────────────────────────────────────────────


def test_hintergrund_liefert_meldungen_wert_und_fehler():
    def _aufgabe(melde):
        melde("halb")
        return 42

    lauf = Hintergrund(_aufgabe)
    lauf.warte(5)
    assert lauf.meldungen() == ["halb"]
    erledigt = lauf.ergebnis()
    assert erledigt is not None and erledigt.wert == 42 and erledigt.fehler is None

    def _scheitert(_melde):
        raise aktualisierung.AktualisierungsFehler("kein Netz")

    lauf = Hintergrund(_scheitert)
    lauf.warte(5)
    erledigt = lauf.ergebnis()
    assert erledigt is not None and erledigt.wert is None and str(erledigt.fehler) == "kein Netz"


_ALT = "a" * 40
_NEU = "b" * 40


def _pumpe(fenster: Any, bis: Any, sekunden: float = 10.0) -> None:
    """Lässt Tk laufen, bis ``bis()`` stimmt - oder das Fenster zu ist."""
    import tkinter

    ende = time.monotonic() + sekunden
    while not bis() and time.monotonic() < ende:
        try:
            fenster.wurzel.update()
        except tkinter.TclError:
            break
        time.sleep(0.02)
    assert bis()


class _Dialoge:
    """Statt der Systemdialoge: merkt sich, was gezeigt wurde, und antwortet."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, antwort: bool = False) -> None:
        from tkinter import messagebox

        self.gezeigt: list[tuple[str, str, str]] = []
        for art in ("askyesno", "showinfo", "showwarning", "showerror", "askokcancel"):
            monkeypatch.setattr(messagebox, art, self._dialog(art, antwort))

    def _dialog(self, art: str, antwort: bool) -> Any:
        def dialog(titel: str, text: str, **_optionen: Any) -> bool:
            self.gezeigt.append((art, titel, text))
            return antwort
        return dialog

    def arten(self) -> list[str]:
        return [art for art, _titel, _text in self.gezeigt]


@baut_fenster
def test_beim_start_meldet_sich_nur_ein_verfuegbares_update(
        steuerung: Fenstersteuerung, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    dialoge = _Dialoge(monkeypatch, antwort=False)
    aktualisierung._schreibe_ergebnis(aktualisierung.datenordner(), True,
                                      "Das Update wurde installiert.")
    monkeypatch.setattr(aktualisierung, "pruefe",
                        lambda _wurzel: aktualisierung.Pruefung(_ALT, _ALT))
    fenster = Hauptfenster(steuerung, programmordner=tmp_path)
    try:
        assert fenster._zeile_meldung.cget("text") == "Das Update wurde installiert."
        assert fenster._knopf_update is not None
        _pumpe(fenster, lambda: fenster._pruefung is None)
        assert dialoge.gezeigt == []                 # aktuell: kein Dialog

        monkeypatch.setattr(aktualisierung, "pruefe",
                            lambda _wurzel: aktualisierung.Pruefung(_ALT, _NEU))
        fenster._pruefe_updates(still=True)
        _pumpe(fenster, lambda: fenster._pruefung is None)
        [(art, titel, text)] = dialoge.gezeigt
        assert (art, titel) == ("askyesno", "Updates")
        assert "neue Version" in text
        # "Nein": nichts wird geladen, der Knopf ist wieder bedienbar.
        assert fenster._laden is None and fenster.neustart is None
        assert str(fenster._knopf_update.cget("state")) == "normal"
    finally:
        _schliesse(fenster)


@baut_fenster
def test_updates_pruefen_meldet_auch_den_neuesten_stand_und_fehler(
        steuerung: Fenstersteuerung, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    dialoge = _Dialoge(monkeypatch)
    monkeypatch.setattr(aktualisierung, "pruefe",
                        lambda _wurzel: aktualisierung.Pruefung(_ALT, _ALT))
    fenster = Hauptfenster(steuerung, programmordner=tmp_path)
    try:
        _pumpe(fenster, lambda: fenster._pruefung is None)
        fenster._pruefe_updates()
        _pumpe(fenster, lambda: len(dialoge.gezeigt) == 1)
        art, _titel, text = dialoge.gezeigt[0]
        assert art == "showinfo" and "neuesten Stand" in text

        def _kein_netz(_wurzel):
            raise aktualisierung.AktualisierungsFehler("GitHub ist nicht erreichbar.")

        monkeypatch.setattr(aktualisierung, "pruefe", _kein_netz)
        fenster._pruefe_updates()
        _pumpe(fenster, lambda: len(dialoge.gezeigt) == 2)
        art, _titel, text = dialoge.gezeigt[1]
        assert art == "showwarning" and "nicht erreichbar" in text
    finally:
        _schliesse(fenster)


@baut_fenster
def test_jetzt_aktualisieren_schliesst_das_fenster_mit_dem_auftrag(
        steuerung: Fenstersteuerung, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("tkinter")
    import tkinter

    from app._fenster_tk import Hauptfenster

    dialoge = _Dialoge(monkeypatch, antwort=True)
    auftrag = aktualisierung.Auftrag("git", str(tmp_path), _NEU, str(tmp_path))
    monkeypatch.setattr(aktualisierung, "pruefe",
                        lambda _wurzel: aktualisierung.Pruefung(_ALT, _NEU))
    darf_weiter = threading.Event()

    def _vorbereiten(wurzel, sha, melde):
        assert (wurzel, sha) == (tmp_path, _NEU)
        melde("Die neue Version wird geladen (5 MB) …")
        darf_weiter.wait(10)
        return auftrag

    monkeypatch.setattr(aktualisierung, "vorbereiten", _vorbereiten)
    fenster = Hauptfenster(steuerung, programmordner=tmp_path)
    try:
        _pumpe(fenster, lambda: "5 MB" in fenster._zeile_meldung.cget("text"))
        assert dialoge.arten() == ["askyesno"]
        assert str(fenster._knopf_update.cget("state")) == "disabled"

        # Beenden mitten im Laden: ein Hinweis, das Fenster bleibt offen.
        fenster._beenden()
        assert dialoge.arten() == ["askyesno", "showinfo"]
        assert fenster.wurzel.winfo_exists()

        darf_weiter.set()
        _pumpe(fenster, lambda: fenster.neustart is not None)
        assert fenster.neustart is auftrag
    finally:
        darf_weiter.set()
        try:
            fenster.wurzel.destroy()
        except tkinter.TclError:
            pass
        gc.collect()


@baut_fenster
def test_ein_gescheitertes_update_meldet_sich_als_fehlerdialog(
        steuerung: Fenstersteuerung, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    dialoge = _Dialoge(monkeypatch, antwort=True)
    monkeypatch.setattr(aktualisierung, "pruefe",
                        lambda _wurzel: aktualisierung.Pruefung(_ALT, _NEU))

    def _vorbereiten(_wurzel, _sha, melde):
        raise aktualisierung.AktualisierungsFehler("GitHub ist nicht erreichbar.")

    monkeypatch.setattr(aktualisierung, "vorbereiten", _vorbereiten)
    fenster = Hauptfenster(steuerung, programmordner=tmp_path)
    try:
        _pumpe(fenster, lambda: "showerror" in dialoge.arten())
        art, _titel, text = dialoge.gezeigt[-1]
        assert "gescheitert" in text and "nicht erreichbar" in text
        assert fenster._laden is None and fenster.neustart is None
        assert fenster._zeile_meldung.cget("text") == ""
        assert str(fenster._knopf_update.cget("state")) == "normal"
    finally:
        _schliesse(fenster)
