"""Die Fundregel: welche Mappe das Programm in einem Ordner nimmt.

Die Regel selbst steht bei ``app.settings.mappe_im_ordner``; hier steht, dass sie
die Fälle trifft, um die es auf dem Laufwerk der Schule tatsächlich geht - allen
voran die alte Mappe, die nach dem Schuljahreswechsel noch daneben liegt.
"""
from __future__ import annotations

import json
import os
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from app.ablage import (
    OhneKennung,
    PfadDatei,
    PfadHauptordner,
    bestandsmappe,
    buchplanung_datei,
    kalender_schuljahr,
    kennzeichne,
    lose_dateien,
    mehrjahresbaende_datei,
    mit_kennung,
    schuljahr_quelle,
)
from app.excel import ExcelFehlt
from app.settings import (
    GEMEINSAME_SCHLUESSEL,
    KENNUNGSDATEI,
    Einstellungen,
    ist_jahresordner,
    jahresordner_name,
    mappe_im_ordner,
)

BLATT = "Bestand- und Nachbestellung"


def _datei(ordner: Path, name: str, mtime: float | None = None) -> Path:
    pfad = ordner / name
    pfad.write_text("x", encoding="utf-8")
    if mtime is not None:
        os.utime(pfad, (mtime, mtime))
    return pfad


def test_ein_leerer_ordner_liefert_nichts(tmp_path: Path):
    assert mappe_im_ordner(tmp_path) is None


def test_ein_ordner_der_nicht_existiert_liefert_nichts(tmp_path: Path):
    """Netzlaufwerk nicht verbunden - dasselbe Ergebnis, keine Ausnahme."""
    assert mappe_im_ordner(tmp_path / "gibt-es-nicht") is None


def test_eine_einzelne_mappe_gewinnt(tmp_path: Path):
    mappe = _datei(tmp_path, "Bestand- und Nachbestellungsliste 2026.xlsx")
    _datei(tmp_path, "Notizen.docx")
    _datei(tmp_path, "liste.csv")
    assert mappe_im_ordner(tmp_path) == mappe


def test_das_groessere_jahr_gewinnt(tmp_path: Path):
    """Der Fall nach dem Schuljahreswechsel: die alte Mappe liegt noch daneben."""
    _datei(tmp_path, "Bestand- und Nachbestellungsliste 2025.xlsx")
    neu = _datei(tmp_path, "Bestand- und Nachbestellungsliste 2026.xlsx")
    assert mappe_im_ordner(tmp_path) == neu


def test_ohne_jahreszahl_entscheidet_die_aenderungszeit(tmp_path: Path):
    _datei(tmp_path, "alt.xlsx", mtime=1_000_000)
    neu = _datei(tmp_path, "aktuell.xlsx", mtime=2_000_000)
    assert mappe_im_ordner(tmp_path) == neu


def test_eine_mappe_mit_jahr_schlaegt_eine_neuere_ohne(tmp_path: Path):
    """Die Jahreszahl ist die Absicht, die Änderungszeit nur ein Nebeneffekt.

    Ein Klick auf "Speichern" in der alten Mappe darf die Wahl nicht umdrehen.
    """
    mit_jahr = _datei(tmp_path, "Bestandsliste 2026.xlsx", mtime=1_000_000)
    _datei(tmp_path, "Kopie von Bestandsliste.xlsx", mtime=2_000_000)
    assert mappe_im_ordner(tmp_path) == mit_jahr


def test_excels_sperrdatei_wird_uebersehen(tmp_path: Path):
    """``~$…`` entsteht, während die Mappe offen ist - und ist keine Mappe."""
    mappe = _datei(tmp_path, "Bestand- und Nachbestellungsliste 2026.xlsx")
    _datei(tmp_path, "~$Bestand- und Nachbestellungsliste 2026.xlsx")
    assert mappe_im_ordner(tmp_path) == mappe


def test_die_sicherungen_im_unterordner_zaehlen_nicht(tmp_path: Path):
    """``speichere_mappe`` legt sie in ``backups/`` ab - eine Ebene tiefer."""
    mappe = _datei(tmp_path, "Bestand- und Nachbestellungsliste 2026.xlsx")
    sicherungen = tmp_path / "backups"
    sicherungen.mkdir()
    _datei(sicherungen, "Bestand- und Nachbestellungsliste 2099.xlsx", mtime=9_000_000)
    assert mappe_im_ordner(tmp_path) == mappe


def test_grossschreibung_der_endung_zaehlt_nicht(tmp_path: Path):
    mappe = _datei(tmp_path, "Bestandsliste 2026.XLSX")
    assert mappe_im_ordner(tmp_path) == mappe


def test_planung_und_mehrjahresbaende_sind_keine_bestandsmappe(tmp_path: Path):
    """Alle drei liegen im selben Ordner, und "2026-2027" ist die größere Jahreszahl.

    Ohne Ausnahme gewönne die Planungsdatei die Regel - und die Startseite
    zeigte sie als Bestand.
    """
    einst = _einstellungen(tmp_path, None)
    mappe = _datei(tmp_path, "Bestand- und Nachbestellungsliste 2026.xlsx")
    _datei(tmp_path, "Planungsbücherliste 2026-2027.xlsx")
    _datei(tmp_path, "Mehrjahresbände Schulbuchausleihe.xlsx", mtime=9_000_000_000)
    assert mappe_im_ordner(tmp_path, einst.ist_andere_mappe) == mappe
    assert einst.ist_andere_mappe("planungsbücherliste 2025-2026.xlsx")
    # Der Name bis 2026-12-09: eine solche Datei wird nicht gelesen, gilt aber
    # auch nicht als Bestand.
    assert einst.ist_andere_mappe("Bücherlisten und Planung 2026-2027.xlsx")
    assert not einst.ist_andere_mappe("Bestand- und Nachbestellungsliste 2026.xlsx")


@pytest.mark.parametrize(("name", "ja"), [
    ("2026-2027", True), ("1999-2000", True), ("2026-2028", False), ("2026", False),
    ("2026/2027", False), ("Archiv 2026-2027", False), ("backups", False),
])
def test_welche_namen_jahresordner_sind(name: str, ja: bool):
    assert ist_jahresordner(name) is ja


def test_der_name_des_jahresordners():
    assert jahresordner_name("2026/2027") == "2026-2027"


@pytest.mark.parametrize(("heute", "schuljahr"), [
    (date(2026, 12, 9), "2026/2027"), (date(2027, 7, 31), "2026/2027"),
    (date(2027, 8, 1), "2027/2028"),
])
def test_ohne_iserv_gilt_das_schuljahr_nach_kalender(heute: date, schuljahr: str):
    assert kalender_schuljahr(heute) == schuljahr


# ── Der Hauptordner auf diesem Rechner ────────────────────────────────────────

def _einstellungen(tmp_path: Path, ordner: Path | None) -> Einstellungen:
    return Einstellungen(
        iserv_domain="beispiel-schule.de",
        excel_pfad_kandidaten=(tmp_path / "kandidat.xlsx",),
        blatt_raster=BLATT,
        excel_ordner=ordner,
    )


@pytest.fixture()
def laufend() -> Iterator[None]:
    """Das laufende Schuljahr fest auf 2026/2027 - sonst entschiede der Kalender."""
    marke = schuljahr_quelle.set(lambda: "2026/2027")
    yield
    schuljahr_quelle.reset(marke)


def _hauptordner(tmp_path: Path, kennung: dict | None = None) -> Path:
    ordner = tmp_path / "Buchausleihe"
    (ordner / "2026-2027").mkdir(parents=True)
    (ordner / KENNUNGSDATEI).write_text(json.dumps(kennung or {}), encoding="utf-8")
    return ordner


def test_der_ordner_schlaegt_die_kandidatenliste(tmp_path: Path, laufend: None):
    kandidat = _datei(tmp_path, "kandidat.xlsx")
    ordner = _hauptordner(tmp_path)
    aus_ordner = _datei(ordner / "2026-2027", "Bestand- und Nachbestellungsliste 2026.xlsx")
    _datei(ordner / "2026-2027", "Planungsbücherliste 2026-2027.xlsx")

    assert bestandsmappe(_einstellungen(tmp_path, ordner)) == PfadDatei(aus_ordner)
    # Ohne eingestellten Ordner bleibt es beim alten Weg.
    assert bestandsmappe(_einstellungen(tmp_path, None)) == PfadDatei(kandidat)


def test_ein_leerer_hauptordner_faellt_nicht_auf_die_kandidaten_zurueck(
        tmp_path: Path, laufend: None):
    """Seit 2026-12-09: der Ordner ist gewählt und gekennzeichnet, also gilt er -
    eine Mappe von woanders wäre eine Überraschung."""
    _datei(tmp_path, "kandidat.xlsx")
    ordner = _hauptordner(tmp_path)
    _datei(ordner, "Bestand- und Nachbestellungsliste 2026.xlsx")  # lose, nicht im Jahresordner
    einst = _einstellungen(tmp_path, ordner)
    assert bestandsmappe(einst) is None
    assert einst.gepruefte_pfade() == []
    assert lose_dateien(einst) == ["Bestand- und Nachbestellungsliste 2026.xlsx"]


def test_planung_und_mehrjahresbaende_liegen_im_jahresordner(tmp_path: Path, laufend: None):
    ordner = _hauptordner(tmp_path)
    einst = _einstellungen(tmp_path, ordner)
    assert buchplanung_datei(einst, "2027/2028") == PfadDatei(
        ordner / "2027-2028" / "Planungsbücherliste 2027-2028.xlsx")
    assert mehrjahresbaende_datei(einst) == PfadDatei(
        ordner / "2026-2027" / "Mehrjahresbände Schulbuchausleihe.xlsx")
    assert mehrjahresbaende_datei(einst, "2025/2026") == PfadDatei(
        ordner / "2025-2026" / "Mehrjahresbände Schulbuchausleihe.xlsx")


def test_ohne_kennung_gibt_es_keine_datei(tmp_path: Path, laufend: None):
    ordner = _hauptordner(tmp_path)
    (ordner / KENNUNGSDATEI).unlink()
    einst = _einstellungen(tmp_path, ordner)
    with pytest.raises(OhneKennung, match=KENNUNGSDATEI):
        bestandsmappe(einst)
    with pytest.raises(OhneKennung):
        buchplanung_datei(einst, "2026/2027")


def test_die_kennung_traegt_die_gemeinsamen_werte(tmp_path: Path):
    ordner = _hauptordner(tmp_path, {"backups_behalten": 3, "sicherheitsbestand": 2,
                                     "port": 1, "unbekannt": True})
    einst = mit_kennung(_einstellungen(tmp_path, ordner))
    assert (einst.backups_behalten, einst.sicherheitsbestand) == (3, 2)
    # Der Port gehört zum Rechner und bleibt; Unbekanntes wird übergangen.
    assert einst.port == 8765


def test_kennzeichnen_schreibt_die_werte_des_rechners_und_ueberschreibt_nichts(tmp_path: Path):
    ordner = tmp_path / "neu"
    ordner.mkdir()
    einst = replace(_einstellungen(tmp_path, ordner), backups_behalten=12)
    kennzeichne(PfadHauptordner(ordner), einst)
    inhalt = json.loads((ordner / KENNUNGSDATEI).read_text(encoding="utf-8"))
    assert inhalt["backups_behalten"] == 12
    assert set(GEMEINSAME_SCHLUESSEL) <= set(inhalt)

    kennzeichne(PfadHauptordner(ordner), replace(einst, backups_behalten=99))
    assert json.loads((ordner / KENNUNGSDATEI).read_text(encoding="utf-8"))["backups_behalten"] == 12


def test_ein_fehlender_hauptordner_ist_nicht_erreichbar_statt_ungekennzeichnet(
        tmp_path: Path, laufend: None):
    """Netzlaufwerk nicht verbunden: die Meldung soll das sagen, nicht „kennzeichnen“."""
    einst = _einstellungen(tmp_path, tmp_path / "N-Laufwerk-weg")
    with pytest.raises(ExcelFehlt, match="nicht erreichbar"):
        bestandsmappe(einst)
    # Die Werte des Rechners gelten weiter, statt dass jede Seite scheitert.
    assert mit_kennung(einst) == einst
