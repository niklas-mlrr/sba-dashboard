"""Das Programmfenster, geprüft ohne Bildschirm.

Möglich ist das, weil die Logik in ``Fenstersteuerung`` steckt und dort nur eine
URL kennt (Begründung im Modul-Docstring von ``app/fenster.py``). Hier hängt sie
an einem ``TestClient`` - damit läuft jeder Weg, den ein Knopf nimmt, gegen die
echten Routen, ohne dass ein Fenster gebaut wird.

Der eine Test, der wirklich ein ``Tk()`` baut, steht am Ende und wird überall
übersprungen, wo es keinen Bildschirm gibt.
"""
from __future__ import annotations

import os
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
from conftest import TEST_BASIS_URL, TEST_BENUTZER, TEST_PASSWORT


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

def test_anmelden_gibt_die_statuszeile_zurueck(steuerung: Fenstersteuerung):
    zeile = steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    assert f"Angemeldet als {TEST_BENUTZER}" in zeile
    assert "30 Minuten" in zeile
    assert steuerung.anmeldestatus()["angemeldet"] is True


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
    zeile = steuerung.abmelden()
    assert "Nicht angemeldet" in zeile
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


# ── Statuszeile ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("status,erwartet", [
    ({"angemeldet": False}, "Nicht angemeldet"),
    ({"angemeldet": True, "benutzer": "b.lehrer", "verfaellt_in": 1800}, "30 Minuten"),
    # Aufgerundet: "0 Minuten" wäre für zwanzig Sekunden die unfreundlichste
    # aller wahren Aussagen.
    ({"angemeldet": True, "benutzer": "b.lehrer", "verfaellt_in": 20}, "1 Minuten"),
    ({"angemeldet": True, "benutzer": "b.lehrer", "verfaellt_in": 61}, "2 Minuten"),
    ({"angemeldet": True, "benutzer": "b.lehrer"}, "Angemeldet als b.lehrer."),
])
def test_statuszeile(status: dict, erwartet: str):
    assert erwartet in Fenstersteuerung.statuszeile(status)


# ── Einstellungen ─────────────────────────────────────────────────────────────

def test_einstellungen_kommen_vorbelegt_zurueck(steuerung: Fenstersteuerung,
                                                workbook_path: Path):
    werte = steuerung.einstellungen()
    assert werte["server"] == "beispiel-schule.de"
    assert werte["ordner"] is None          # noch nichts eingestellt
    assert werte["mappe"] == str(workbook_path)
    assert steuerung.mappenzeile(werte) == str(workbook_path)


def test_speichern_nennt_die_gefundene_mappe(steuerung: Fenstersteuerung,
                                             workbook_path: Path, tmp_path: Path):
    ordner = tmp_path / "Buchausleihe"
    (ordner / "2026-2027").mkdir(parents=True)
    (ordner / KENNUNGSDATEI).write_text("{}", encoding="utf-8")
    mappe = ordner / "2026-2027" / workbook_path.name
    shutil.copy(workbook_path, mappe)
    assert steuerung.speichere_domain("neu-schule.de") == "Gespeichert. Server: neu-schule.de"
    zeile = steuerung.speichere_lokalen_ordner(str(ordner))
    assert zeile == f"Gespeichert. Bestandsmappe: {mappe}"

    werte = steuerung.einstellungen()
    assert werte["server"] == "neu-schule.de"
    assert werte["ordner"] == str(ordner)


def test_ein_ordner_ohne_kennung_wird_erst_nach_rueckfrage_gespeichert(
        steuerung: Fenstersteuerung, tmp_path: Path):
    leer = tmp_path / "leer"
    leer.mkdir()
    with pytest.raises(Rueckfrage, match="Soll er dafür benutzt werden"):
        steuerung.speichere_lokalen_ordner(str(leer))
    assert steuerung.einstellungen()["ordner"] is None
    assert steuerung.speichere_lokalen_ordner(str(leer), kennzeichnen=True) == "Gespeichert."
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


@pytest.mark.skipif(
    not os.environ.get("DISPLAY") and sys.platform not in ("win32", "darwin"),
    reason="Kein Bildschirm vorhanden - das Fenster lässt sich hier nicht bauen.",
)
def test_das_fenster_baut_sich_und_zeigt_die_vorbelegten_werte(steuerung: Fenstersteuerung):
    """Der einzige Test, der Widgets anfasst: baut er sich, stimmt die Verdrahtung."""
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(steuerung, version="9.9.9")
    try:
        assert "beispiel-schule.de" in fenster._zeile_server.cget("text")
        assert "Nicht angemeldet" in fenster._zeile_status.cget("text")
        assert fenster._knopf_anmelden.cget("text") == "Anmelden"

        fenster._benutzer.set(TEST_BENUTZER)
        fenster._passwort.set(TEST_PASSWORT)
        fenster._anmelden()

        assert fenster._passwort.get() == ""       # sofort überschrieben
        assert fenster._knopf_anmelden.cget("text") == "Abmelden"
        assert TEST_BENUTZER in fenster._zeile_status.cget("text")
    finally:
        if fenster._timer is not None:
            fenster.wurzel.after_cancel(fenster._timer)
        fenster.wurzel.destroy()


@pytest.mark.skipif(
    not os.environ.get("DISPLAY") and sys.platform not in ("win32", "darwin"),
    reason="Kein Bildschirm vorhanden - das Fenster lässt sich hier nicht bauen.",
)
def test_das_fenster_steht_vor_dem_server_und_wird_erst_danach_bedienbar(
        steuerung: Fenstersteuerung):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(version="9.9.9")
    try:
        assert "startet" in fenster._zeile_status.cget("text")
        for knopf in (fenster._knopf_anmelden, fenster._knopf_seite, fenster._knopf_zahnrad):
            assert str(knopf.cget("state")) == "disabled"

        fenster.bereit(steuerung)
        assert fenster._ladetimer is None
        assert "Nicht angemeldet" in fenster._zeile_status.cget("text")
        assert "beispiel-schule.de" in fenster._zeile_server.cget("text")
        for knopf in (fenster._knopf_anmelden, fenster._knopf_seite, fenster._knopf_zahnrad):
            assert str(knopf.cget("state")) == "normal"
    finally:
        if fenster._timer is not None:
            fenster.wurzel.after_cancel(fenster._timer)
        fenster.wurzel.destroy()


@pytest.mark.skipif(
    not os.environ.get("DISPLAY") and sys.platform not in ("win32", "darwin"),
    reason="Kein Bildschirm vorhanden - das Fenster lässt sich hier nicht bauen.",
)
def test_ein_startfehler_bleibt_im_fenster_stehen():
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster()
    try:
        fenster.startfehler("Die Ports 1 bis 2 sind alle belegt.")
        assert fenster._ladetimer is None
        assert "nicht starten" in fenster._zeile_status.cget("text")
        assert "belegt" in fenster._zeile_meldung.cget("text")
        assert str(fenster._knopf_anmelden.cget("state")) == "disabled"
    finally:
        fenster.wurzel.destroy()
