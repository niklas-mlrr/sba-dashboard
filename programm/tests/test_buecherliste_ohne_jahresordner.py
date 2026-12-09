"""Die Bücherlisten im Hauptordner, bevor es den Jahresordner gibt.

Entscheidung Niklas, 2026-12-09: Die Bücherlisten lassen sich öffnen, auch
wenn es für das Schuljahr weder Planungsdatei noch Jahresordner gibt. Beides
entsteht erst, wenn die Datei angelegt wird. Auf der Platte und im IServ
gleich (Marke ``beide_ablagen``).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import KENNUNGSDATEI, Einstellungen
from conftest import TEST_BASIS_URL
from tests.test_anlegen_http import _anlegen, _anlegen_wie_vorgeschlagen
from tests.test_planung_http import FakeClient, _anmelden

pytestmark = pytest.mark.beide_ablagen

JAHR = "2026-2027"


@pytest.fixture()
def hauptordner(tmp_path: Path) -> Path:
    ordner = tmp_path / "Buchausleihe"
    ordner.mkdir()
    (ordner / KENNUNGSDATEI).write_text("{}", encoding="utf-8")
    return ordner


@pytest.fixture()
def seiten(einstellungen: Einstellungen, hauptordner: Path) -> Iterator[TestClient]:
    eigene = replace(einstellungen, excel_ordner=hauptordner)
    application = create_app(einstellungen=eigene, client_factory=FakeClient)
    with TestClient(application, base_url=TEST_BASIS_URL) as testclient:
        _anmelden(testclient)
        yield testclient


@pytest.mark.parametrize(("pfad", "erwartet"), [
    ("/buecherliste/fach", "Deutsch"), ("/buecherliste/fach/Deutsch", "Deutschbuch 5"),
    ("/buecherliste/verlag", "Cornelsen"), ("/buecherliste/jahrgang/5", "Deutschbuch 5"),
])
def test_die_buecherliste_oeffnet_ohne_jahresordner(seiten: TestClient, hauptordner: Path,
                                                    pfad: str, erwartet: str) -> None:
    antwort = seiten.get(pfad)
    assert antwort.status_code == 200, antwort.text
    assert "nicht lesbar" not in antwort.text
    assert erwartet in antwort.text
    assert not (hauptordner / JAHR).exists()


def test_ohne_jahresordner_steht_der_knopf_zum_anlegen(seiten: TestClient) -> None:
    text = seiten.get("/buecherliste/fach").text
    assert 'data-menue="anlegen-menue"' in text and 'id="anlegen-menue"' in text
    assert 'class="hinweis"' not in text


def test_lesen_ohne_jahresordner_meldet_keinen_stand(seiten: TestClient,
                                                      hauptordner: Path) -> None:
    antwort = seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"})
    assert antwort.status_code == 200, antwort.text
    assert antwort.json()["planung"] is None
    assert not (hauptordner / JAHR).exists()


def test_anlegen_legt_jahresordner_und_datei_an(seiten: TestClient, hauptordner: Path) -> None:
    antwort = seiten.post("/api/buchplanung/abgleich", json={})
    assert antwort.status_code == 200, antwort.text
    assert (hauptordner / JAHR / "Bücherlisten und Planung 2026-2027.xlsx").is_file()
    # Danach liest die Seite die neue Datei.
    assert seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"}
                      ).json()["planung"] is not None


def test_aus_iserv_anlegen_legt_jahresordner_und_datei_an(seiten: TestClient,
                                                          hauptordner: Path) -> None:
    antwort = _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    assert antwort["planung"]["schuljahr"] == "2026/2027"
    assert (hauptordner / JAHR / "Bücherlisten und Planung 2026-2027.xlsx").is_file()
    assert 'data-menue="anlegen-menue"' not in seiten.get("/buecherliste/fach").text


def test_als_kopie_anlegen_legt_den_neuen_jahresordner_an(seiten: TestClient,
                                                          hauptordner: Path) -> None:
    """Vorjahr da, neuer Jahresordner fehlt: das Menü bietet die Kopie an."""
    _anlegen_wie_vorgeschlagen(seiten, "2025/2026", "iserv")
    assert (hauptordner / "2025-2026").is_dir() and not (hauptordner / JAHR).exists()
    assert 'value="kopie" checked' in seiten.get("/buecherliste/fach").text
    _anlegen(seiten, "2026/2027", "kopie")
    assert (hauptordner / JAHR / "Bücherlisten und Planung 2026-2027.xlsx").is_file()
