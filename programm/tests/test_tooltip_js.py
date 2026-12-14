"""``platziereTooltip()`` aus app/static/tooltip.js - über node, wenn es da ist.

Die Funktion entscheidet, wo der IServ-Popover steht: unter dem Element,
waagrecht mittig, nie über den Fensterrand, und oben nur, wenn er unten nicht
hinpasst. Auf den Schulrechnern gibt es kein node; dort wird übersprungen.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parent.parent / "app" / "static" / "tooltip.js"
BASIS = SKRIPT.parent.parent / "templates" / "base.html"
NODE = shutil.which("node")


def _platziere(ziel: dict, breite: int, hoehe: int, fenster: tuple[int, int] = (1000, 800)) -> dict:
    programm = (
        f"const t = require({json.dumps(str(SKRIPT))});"
        f"const r = t.platziereTooltip({json.dumps(ziel)}, {breite}, {hoehe},"
        f" {fenster[0]}, {fenster[1]});"
        "console.log(JSON.stringify({ ...r, ABSTAND: t.ABSTAND, RAND: t.RAND,"
        " PFEIL: t.PFEIL, ECKE: t.ECKE }));"
    )
    ausgabe = subprocess.run([NODE, "-e", programm], capture_output=True, encoding="utf-8",
                             check=True, timeout=20)
    return json.loads(ausgabe.stdout)


def _ziel(links: float, oben: float, breite: float = 40, hoehe: float = 20) -> dict:
    return {"left": links, "top": oben, "right": links + breite, "bottom": oben + hoehe}


def test_jede_seite_laedt_das_skript():
    assert '<script src="/static/tooltip.js"></script>' in BASIS.read_text(encoding="utf-8")


@pytest.mark.skipif(NODE is None, reason="node ist nicht installiert")
class TestPlatzierung:
    def test_unter_dem_element_und_mittig(self):
        r = _platziere(_ziel(480, 100), 120, 40)
        assert r["seite"] == "bottom"
        assert r["oben"] == 120 + r["ABSTAND"]
        assert r["links"] == 500 - 60 and r["pfeil"] == 60

    def test_am_linken_rand_bleibt_er_im_fenster_und_der_pfeil_auf_dem_element(self):
        r = _platziere(_ziel(0, 100, breite=20), 200, 40)
        assert r["links"] == r["RAND"]
        assert r["pfeil"] == r["PFEIL"] + r["ECKE"]  # Mitte 10 läge in der Rundung

    def test_am_rechten_rand_bleibt_er_im_fenster(self):
        r = _platziere(_ziel(940, 100), 200, 40)
        assert r["links"] + 200 == 1000 - r["RAND"]
        assert r["pfeil"] == 960 - r["links"]

    def test_unten_kein_platz_dann_oben(self):
        r = _platziere(_ziel(480, 760), 120, 60)
        assert r["seite"] == "top" and r["oben"] == 760 - r["ABSTAND"] - 60

    def test_weder_unten_noch_oben_platz_dann_bleibt_er_unten(self):
        r = _platziere(_ziel(480, 30, hoehe=740), 120, 60)
        assert r["seite"] == "bottom"
