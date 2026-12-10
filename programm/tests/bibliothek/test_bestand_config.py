"""bestand/core/config.py: config.json lesen, Argumente vorziehen, Fehler als ConfigError."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from bestand.core.config import BestandConfig, ConfigError

GUELTIG: dict[str, Any] = {"excel_file": "Bestand.xlsx", "sheet_name": "Bestand",
                           "safety_stock": 3, "match_overrides": {"Deutsch 5": "9783060000000"}}


def _config(tmp_path: Path, inhalt: dict[str, Any] | str) -> Path:
    pfad = tmp_path / "config.json"
    pfad.write_text(inhalt if isinstance(inhalt, str) else json.dumps(inhalt), encoding="utf-8")
    return pfad


def test_liest_alle_werte_und_loest_die_mappe_neben_der_config_auf(tmp_path: Path) -> None:
    config = BestandConfig.load(_config(tmp_path, GUELTIG))
    assert config.excel_path == tmp_path / "Bestand.xlsx"
    assert config.sheet_name == "Bestand"
    assert config.safety_stock == 3
    assert config.match_overrides == {"Deutsch 5": "9783060000000"}


def test_argumente_haben_vorrang(tmp_path: Path) -> None:
    absolut = tmp_path / "anderswo" / "Mappe.xlsx"
    config = BestandConfig.load(_config(tmp_path, GUELTIG), excel=absolut, sheet="Blatt",
                                safety_stock=0)
    assert config.excel_path == absolut
    assert config.sheet_name == "Blatt"
    assert config.safety_stock == 0


def test_ohne_sicherheitsbestand_gilt_fuenf(tmp_path: Path) -> None:
    ohne = {k: v for k, v in GUELTIG.items() if k not in {"safety_stock", "match_overrides"}}
    config = BestandConfig.load(_config(tmp_path, ohne))
    assert config.safety_stock == 5
    assert config.match_overrides == {}


def test_fehlende_datei(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="config.json nicht gefunden"):
        BestandConfig.load(tmp_path / "config.json")


def test_kaputtes_json(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="kein gueltiges JSON"):
        BestandConfig.load(_config(tmp_path, "{excel_file:"))


@pytest.mark.parametrize(("aenderung", "meldung"), [
    ({"excel_file": ""}, "'excel_file' fehlt"),
    ({"sheet_name": None}, "'sheet_name' fehlt"),
    ({"safety_stock": -1}, "Sicherheitsbestand"),
    ({"safety_stock": True}, "Sicherheitsbestand"),
    ({"safety_stock": "5"}, "Sicherheitsbestand"),
    ({"match_overrides": ["9783060000000"]}, "match_overrides"),
    ({"match_overrides": {"Deutsch 5": 9783060000000}}, "match_overrides"),
])
def test_unbrauchbare_werte(tmp_path: Path, aenderung: dict[str, Any], meldung: str) -> None:
    with pytest.raises(ConfigError, match=meldung):
        BestandConfig.load(_config(tmp_path, {**GUELTIG, **aenderung}))


def test_configerror_ist_kein_systemexit() -> None:
    """Das Dashboard fängt ihn; ein Webserver darf sich davon nicht beenden lassen."""
    assert issubclass(ConfigError, ValueError)
    assert not issubclass(ConfigError, SystemExit)
