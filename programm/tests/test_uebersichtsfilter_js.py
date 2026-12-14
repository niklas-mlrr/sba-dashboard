"""Der Filter der Übersicht aus app/static/uebersichtsfilter.js - über node, wenn es da ist.

Geprüft werden die reinen Funktionen: welche Filter in der URL stehen, wie die
URL nach einem Umschalten aussieht und welche Zeile stehen bleibt. Die Regel
für die Zeilen ist dieselbe wie ``passt_zum_filter`` in app/buecherlisten.py.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parent.parent / "app" / "static" / "uebersichtsfilter.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node ist nicht installiert")

ALLE = ["fach", "jahrgang", "buchreihe", "iserv"]


def _js(ausdruck: str) -> object:
    programm = (f"const m = require({json.dumps(str(SKRIPT))});"
                f"const r = (({ausdruck}))(m);"
                "console.log(JSON.stringify(r));")
    ausgabe = subprocess.run([NODE, "-e", programm], capture_output=True, encoding="utf-8",
                             check=True, timeout=20)
    return json.loads(ausgabe.stdout)


@pytest.mark.parametrize(("suche", "erwartet"), [
    ("", []),
    ("?filter=iserv&filter=fach", ["fach"]),
    ("?filter=quatsch&filter=jahrgang&filter=jahrgang", ["jahrgang"]),
])
def test_der_filter_kommt_aus_der_url_bei_mehreren_der_erste_der_leiste(
    suche: str, erwartet: list[str],
) -> None:
    assert _js(f"(m) => m.filterAusSuche({json.dumps(suche)}, {json.dumps(ALLE)})") == erwartet


@pytest.mark.parametrize(("suche", "auswahl", "erwartet"), [
    ("", ["fach", "iserv"], "?filter=fach&filter=iserv"),
    ("?filter=fach", [], ""),
    ("?x=1&filter=fach", ["buchreihe"], "?x=1&filter=buchreihe"),
])
def test_die_url_traegt_die_auswahl_und_behaelt_den_rest(
    suche: str, auswahl: list[str], erwartet: str,
) -> None:
    assert _js(f"(m) => m.filterSuche({json.dumps(suche)}, {json.dumps(auswahl)})") == erwartet


@pytest.mark.parametrize(("arten", "auswahl", "erwartet"), [
    ([], [], True),
    (["fach"], [], True),
    ([], ["fach"], False),
    (["fach", "iserv"], ["jahrgang", "iserv"], True),
    (["buchreihe"], ["fach", "jahrgang"], False),
])
def test_eine_zeile_bleibt_wenn_sie_fuer_einen_gewaehlten_filter_zaehlt(
    arten: list[str], auswahl: list[str], erwartet: bool,
) -> None:
    assert _js(f"(m) => m.filterPasst({json.dumps(arten)}, {json.dumps(auswahl)})") is erwartet


@pytest.mark.parametrize(("auswahl", "art", "erwartet"), [
    ([], "iserv", ["iserv"]),
    (["iserv"], "fach", ["fach"]),
    (["fach"], "fach", ["fach"]),
    (["fach"], "", []),
    (["fach"], "quatsch", []),
])
def test_ein_klick_waehlt_genau_einen_reiter_und_alle_hebt_die_auswahl_auf(
    auswahl: list[str], art: str, erwartet: list[str],
) -> None:
    ausdruck = (f"(m) => m.filterUmschalten({json.dumps(auswahl)}, {json.dumps(art)}, "
                f"{json.dumps(ALLE)})")
    assert _js(ausdruck) == erwartet


MARKIERUNGEN = {"fach": "zeigt-planung", "jahrgang": "zeigt-planung",
                "buchreihe": "zeigt-buchreihe", "iserv": "iserv-vergleich"}


@pytest.mark.parametrize(("auswahl", "erwartet"), [
    ([], ["zeigt-planung", "zeigt-buchreihe", "iserv-vergleich"]),
    (["jahrgang"], ["zeigt-planung"]),
    (["buchreihe"], ["zeigt-buchreihe"]),
    (["iserv"], ["iserv-vergleich"]),
])
def test_markiert_wird_was_der_reiter_zeigt_bei_alle_alles(
    auswahl: list[str], erwartet: list[str],
) -> None:
    ausdruck = f"(m) => m.filterMarkiert({json.dumps(auswahl)}, {json.dumps(MARKIERUNGEN)})"
    assert _js(ausdruck) == erwartet
