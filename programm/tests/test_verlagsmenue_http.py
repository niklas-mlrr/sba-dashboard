"""Das Buchmenü der Verlags-Ansicht über HTTP (``POST /api/buchplanung/buchreihe``).

Die Buchreihe wie im Fach-Menü und dazu, ab wann und bis wann es sie beim
Verlag gibt. Das gilt für jede Zeile des Buchs in jedem Fach; eine
Bestätigung, deren Liste sich dadurch ändert, verfällt ohne Rückfrage.
"""
from __future__ import annotations

import html
import json
from dataclasses import replace
from datetime import date

import test_planung_http as http
from fastapi.testclient import TestClient
from test_planung_http import DEUTSCH, TERRA, _datei

from app.settings import Einstellungen
from buecherlisten.planung import Verfuegbarkeit, lies_datei, schreibe_datei

# Dieselben Fixtures wie dort: ein Fake-IServ und eine abgeglichene Datei.
seiten = http.seiten
abgeglichen = http.abgeglichen

DEUTSCHBUCH = {"titel": "Deutschbuch 5", "verlag": "Cornelsen", "neupreis": 22.5,
               "leihgebuehr": 5.0}


def _verlagsmenue(seiten: TestClient, mtime: float, isbn: str = DEUTSCH,
                  buchreihe: dict | None = None, **verfuegbarkeit: str):
    return seiten.post("/api/buchplanung/buchreihe", json={
        "schuljahr": "2026/2027", "isbn": isbn, "buchreihe": buchreihe or DEUTSCHBUCH,
        "verfuegbarkeit": verfuegbarkeit, "mtime": mtime,
    })


def _buch(antwort: dict, isbn: str) -> dict:
    return next(b for b in antwort["planung"]["buecher"] if b["isbn"] == isbn)


def _fach(antwort: dict, fach: str) -> dict:
    return next(f for f in antwort["planung"]["faecher"] if f["fach"] == fach)


def test_das_auslaufen_mustert_aus_genehmigt_und_kostet_die_bestaetigung(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Nach dem Vorjahr ausgelaufen: das Buch fehlt in der Liste dieses
    Schuljahrs - die bestätigte Fachliste verfällt, ohne Rückfrage."""
    bestaetigt = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"]}).json()
    assert _fach(bestaetigt, "Deutsch")["status"] == "bestätigt"

    antwort = _verlagsmenue(seiten, bestaetigt["mtime"], nach="2025/26")
    assert antwort.status_code == 200, antwort.text
    daten = antwort.json()
    buch = _buch(daten, DEUTSCH)
    assert buch["verfuegbarkeit"]["nach"] == "2025/2026"
    assert buch["verfuegbarkeit"]["nach_signatur"] == "b.lehrer"
    zeile = next(z for z in buch["planung"] if z["jahrgang"] == 5)
    assert zeile["ausgemustert_nach"] == "2025/2026"
    assert zeile["antrag_ausmusterung"]["ergebnis"] == "genehmigt"
    assert zeile["antrag_ausmusterung"]["signatur"] == "b.lehrer"
    assert zeile["antrag_ausmusterung"]["datum"] == date.today().isoformat()
    assert "läuft beim Verlag aus" in zeile["antrag_ausmusterung"]["begruendung"]
    assert _fach(daten, "Deutsch")["status"] == "offen"


def test_ein_spaeteres_auslaufen_laesst_die_bestaetigung_stehen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    bestaetigt = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"]}).json()
    antwort = _verlagsmenue(seiten, bestaetigt["mtime"], nach="2028/2029")
    assert antwort.status_code == 200, antwort.text
    assert _fach(antwort.json(), "Deutsch")["status"] == "bestätigt"


def test_eine_spaeter_geplante_einfuehrung_vor_dem_erscheinen_wird_abgelehnt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Erst die Auskunft des Verlags, dann plant das Fach - die Regel greift trotzdem."""
    stand = _verlagsmenue(seiten, abgeglichen["mtime"], isbn=TERRA, ab="2028/2029",
                          buchreihe={"titel": "Terra 5/6", "verlag": "Klett",
                                     "neupreis": 25.0, "leihgebuehr": 5.0}).json()
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [{"jahrgang": 5, "bisher_ab": ""}, {"jahrgang": 6, "bisher_ab": ""},
                   {"jahrgang": 7, "eingefuehrt_ab": "2027/2028", "leihbar": True, "neu": True},
                   {"jahrgang": 8, "eingefuehrt_ab": "2028/2029", "leihbar": True, "neu": True}],
        "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    zeilen = {z["jahrgang"]: z for z in _buch(antwort.json(), TERRA)["planung"]
              if z["fach"] == "Erdkunde"}
    assert zeilen[7]["antrag_einfuehrung"]["ergebnis"] == "abgelehnt"
    assert zeilen[7]["antrag_einfuehrung"]["begruendung"] == (
        "Die Buchreihe erscheint laut Verlag erst zum Schuljahr 2028/2029.")
    assert zeilen[8]["antrag_einfuehrung"]["ergebnis"] == "offen"
    # Im Fach-Menü steht die Auskunft des Verlags zum Lesen.
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    assert "erscheint die Buchreihe zum Schuljahr 2028/2029" in " ".join(text.split())


def test_die_verfuegbarkeit_zu_aendern_braucht_die_anmeldung(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    seiten.delete("/api/anmeldung")
    antwort = _verlagsmenue(seiten, abgeglichen["mtime"], nach="2028/2029")
    assert antwort.status_code == 401
    # Nur die Buchreihe zu ändern geht auch ohne.
    antwort = _verlagsmenue(seiten, abgeglichen["mtime"],
                            buchreihe={**DEUTSCHBUCH, "titel": "Deutschbuch 5 neu"})
    assert antwort.status_code == 200, antwort.text
    assert _buch(antwort.json(), DEUTSCH)["titel"] == "Deutschbuch 5 neu"


def test_eine_ungueltige_eingabe_ist_400(seiten: TestClient, abgeglichen: dict) -> None:
    antwort = _verlagsmenue(seiten, abgeglichen["mtime"], nach="2020/2021")
    assert antwort.status_code == 400
    assert "frühestens nach dem Schuljahr 2025/2026" in antwort.json()["fehler"]


def test_ein_eintrag_in_excel_wirkt_beim_lesen(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    pfad = _datei(einstellungen)
    stand = lies_datei(pfad)
    schreibe_datei(pfad, replace(stand, verfuegbarkeiten=(
        Verfuegbarkeit(isbn=DEUTSCH, nach="2027/2028"),)))
    daten = seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"}).json()
    zeile = _buch(daten, DEUTSCH)["planung"][0]
    assert zeile["ausgemustert_nach"] == "2027/2028"
    assert zeile["antrag_ausmusterung"]["signatur"] == "System"
    # Das Buchmenü des Verlags zeigt, was daraus folgt.
    text = " ".join(seiten.get("/buecherliste/verlag/Cornelsen").text.split())
    assert "Deutsch, Jg. 5: ausgemustert nach 2027/2028" in text


def test_hat_jemand_die_buchreihe_inzwischen_geaendert_ist_das_409(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/verlag/Cornelsen").text
    vorlage = text.split(f'data-isbn="{DEUTSCH}" data-fach="" data-verlag')[1]
    vorher = json.loads(html.unescape(vorlage.split("data-vorher='")[1].split("'")[0]))
    assert vorher == {"buchreihe": {**DEUTSCHBUCH, "bemerkung": ""},
                      "verfuegbarkeit": {"ab": "", "nach": ""}}
    _verlagsmenue(seiten, abgeglichen["mtime"], buchreihe={**DEUTSCHBUCH, "titel": "Anders"})
    antwort = seiten.post("/api/buchplanung/buchreihe", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "buchreihe": DEUTSCHBUCH,
        "verfuegbarkeit": {"nach": "2028/2029"}, "vorher": vorher,
    })
    assert antwort.status_code == 409
    assert antwort.json()["konflikt"]["buchreihe"]["titel"] == "Anders"
