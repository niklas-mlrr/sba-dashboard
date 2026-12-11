"""``docs/api.md`` nennt genau die Routen, die die Anwendung hat.

Eine Tabelle, die niemand prüft, veraltet still; dieser Test macht aus jeder
neuen, umbenannten oder gelöschten Route ohne passende Zeile eine rote Suite.
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi.routing import APIRoute

from app.api import ROUTER

API_DOKU = Path(__file__).resolve().parents[1] / "docs" / "api.md"

# Erste Spalte einer Tabellenzeile: | `GET /pfad` | ...
_ZEILE = re.compile(r"^\|\s*`(GET|POST|PUT|PATCH|DELETE) (/[^`]*)`\s*\|", re.MULTILINE)


def _ohne_konverter(pfad: str) -> str:
    """``{name:path}`` heißt in der Doku ``{name}``."""
    return re.sub(r"\{(\w+):\w+\}", r"{\1}", pfad)


def _routen_im_code() -> set[tuple[str, str]]:
    return {
        (methode, _ohne_konverter(route.path))
        for router in ROUTER
        for route in router.routes
        if isinstance(route, APIRoute)
        for methode in route.methods
        if methode != "HEAD"
    }


def _routen_in_der_doku() -> list[tuple[str, str]]:
    return _ZEILE.findall(API_DOKU.read_text(encoding="utf-8"))


def test_doku_nennt_jede_route_genau_einmal():
    doku = _routen_in_der_doku()
    doppelt = sorted({r for r in doku if doku.count(r) > 1})
    assert not doppelt, f"doppelt in docs/api.md: {doppelt}"


def test_doku_und_code_haben_dieselben_routen():
    code = _routen_im_code()
    doku = set(_routen_in_der_doku())
    assert not code - doku, f"fehlt in docs/api.md: {sorted(code - doku)}"
    assert not doku - code, f"in docs/api.md, aber nicht im Code: {sorted(doku - code)}"


def test_genannte_modelle_gibt_es():
    import app.modelle as modelle

    text = API_DOKU.read_text(encoding="utf-8")
    genannt = set(re.findall(r"\|\s*`([A-Z]\w+Anfrage)`\s*\|", text))
    assert genannt, "keine Körper-Modelle in docs/api.md gefunden"
    fehlend = sorted(name for name in genannt if not hasattr(modelle, name))
    assert not fehlend, f"in docs/api.md genannt, nicht in app/modelle.py: {fehlend}"
