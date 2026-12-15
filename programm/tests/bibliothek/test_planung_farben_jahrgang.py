"""farben.jahrgangsliste: eine Zeile der Bücherliste eines Jahrgangs (Vorgabe vom 2026-12-15).

Die Zeile ist der Eintrag dieser Liste: hinterlegt ist, was an ihr in IServ zu
ändern ist (blau hinzufügen, rot entfernen, gelb nur „leihbar“ umstellen), am
Fach markiert nur, was die Buchreihe angeht (Strich oben), und die Schrift der
Planung trägt die ganze Zeile, wenn jedes Fach dieselbe hat.
"""
from __future__ import annotations

from buecherlisten.planung.farben import (
    AENDERUNG,
    AUSMUSTERUNG,
    EINFUEHRUNG,
    FEHLT,
    STEHT_NOCH,
    Markierung,
    Teilzeile,
    Wert,
    jahrgangsliste,
)


def _wert(fach: str = "Deutsch", **angaben: object) -> Wert:
    return Wert(text=fach, jahrgang=5, **angaben)  # type: ignore[arg-type]


def _zeile(*teile: Teilzeile, ganz: str = "") -> Markierung:
    return jahrgangsliste(Markierung(teilzeilen=teile, ganz=ganz))


def test_fehlt_der_eintrag_ist_die_ganze_zeile_blau_hinterlegt() -> None:
    m = _zeile(Teilzeile(leihbar=True, werte=(_wert(iserv=FEHLT, liste_fehlt=True),),
                         ganz=EINFUEHRUNG), ganz=EINFUEHRUNG)
    # Die Hinterlegung der Planung ist weg, die der Liste an der Zeile.
    assert (m.aufgabe, m.ganz, m.teilzeilen[0].aufgabe, m.teilzeilen[0].ganz) \
        == (EINFUEHRUNG, "", "", "")
    # Am Fach keine Markierung: der Strich unten ist die Hinterlegung.
    assert m.werte[0].markierung == ""


def test_fehlt_der_jahrgang_auch_an_der_buchreihe_bleibt_der_strich_oben() -> None:
    m = _zeile(Teilzeile(leihbar=True, werte=(
        _wert(iserv=FEHLT, liste_fehlt=True, reihe_fehlt=True),)))
    assert (m.werte[0].markierung, m.werte[0].striche) == (EINFUEHRUNG, "oben")


def test_steht_er_noch_ist_sie_rot_und_geht_die_buchreihe_ganz_oben_markiert() -> None:
    m = _zeile(Teilzeile(leihbar=True, werte=(_wert(iserv=STEHT_NOCH),)))
    assert (m.aufgabe, m.werte[0].markierung) == (AUSMUSTERUNG, "")
    m = _zeile(Teilzeile(leihbar=True, werte=(_wert(iserv=STEHT_NOCH, reihe_weg=True),)))
    assert (m.aufgabe, m.werte[0].markierung, m.werte[0].striche) \
        == (AUSMUSTERUNG, AUSMUSTERUNG, "oben")


def test_ein_wechsel_von_leihbar_ist_gelb() -> None:
    m = _zeile(Teilzeile(leihbar=True, werte=(_wert(iserv=STEHT_NOCH),)),
               Teilzeile(leihbar=False, werte=(_wert(iserv=FEHLT, liste_fehlt=True),)))
    assert (m.aufgabe, [t.aufgabe for t in m.teilzeilen]) == (AENDERUNG, ["", ""])


def test_unterscheiden_sich_die_teilzeilen_ist_jede_fuer_sich_hinterlegt() -> None:
    # Läuft als Leihbuch, ist in IServ aber schon als Kaufbuch eingetragen.
    m = _zeile(Teilzeile(leihbar=True, werte=(_wert(),)),
               Teilzeile(leihbar=False, werte=(_wert(iserv=STEHT_NOCH),)))
    assert (m.aufgabe, [t.aufgabe for t in m.teilzeilen]) == ("", ["", AUSMUSTERUNG])


def test_die_schrift_traegt_die_zeile_nur_wenn_jedes_fach_dieselbe_hat() -> None:
    weg = _wert(plan=AUSMUSTERUNG, weg=True)
    m = _zeile(Teilzeile(leihbar=True, werte=(weg, _wert("Politik", plan=AUSMUSTERUNG, weg=True))))
    assert m.zeilenschrift == ("schrift-ausmusterung", "durch")
    m = _zeile(Teilzeile(leihbar=True, werte=(weg, _wert("Politik", plan=AUSMUSTERUNG))))
    assert m.zeilenschrift == ()
    m = _zeile(Teilzeile(leihbar=True, werte=(_wert(grau=True),)))
    assert m.zeilenschrift == ("schrift-grau",)
    assert _zeile(Teilzeile(leihbar=True, werte=(_wert(),))).zeilenschrift == ()
