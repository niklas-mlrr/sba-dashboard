"""buecherlisten/planung/farben.py, ``verlag_markierung``: die Verlags-Ansicht.

Das Fach ist dort, was in der Fach-Ansicht der Jahrgang ist: eine Teilzeile je
(Fach, leihbar), Schrift und Markierung am Fach wie am Jahrgang. Die Regeln
stehen im README des Pakets („Die Tabelle der Verlags-Ansicht“).
"""
from __future__ import annotations

from buecherlisten.planung import Buch, Buchplanung, Planungszeile
from buecherlisten.planung.farben import (
    AUSMUSTERUNG,
    BUCHREIHE,
    EINFUEHRUNG,
    FACH,
    FEHLT,
    ISERV,
    JAHRGANG,
    SPAETER,
    STEHT_NOCH,
    verlag_markierung,
)
from buecherlisten.planung.vergleich import IservBuch, vergleiche

ISBN = "9783060000005"


def _stand(*zeilen: Planungszeile) -> Buchplanung:
    return Buchplanung(
        schuljahr="2026/2027", vorjahr="2025/2026",
        buecher=(Buch(isbn=ISBN, titel="Lambacher", verlag="Klett", neupreis=20.0,
                      leihgebuehr=5.0),),
        planung=zeilen,
    )


def _zeile(fach: str, jahrgang: int, ab: str = "", nach: str = "",
           leihbar: bool = True) -> Planungszeile:
    return Planungszeile(isbn=ISBN, fach=fach, jahrgang=jahrgang, eingefuehrt_ab=ab,
                         ausgemustert_nach=nach, leihbar=leihbar)


def _iserv(*paare: tuple[str, int], leihbar: bool = True) -> IservBuch:
    return IservBuch(isbn=ISBN, titel="Lambacher", verlag="Klett", neupreis=20.0,
                     leihgebuehr=5.0, leihbar=leihbar, paare=frozenset(paare),
                     buchreihe_jahrgaenge=frozenset(jg for _, jg in paare))


def _m(*zeilen: Planungszeile, iserv: IservBuch | None = None):
    stand = _stand(*zeilen)
    abweichung = vergleiche(stand, {ISBN: iserv} if iserv else {}).get(ISBN) if iserv else None
    return verlag_markierung(stand, stand.buecher[0], abweichung)


def _fach(m) -> list[tuple[str, bool, str, str, tuple[int, ...]]]:
    """(Fach, leihbar, Schrift, IServ, Jahrgänge) je Teilzeile."""
    return [(t.fach.text, t.leihbar, t.fach.plan, t.fach.iserv, t.jahrgaenge)
            for t in m.teilzeilen]


def test_eine_teilzeile_je_fach_und_leihbar_nach_fach_geordnet():
    m = _m(_zeile("Physik", 9, leihbar=False), _zeile("Mathe", 10), _zeile("Mathe", 9),
           _zeile("Mathe", 11, leihbar=False))
    assert _fach(m) == [("Mathe", True, "", "", (9, 10)),
                        ("Mathe", False, "", "", (11,)),
                        ("Physik", False, "", "", (9,))]
    # Jede Teilzeile nennt nur die Jahrgänge ihres Fachs.
    assert [t.leihbar for t in m.teilzeilen] == [True, False, False]
    # Das Fach steht je Fach einmal da: beide Teilzeilen von Mathe teilen seinen Wert.
    assert m.teilzeilen[0].fach is m.teilzeilen[1].fach


def test_die_anfangsfolge_haelt_jedes_fach_als_block_wie_static_sortieren_js():
    """Ebenen Fach, Jahrgang, ISBN: die Fächer alphabetisch, darin die Teilzeilen
    nach Jahrgang - ein Kaufbuch mit kleinerem Jahrgang steht oben."""
    m = _m(_zeile("Mathe", 5), _zeile("Mathe", 6), _zeile("Mathe", 11, leihbar=False),
           _zeile("Physik", 8), _zeile("Chemie", 7, leihbar=False),
           _zeile("Erdkunde", 9), _zeile("Erdkunde", 7, leihbar=False))
    assert [(t.fach.text, t.leihbar, t.jahrgaenge) for t in m.teilzeilen] == [
        ("Chemie", False, (7,)),
        ("Erdkunde", False, (7,)), ("Erdkunde", True, (9,)),
        ("Mathe", True, (5, 6)), ("Mathe", False, (11,)),
        ("Physik", True, (8,)),
    ]


def test_das_fach_ist_gefaerbt_wenn_alle_jahrgaenge_beider_teilzeilen_es_sind():
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Mathe", 10, ab="2027/2028", leihbar=False))
    assert [t.fach.plan for t in m.teilzeilen] == [EINFUEHRUNG, EINFUEHRUNG]
    assert m.teilzeilen[0].fach.hinweis == (
        "Einführung der Buchreihe in Mathe (Jahrgänge 9-10) für 2027/2028 beantragt")
    # Ist es in einer der beiden Teilzeilen anders, bleibt das Fach neutral.
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Mathe", 10, leihbar=False))
    assert [t.fach.plan for t in m.teilzeilen] == ["", ""]


def test_das_fach_ist_gefaerbt_wenn_alle_seine_jahrgaenge_es_sind():
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Mathe", 10, ab="2027/2028"),
           _zeile("Physik", 9, ab="2027/2028"), _zeile("Physik", 10))
    assert [(t.fach.text, t.fach.plan) for t in m.teilzeilen] == [
        ("Mathe", EINFUEHRUNG), ("Physik", "")]
    # Der Tooltip fasst die Jahrgänge des Fachs zusammen.
    assert m.teilzeilen[0].fach.hinweis == (
        "Einführung der Buchreihe in Mathe (Jahrgänge 9-10) für 2027/2028 beantragt")
    # Die Jahrgänge färben einzeln, auch wo das Fach neutral bleibt.
    assert [w.plan for w in m.teilzeilen[1].werte] == [EINFUEHRUNG, ""]


def test_ein_fach_nach_dem_vorjahr_ausgemustert_ist_durchgestrichen():
    m = _m(_zeile("Mathe", 9, nach="2025/2026"), _zeile("Mathe", 10, nach="2025/2026"),
           _zeile("Physik", 9))
    mathe, physik = (t.fach for t in m.teilzeilen)
    assert (mathe.plan, mathe.durch, mathe.hinweis) == (
        AUSMUSTERUNG, False, "Ausmusterung der Buchreihe in Mathe (Jahrgänge 9-10) beantragt")
    assert (physik.plan, physik.durch) == ("", False)


def test_der_hintergrund_gilt_der_buchreihe_nicht_dem_fach():
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Mathe", 10, ab="2027/2028"),
           _zeile("Physik", 9, nach="2027/2028"))
    # Die Buchreihe ist weder neu noch ganz weg - auch nicht in einem Fach.
    assert m.ganz == ""
    assert [t.ganz for t in m.teilzeilen] == ["", ""]
    # Ist die ganze Zeile ganz neu, hinterlegt sie allein.
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Physik", 9, ab="2027/2028"))
    assert m.ganz == EINFUEHRUNG + SPAETER and [t.ganz for t in m.teilzeilen] == ["", ""]


def test_ein_fach_das_iserv_nicht_nennt_ist_blau_mit_strich_oben():
    m = _m(_zeile("Mathe", 9), _zeile("Physik", 9),
           iserv=_iserv(("Mathe", 9)))
    assert _fach(m) == [("Mathe", True, "", "", (9,)), ("Physik", True, "", FEHLT, (9,))]
    physik = m.teilzeilen[1].fach
    assert physik.markierung == EINFUEHRUNG and physik.striche == "oben"
    assert physik.hinweis == "Fach Physik ist der Buchreihe hinzuzufügen"


def test_ein_fach_das_nur_iserv_nennt_steht_rot_da_mit_den_jahrgaengen_aus_iserv():
    m = _m(_zeile("Mathe", 9), iserv=_iserv(("Mathe", 9), ("Chemie", 9), ("Chemie", 10)))
    assert _fach(m) == [("Chemie", True, "", STEHT_NOCH, (9, 10)),
                        ("Mathe", True, "", "", (9,))]
    chemie = m.teilzeilen[0].fach
    assert chemie.markierung == AUSMUSTERUNG and chemie.striche == "oben"
    assert chemie.hinweis == "Fach Chemie ist aus der Buchreihe zu entfernen"
    # Die Jahrgänge folgen ihrer eigenen Regel: IServ vergleicht je Jahrgang. 9
    # führt die Datei (in Mathe), 10 in keinem Fach - nur der ist rot.
    assert [w.iserv for w in m.teilzeilen[0].werte] == ["", STEHT_NOCH]


def test_laeuft_die_buchreihe_in_keinem_fach_mehr_ist_kein_fach_zu_entfernen():
    """Aus der Buchreihe zu entfernen ist ein Fach nur, wenn sie in diesem
    Schuljahr noch läuft, nur nicht mehr in dem Fach. Geht sie ganz, bleiben
    ihre Fächer in IServ, wie sie sind - das sagen die Jahrgänge."""
    m = _m(_zeile("Mathe", 9, nach="2024/2025"), _zeile("Physik", 9, nach="2024/2025"),
           iserv=_iserv(("Mathe", 9), ("Physik", 9), ("Chemie", 10)))
    assert m.reihe_weg
    assert [t.fach.iserv for t in m.teilzeilen] == ["", "", ""]
    assert [t.fach.markierung for t in m.teilzeilen] == ["", "", ""]
    assert not any("aus der Buchreihe zu entfernen" in t.fach.hinweis for t in m.teilzeilen)
    # Die Jahrgänge sind weiter rot, mit Strich oben: die Buchreihe geht ganz.
    assert {w.iserv for t in m.teilzeilen for w in t.werte} == {STEHT_NOCH}
    assert all(w.reihe_weg for t in m.teilzeilen for w in t.werte)


def test_fach_und_jahrgang_werden_getrennt_verglichen():
    # Jahrgang 10 fehlt in IServ, das Fach ist dort bekannt: nur der Jahrgang ist blau.
    m = _m(_zeile("Mathe", 9), _zeile("Mathe", 10), iserv=_iserv(("Mathe", 9)))
    teil = m.teilzeilen[0]
    assert teil.fach.iserv == "" and [w.iserv for w in teil.werte] == ["", FEHLT]


def test_ohne_vergleich_und_ohne_fach_in_iserv_ist_nichts_rot():
    assert _fach(_m(_zeile("Mathe", 9))) == [("Mathe", True, "", "", (9,))]
    m = _m(_zeile("Mathe", 9), iserv=_iserv(("(ohne Fach)", 9)))
    assert [(t.fach.text, t.fach.iserv) for t in m.teilzeilen] == [("Mathe", FEHLT)]


def test_der_strich_vorn_liest_erst_das_fach_dann_die_jahrgaenge():
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Mathe", 10, ab="2027/2028"),
           _zeile("Physik", 9, nach="2027/2028"))
    assert m.strich() == (EINFUEHRUNG + SPAETER, AUSMUSTERUNG + SPAETER)
    assert m.teilzeilen[0].farben == (EINFUEHRUNG + SPAETER,)


def test_zeilenweite_werte_rechnet_ein_durchgang_ueber_alle_faecher():
    m = _m(_zeile("Mathe", 9), _zeile("Physik", 10), iserv=None)
    assert m.jahrgaenge == (9, 10) and not m.felder_anders and m.zeile == ""


# ── Filter der Übersicht ─────────────────────────────────────────────────────


def test_ohne_planung_und_ohne_abweichung_zaehlt_die_zeile_fuer_keinen_filter():
    assert _m(_zeile("Mathe", 9), _zeile("Physik", 10)).aenderungsarten == ()
    assert _m(_zeile("Mathe", 9), iserv=_iserv(("Mathe", 9))).aenderungsarten == ()


def test_eine_ganz_neue_buchreihe_ist_nur_buchreihe():
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Physik", 9, ab="2027/2028"))
    assert m.ganz == EINFUEHRUNG + SPAETER
    assert m.aenderungsarten == (BUCHREIHE,)


def test_ein_ganz_gefaerbtes_fach_ist_fach_nicht_jahrgang():
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Mathe", 10, ab="2027/2028"),
           _zeile("Physik", 9))
    assert m.aenderungsarten == (FACH,)


def test_ein_einzelner_jahrgang_ist_jahrgang():
    m = _m(_zeile("Mathe", 9), _zeile("Mathe", 10, ab="2027/2028"))
    assert m.aenderungsarten == (JAHRGANG,)
    # Beides in derselben Zeile: ein Fach ganz, in einem anderen ein Jahrgang.
    m = _m(_zeile("Mathe", 9, ab="2027/2028"), _zeile("Physik", 9), _zeile("Physik", 10,
                                                                           nach="2026/2027"))
    assert m.aenderungsarten == (FACH, JAHRGANG)


def test_jede_markierung_aus_iserv_zaehlt_fuer_den_iserv_vergleich():
    # Ein Fach, das IServ nicht nennt.
    assert _m(_zeile("Mathe", 9), _zeile("Physik", 9),
              iserv=_iserv(("Mathe", 9))).aenderungsarten == (ISERV,)
    # Ein Jahrgang, der in IServ fehlt.
    assert _m(_zeile("Mathe", 9), _zeile("Mathe", 10),
              iserv=_iserv(("Mathe", 9))).aenderungsarten == (ISERV,)


def test_das_fach_ist_erst_nach_seiner_letzten_ausmusterung_rein_rot():
    m = _m(_zeile("Mathe", 5, nach="2025/2026"), _zeile("Mathe", 6, nach="2026/2027"),
           _zeile("Physik", 5, nach="2025/2026"))
    assert [t.fach.farbe for t in m.teilzeilen] == [AUSMUSTERUNG + SPAETER, AUSMUSTERUNG]
