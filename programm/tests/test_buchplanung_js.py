"""``leihbarSchritt()`` aus app/static/buchplanung.js - über node, wenn es da ist.

Die Funktion entscheidet, was ein Klick auf „Leihbar“ in einer Zeile des
Buchmenüs bewirkt: die Zeile teilen, einen Wechsel zurücknehmen oder nur
umschalten. Sie ist rein (Zeilen hinein, Anweisung heraus); wie
tests/test_mittelspalte_js.py wird sie ohne node übersprungen.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SKRIPT = Path(__file__).resolve().parent.parent / "app" / "static" / "buchplanung.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node ist nicht installiert")

SCHULJAHR = "2026/2027"


def _schritt(zeilen: list[dict], nummer: int) -> dict:
    programm = (
        f"const {{ leihbarSchritt }} = require({json.dumps(str(SKRIPT))});"
        f"console.log(JSON.stringify(leihbarSchritt({json.dumps(zeilen)}, {nummer},"
        f" {json.dumps(SCHULJAHR)})));"
    )
    ausgabe = subprocess.run([NODE, "-e", programm], capture_output=True, encoding="utf-8",
                             check=True, timeout=20)
    return json.loads(ausgabe.stdout)


def _zeile(jahrgang=7, ab="", nach="", leihbar=True, alt=None) -> dict:
    return {"jahrgang": jahrgang, "eingefuehrt_ab": ab, "ausgemustert_nach": nach,
            "leihbar": leihbar, "alt": (not ab or ab < SCHULJAHR) if alt is None else alt}


def test_eine_schon_gefuehrte_zeile_wird_geteilt():
    assert _schritt([_zeile()], 0) == {"art": "teilen"}
    assert _schritt([_zeile(ab="2024/2025")], 0) == {"art": "teilen"}


def test_eine_kuenftige_oder_neue_zeile_wird_nur_umgeschaltet():
    assert _schritt([_zeile(ab="2028/2029")], 0) == {"art": "umschalten"}
    # Ab diesem Schuljahr, aber ohne Vorgängerin: auch nur umschalten.
    assert _schritt([_zeile(ab="2026/2027")], 0) == {"art": "umschalten"}


def test_die_untere_zeile_nimmt_den_wechsel_zurueck():
    zeilen = [_zeile(nach="2025/2026", leihbar=True),
              _zeile(ab="2026/2027", leihbar=False)]
    assert _schritt(zeilen, 1) == {"art": "zurueck", "vorgaenger": 0}
    # „2026/27“ ist dasselbe Schuljahr.
    zeilen[1]["eingefuehrt_ab"] = "2026/27"
    assert _schritt(zeilen, 1) == {"art": "zurueck", "vorgaenger": 0}


def test_zurueck_nur_zur_passenden_vorgaengerin():
    # Anderer Jahrgang, anderes Ende oder schon dasselbe Häkchen: keine Vorgängerin.
    for vorher in (_zeile(jahrgang=8, nach="2025/2026"), _zeile(nach="2024/2025"),
                   _zeile(nach="2025/2026", leihbar=False)):
        assert _schritt([vorher, _zeile(ab="2026/2027", leihbar=False)], 1) \
            == {"art": "umschalten"}


def test_eine_kuenftige_zeile_nimmt_den_wechsel_ebenfalls_zurueck():
    """Auch ab einem späteren Schuljahr: die Vorgängerin endet im Jahr davor."""
    zeilen = [_zeile(nach="2027/2028", leihbar=True),
              _zeile(ab="2028/2029", leihbar=False)]
    assert _schritt(zeilen, 1) == {"art": "zurueck", "vorgaenger": 0}
    # Mit einer Lücke dazwischen ist es keine Vorgängerin: nur umschalten.
    zeilen[0]["ausgemustert_nach"] = "2026/2027"
    assert _schritt(zeilen, 1) == {"art": "umschalten"}


# ── dreiwege(): vorher, aktuell und Eingabe zusammenführen ──────────────────


def _js(ausdruck: str, **werte) -> object:
    belegung = "".join(f"const {name} = {json.dumps(wert)};" for name, wert in werte.items())
    programm = (
        f"const {{ dreiwege, mitWahl, beschreibe, zeitstrahl, mitZeitstrahl, zeitstrahlBild }} = "
        f"require({json.dumps(str(SKRIPT))});"
        f"{belegung} console.log(JSON.stringify({ausdruck}));"
    )
    ausgabe = subprocess.run([NODE, "-e", programm], capture_output=True, encoding="utf-8",
                             check=True, timeout=20)
    return json.loads(ausgabe.stdout)


def _eintrag(titel="Deutschbuch", preis=22.5, zeilen=None) -> dict:
    return {
        "buchreihe": {"titel": titel, "verlag": "Cornelsen", "neupreis": preis,
                      "leihgebuehr": 5.0, "bemerkung": ""},
        "zeilen": zeilen if zeilen is not None else {
            "5|": {"jahrgang": 5, "eingefuehrt_ab": "", "ausgemustert_nach": "",
                   "leihbar": True, "bemerkung_einfuehrung": "",
                   "bemerkung_ausmusterung": ""}},
        "ruecklage": None,
    }


def _dreiwege(vorher, aktuell, eingabe) -> dict:
    return _js("dreiwege(v, a, e)", v=vorher, a=aktuell, e=eingabe)


def test_was_nur_eine_seite_geaendert_hat_wird_ohne_frage_uebernommen():
    vorher = _eintrag()
    aktuell = _eintrag(preis=24.0)        # dort geändert
    eingabe = _eintrag(titel="Deutsch!")  # hier geändert
    ergebnis = _dreiwege(vorher, aktuell, eingabe)
    assert ergebnis["konflikte"] == []
    assert ergebnis["ergebnis"]["buchreihe"]["titel"] == "Deutsch!"
    assert ergebnis["ergebnis"]["buchreihe"]["neupreis"] == 24.0


def test_beide_verschieden_geaendert_ist_ein_konflikt_vorgewaehlt_die_eingabe():
    ergebnis = _dreiwege(_eintrag(), _eintrag(titel="A"), _eintrag(titel="B"))
    assert ergebnis["konflikte"] == [
        {"pfad": ["buchreihe", "titel"], "neu": "A", "deins": "B"}]
    assert ergebnis["ergebnis"]["buchreihe"]["titel"] == "B"
    gewaehlt = _js("mitWahl(r.ergebnis, r.konflikte, ['neu'])", r=ergebnis)
    assert gewaehlt["buchreihe"]["titel"] == "A"
    assert _js("beschreibe(k)", k=ergebnis["konflikte"][0]) == {
        "feld": "Titel", "neu": "A", "deins": "B"}


def test_beide_gleich_geaendert_ist_kein_konflikt():
    ergebnis = _dreiwege(_eintrag(), _eintrag(titel="A"), _eintrag(titel="A"))
    assert ergebnis["konflikte"] == []


def test_zeilen_werden_feldweise_zusammengefuehrt():
    def zeile(nach="", bemerkung=""):
        return {"5|": {"jahrgang": 5, "eingefuehrt_ab": "", "ausgemustert_nach": nach,
                       "leihbar": True, "bemerkung_einfuehrung": "",
                       "bemerkung_ausmusterung": bemerkung}}
    ergebnis = _dreiwege(_eintrag(zeilen=zeile()),
                         _eintrag(zeilen=zeile(nach="2027/2028")),
                         _eintrag(zeilen=zeile(bemerkung="neu")))
    assert ergebnis["konflikte"] == []
    assert ergebnis["ergebnis"]["zeilen"]["5|"]["ausgemustert_nach"] == "2027/2028"
    assert ergebnis["ergebnis"]["zeilen"]["5|"]["bemerkung_ausmusterung"] == "neu"
    # Beide ändern die Ausmusterung verschieden: ein Konflikt in genau diesem Feld.
    ergebnis = _dreiwege(_eintrag(zeilen=zeile()), _eintrag(zeilen=zeile(nach="2027/2028")),
                         _eintrag(zeilen=zeile(nach="2028/2029")))
    [konflikt] = ergebnis["konflikte"]
    assert konflikt["pfad"] == ["zeilen", "5|", "ausgemustert_nach"]
    assert _js("beschreibe(k)", k=konflikt) == {
        "feld": "Jg. 5: Ausmusterung", "neu": "2027/2028", "deins": "2028/2029"}


def test_eine_dort_entfernte_hier_geaenderte_zeile_steht_als_ganzes_zur_wahl():
    vorher = _eintrag(zeilen={
        "7|2027/2028": {"jahrgang": 7, "eingefuehrt_ab": "2027/2028", "ausgemustert_nach": "",
                        "leihbar": True, "bemerkung_einfuehrung": "",
                        "bemerkung_ausmusterung": ""}})
    eingabe = json.loads(json.dumps(vorher))
    eingabe["zeilen"]["7|2027/2028"]["bemerkung_einfuehrung"] = "wichtig"
    # Eine hier neu angelegte Zeile kommt ohne Frage dazu.
    eingabe["zeilen"]["neu:1"] = {"jahrgang": 8, "eingefuehrt_ab": "2028/2029",
                                  "ausgemustert_nach": "", "leihbar": False,
                                  "bemerkung_einfuehrung": "", "bemerkung_ausmusterung": ""}
    ergebnis = _dreiwege(vorher, _eintrag(zeilen={}), eingabe)
    [konflikt] = ergebnis["konflikte"]
    assert konflikt["pfad"] == ["zeilen", "7|2027/2028"]
    assert "neu:1" in ergebnis["ergebnis"]["zeilen"]
    assert _js("beschreibe(k)", k=konflikt) == {
        "feld": "Jg. 7 (ab 2027/2028)", "neu": "nicht vorhanden",
        "deins": "Jg. 7, ab 2027/2028, wichtig, leihbar"}
    # „Neuer Stand“ gewählt: die Zeile bleibt weg.
    gewaehlt = _js("mitWahl(r.ergebnis, r.konflikte, ['neu'])", r=ergebnis)
    assert set(gewaehlt["zeilen"]) == {"neu:1"}


def test_die_bestaetigung_wird_genauso_verglichen():
    vorher = {"fach": {"kuerzel": "", "datum": None}}
    ergebnis = _dreiwege(vorher, {"fach": {"kuerzel": "ABC", "datum": "2026-10-01"}},
                         {"fach": {"kuerzel": "XY", "datum": "2026-10-30"}})
    assert [_js("beschreibe(k)", k=k) for k in ergebnis["konflikte"]] == [
        {"feld": "Kürzel", "neu": "ABC", "deins": "XY"},
        {"feld": "Datum", "neu": "01.10.2026", "deins": "30.10.2026"}]


# ── zeitstrahl(): Einführung und Ausmusterung je Jahrgang ────────────────────
#
# Regel (Niklas, 2026-12-04), je Jahrgang: neuer Stand wie ``vorher`` - die
# Eingabe gilt; Eingabe wie ``vorher`` - der neue Stand gilt; beide gleich -
# passt. Sonst steht der Abschnitt vom ersten bis zum letzten Punkt, den nur
# eine Seite hat, zur Wahl; sind die Punkte gleich, werden nur die Bemerkungen
# verglichen wie der Preis. Die Sonderfälle sind die aus Mockup E
# („Unterschiede-Menü Mockup“).


def _z(jahrgang, ab="", nach="", leihbar=True, bem_ab="", bem_bis="") -> dict:
    return {"jahrgang": jahrgang, "eingefuehrt_ab": ab, "ausgemustert_nach": nach,
            "leihbar": leihbar, "bemerkung_einfuehrung": bem_ab, "bemerkung_ausmusterung": bem_bis}


def _strahl(vorher: dict, aktuell: dict, eingabe: dict, wahl: dict | None = None,
            tabelle: list | None = None) -> dict:
    """``zeitstrahl`` über drei Zeilen-Stände, dazu Stand und Bild mit ``wahl``."""
    return _js(
        "(() => { const r = zeitstrahl({zeilen: v}, {zeilen: a}, {zeilen: e});"
        " const stand = mitZeitstrahl(r, t, w);"
        " return { r, stand, bilder: r.strahlen.filter((s) => s.zeigen)"
        "   .map((s) => zeitstrahlBild(s, stand, w)) }; })()",
        v=vorher, a=aktuell, e=eingabe, w=wahl or {}, t=tabelle or [])


def _kaesten(bild: dict, seite: str) -> list[tuple]:
    return [(k["von"], k["bis"], [e["text"] for e in k["eintraege"]])
            for k in bild["kaesten"] if k["seite"] == seite]


def _haekchen(bild: dict) -> dict:
    """Je Häkchen im Bild: Seite, Text und ob es gesetzt ist."""
    return {e["wahl"]: (k["seite"], e["text"], e["gewaehlt"])
            for k in bild["kaesten"] for e in k["eintraege"] if e["wahl"]}


def test_was_nur_eine_seite_geaendert_hat_gilt_ohne_frage():
    # Nur dort ausgemustert (Sonderfall 7, Jg. 9 aus Mockup D): keine Frage.
    ergebnis = _strahl({"9|": _z(9)}, {"9|": _z(9, nach="2028/2029")}, {"9|": _z(9)})
    assert ergebnis["bilder"] == []
    assert ergebnis["r"]["konflikte"] == []
    assert ergebnis["stand"]["zeilen"] == {"9|": _z(9, nach="2028/2029")}
    # Dort das „bis“ gelöscht, hier nichts angefasst: gelöscht.
    vorher = {"6|": _z(6, nach="2027/2028")}
    ergebnis = _strahl(vorher, {"6|": _z(6)}, vorher)
    assert ergebnis["bilder"] == []
    assert ergebnis["stand"]["zeilen"] == {"6|": _z(6)}
    # Dort ein Jahrgang geändert, hier andere: jeder Jahrgang für sich.
    vorher = {"6|": _z(6), "7|": _z(7)}
    aktuell = {"6|": _z(6, nach="2027/2028"), "7|": _z(7)}
    eingabe = {"6|": _z(6), "7|": _z(7, nach="2029/2030"), "neu:1": _z(8, "2028/2029")}
    ergebnis = _strahl(vorher, aktuell, eingabe)
    assert ergebnis["bilder"] == []
    assert ergebnis["stand"]["zeilen"] == {
        "6|": _z(6, nach="2027/2028"), "7|": _z(7, nach="2029/2030"), "neu:1": _z(8, "2028/2029")}
    # Beide gleich geändert: passt.
    ergebnis = _strahl({"9|": _z(9)}, {"9|": _z(9, nach="2028/2029")},
                       {"9|": _z(9, nach="2028/2029")})
    assert ergebnis["bilder"] == []


def test_beide_haben_den_jahrgang_geaendert_dann_wird_immer_gewaehlt():
    # Auch wenn es zusammenpasste: dort eine neue Zeile, hier eine spätere.
    vorher = {"7|": _z(7, nach="2026/2027")}
    aktuell = dict(vorher, **{"7|2027/2028": _z(7, "2027/2028", "2028/2029", leihbar=False)})
    eingabe = dict(vorher, **{"neu:1": _z(7, "2029/2030")})
    ergebnis = _strahl(vorher, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    assert _haekchen(bild) == {
        "7:ab:2027:K": ("neu", "ab 2027/28", False), "7:bis:2028:K": ("neu", "bis 2028/29", False),
        "7:ab:2029:L": ("deins", "ab 2029/30", True), "7:bis:-:L": ("deins", "bis –", True)}
    assert ergebnis["stand"]["zeilen"] == eingabe
    # Alles angehakt: beide Zeilen bleiben.
    beide = _strahl(vorher, aktuell, eingabe, {"7:ab:2027:K": True, "7:bis:2028:K": True})
    assert beide["bilder"][0]["fehler"] is None
    assert beide["stand"]["zeilen"] == dict(aktuell, **{"neu:1": _z(7, "2029/2030")})
    # Dort eine geplante Zeile gelöscht, hier eine Bemerkung desselben Jahrgangs geändert.
    vorher = {"6|": _z(6, nach="2026/2027"), "6|2027/2028": _z(6, "2027/2028", leihbar=False)}
    eingabe = {"6|": _z(6, nach="2026/2027", bem_bis="Restbestand"),
               "6|2027/2028": vorher["6|2027/2028"]}
    ergebnis = _strahl(vorher, {"6|": vorher["6|"]}, eingabe)
    [bild] = ergebnis["bilder"]
    assert set(_haekchen(bild)) == {"6:ab:2027:K", "6:bis:-:K"}
    assert ergebnis["r"]["konflikte"] == []  # die Bemerkung hat nur hier jemand geändert
    assert ergebnis["stand"]["zeilen"] == eingabe
    geloescht = _strahl(vorher, {"6|": vorher["6|"]}, eingabe,
                        {"6:ab:2027:K": False, "6:bis:-:K": False})
    assert geloescht["stand"]["zeilen"] == {"6|": eingabe["6|"]}


def test_verschiedene_ausmusterung_steht_im_zeitstrahl_statt_in_der_tabelle():
    vorher = {"5|": _z(5)}
    aktuell = {"5|": _z(5, nach="2027/2028")}
    eingabe = {"5|": _z(5, nach="2031/2032")}
    ergebnis = _strahl(vorher, aktuell, eingabe)
    assert ergebnis["r"]["konflikte"] == []
    [bild] = ergebnis["bilder"]
    # Nur die strittigen Schuljahre; die ruhigen dazwischen sind eine Zeile „⋮“.
    assert [z["sj"] for z in bild["zeilen"]] == ["2027/28", "⋮", "2031/32"]
    assert bild["zeilen"][1]["titel"] == "2028/29, 2029/30, 2030/31"
    assert _kaesten(bild, "neu") == [(0, 0, ["bis 2027/28"])]
    assert _kaesten(bild, "deins") == [(0, 2, ["", "bis 2031/32"])]
    # Je Punkt ein Häkchen; vorgewählt ist die Eingabe.
    assert _haekchen(bild) == {"5:bis:2027:L": ("neu", "bis 2027/28", False),
                               "5:bis:2031:L": ("deins", "bis 2031/32", True)}
    assert bild["fehler"] is None
    assert ergebnis["stand"]["zeilen"]["5|"]["ausgemustert_nach"] == "2031/2032"
    gewaehlt = _strahl(vorher, aktuell, eingabe, {"5:bis:2027:L": True, "5:bis:2031:L": False})
    assert gewaehlt["stand"]["zeilen"]["5|"]["ausgemustert_nach"] == "2027/2028"
    # Beide gesetzt: die Kette geht nicht auf.
    [bild] = _strahl(vorher, aktuell, eingabe, {"5:bis:2027:L": True})["bilder"]
    assert bild["fehler"] == ("Jg. 5: „leihbar“ bis 2027/28 und „leihbar“ bis 2031/32 "
                              "widersprechen sich. Bitte „ab“ oder „bis“ anders wählen.")


def test_der_abschnitt_beginnt_erst_am_ersten_unterschied():
    # Was beide Seiten gleich haben, wird nicht gezeigt.
    vorher = {"8|": _z(8, nach="2025/2026"), "8|2026/2027": _z(8, "2026/2027", leihbar=False)}
    aktuell = dict(vorher, **{"8|2026/2027": _z(8, "2026/2027", "2030/2031", leihbar=False)})
    eingabe = dict(vorher, **{"8|2026/2027": _z(8, "2026/2027", "2032/2033", leihbar=False)})
    [bild] = _strahl(vorher, aktuell, eingabe)["bilder"]
    assert [z["sj"] for z in bild["zeilen"]] == ["2030/31", "⋮", "2032/33"]


def test_zwei_neue_einfuehrungen_derselben_art_sind_ein_paar():
    # Sonderfall 4: dort und hier je eine neue Zeile „nicht leihbar“.
    vorher = {"7|": _z(7)}
    aktuell = {"7|": _z(7, nach="2026/2027"), "7|2027/2028": _z(7, "2027/2028", leihbar=False)}
    eingabe = {"7|": _z(7, nach="2027/2028"), "neu:1": _z(7, "2028/2029", leihbar=False)}
    ergebnis = _strahl(vorher, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    assert bild["fehler"] is None
    # Vorgewählt ist die Eingabe - als Änderung der Zeile, die es in der Datei gibt.
    assert ergebnis["stand"]["zeilen"] == {
        "7|": _z(7, nach="2027/2028"), "7|2027/2028": _z(7, "2028/2029", leihbar=False)}
    # Der Abschnitt wächst, bis „alles links“ wie „alles rechts“ aufgeht.
    assert [z["sj"] for z in bild["zeilen"]] == ["2026/27", "2027/28", "2028/29"]
    assert set(_haekchen(bild)) == {"7:bis:2026:L", "7:ab:2027:K", "7:bis:2027:L", "7:ab:2028:K"}
    # Ganz der neue Stand.
    links = _strahl(vorher, aktuell, eingabe, {"7:bis:2026:L": True, "7:ab:2027:K": True,
                                               "7:bis:2027:L": False, "7:ab:2028:K": False})
    assert links["stand"]["zeilen"] == aktuell
    assert links["bilder"][0]["fehler"] is None
    # Über Kreuz gewählt überschneiden sich die Zeilen: die Mitte halbiert, ein Fehler.
    kreuz = _strahl(vorher, aktuell, eingabe, {"7:ab:2027:K": True, "7:ab:2028:K": False})
    [bild] = kreuz["bilder"]
    assert sorted(k["halb"] for k in bild["kaesten"] if k["seite"] == "mitte") == ["links", "rechts"]
    assert bild["fehler"] == ("Jg. 7: „nicht leihbar“ ab 2027/28 beginnt, bevor „leihbar“ "
                              "ausgemustert ist. Bitte „ab“ oder „bis“ anders wählen.")


def test_neue_zeilen_verschiedener_art_stehen_zur_wahl():
    # Sonderfall 5: dort „nicht leihbar ab 2027/28“, hier „leihbar ab 2028/29“.
    vorher = {"7|": _z(7, nach="2026/2027")}
    aktuell = dict(vorher, **{"7|2027/2028": _z(7, "2027/2028", leihbar=False)})
    eingabe = dict(vorher, **{"neu:1": _z(7, "2028/2029")})
    ergebnis = _strahl(vorher, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    assert [z["sj"] for z in bild["zeilen"]] == ["2027/28", "2028/29", "⋮"]
    assert _haekchen(bild) == {
        "7:ab:2027:K": ("neu", "ab 2027/28", False), "7:bis:-:K": ("neu", "bis –", False),
        "7:ab:2028:L": ("deins", "ab 2028/29", True), "7:bis:-:L": ("deins", "bis –", True)}
    assert bild["fehler"] is None
    assert ergebnis["stand"]["zeilen"] == {"7|": vorher["7|"], "neu:1": _z(7, "2028/2029")}
    # Die neue Zeile von dort gewählt: sie behält ihren Schlüssel.
    dort = _strahl(vorher, aktuell, eingabe, {
        "7:ab:2027:K": True, "7:bis:-:K": True, "7:ab:2028:L": False, "7:bis:-:L": False})
    assert dort["stand"]["zeilen"] == aktuell


def test_einfuehrung_und_ausmusterung_im_selben_schuljahr():
    vorher = {"8|": _z(8, nach="2027/2028", leihbar=False), "8|2028/2029": _z(8, "2028/2029")}
    aktuell = {"8|": vorher["8|"], "8|2028/2029": _z(8, "2028/2029", "2028/2029")}
    eingabe = {"8|": vorher["8|"], "8|2028/2029": _z(8, "2028/2029", "2030/2031")}
    [bild] = _strahl(vorher, aktuell, eingabe)["bilder"]
    assert [z["sj"] for z in bild["zeilen"]] == ["2028/29", "⋮", "2030/31"]
    # Ein Schuljahr lang: „ab“ und „bis“ untereinander in derselben Zeile.
    assert _kaesten(bild, "neu") == [(0, 0, ["ab 2028/29", "bis 2028/29"])]


def test_dort_verschobene_einfuehrung_hier_ergaenzte_ausmusterung():
    # Sonderfall 1: dort wurde die Einführung verschoben (die Zeile hat einen
    # neuen Schlüssel), hier die Ausmusterung eingetragen - beide haben den
    # Jahrgang geändert, also eine Frage.
    vorher = {"7|2027/2028": _z(7, "2027/2028", leihbar=False)}
    aktuell = {"7|2028/2029": _z(7, "2028/2029", leihbar=False)}
    eingabe = {"7|2027/2028": _z(7, "2027/2028", "2030/2031", leihbar=False)}
    ergebnis = _strahl(vorher, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    assert _haekchen(bild) == {
        "7:ab:2028:K": ("neu", "ab 2028/29", False), "7:bis:-:K": ("neu", "bis –", False),
        "7:ab:2027:K": ("deins", "ab 2027/28", True), "7:bis:2030:K": ("deins", "bis 2030/31", True)}
    # Beides zusammen: die Zeile der Datei, mit der Einführung von dort.
    beides = _strahl(vorher, aktuell, eingabe, {"7:ab:2028:K": True, "7:ab:2027:K": False})
    assert beides["bilder"][0]["fehler"] is None
    assert beides["stand"]["zeilen"] == {
        "7|2028/2029": _z(7, "2028/2029", "2030/2031", leihbar=False)}


def test_keine_ausmusterung_ist_auch_eine_wahl():
    # Sonderfall 2: dort die Ausmusterung verschoben, hier gelöscht.
    vorher = {"6|": _z(6, nach="2027/2028")}
    aktuell = {"6|": _z(6, nach="2028/2029")}
    eingabe = {"6|": _z(6)}
    ergebnis = _strahl(vorher, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    # Ein Schuljahr mehr („⋮“), damit man sieht, dass es weitergeht; das Häkchen steht bei „bis –“.
    assert [z["sj"] for z in bild["zeilen"]] == ["2028/29", "⋮"]
    [deins] = [k for k in bild["kaesten"] if k["seite"] == "deins"]
    assert deins["eintraege"][-1] == {"text": "bis –", "wahl": "6:bis:-:L", "gewaehlt": True}
    assert ergebnis["stand"]["zeilen"] == {"6|": _z(6)}


def test_seit_jeher_gegen_ab():
    # Sonderfall 3: dort „seit jeher“ (eingeführt), hier die Einführung verschoben.
    vorher = {"9|2027/2028": _z(9, "2027/2028")}
    aktuell = {"9|": _z(9)}
    eingabe = {"9|2027/2028": _z(9, "2028/2029")}
    ergebnis = _strahl(vorher, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    # Ein Schuljahr davor („⋮“), damit man sieht, dass es schon läuft.
    assert [z["sj"] for z in bild["zeilen"]] == ["⋮", "2028/29"]
    assert _haekchen(bild) == {"9:ab:-:L": ("neu", "ab –", False),
                               "9:ab:2028:L": ("deins", "ab 2028/29", True)}
    # Als Änderung der Zeile in der Datei - sonst bliebe die eingeführte leer stehen.
    assert ergebnis["stand"]["zeilen"] == {"9|": _z(9, "2028/2029")}
    # Keins gesetzt: es fehlt die Einführung.
    [bild] = _strahl(vorher, aktuell, eingabe, {"9:ab:2028:L": False})["bilder"]
    assert bild["fehler"] == ("Jg. 9: „leihbar“ ohne Ausmusterung hat keine Einführung davor. "
                              "Bitte „ab“ oder „bis“ anders wählen.")


def test_dort_geloescht_hier_geaendert_steht_zur_wahl():
    # Dort die geplante Zeile gelöscht, hier ihre Bemerkung geändert: das ist
    # kein stilles Löschen.
    vorher = {"6|": _z(6, nach="2026/2027"), "6|2027/2028": _z(6, "2027/2028", leihbar=False)}
    eingabe = dict(vorher, **{"6|2027/2028": _z(6, "2027/2028", leihbar=False, bem_ab="bestellt")})
    ergebnis = _strahl(vorher, {"6|": vorher["6|"]}, eingabe)
    [bild] = ergebnis["bilder"]
    assert _haekchen(bild) == {"6:ab:2027:K": ("deins", "ab 2027/28", True),
                               "6:bis:-:K": ("deins", "bis –", True)}
    assert ergebnis["stand"]["zeilen"]["6|2027/2028"] == eingabe["6|2027/2028"]


def test_bemerkungen_gehoeren_zu_ihrem_punkt():
    # Nur eine Seite hat die Bemerkung geändert: ohne Frage.
    vorher = {"5|": _z(5, nach="2028/2029", bem_bis="alt")}
    ergebnis = _strahl(vorher, {"5|": _z(5, nach="2028/2029", bem_bis="neu")},
                       {"5|": _z(5, nach="2028/2029", bem_ab="Auflage 3", bem_bis="alt")})
    assert ergebnis["r"]["konflikte"] == []
    assert ergebnis["stand"]["zeilen"] == {
        "5|": _z(5, nach="2028/2029", bem_ab="Auflage 3", bem_bis="neu")}
    # Gleicher Punkt, beide verschieden geändert (Sonderfall 6): die Tabelle oben.
    aktuell = {"5|": _z(5, nach="2028/2029", bem_bis="Restbestand")}
    eingabe = {"5|": _z(5, nach="2028/2029", bem_bis="neue Auflage")}
    ergebnis = _strahl(vorher, aktuell, eingabe)
    assert ergebnis["bilder"] == []
    [konflikt] = ergebnis["r"]["konflikte"]
    assert _js("beschreibe(k)", k=konflikt) == {
        "feld": "Jg. 5 (bis 2028/2029): Bemerkung zur Ausmusterung",
        "neu": "Restbestand", "deins": "neue Auflage"}
    assert ergebnis["stand"]["zeilen"]["5|"]["bemerkung_ausmusterung"] == "neue Auflage"
    gewaehlt = _strahl(vorher, aktuell, eingabe, tabelle=["neu"])
    assert gewaehlt["stand"]["zeilen"] == aktuell
    # Ein gewählter Punkt bringt seine Bemerkung mit - keine zweite Frage.
    aktuell = {"5|": _z(5, nach="2027/2028", bem_bis="früher")}
    eingabe = {"5|": _z(5, nach="2029/2030", bem_bis="später")}
    ergebnis = _strahl(vorher, aktuell, eingabe, {"5:bis:2027:L": True, "5:bis:2029:L": False})
    assert ergebnis["r"]["konflikte"] == []
    assert ergebnis["stand"]["zeilen"] == aktuell


_VORHER_6 = {"6|": _z(6, nach="2026/2027"),
             "6|2027/2028": _z(6, "2027/2028", "2028/2029", leihbar=False)}


def test_dort_verschoben_hier_geloescht_steht_zur_wahl():
    # Die Kette ginge auf - trotzdem eine Frage, sonst gälte still die verschobene Zeile.
    aktuell = {"6|": _VORHER_6["6|"], "6|2029/2030": _z(6, "2029/2030", "2030/2031", leihbar=False)}
    eingabe = {"6|": _VORHER_6["6|"]}
    ergebnis = _strahl(_VORHER_6, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    assert [z["sj"] for z in bild["zeilen"]] == ["2029/30", "2030/31"]
    assert _haekchen(bild) == {"6:ab:2029:K": ("neu", "ab 2029/30", False),
                               "6:bis:2030:K": ("neu", "bis 2030/31", False)}
    assert bild["fehler"] is None
    # Vorgewählt ist die Eingabe: gelöscht.
    assert ergebnis["stand"]["zeilen"] == eingabe
    dort = _strahl(_VORHER_6, aktuell, eingabe, {"6:ab:2029:K": True, "6:bis:2030:K": True})
    assert dort["stand"]["zeilen"] == aktuell
    # Nur eins von beiden: die Kette bricht.
    [bild] = _strahl(_VORHER_6, aktuell, eingabe, {"6:ab:2029:K": True})["bilder"]
    assert bild["fehler"] is not None


def test_hier_verschoben_dort_geloescht_steht_zur_wahl():
    aktuell = {"6|": _VORHER_6["6|"]}
    eingabe = {"6|": _VORHER_6["6|"],
               "6|2027/2028": _z(6, "2029/2030", "2030/2031", leihbar=False)}
    ergebnis = _strahl(_VORHER_6, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    assert _haekchen(bild) == {"6:ab:2029:K": ("deins", "ab 2029/30", True),
                               "6:bis:2030:K": ("deins", "bis 2030/31", True)}
    assert ergebnis["stand"]["zeilen"] == eingabe
    geloescht = _strahl(_VORHER_6, aktuell, eingabe, {"6:ab:2029:K": False, "6:bis:2030:K": False})
    assert geloescht["stand"]["zeilen"] == aktuell


def test_verschieden_verschoben_steht_zur_wahl():
    # Beide verschieben dieselbe Zeile, ohne dass sich etwas überschneidet.
    aktuell = {"6|": _VORHER_6["6|"], "6|2029/2030": _z(6, "2029/2030", "2030/2031", leihbar=False)}
    eingabe = {"6|": _VORHER_6["6|"],
               "6|2027/2028": _z(6, "2031/2032", "2032/2033", leihbar=False)}
    ergebnis = _strahl(_VORHER_6, aktuell, eingabe)
    [bild] = ergebnis["bilder"]
    assert set(_haekchen(bild)) == {"6:ab:2029:K", "6:bis:2030:K", "6:ab:2031:K", "6:bis:2032:K"}
    # Vorgewählt die Eingabe - als Änderung der Zeile, die in der Datei steht.
    assert ergebnis["stand"]["zeilen"] == {
        "6|": _VORHER_6["6|"], "6|2029/2030": eingabe["6|2027/2028"]}
    dort = _strahl(_VORHER_6, aktuell, eingabe, {"6:ab:2029:K": True, "6:bis:2030:K": True,
                                                 "6:ab:2031:K": False, "6:bis:2032:K": False})
    assert dort["stand"]["zeilen"] == aktuell


def test_beide_geloescht_ist_keine_frage():
    ergebnis = _strahl(_VORHER_6, {"6|": _VORHER_6["6|"]}, {"6|": _VORHER_6["6|"]})
    assert ergebnis["bilder"] == []
    assert ergebnis["stand"]["zeilen"] == {"6|": _VORHER_6["6|"]}
