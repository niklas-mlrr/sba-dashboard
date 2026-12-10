"""Die Mappen im IServ: Einstellung, Anmeldung, Ordnerbrowser und Umschaltung.

``tests/test_webdav_ablage.py`` prüft ``WebdavDatei`` allein, die Tests mit der
Marke ``beide_ablagen`` die API-Abläufe über einen umgebogenen ``_datei_fuer``.
Hier läuft der Weg so wie im Betrieb: ``webdav_ordner`` steht in den
Einstellungen, die Verbindung kommt aus der Anmeldung im Programmfenster, und
wsgidav auf 127.0.0.1 spielt das WebDAV von IServ (``Files`` und ``Groups``).
"""
from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.ablage import (
    PfadDatei,
    WebdavDatei,
    bestandsmappe,
    buchplanung_datei,
    mehrjahresbaende_datei,
    vergiss_kennungen,
    zugang,
)
from app.fenster import Antwort, Fenstersteuerung, Rueckfrage
from app.main import create_app
from app.settings import (
    KENNUNGSDATEI,
    Einstellungen,
    EinstellungsFehler,
    pruefe_webdav_ordner,
    speichere_benutzerwerte,
    waehle_mappe,
)
from app.sitzung import Anmeldung, NichtAngemeldet
from app.webdav import Verbindung
from bestand.core.testing import SHEET_NAME, FakeClient
from conftest import TEST_BASIS_URL, TEST_BENUTZER, TEST_PASSWORT, baut_fenster, melde_an
from tests.webdav_server import webdav_server

GRUPPE = "Groups/Ausleihe"
# Das laufende Schuljahr des FakeClient; ohne Anmeldung gilt der Kalender.
JAHR = "2026-2027"


@pytest.fixture()
def wurzel(tmp_path: Path, workbook_path: Path) -> Path:
    """Das WebDAV: eigene Dateien leer, eine gekennzeichnete Gruppe mit der
    Bestandsmappe im Ordner des laufenden Schuljahrs."""
    dav = tmp_path / "dav"
    (dav / "Files").mkdir(parents=True)
    (dav / GRUPPE / JAHR).mkdir(parents=True)
    (dav / "Groups" / "Andere Gruppe").mkdir()
    (dav / GRUPPE / ".versteckt").mkdir()
    (dav / GRUPPE / KENNUNGSDATEI).write_text("{}", encoding="utf-8")
    shutil.copy(workbook_path, dav / GRUPPE / JAHR / workbook_path.name)
    return dav


@pytest.fixture()
def basis(wurzel: Path) -> Iterator[str]:
    with webdav_server(wurzel, TEST_BENUTZER, TEST_PASSWORT) as adresse:
        yield adresse


@pytest.fixture()
def anmeldung(basis: str) -> Anmeldung:
    return Anmeldung(verbindungs_fabrik=lambda _domain, benutzer, passwort:
                     Verbindung(basis, benutzer, passwort))


@pytest.fixture()
def konfig(tmp_path: Path) -> Path:
    return tmp_path / "benutzer.json"


@pytest.fixture()
def iserv_einstellungen(einstellungen: Einstellungen, konfig: Path) -> Einstellungen:
    return replace(einstellungen, webdav_ordner=GRUPPE, benutzer_config_pfad=konfig)


@pytest.fixture()
def iserv(iserv_einstellungen: Einstellungen, anmeldung: Anmeldung) -> Iterator[TestClient]:
    app = create_app(einstellungen=iserv_einstellungen, anmeldung=anmeldung)
    with TestClient(app, base_url=TEST_BASIS_URL) as testclient:
        yield testclient


def _mappe_im_dav(wurzel: Path) -> Path:
    return next((wurzel / GRUPPE / JAHR).glob("*.xlsx"))


# ── Die Regel und die Einstellung ─────────────────────────────────────────────

def test_die_mappenregel_gilt_fuer_namen_ohne_platte():
    assert waehle_mappe([("Bestand 2025.xlsx", 9.0), ("Bestand 2026.xlsx", 1.0),
                         ("~$Bestand 2027.xlsx", 5.0), ("Notizen.docx", 9.0)]) == "Bestand 2026.xlsx"
    assert waehle_mappe([("a.xlsx", 1.0), ("b.xlsx", 2.0)]) == "b.xlsx"
    assert waehle_mappe([("Notizen.txt", 1.0)]) is None


@pytest.mark.parametrize(("ordner", "gut"), [
    ("Files", True), ("Files/Bestand", True), ("Groups/Ausleihe", True),
    ("/Groups/Ausleihe/Unterordner/", True), ("Groups", False), ("", False),
    ("Homepage", False), ("Files/../Groups", False), ("Temp/x", False),
])
def test_welche_iserv_ordner_taugen(ordner: str, gut: bool):
    assert (pruefe_webdav_ordner(ordner) is None) is gut


def test_webdav_ordner_wird_gelesen_und_geprueft(tmp_path: Path):
    roh = {"iserv_domain": "beispiel-schule.de", "excel_pfad_kandidaten": ["x.xlsx"],
           "blatt_raster": SHEET_NAME, "webdav_ordner": "/Groups/Ausleihe/"}
    datei = tmp_path / "c.json"
    datei.write_text(json.dumps(roh), encoding="utf-8")
    einst = Einstellungen.laden(datei)
    assert einst.webdav_ordner == "Groups/Ausleihe"
    # Im IServ-Betrieb wird auf der Platte nicht gesucht.
    assert einst.gepruefte_pfade() == []
    assert einst.excel_pfad() is None

    datei.write_text(json.dumps({**roh, "webdav_ordner": "Groups"}), encoding="utf-8")
    with pytest.raises(EinstellungsFehler, match="Gruppen"):
        Einstellungen.laden(datei)


def test_ohne_domain_startet_das_programm_trotzdem(tmp_path: Path):
    datei = tmp_path / "c.json"
    datei.write_text(json.dumps({"excel_pfad_kandidaten": ["x.xlsx"],
                                 "blatt_raster": SHEET_NAME}), encoding="utf-8")
    assert Einstellungen.laden(datei).iserv_domain == ""


def test_der_zuletzt_gewaehlte_ordner_gilt(einstellungen: Einstellungen, konfig: Path,
                                           tmp_path: Path):
    einst = replace(einstellungen, benutzer_config_pfad=konfig)
    einst = speichere_benutzerwerte(einst, excel_ordner=tmp_path)
    einst = speichere_benutzerwerte(einst, webdav_ordner="Files/Bestand")
    assert json.loads(konfig.read_text(encoding="utf-8")) == {"webdav_ordner": "Files/Bestand"}
    assert (einst.webdav_ordner, einst.excel_ordner) == ("Files/Bestand", None)

    einst = speichere_benutzerwerte(einst, excel_ordner=tmp_path)
    assert json.loads(konfig.read_text(encoding="utf-8")) == {"excel_ordner": str(tmp_path)}
    assert (einst.webdav_ordner, einst.excel_ordner) == (None, tmp_path)


# ── Die Umschaltung in der Ablage ─────────────────────────────────────────────

def test_ohne_anmeldung_kommt_niemand_an_die_mappe(iserv_einstellungen: Einstellungen):
    with pytest.raises(NichtAngemeldet):
        bestandsmappe(iserv_einstellungen)


def test_alle_dateien_liegen_im_iserv_ordner(iserv_einstellungen: Einstellungen,
                                             anmeldung: Anmeldung, workbook_path: Path):
    anmeldung.anmelden(iserv_einstellungen, TEST_BENUTZER, TEST_PASSWORT,
                       client_factory=FakeClient)
    marke = zugang.set(anmeldung)
    try:
        mappe = bestandsmappe(iserv_einstellungen)
        planung = buchplanung_datei(iserv_einstellungen, "2026/2027")
        mehrjahr = mehrjahresbaende_datei(iserv_einstellungen)
    finally:
        zugang.reset(marke)
    assert isinstance(mappe, WebdavDatei)
    assert mappe.pfad == f"{GRUPPE}/{JAHR}/{workbook_path.name}"
    assert isinstance(planung, WebdavDatei)
    assert planung.pfad == f"{GRUPPE}/{JAHR}/Planungsbücherliste 2026-2027.xlsx"
    assert isinstance(mehrjahr, WebdavDatei)
    assert mehrjahr.pfad == f"{GRUPPE}/{JAHR}/Mehrjahresbände Schulbuchausleihe.xlsx"


def test_ohne_iserv_ordner_bleibt_es_beim_pfad(einstellungen: Einstellungen, workbook_path: Path):
    assert bestandsmappe(einstellungen) == PfadDatei(workbook_path)


# ── Über HTTP, wie im Betrieb ─────────────────────────────────────────────────

def test_tabelle_und_seite_verlangen_die_anmeldung(iserv: TestClient):
    antwort = iserv.get("/api/rows")
    assert antwort.status_code == 401
    assert "anmelden" in antwort.json()["fehler"]
    seite = iserv.get("/")
    assert seite.status_code == 401
    assert "Programmfenster" in seite.text


def test_nach_der_anmeldung_wird_im_iserv_gelesen_und_gespeichert(iserv: TestClient,
                                                                   wurzel: Path):
    melde_an(iserv)
    daten = iserv.get("/api/rows").json()
    zeile = next(z for z in daten["zeilen"] if z["bestand_ref"] == "G3")
    antwort = iserv.post("/api/cell", json={
        "key": zeile["key"], "spalte": "bestellt", "wert": 71, "mtime": daten["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    wb = load_workbook(str(_mappe_im_dav(wurzel)))
    assert wb[SHEET_NAME]["H3"].value == 71
    assert list((wurzel / GRUPPE / JAHR / "backups").glob("*.xlsx"))
    assert iserv.get("/").status_code == 200

    iserv.delete("/api/anmeldung")
    assert iserv.get("/api/rows").status_code == 401


def test_der_abruf_schreibt_ueber_webdav(iserv: TestClient, wurzel: Path):
    """Der Abruf läuft in einem eigenen Thread - die Anmeldung muss ihn erreichen."""
    melde_an(iserv)
    vorher = _mappe_im_dav(wurzel).stat().st_mtime
    assert iserv.post("/api/refresh").status_code == 202
    frist = time.monotonic() + 20
    while not (stand := iserv.get("/api/refresh/status").json())["fertig"]:
        assert time.monotonic() < frist, stand
        time.sleep(0.05)
    assert stand["fehler"] is None, stand
    assert _mappe_im_dav(wurzel).stat().st_mtime != vorher


def test_leerer_iserv_ordner_zeigt_die_einrichtung(iserv: TestClient, wurzel: Path):
    _mappe_im_dav(wurzel).unlink()
    melde_an(iserv)
    seite = iserv.get("/")
    assert seite.status_code == 503
    assert f"{GRUPPE}/{JAHR}" in seite.text
    antwort = iserv.get("/api/rows")
    assert antwort.status_code == 503
    assert antwort.json()["geprueft"] == [f"https://beispiel-schule.de/webdav/{GRUPPE}/{JAHR}"]


# ── Einstellungen über HTTP ──────────────────────────────────────────────────

def test_die_einstellungen_nennen_ordner_und_mappe(iserv: TestClient, workbook_path: Path):
    vorher = iserv.get("/api/einstellungen").json()
    assert vorher["webdav_ordner"] == GRUPPE
    assert vorher["mappe"] is None  # vor der Anmeldung unbekannt, kein Fehler
    assert vorher["einrichtung"] is None
    melde_an(iserv)
    nachher = iserv.get("/api/einstellungen").json()
    assert nachher["gekennzeichnet"] is True
    assert nachher["mappe"].endswith(f"{GRUPPE}/{JAHR}/{workbook_path.name}")


def test_ordner_im_iserv_waehlen(iserv: TestClient, konfig: Path, wurzel: Path):
    assert iserv.post("/api/einstellungen",
                      json={"webdav_ordner": "Files"}).status_code == 401
    melde_an(iserv)
    assert iserv.post("/api/einstellungen", json={"webdav_ordner": "Groups"}).status_code == 400
    fehlt = iserv.post("/api/einstellungen", json={"webdav_ordner": "Files/Gibt es nicht"})
    assert fehlt.status_code == 400
    assert "nicht gefunden" in fehlt.json()["fehler"]

    voll = iserv.post("/api/einstellungen", json={"webdav_ordner": GRUPPE})
    assert voll.status_code == 200
    assert voll.json()["mappe"].endswith(f"{JAHR}/{_mappe_im_dav(wurzel).name}")


def test_ein_ordner_ohne_kennung_wird_erst_nach_rueckfrage_genommen(
        iserv: TestClient, konfig: Path, wurzel: Path):
    melde_an(iserv)
    frage = iserv.post("/api/einstellungen", json={"webdav_ordner": "Files"})
    assert frage.status_code == 409
    assert "Soll er dafür benutzt werden?" in frage.json()["frage"]
    assert not (wurzel / "Files" / KENNUNGSDATEI).exists()
    assert not konfig.exists()

    ja = iserv.post("/api/einstellungen", json={"webdav_ordner": "Files", "kennzeichnen": True})
    assert ja.status_code == 200, ja.text
    assert ja.json()["mappe"] is None
    kennung = json.loads((wurzel / "Files" / KENNUNGSDATEI).read_text(encoding="utf-8"))
    assert kennung["backups_behalten"] == 30
    assert json.loads(konfig.read_text(encoding="utf-8"))["webdav_ordner"] == "Files"


def test_ein_jahresordner_waehlt_den_hauptordner(iserv: TestClient, konfig: Path):
    melde_an(iserv)
    antwort = iserv.post("/api/einstellungen", json={"webdav_ordner": f"{GRUPPE}/{JAHR}"})
    assert antwort.status_code == 200, antwort.text
    assert "Jahresordner" in antwort.json()["hinweis"]
    assert json.loads(konfig.read_text(encoding="utf-8"))["webdav_ordner"] == GRUPPE


def test_lose_dateien_im_hauptordner_werden_genannt_und_nicht_gelesen(
        iserv: TestClient, wurzel: Path):
    shutil.move(str(_mappe_im_dav(wurzel)), wurzel / GRUPPE / "Bestand 2026.xlsx")
    melde_an(iserv)
    gewaehlt = iserv.post("/api/einstellungen", json={"webdav_ordner": GRUPPE}).json()
    assert "Bestand 2026.xlsx" in gewaehlt["hinweis"]
    seite = iserv.get("/")
    assert seite.status_code == 503
    assert "Bestand 2026.xlsx" in seite.text


def test_ohne_kennung_kommt_niemand_an_die_mappen(iserv: TestClient, wurzel: Path):
    (wurzel / GRUPPE / KENNUNGSDATEI).unlink()
    melde_an(iserv)
    antwort = iserv.get("/api/rows")
    assert antwort.status_code == 500
    assert KENNUNGSDATEI in antwort.json()["fehler"]
    assert iserv.get("/api/einstellungen").json()["einrichtung"] == "kennung"


def test_die_kennung_gilt_vor_dem_rechner(iserv: TestClient, wurzel: Path):
    """Die Backupzahl aus der Kennungsdatei gilt, nicht die des Rechners (30)."""
    (wurzel / GRUPPE / KENNUNGSDATEI).write_text(
        json.dumps({"backups_behalten": 1}), encoding="utf-8")
    melde_an(iserv)
    for wert in (71, 72, 73):
        daten = iserv.get("/api/rows").json()
        zeile = next(z for z in daten["zeilen"] if z["bestand_ref"] == "G3")
        antwort = iserv.post("/api/cell", json={
            "key": zeile["key"], "spalte": "bestellt", "wert": wert, "mtime": daten["mtime"]})
        assert antwort.status_code == 200, antwort.text
    assert len(list((wurzel / GRUPPE / JAHR / "backups").glob("*.xlsx"))) == 1


def test_eine_kaputte_kennung_wird_gemeldet(iserv: TestClient, wurzel: Path):
    (wurzel / GRUPPE / KENNUNGSDATEI).write_text("{kaputt", encoding="utf-8")
    melde_an(iserv)
    antwort = iserv.get("/api/rows")
    assert antwort.status_code == 500
    assert "kein gültiges JSON" in antwort.json()["fehler"]
    (wurzel / GRUPPE / KENNUNGSDATEI).write_text(
        json.dumps({"backups_behalten": "viele"}), encoding="utf-8")
    vergiss_kennungen()
    antwort = iserv.get("/api/rows")
    assert antwort.status_code == 500
    assert "backups_behalten" in antwort.json()["fehler"]


# ── Der Ordnerbrowser ─────────────────────────────────────────────────────────

def test_oben_stehen_nur_eigene_dateien_und_gruppen(iserv: TestClient):
    oben = iserv.get("/api/webdav/ordner").json()
    assert [(o["pfad"], o["waehlbar"]) for o in oben["ordner"]] == [
        ("Files", True), ("Groups", False)]


def test_der_browser_zeigt_unterordner_und_kennung(iserv: TestClient, workbook_path: Path):
    assert iserv.get("/api/webdav/ordner", params={"pfad": "Groups"}).status_code == 401
    melde_an(iserv)
    gruppen = iserv.get("/api/webdav/ordner", params={"pfad": "Groups"}).json()
    assert gruppen["waehlbar"] is False and gruppen["anlegen"] is False
    assert [o["name"] for o in gruppen["ordner"]] == ["Andere Gruppe", "Ausleihe"]
    assert all(o["waehlbar"] for o in gruppen["ordner"])

    gruppe = iserv.get("/api/webdav/ordner", params={"pfad": GRUPPE}).json()
    assert gruppe["waehlbar"] is True
    assert gruppe["dashboard"] is True and gruppe["jahre"] == [JAHR]
    assert [o["name"] for o in gruppe["ordner"]] == [JAHR]  # ".versteckt" erscheint nicht
    jahr = iserv.get("/api/webdav/ordner", params={"pfad": f"{GRUPPE}/{JAHR}"}).json()
    assert jahr["jahresordner"] is True and jahr["dashboard"] is False

    assert iserv.get("/api/webdav/ordner", params={"pfad": "Homepage"}).status_code == 400
    assert iserv.get("/api/webdav/ordner", params={"pfad": "Files/fehlt"}).status_code == 404


def test_neuen_ordner_anlegen(iserv: TestClient, wurzel: Path):
    melde_an(iserv)
    neu = iserv.post("/api/webdav/ordner", json={"pfad": "Files", "name": "Bestand"})
    assert neu.status_code == 201, neu.text
    assert neu.json()["pfad"] == "Files/Bestand"
    assert (wurzel / "Files" / "Bestand").is_dir()

    doppelt = iserv.post("/api/webdav/ordner", json={"pfad": "Files", "name": "Bestand"})
    assert doppelt.status_code == 409
    for pfad, name in (("Groups", "Neu"), ("", "Neu"), ("Files", "a/b"), ("Files", ".x"),
                       ("Files", "a:b")):
        antwort = iserv.post("/api/webdav/ordner", json={"pfad": pfad or " ", "name": name})
        assert antwort.status_code in (400, 422), (pfad, name, antwort.text)
    assert not (wurzel / "Groups" / "Neu").exists()



def test_gruppenordner_ohne_schreibrechte_ist_kein_falsches_passwort(
        iserv_einstellungen: Einstellungen, wurzel: Path):
    """IServ antwortet auf ein Schreiben ohne Rechte mit 403 - wie auf ein falsches
    Passwort. Gemeldet wird das fehlende Recht, die Anmeldung bleibt bestehen."""
    with webdav_server(wurzel, TEST_BENUTZER, TEST_PASSWORT, nur_lesen=(GRUPPE,)) as basis:
        anmeldung = Anmeldung(verbindungs_fabrik=lambda _domain, benutzer, passwort:
                              Verbindung(basis, benutzer, passwort))
        app = create_app(einstellungen=iserv_einstellungen, anmeldung=anmeldung)
        with TestClient(app, base_url=TEST_BASIS_URL) as client:
            melde_an(client)
            vorher = _mappe_im_dav(wurzel).read_bytes()
            daten = client.get("/api/rows").json()
            zeile = next(z for z in daten["zeilen"] if z["bestand_ref"] == "G3")
            antwort = client.post("/api/cell", json={
                "key": zeile["key"], "spalte": "bestellt", "wert": 71, "mtime": daten["mtime"],
            })
            assert antwort.status_code == 403, antwort.text
            assert "keine Schreibrechte" in antwort.json()["fehler"]
            assert GRUPPE in antwort.json()["fehler"]
            assert "Passwort" not in antwort.json()["fehler"]
            assert _mappe_im_dav(wurzel).read_bytes() == vorher
            assert client.get("/api/rows").status_code == 200

            neu = client.post("/api/webdav/ordner", json={"pfad": GRUPPE, "name": "Neu"})
            assert neu.status_code == 403
            assert "keine Schreibrechte" in neu.json()["fehler"]
            assert not (wurzel / GRUPPE / "Neu").exists()


# ── Erster Start: zuerst die Domain ──────────────────────────────────────────

@pytest.fixture()
def erststart(einstellungen: Einstellungen, konfig: Path, tmp_path: Path) -> Iterator[TestClient]:
    leer = replace(einstellungen, iserv_domain="", benutzer_config_pfad=konfig,
                   excel_pfad_kandidaten=(tmp_path / "gibt-es-nicht.xlsx",))
    with TestClient(create_app(einstellungen=leer), base_url=TEST_BASIS_URL) as testclient:
        yield testclient


def test_beim_ersten_start_fehlt_zuerst_die_domain(erststart: TestClient, konfig: Path):
    assert erststart.get("/api/einstellungen").json()["einrichtung"] == "domain"
    erststart.app.state.client_factory = FakeClient
    anmeldung = erststart.post("/api/anmeldung",
                               json={"benutzer": TEST_BENUTZER, "passwort": TEST_PASSWORT})
    assert anmeldung.status_code == 409
    assert "Domain" in anmeldung.json()["fehler"]

    assert erststart.post("/api/einstellungen",
                          json={"server": "meine-schule.de"}).status_code == 200
    assert json.loads(konfig.read_text(encoding="utf-8")) == {"iserv_domain": "meine-schule.de"}
    werte = erststart.get("/api/einstellungen").json()
    assert werte["server"] == "meine-schule.de"
    assert werte["einrichtung"] == "ordner"


# ── Die Fenstersteuerung ─────────────────────────────────────────────────────

def _steuerung(client: TestClient) -> Fenstersteuerung:
    def anfrage(url: str, methode: str, koerper: dict[str, Any] | None) -> Antwort:
        antwort = client.request(methode, url, json=koerper)
        return Antwort(status=antwort.status_code, koerper=antwort.json())
    return Fenstersteuerung(TEST_BASIS_URL, anfrage=anfrage, browser_oeffnen=lambda _u: None)


def test_die_steuerung_fuehrt_durch_domain_und_ordner(erststart: TestClient):
    steuerung = _steuerung(erststart)
    assert steuerung.einrichtungsschritt(steuerung.einstellungen()) == "domain"
    assert steuerung.speichere_domain(" meine-schule.de ") == "Gespeichert. Server: meine-schule.de"
    assert steuerung.einrichtungsschritt(steuerung.einstellungen()) == "ordner"


def test_die_steuerung_bedient_den_browser(iserv: TestClient, workbook_path: Path):
    steuerung = _steuerung(iserv)
    werte = steuerung.einstellungen()
    assert steuerung.ortzeile(werte) == f"IServ › {GRUPPE}"
    assert steuerung.mappenzeile(werte, angemeldet=False) == \
        "wird nach der Anmeldung im IServ gesucht"

    iserv.app.state.client_factory = FakeClient
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    oben = steuerung.iserv_ordner()
    assert [o["pfad"] for o in oben["ordner"]] == ["Files", "Groups"]
    assert steuerung.lege_iserv_ordner_an("Files", "Mappen") == "Files/Mappen"
    with pytest.raises(Rueckfrage, match="Soll er dafür benutzt werden"):
        steuerung.waehle_iserv_ordner("Files/Mappen")
    zeile = steuerung.waehle_iserv_ordner("Files/Mappen", kennzeichnen=True)
    assert zeile == "Gespeichert."
    assert steuerung.mappenzeile(steuerung.einstellungen()) == \
        "noch keine im Ordner des laufenden Schuljahrs"

    zeile = steuerung.waehle_iserv_ordner(GRUPPE)
    assert zeile.endswith(workbook_path.name)


# ── Mit Bildschirm (lokal unter xvfb-run, sonst übersprungen) ───────────────

@baut_fenster
def test_das_fenster_fragt_beim_ersten_start_nach_der_domain(erststart: TestClient):
    pytest.importorskip("tkinter")
    from app._fenster_tk import Hauptfenster

    fenster = Hauptfenster(_steuerung(erststart))
    try:
        assert fenster._seite is fenster._domainseite
        assert fenster._knopf_domain_zurueck.winfo_manager() == ""   # nichts zum Zurückgehen
        fenster._server.set("meine-schule.de")
        fenster._speichere_domain()
        assert fenster._seite is fenster._anmeldeseite
        assert "meine-schule.de" in fenster._zeile_server.cget("text")
    finally:
        if fenster._timer is not None:
            fenster.wurzel.after_cancel(fenster._timer)
        fenster.wurzel.destroy()


@baut_fenster
def test_der_ordnerbrowser_laesst_gruppen_nicht_waehlen(iserv: TestClient):
    pytest.importorskip("tkinter")
    import tkinter as tk

    from app._fenster_tk import IservOrdnerDialog

    iserv.app.state.client_factory = FakeClient
    steuerung = _steuerung(iserv)
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    gewaehlt: list[str] = []
    wurzel = tk.Tk()
    try:
        dialog = IservOrdnerDialog(wurzel, steuerung, gewaehlt.append, aktuell=GRUPPE)
        baum = dialog._baum
        assert baum.get_children("") == ("Files", "Groups")
        assert baum.selection() == (GRUPPE,)   # bis zum eingestellten Ordner aufgeklappt

        baum.focus("Groups")
        dialog._ausgewaehlt(None)
        assert str(dialog._knopf_waehlen.cget("state")) == "disabled"
        assert str(dialog._knopf_neu.cget("state")) == "disabled"

        baum.focus(GRUPPE)
        dialog._ausgewaehlt(None)
        # Seit 2026-12-09 nennt die Zeile den Ordner des Dashboards und seine
        # Jahresordner statt einer Mappe.
        zeile = dialog._zeile_mappe.cget("text")
        assert "Ordner des Dashboards" in zeile and "2026-2027" in zeile
        dialog._waehlen()
        assert gewaehlt and gewaehlt[0].startswith("Gespeichert.")
    finally:
        wurzel.destroy()


@baut_fenster
def test_das_zahnrad_im_ordnerbrowser_waehlt_einen_ordner_auf_diesem_rechner(
        iserv: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    pytest.importorskip("tkinter")
    import tkinter as tk
    from tkinter import filedialog

    from app._fenster_tk import IservOrdnerDialog

    iserv.app.state.client_factory = FakeClient
    steuerung = _steuerung(iserv)
    steuerung.anmelden(TEST_BENUTZER, TEST_PASSWORT)
    ordner = tmp_path / "Netzlaufwerk"
    ordner.mkdir()
    (ordner / KENNUNGSDATEI).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(filedialog, "askdirectory", lambda **_kw: str(ordner))
    gewaehlt: list[str] = []
    wurzel = tk.Tk()
    try:
        dialog = IservOrdnerDialog(wurzel, steuerung, gewaehlt.append)
        menue = dialog._zahnrad_menue
        assert menue.entrycget(0, "label") == "Ordner auf diesem Rechner wählen…"
        menue.invoke(0)
        assert gewaehlt and gewaehlt[0].startswith("Gespeichert.")
        assert steuerung.einstellungen()["ordner"] == str(ordner)
    finally:
        wurzel.destroy()


# ── Anfragen je Vorgang (Sparplan 2026-12-09) ────────────────────────────────
# Am IServ kostet jede WebDAV-Anfrage rund 0,25 s (Handtest Windows: eine Zelle
# 4 s bei 17 Anfragen). Diese Tests zählen mit, was über die Leitung geht, und
# halten fest, welche Anfragen gestrichen sind - und welche bleiben müssen.


@pytest.fixture()
def mitschnitt(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str]]:
    """(Methode, Depth, Pfad) jeder WebDAV-Anfrage, in Reihenfolge."""
    anfragen: list[tuple[str, str, str]] = []
    original = Verbindung._schicke

    def schicke(self: Verbindung, methode: str, pfad: str, *,
                headers: dict[str, str] | None = None, data: bytes | None = None) -> Any:
        anfragen.append((methode, (headers or {}).get("Depth", ""), pfad))
        return original(self, methode, pfad, headers=headers, data=data)

    monkeypatch.setattr(Verbindung, "_schicke", schicke)
    return anfragen


def _ordnerlisten(anfragen: list[tuple[str, str, str]]) -> int:
    return sum(1 for m, tiefe, pfad in anfragen
               if m == "PROPFIND" and tiefe == "1" and pfad.rstrip("/") == f"{GRUPPE}/{JAHR}")


def _alte_mappe(wurzel: Path) -> None:
    """Die Mappe eine Minute in die Vergangenheit - sonst lädt das Speichern
    innerhalb derselben Sekunde ein zweites Mal hoch (``_lade_hoch``)."""
    mappe = _mappe_im_dav(wurzel)
    alt = time.time() - 60
    os.utime(mappe, (alt, alt))


def test_startseite_und_liste_listen_den_ordner_einmal(iserv: TestClient, wurzel: Path,
                                                        mitschnitt: list):
    melde_an(iserv)
    mitschnitt.clear()
    assert iserv.get("/").status_code == 200
    assert _ordnerlisten(mitschnitt) == 1, mitschnitt
    # Die Kennungsdatei holt die erste Anfrage, danach ist sie eine Minute gemerkt.
    assert [(m, p) for m, _, p in mitschnitt] == [
        ("GET", f"{GRUPPE}/{KENNUNGSDATEI}"), ("PROPFIND", f"{GRUPPE}/{JAHR}/"),
        ("GET", f"{GRUPPE}/{JAHR}/{_mappe_im_dav(wurzel).name}")], mitschnitt

    mitschnitt.clear()
    assert iserv.get("/api/rows").status_code == 200
    assert [m for m, _, _ in mitschnitt] == ["PROPFIND", "GET"]

    # Der Speicher gilt je Anfrage: die nächste listet wieder selbst.
    mitschnitt.clear()
    iserv.get("/api/rows")
    assert _ordnerlisten(mitschnitt) == 1


def test_zelle_speichern_kommt_mit_elf_anfragen_aus(iserv: TestClient, wurzel: Path,
                                                    mitschnitt: list):
    melde_an(iserv)
    (wurzel / GRUPPE / JAHR / "backups").mkdir()
    _alte_mappe(wurzel)
    daten = iserv.get("/api/rows").json()
    zeile = next(z for z in daten["zeilen"] if z["bestand_ref"] == "G3")
    mitschnitt.clear()
    antwort = iserv.post("/api/cell", json={
        "key": zeile["key"], "spalte": "bestellt", "wert": 71, "mtime": daten["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    methoden = [m for m, _, _ in mitschnitt]
    assert methoden == [
        "PROPFIND",              # Mappe finden; der Blick vor dem LOCK nimmt dieselbe Liste
        "LOCK",
        "PROPFIND",              # nach dem LOCK, frisch: gibt_es/zustand antworten daraus
        "GET",
        "PROPFIND",              # direkt vor dem Schreiben: ~$-Datei? Stand unverändert?
        "COPY",                  # backups/ steht in dieser Liste - kein MKCOL
        "PUT",
        "PROPFIND",              # die hochgeladene Datei nachmessen
        "MOVE",                  # hebt die Sperre auf - kein UNLOCK
        "PROPFIND",              # neue Änderungszeit, auch für die Antwort
        "PROPFIND",              # backups/ kürzen
    ], mitschnitt
    # Die Antwort trägt die Änderungszeit der neuen Fassung.
    assert antwort.json()["mtime"] == pytest.approx(_mappe_im_dav(wurzel).stat().st_mtime, abs=1)


def test_ohne_backups_ordner_wird_er_angelegt(iserv: TestClient, wurzel: Path,
                                              mitschnitt: list):
    melde_an(iserv)
    _alte_mappe(wurzel)
    daten = iserv.get("/api/rows").json()
    zeile = next(z for z in daten["zeilen"] if z["bestand_ref"] == "G3")
    mitschnitt.clear()
    assert iserv.post("/api/cell", json={
        "key": zeile["key"], "spalte": "bestellt", "wert": 5, "mtime": daten["mtime"],
    }).status_code == 200
    assert [m for m, _, _ in mitschnitt].count("MKCOL") == 1
    assert list((wurzel / GRUPPE / JAHR / "backups").glob("*.xlsx"))


def test_zweite_zelle_sieht_die_erste(iserv: TestClient, wurzel: Path):
    """Nach dem Speichern zählt die neue Fassung: die Antwort der ersten Zelle
    ist der Stand, mit dem die zweite ohne Konflikt durchgeht."""
    melde_an(iserv)
    _alte_mappe(wurzel)
    daten = iserv.get("/api/rows").json()
    zeile = next(z for z in daten["zeilen"] if z["bestand_ref"] == "G3")
    erste = iserv.post("/api/cell", json={
        "key": zeile["key"], "spalte": "bestellt", "wert": 1, "mtime": daten["mtime"],
    })
    assert erste.status_code == 200, erste.text
    time.sleep(1.1)  # getlastmodified ist sekundengenau
    zweite = iserv.post("/api/cell", json={
        "key": zeile["key"], "spalte": "bestellt", "wert": 2, "mtime": erste.json()["mtime"],
    })
    assert zweite.status_code == 200, zweite.text
    assert load_workbook(str(_mappe_im_dav(wurzel)))[SHEET_NAME]["H3"].value == 2


def test_excel_oeffnet_zwischen_laden_und_speichern(iserv: TestClient, wurzel: Path):
    """Die ~$-Datei, die erst nach dem Blick beim Laden der Seite erscheint,
    hält das Speichern auf - die Prüfung vor dem Schreiben listet frisch."""
    melde_an(iserv)
    daten = iserv.get("/api/rows").json()
    zeile = next(z for z in daten["zeilen"] if z["bestand_ref"] == "G3")
    mappe = _mappe_im_dav(wurzel)
    (mappe.parent / f"~${mappe.name}").write_bytes(b"\x05Lehrer" + b" " * 50)
    antwort = iserv.post("/api/cell", json={
        "key": zeile["key"], "spalte": "bestellt", "wert": 9, "mtime": daten["mtime"],
    })
    assert antwort.status_code == 423, antwort.text
    assert load_workbook(str(mappe))[SHEET_NAME]["H3"].value != 9


def test_der_abruf_speichert_ohne_unlock(iserv: TestClient, wurzel: Path,
                                        mitschnitt: list):
    """Der Abruf geht denselben Speicherweg wie eine Zelle, im eigenen Thread.
    Dass der Thread frisch listet, prüft ``test_webdav_ablage.py``."""
    melde_an(iserv)
    _alte_mappe(wurzel)
    mitschnitt.clear()
    assert iserv.post("/api/refresh").status_code == 202
    frist = time.monotonic() + 20
    while not (stand := iserv.get("/api/refresh/status").json())["fertig"]:
        assert time.monotonic() < frist, stand
        time.sleep(0.05)
    assert stand["fehler"] is None, stand
    assert "UNLOCK" not in [m for m, _, _ in mitschnitt]
    assert _ordnerlisten(mitschnitt) >= 3, mitschnitt
