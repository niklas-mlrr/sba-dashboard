"""Die Haken der Farblegende aus app/static/farblegende.js - über node, wenn es da ist.

Geprüft werden die reinen Funktionen: welcher Stand nach dem Laden gilt und
was gespeichert wird. Nach einem neuen Programmstart (anderes Kennzeichen)
gilt wieder die Vorauswahl des Servers; davor der zuletzt gesetzte Stand.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parent.parent / "app" / "static" / "farblegende.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node ist nicht installiert")


def _js(ausdruck: str) -> object:
    programm = (f"const m = require({json.dumps(str(SKRIPT))});"
                f"const r = (({ausdruck}))(m);"
                "console.log(JSON.stringify(r));")
    ausgabe = subprocess.run([NODE, "-e", programm], capture_output=True, encoding="utf-8",
                             check=True, timeout=20)
    return json.loads(ausgabe.stdout)


@pytest.mark.parametrize(("gespeichert", "vorauswahl", "erwartet"), [
    (None, True, True),
    (None, False, False),
    ("17|aus", True, False),
    ("17|an", False, True),
    # Ein anderer Programmstart: die Vorauswahl gilt wieder.
    ("16|aus", True, True),
    ("16|an", False, False),
    # Unlesbares zählt nicht.
    ("17", True, True),
    ("17|vielleicht", False, False),
])
def test_nach_dem_laden_gilt_der_gesetzte_stand_bis_zum_naechsten_start(
    gespeichert: str | None, vorauswahl: bool, erwartet: bool,
) -> None:
    assert _js(f"(m) => m.hakenStand({json.dumps(gespeichert)}, '17', "
               f"{json.dumps(vorauswahl)})") is erwartet


def test_gespeichert_wird_je_gruppe_und_haken_mit_dem_kennzeichen_des_starts() -> None:
    assert _js("(m) => [m.hakenSchluessel('jahrgang', 'iserv-vergleich'),"
               " m.hakenWert('17', true), m.hakenWert('17', false)]") == [
        "farbschalter:jahrgang:iserv-vergleich", "17|an", "17|aus"]
    # Was gespeichert wird, liest sich wieder so.
    assert _js("(m) => [m.hakenStand(m.hakenWert('17', false), '17', true),"
               " m.hakenStand(m.hakenWert('17', true), '17', false)]") == [False, True]
