"""Fixtures: synthetisches Workbook aus bestand.core.testing, App ohne Netz."""
from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path

import pytest
from ausleihe.exceptions import ForbiddenError, NotFoundError
from fastapi.testclient import TestClient

_WURZEL = Path(__file__).resolve().parent.parent
if str(_WURZEL) not in sys.path:
    sys.path.insert(0, str(_WURZEL))

from app.main import create_app  # noqa: E402
from app.settings import Einstellungen  # noqa: E402
from bestand.core import (  # noqa: E402
    UpdateResult,
    apply_snapshot,
    fetch_snapshot,
    load_bestellt_counts,
    parse_grid,
    write_stand,
)
from bestand.core.config import BestandConfig  # noqa: E402
from bestand.core.testing import SHEET_NAME, FakeClient, build_workbook  # noqa: E402


@pytest.fixture(autouse=True)
def _isolierte_plattformordner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Für die GESAMTE Suite, nicht nur für Tests, die selbst daran denken: zeigt
    ``SBA_CONFIG_DIR`` und ``SBA_CACHE_DIR`` auf je ein eigenes ``tmp_path``-
    Unterverzeichnis dieses Tests.

    Ohne diese Fixture entscheidet allein das Gedächtnis der Testautorin, ob ein
    schreibender Test ``SBA_CACHE_DIR``/``SBA_CONFIG_DIR`` selbst setzt - vergisst
    sie es, schreibt der Code klammheimlich ins echte Benutzerprofil
    (``~/.cache/sba-dashboard`` bzw. ``~/.config/sba-dashboard``), und nichts im
    Testlauf bemerkt das. ``tmp_path`` ist pro Testfunktion eindeutig, also
    bekommt auch jeder Test seinen eigenen, von jedem anderen Test unabhängigen
    Ordner - kein gemeinsam genutztes Verzeichnis, über das ein Test die
    Cache-Datei eines anderen sehen könnte.

    Ein Test, der einen BESTIMMTEN Wert dieser Variablen braucht (weil er ihn
    hinterher selbst prüft, z. B. ``test_sba_cache_dir_hat_vorrang_vor_jeder_
    plattformlogik``) oder ihn bewusst entfernen will, um die Plattform-Rückfälle
    zu prüfen (``monkeypatch.delenv(..., raising=False)``), tut das weiterhin
    selbst - sein eigener ``monkeypatch``-Aufruf läuft im Testkörper und damit
    NACH dieser Fixture, überschreibt oder entfernt den hier gesetzten Wert also
    zuverlässig.
    """
    monkeypatch.setenv("SBA_CONFIG_DIR", str(tmp_path / "sba-config-dir"))
    monkeypatch.setenv("SBA_CACHE_DIR", str(tmp_path / "sba-cache-dir"))


@pytest.fixture(autouse=True)
def _frischer_kennungsspeicher() -> Iterator[None]:
    """Jeder Test liest die Kennungsdatei seines Hauptordners selbst (``app/ablage.py``)."""
    from app.ablage import vergiss_kennungen

    vergiss_kennungen()
    yield
    vergiss_kennungen()


@pytest.fixture(autouse=True)
def _festes_kalenderschuljahr(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ohne Anmeldung gilt das Schuljahr nach dem Kalender (``app/ablage.py``) -
    in den Tests fest 2026/2027, wie beim FakeClient. Sonst stünde die
    Bestandsmappe der Tests ab dem 1. August 2027 im falschen Jahresordner."""
    from app import ablage

    monkeypatch.setattr(ablage, "kalender_schuljahr", lambda _heute: "2026/2027")


@pytest.fixture()
def leeres_workbook(tmp_path: Path) -> Path:
    """Das Raster ohne Zahlen - so sieht die Mappe vor dem ersten Abruf aus."""
    return build_workbook(tmp_path / "Bestand- und Nachbestellungsliste 2026.xlsx")


@pytest.fixture()
def workbook_path(leeres_workbook: Path) -> Path:
    """Dieselbe Mappe, gefüllt über den Kern - kein Netz, keine echten Daten.

    Der Umweg über ``apply_snapshot`` statt handgesetzter Zellen ist Absicht:
    so testet das Dashboard gegen genau die Zahlen, die das Skript schreiben
    würde, inklusive Mehrjahresbändern und leer gelassener Bestellt-Zellen.
    """
    from openpyxl import load_workbook

    wb = load_workbook(str(leeres_workbook))
    ws = wb[SHEET_NAME]
    grid = parse_grid(ws)
    snapshot = fetch_snapshot(FakeClient(), "2026/2027",
                              fetched_at=datetime(2026, 9, 4, 12, 0, 0))
    counts, fehler = load_bestellt_counts(wb["bestellt"])
    config = BestandConfig(excel_path=leeres_workbook, sheet_name=SHEET_NAME)
    result = apply_snapshot(ws, grid, snapshot, config, bestellt_counts=counts,
                            result=UpdateResult(diagnostics=list(fehler)))
    assert result.ok, result.diagnostics
    write_stand(ws, grid, snapshot.fetched_at, result)
    wb.save(str(leeres_workbook))
    return leeres_workbook


@pytest.fixture()
def einstellungen(workbook_path: Path) -> Einstellungen:
    """Zwei Kandidaten - der erste existiert nicht, wie im Schulnetz üblich."""
    return Einstellungen(
        iserv_domain="beispiel-schule.de",
        excel_pfad_kandidaten=(
            workbook_path.parent / "gibt-es-nicht.xlsx",
            workbook_path,
        ),
        blatt_raster=SHEET_NAME,
    )


# Ohne base_url schickt der TestClient ``Host: testserver``. Seit der
# Host-Prüfung (app/sicherheit.py, gegen DNS-Rebinding) beantwortet die
# Anwendung das mit 400, und zwar jede einzelne Route - der Testlauf wäre
# vollständig rot, ohne dass an der Anwendung etwas kaputt wäre. Die
# Testadresse ist deshalb dieselbe, unter der das Dashboard produktiv läuft
# (``app.start.HOST``); der Port fehlt bewusst, weil ihn weder Starlette noch
# die Prüfung ansieht.
TEST_BASIS_URL = "http://127.0.0.1"


# Die Zugangsdaten der Suite. Sie stehen hier und nicht in jedem Modul einzeln,
# weil mehrere Module prüfen, dass das Passwort NIRGENDS auftaucht - und dafür
# müssen sie genau dieselbe Zeichenkette suchen, die auch eingegeben wurde.
TEST_BENUTZER = "b.lehrer"
TEST_PASSWORT = "geheim-Kennwort-2026!"


def melde_an(client: TestClient, factory=FakeClient) -> dict:
    """Meldet die Testanwendung an - die Vorbedingung jedes Abrufs.

    Seit 2026-09-10 bringt ``POST /api/refresh`` keine Zugangsdaten mehr mit;
    angemeldet wird einmal über ``POST /api/anmeldung`` (im Betrieb aus dem
    Programmfenster, siehe ``app/sitzung.py``). Jeder Test, der einen Abruf
    startet, braucht deshalb diesen Schritt davor.
    """
    client.app.state.client_factory = factory
    antwort = client.post(
        "/api/anmeldung", json={"benutzer": TEST_BENUTZER, "passwort": TEST_PASSWORT},
    )
    assert antwort.status_code == 200, antwort.text
    return antwort.json()


@pytest.fixture()
def client(einstellungen: Einstellungen) -> TestClient:
    """Eine isolierte App mit dieser Mappe und ohne echten IServ-Client."""
    application = create_app(einstellungen=einstellungen)
    with TestClient(application, base_url=TEST_BASIS_URL) as testclient:
        yield testclient


# ── Fakes für IServ ──────────────────────────────────────────────────────────
# Die Test-Clients werfen dieselben Ausnahmen wie ausleihe.AusleiheClient:
# app/schuljahr.py fängt seit 2026-12-10 nur noch diese und nicht mehr jeden
# Fehler - ein KeyError oder ein fehlendes Attribut im Fake wäre sonst ein
# Programmfehler und kein "IServ kennt das Schuljahr nicht".


class OhneVerwalterrechte:
    """``client.admin`` eines Helfer-Kontos: jeder Verwalter-Endpunkt ist 403."""

    def get_schoolyears(self) -> list[dict]:
        raise ForbiddenError("Zugriff verweigert (403). Verwalter-Rolle benötigt.")

    def get_school_address(self) -> dict:
        raise ForbiddenError("Zugriff verweigert (403). Verwalter-Rolle benötigt.")


def nicht_gefunden(schuljahr: str) -> NotFoundError:
    """Was ``client.schoolyears.get_by_id`` für ein unbekanntes Schuljahr wirft."""
    return NotFoundError(f"Nicht gefunden: /schoolyears/{schuljahr}")


# ── node in der CI ───────────────────────────────────────────────────────────
# tests/test_buchplanung_js.py, test_mittelspalte_js.py und test_sortieren_js.py
# prüfen Funktionen aus app/static/ über node und werden ohne node übersprungen -
# auf einem Rechner ohne node richtig, in der CI aber ein stiller Verlust: fehlt
# node dort einmal, wird der Lauf trotzdem grün. Die CI setzt deshalb
# SBA_NODE_PFLICHT=1, und dann bricht der Lauf ohne node gleich zu Beginn ab.


def pytest_sessionstart(session: pytest.Session) -> None:
    if os.environ.get("SBA_NODE_PFLICHT") and shutil.which("node") is None:
        raise pytest.UsageError(
            "SBA_NODE_PFLICHT ist gesetzt, aber node ist nicht auf dem PATH - "
            "die JS-Tests würden still übersprungen."
        )


# ── Tests mit echtem Tk-Fenster ──────────────────────────────────────────────
# Ohne Bildschirm übersprungen (Linux ohne DISPLAY; lokal unter xvfb-run
# laufen sie). Mit Bildschirm, also auf dem Windows-Runner, laufen alle in
# EINEM pytest-xdist-Worker nacheinander (``xdist_group`` mit
# ``--dist loadgroup`` in addopts): mehrere Worker, die zugleich Tk starten,
# scheiterten dort am 2026-12-10 beim Lesen der Tcl-Bibliothek ("couldn't
# read file .../tk8.6/listbox.tcl") - seriell lief dieselbe Suite immer.
# Gegen das gelegentliche 'invalid command name "tcl_findLibrary"' auf Windows
# steht ``--capture=sys`` in addopts (Begründung in pyproject.toml).
_KEIN_BILDSCHIRM = pytest.mark.skipif(
    not os.environ.get("DISPLAY") and sys.platform not in ("win32", "darwin"),
    reason="Kein Bildschirm vorhanden - das Fenster lässt sich hier nicht bauen.",
)


def baut_fenster(test: Callable[..., None]) -> Callable[..., None]:
    """Markiert einen Test, der ein echtes Tk-Fenster baut (siehe oben)."""
    return _KEIN_BILDSCHIRM(pytest.mark.xdist_group("tk")(test))


# ── Beide Ablagen ────────────────────────────────────────────────────────────
# Ein Test mit der Marke ``beide_ablagen`` läuft zweimal: über Dateipfade wie
# bisher und über WebDAV gegen einen wsgidav auf 127.0.0.1, der ``tmp_path``
# ausliefert. Die Mappe liegt in beiden Fällen in derselben Datei, also prüfen
# die Tests auf der Platte, was über WebDAV angekommen ist.


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    definition = metafunc.definition
    if definition.get_closest_marker("nur_pfad"):
        return
    if definition.get_closest_marker("beide_ablagen"):
        metafunc.parametrize("ablage", ["pfad", "webdav"], indirect=True)


@pytest.fixture(autouse=True)
def ablage(request: pytest.FixtureRequest, tmp_path: Path,
           monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """``pfad`` (Vorgabe) oder ``webdav`` - siehe ``pytest_generate_tests``."""
    art = getattr(request, "param", "pfad")
    if art != "webdav":
        yield art
        return
    from app import ablage as ablage_modul
    from app.webdav import Verbindung
    from tests.webdav_server import webdav_server

    with webdav_server(tmp_path, TEST_BENUTZER, TEST_PASSWORT,
                       fortlaufende_zeit=True) as basis:
        verbindung = Verbindung(basis, TEST_BENUTZER, TEST_PASSWORT)

        def datei_fuer(pfad: Path) -> ablage_modul.Datei:
            try:
                relativ = pfad.resolve().relative_to(tmp_path.resolve())
            except ValueError:
                return ablage_modul.PfadDatei(pfad)
            return ablage_modul.WebdavDatei(verbindung, relativ.as_posix(),
                                            warte_fehlend=0.3, takt=0.05,
                                            warte_dashboard=2.0)

        monkeypatch.setattr(ablage_modul, "_datei_fuer", datei_fuer)
        yield art

