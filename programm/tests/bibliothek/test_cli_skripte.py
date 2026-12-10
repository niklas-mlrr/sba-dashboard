"""Die Kommandozeilen: generate_booklists.py, erzeuge_mehrjahresbaende.py, update_bestand_auto.py.

Alle drei sind nur Hüllen um ``buecherlisten/core``, ``mehrjahresbaende/core``
und ``bestand/core``, die eigene Tests haben. Hier geht es um die Hülle selbst:
Argumente, Fehlerwege mit ihrem Rückgabewert und dass am Ende eine Datei liegt.
Ohne Netz - IServ kommt aus ``FakeClient``, die Schulwebsite ist gesperrt, und
die ``.env`` des Geschwister-Repos wird beim Laden nicht gelesen.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from openpyxl import load_workbook

from bestand.core.testing import FakeClient, build_workbook

_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _ohne_netz(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Jeder Abruf der Schulwebsite schlägt fehl und wird gezählt."""
    import requests

    from buecherlisten import trg_web

    abrufe: list[str] = []

    def gesperrt(url: str, *args: Any, **kwargs: Any) -> Any:
        abrufe.append(url)
        raise requests.ConnectionError("im Test kein Netz")

    monkeypatch.setattr(trg_web.requests, "get", gesperrt)
    return abrufe


def _lade(monkeypatch: pytest.MonkeyPatch, relativ: str) -> ModuleType:
    """Lädt ein Skript als Modul, ohne die echte ``.env`` einzulesen."""
    import dotenv

    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: False)
    pfad = _ROOT / relativ
    spec = importlib.util.spec_from_file_location(pfad.stem, pfad)
    assert spec is not None and spec.loader is not None
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


# ── generate_booklists.py ────────────────────────────────────────────────────

@pytest.fixture()
def buecherlisten(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    pytest.importorskip("reportlab")
    return _lade(monkeypatch, "buecherlisten/generate_booklists.py")


def test_buecherlisten_listet_die_faecher(buecherlisten: ModuleType,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    buecherlisten.main(["--list-subjects"], client_factory=FakeClient)
    assert capsys.readouterr().out.split() == ["Deutsch", "Erdkunde"]


def test_buecherlisten_schreibt_ein_pdf_mit_allen_faechern(
    buecherlisten: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
    _ohne_netz: list[str],
) -> None:
    buecherlisten.main(["--output-dir", str(tmp_path)], client_factory=FakeClient)
    pdfs = list(tmp_path.glob("*.pdf"))
    assert len(pdfs) == 1
    assert pdfs[0].read_bytes().startswith(b"%PDF")
    assert f"PDF gespeichert: {pdfs[0]}" in capsys.readouterr().out
    assert _ohne_netz == [], "alphabetisch ohne Bestätigung braucht die Website nicht"


def test_buecherlisten_split_mit_auswahl_gibt_eine_datei_je_fach(
    buecherlisten: ModuleType, tmp_path: Path,
) -> None:
    buecherlisten.main(["--mode", "split", "--subjects", "deutsch", "--output-dir", str(tmp_path)],
                       client_factory=FakeClient)
    namen = [p.name for p in tmp_path.glob("*.pdf")]
    assert len(namen) == 1
    assert "Deutsch" in namen[0]


def test_buecherlisten_nach_verlag(buecherlisten: ModuleType, tmp_path: Path) -> None:
    buecherlisten.main(["--view", "verlag", "--mode", "split", "--output-dir", str(tmp_path)],
                       client_factory=FakeClient)
    namen = sorted(p.name for p in tmp_path.glob("*.pdf"))
    assert any("Cornelsen" in n for n in namen)
    assert any("Klett" in n for n in namen)


def test_buecherlisten_unbekanntes_fach_endet_mit_1(
    buecherlisten: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as ende:
        buecherlisten.main(["--subjects", "Latein", "--output-dir", str(tmp_path)],
                           client_factory=FakeClient)
    assert ende.value.code == 1
    fehler = capsys.readouterr().err
    assert "Unbekannte Fächer" in fehler and "Latein" in fehler
    assert "Verfügbare Fächer: Deutsch, Erdkunde" in fehler
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("argumente", [
    ["--view", "verlag", "--confirmation"],
    ["--view", "jahrgang", "--mode", "aufgabenfeld"],
    ["--student-list"],
    ["--duplex", "--duplex-if-needed"],
])
def test_buecherlisten_unpassende_argumente_enden_mit_2(
    buecherlisten: ModuleType, argumente: list[str],
) -> None:
    with pytest.raises(SystemExit) as ende:
        buecherlisten.main(argumente, client_factory=FakeClient)
    assert ende.value.code == 2


def test_buecherlisten_schuljahr_ohne_buecher_endet_mit_1(
    buecherlisten: ModuleType, capsys: pytest.CaptureFixture[str],
) -> None:
    class OhneListen(FakeClient):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.schoolyears.get_booklists = lambda sy_id: []  # type: ignore[method-assign]

    with pytest.raises(SystemExit) as ende:
        buecherlisten.main([], client_factory=OhneListen)
    assert ende.value.code == 1
    assert "Keine Bücher für Schuljahr 2026/2027" in capsys.readouterr().err


# ── erzeuge_mehrjahresbaende.py ──────────────────────────────────────────────

@pytest.fixture()
def mehrjahresbaende(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    modul = _lade(monkeypatch, "mehrjahresbaende/erzeuge_mehrjahresbaende.py")
    monkeypatch.setattr(modul, "aufgabenfeld_zuordnung",
                        lambda vorgabe, warnungen, **kwargs: {"Deutsch": "A", "Erdkunde": "B"})
    return modul


def test_mehrjahresbaende_trocken_schreibt_nichts(
    mehrjahresbaende: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    ziel = tmp_path / "Mehrjahresbände.xlsx"
    mehrjahresbaende.main(["--datei", str(ziel), "--trocken"], client_factory=FakeClient)
    ausgabe = capsys.readouterr().out
    assert "2025/2026 → 2026/2027" in ausgabe
    assert "(--trocken: nichts geschrieben)" in ausgabe
    assert not ziel.exists()


def test_mehrjahresbaende_schreibt_und_liest_die_eigene_datei_wieder(
    mehrjahresbaende: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    ziel = tmp_path / "Mehrjahresbände.xlsx"
    mehrjahresbaende.main(["--datei", str(ziel)], client_factory=FakeClient)
    assert ziel.is_file()
    assert f"Geschrieben: {ziel}" in capsys.readouterr().out

    # Der zweite Lauf übernimmt die Spaltenfolge der vorhandenen Datei.
    mehrjahresbaende.main(["--datei", str(ziel), "--schuljahr", "2026/2027",
                           "--vorjahr", "2025/2026"], client_factory=FakeClient)
    assert f"Geschrieben: {ziel}" in capsys.readouterr().out
    assert ziel.is_file()


# ── update_bestand_auto.py ───────────────────────────────────────────────────
# Die Ausgabe des Normalfalls friert test_cli_golden.py ein; hier stehen die
# Abbrüche, die ausführliche Ausgabe und der zweite Lauf.

@pytest.fixture()
def bestand(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setenv("ISERV_DOMAIN", "beispiel-schule.de")
    return _lade(monkeypatch, "bestand/update_bestand_auto.py")


@pytest.fixture()
def mappe(tmp_path: Path) -> Path:
    return build_workbook(tmp_path / "Bestand-Test.xlsx")


def _bestand(modul: ModuleType, mappe: Path, *argumente: str) -> None:
    modul.main(["--excel", str(mappe), *argumente], client_factory=FakeClient)


def test_bestand_speichert_mit_backup_und_ohne_auf_wunsch(
    bestand: ModuleType, mappe: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    _bestand(bestand, mappe)
    erster = capsys.readouterr().out
    assert f"Gespeichert: {mappe}" in erster
    assert "Backup: " in erster
    backups = list((mappe.parent / "backups").iterdir())
    assert len(backups) == 1

    # Der zweite Lauf schreibt wenigstens den Abfragezeitpunkt neu.
    _bestand(bestand, mappe, "--no-backup")
    zweiter = capsys.readouterr().out
    assert f"Gespeichert: {mappe}" in zweiter
    assert "Backup: " not in zweiter
    assert list((mappe.parent / "backups").iterdir()) == backups


def test_bestand_ausfuehrlich_zeigt_die_rohdaten(
    bestand: ModuleType, mappe: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    vorher = mappe.read_bytes()
    _bestand(bestand, mappe, "--dry-run", "--verbose")
    ausgabe = capsys.readouterr().out
    assert "enrolled_counts:" in ausgabe
    assert "bestellt-Sheet: 2 ISBNs mit Bestellungen" in ausgabe
    assert "-- DRY RUN: keine Datei wird gespeichert --" in ausgabe
    assert mappe.read_bytes() == vorher


def _ohne_blatt(mappe: Path, blatt: str) -> None:
    wb = load_workbook(mappe)
    del wb[blatt]
    wb.save(mappe)


@pytest.mark.parametrize(("vorbereiten", "argumente", "meldung"), [
    (None, ["--sheet", "Fehlt"], "Sheet 'Fehlt' fehlt."),
    (None, ["--safety-stock", "-1"], "Sicherheitsbestand muss eine Zahl >= 0 sein."),
    ("bestellt", [], "Sheet 'bestellt' fehlt."),
    ("zu Bestellen", [], "Blatt 'zu Bestellen' fehlt."),
])
def test_bestand_bricht_mit_meldung_ab(
    bestand: ModuleType, mappe: Path, vorbereiten: str | None, argumente: list[str],
    meldung: str,
) -> None:
    if vorbereiten:
        _ohne_blatt(mappe, vorbereiten)
    vorher = mappe.read_bytes()
    with pytest.raises(SystemExit) as ende:
        _bestand(bestand, mappe, *argumente)
    assert meldung in str(ende.value.code)
    assert mappe.read_bytes() == vorher


def test_bestand_unklare_bestellung_bricht_ab_ohne_zu_speichern(
    bestand: ModuleType, mappe: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    wb = load_workbook(mappe)
    wb["bestellt"].append([10, 1, "viele", "Terra 7/8", "Klett", "978-3-12-105208-0", 26.0])
    wb.save(mappe)
    vorher = mappe.read_bytes()
    with pytest.raises(SystemExit) as ende:
        _bestand(bestand, mappe)
    assert ende.value.code == 2
    ausgabe = capsys.readouterr().out
    assert "ABBRUCH" in ausgabe and "ungültige Stückzahl 'viele'" in ausgabe
    assert mappe.read_bytes() == vorher
