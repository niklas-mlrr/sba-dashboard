"""buecherlisten/planung/farben.py, ``fach_markierung``: eine Zeile der Fachübersicht.

Sie fasst die Markierungen der Buchreihen eines Fachs zusammen und hat keine
eigenen Regeln: Strich wie eine Buchzeile, Hintergrund nur, wenn jede
Buchreihe als Ganzes dieselbe Farbe hat, und am Namen, ob in IServ etwas
einzutragen oder zu entfernen ist.
"""
from __future__ import annotations

from buecherlisten.planung.farben import (
    AUSMUSTERUNG,
    EINFUEHRUNG,
    FEHLT,
    GRAU,
    STEHT_NOCH,
    Fachmarkierung,
    Markierung,
    Teilzeile,
    Wert,
    fach_markierung,
)


def _buchreihe(*werte: Wert, ganz: str = "", iserv: str = "",
               felder_anders: bool = False) -> Markierung:
    return Markierung(teilzeilen=(Teilzeile(leihbar=True, werte=werte),), ganz=ganz,
                      iserv=iserv, felder_anders=felder_anders)


def test_ohne_buchreihe_ist_das_fach_neu():
    assert fach_markierung([]) == Fachmarkierung(ganz=EINFUEHRUNG)


def test_ohne_farbe_bleibt_die_zeile_ungefaerbt():
    f = fach_markierung([_buchreihe(Wert(text="5")), _buchreihe(Wert(text="6"))])
    assert f == Fachmarkierung()
    assert f.strich_klassen == () and f.strich_stil() == ""
    assert f.markierung == "" and f.hinweis == ""


def test_der_strich_sammelt_die_farben_in_lesefolge():
    f = fach_markierung([
        _buchreihe(Wert(text="5", plan=AUSMUSTERUNG), Wert(text="6")),
        _buchreihe(Wert(text="7", grau=True), Wert(text="8", plan=AUSMUSTERUNG)),
        _buchreihe(Wert(text="9", plan=EINFUEHRUNG), felder_anders=True),
    ])
    assert f.strich_planung == (AUSMUSTERUNG, GRAU, EINFUEHRUNG)
    assert f.strich_klassen == ("strich", "strich-gelb")
    assert f.strich_stil() == (
        "linear-gradient(var(--ausmusterung-strich) 0% 33.333%, "
        "var(--grau-strich) 33.333% 66.667%, var(--einfuehrung-strich) 66.667% 100%)")


def test_hintergrund_nur_wenn_jede_buchreihe_ganz_dieselbe_farbe_hat():
    neu = _buchreihe(Wert(text="5", plan=EINFUEHRUNG), ganz=EINFUEHRUNG)
    weg = _buchreihe(Wert(text="5", plan=AUSMUSTERUNG), ganz=AUSMUSTERUNG)
    bleibt = _buchreihe(Wert(text="6"))
    assert fach_markierung([neu, neu]).ganz == EINFUEHRUNG
    assert fach_markierung([weg]).ganz == AUSMUSTERUNG
    assert fach_markierung([neu, weg]).ganz == ""
    assert fach_markierung([neu, bleibt]).ganz == ""


def test_am_namen_rot_vor_blau_und_der_tooltip_zaehlt_die_buchreihen():
    fehlt = _buchreihe(Wert(text="5", iserv=FEHLT))
    anlegen = _buchreihe(Wert(text="6"), iserv=FEHLT)
    steht_noch = _buchreihe(Wert(text="7", iserv=STEHT_NOCH), felder_anders=True)
    blau = fach_markierung([fehlt, anlegen])
    assert blau.markierung == EINFUEHRUNG
    assert blau.hinweis == "2 Buchreihen in IServ einzutragen"
    rot = fach_markierung([fehlt, steht_noch])
    assert rot.markierung == AUSMUSTERUNG
    assert rot.hinweis == ("1 Buchreihe in IServ einzutragen\n1 Buchreihe in IServ zu entfernen\n"
                           "1 Buchreihe in IServ anders")
    # Nur ein anderer Wert: kein Name markiert, der gelbe Strich und der Tooltip sagen es.
    gelb = fach_markierung([_buchreihe(Wert(text="5"), felder_anders=True)])
    assert gelb.markierung == "" and gelb.strich_klassen == ("strich-gelb",)
    assert gelb.hinweis == "1 Buchreihe in IServ anders"
