"""Fächer und Wahlregeln (Vorgabe vom 2026-12-15): die Blätter ``Fächer`` und
``Wahlregeln``, ihre Prüfung und die beiden Menüs zum Bearbeiten."""
from __future__ import annotations

from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from buecherlisten.planung import (
    FREIWILLIG,
    PFLICHT,
    WAHLPFLICHT,
    Buchplanung,
    Fachangabe,
    Fachzeile,
    Schnappschuss,
    UngueltigeEingabe,
    Wahlregel,
    bestaetige_fach,
    fuege_fach_hinzu,
    lies_datei,
    schreibe_datei,
    setze_fachangabe,
    setze_faecher,
    zusammenfuehren,
)
from buecherlisten.planung.anlegen import kopiere_vorjahr
from buecherlisten.planung.faecher import (
    FalscheAngabe,
    benenne_kuerzel_um,
    fehler,
    hinweise,
    jahrgangsbereich,
    lies_jahrgaenge,
    lies_optionen,
    status_aus_text,
)
from buecherlisten.planung.modelle import Buch

RELI = "9783120066088"


def _status(**je_jahrgang: str) -> tuple[str, ...]:
    """j5="Pflicht", j11="Wahlpflicht" … → das Tupel für Jahrgang 5 bis 13."""
    return tuple(je_jahrgang.get(f"j{j}", "") for j in range(5, 14))


def _alle(status: str, *jahrgaenge: int) -> tuple[str, ...]:
    return tuple(status if j in jahrgaenge else "" for j in range(5, 14))


@pytest.fixture()
def stand() -> Buchplanung:
    return zusammenfuehren(None, Schnappschuss(
        schuljahr="2026/2027", vorjahr="2025/2026", stand=date(2026, 9, 19),
        buecher=(Buch(isbn=RELI, titel="Moment mal! 1", verlag="Klett",
                      kombinationen=(("Religion", 5),), leihbar_paare=(("Religion", 5),)),),
    ))


# ── Lesen der Texte ─────────────────────────────────────────────────────────


@pytest.mark.parametrize(("text", "erwartet"), [
    ("5-10", (5, 6, 7, 8, 9, 10)),
    ("5 – 7", (5, 6, 7)),
    ("5 bis 6", (5, 6)),
    ("11", (11,)),
    ("Jg. 5, 7; 9", (5, 7, 9)),
    ("7, 5-6", (5, 6, 7)),
])
def test_jahrgaenge_als_bereich_oder_aufzaehlung(text, erwartet):
    assert lies_jahrgaenge(text) == erwartet


@pytest.mark.parametrize("text", ["", "fünf", "10-5", "4-6", "5-14"])
def test_falsche_jahrgaenge_sagen_warum(text):
    with pytest.raises(FalscheAngabe):
        lies_jahrgaenge(text)


def test_plus_und_und_zeichen_buendeln_eine_option():
    assert lies_optionen("Fr, La; GE + DS") == (("Fr",), ("La",), ("GE", "DS"))
    assert lies_optionen("GE & DS, Fr") == (("GE", "DS"), ("Fr",))


@pytest.mark.parametrize("text", ["", "Fr, , La", "GE +", "& DS"])
def test_eine_leere_option_ist_ein_fehler(text):
    with pytest.raises(FalscheAngabe):
        lies_optionen(text)


def test_status_in_kurzform_wird_ausgeschrieben_ein_tippfehler_bleibt():
    assert [status_aus_text(t) for t in ("p", " WP ", "frei", "F", "Pflicht")] == [
        PFLICHT, WAHLPFLICHT, FREIWILLIG, FREIWILLIG, PFLICHT]
    assert status_aus_text("Wahl") == "Wahl"
    assert Fachangabe("Deutsch", status=("p",)).status == (PFLICHT,) + ("",) * 8


def test_ein_neues_kuerzel_ersetzt_das_alte_und_laesst_die_zeichen_stehen():
    assert benenne_kuerzel_um("Fr,La & GE+DS", {"ge": "GEr"}) == "Fr,La & GEr+DS"
    assert jahrgangsbereich([9, 5, 6, 7]) == "5–7, 9"


# ── Prüfen ──────────────────────────────────────────────────────────────────


def _faecher() -> list[Fachangabe]:
    return [
        Fachangabe("Religion", kuerzel="Re", status=_alle(WAHLPFLICHT, *range(5, 12))),
        Fachangabe("Werte und Normen", kuerzel="WN", status=_alle(WAHLPFLICHT, *range(5, 12))),
        Fachangabe("Informatik", kuerzel="Inf", status=_status(j11=FREIWILLIG)),
    ]


def test_stimmige_angaben_haben_weder_fehler_noch_hinweise():
    regeln = [Wahlregel("Religion/WuN", "5-11", "Re, WN", 1, 1)]
    assert fehler(_faecher(), regeln) == []
    assert hinweise(_faecher(), regeln) == []


def test_fehler_nennen_was_unbrauchbar_ist():
    faecher = [*_faecher(), Fachangabe("Recht", kuerzel="re"),
               Fachangabe("Kunst", status=_status(j5="Wahl"))]
    regeln = [
        Wahlregel("NW", "11", "Ch, Bi, Bi", 3, 2),
        Wahlregel("NW", "5", "Re", 1),
        Wahlregel("", "5", "Re", 1),
        Wahlregel("Kaputt", "5-15", "Re, , WN", None),
    ]
    texte = [text for _, text in fehler(faecher, regeln)]
    assert "Das Kürzel re haben Religion und Recht." in texte
    assert any("Kunst, Jahrgang 5: „Wahl“ ist kein Status" in t for t in texte)
    assert "Wahlregel „NW“: Die Kürzel Ch, Bi stehen bei keinem Fach." in texte
    assert "Wahlregel „NW“: Bi steht mehr als einmal in den Optionen." in texte
    assert "Wahlregel „NW“: „höchstens“ ist kleiner als „mindestens“." in texte
    assert "Wahlregel „NW“: mindestens 3, aber es gibt nur 3 Optionen." not in texte
    assert "Die Wahlregel „NW“ steht zweimal da." in texte
    assert "Eine Wahlregel hat keinen Namen." in texte
    assert any(t.startswith("Wahlregel „Kaputt“: „5-15“") for t in texte)
    assert "Wahlregel „Kaputt“: „mindestens“ braucht eine Zahl ab 1." in texte


def test_mindestens_mehr_als_optionen_ist_ein_fehler():
    texte = [t for _, t in fehler(_faecher(), [Wahlregel("R", "5", "Re, WN", 3)])]
    assert texte == ["Wahlregel „R“: mindestens 3, aber es gibt nur 2 Optionen."]


def test_hinweise_nennen_was_noch_nicht_zusammenpasst():
    regeln = [
        Wahlregel("Religion/WuN", "5-10", "Re, WN", 1, 1),
        Wahlregel("Informatik 11", "11", "Inf, Re", 1),
    ]
    assert hinweise(_faecher(), regeln) == [
        # Jahrgang 11: für WN steht keine Regel, für Re schon.
        "Werte und Normen ist in Jahrgang 11 Wahlpflicht, aber keine Wahlregel nennt es dort.",
        "Wahlregel „Informatik 11“: Informatik ist in Jahrgang 11 nicht Wahlpflicht.",
    ]


def test_ein_fach_in_zwei_regeln_desselben_jahrgangs():
    regeln = [Wahlregel("A", "5-6", "Re, WN", 1), Wahlregel("B", "6-7", "WN, Re", 1)]
    texte = hinweise(_faecher(), regeln)
    assert "Re steht in Jahrgang 6 in mehreren Wahlregeln: „A“, „B“." in texte
    assert "WN steht in Jahrgang 6 in mehreren Wahlregeln: „A“, „B“." in texte


def test_hinweise_eines_fachs():
    regeln = [Wahlregel("A", "5-6", "Re, WN", 1), Wahlregel("B", "6-7", "WN, Re", 1)]
    texte = hinweise(_faecher(), regeln, fach="werte und normen")
    assert texte == [
        "Werte und Normen ist in Jahrgang 8–11 Wahlpflicht, aber keine Wahlregel nennt es dort.",
        "WN steht in Jahrgang 6 in mehreren Wahlregeln: „A“, „B“.",
    ]


# ── Die Datei ───────────────────────────────────────────────────────────────


def test_beide_blaetter_kommen_zurueck_wie_eingetragen(tmp_path, stand):
    angaben = [
        Fachangabe("Religion", kuerzel="Re", aufgabenfeld="B", fkl_name="Anna Beispiel",
                   fkl_kuerzel="Bsp", status=_alle(WAHLPFLICHT, *range(5, 14)), bemerkung="ev."),
        Fachangabe("Gesundheit/Ernährung", kuerzel="GE", status=_status(j6=WAHLPFLICHT)),
    ]
    regeln = [Wahlregel("2. FS oder GE+DS", "6-10", "Fr, La, GE & DS", 1, None, "ab 6")]
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, setze_faecher(stand, angaben=angaben, regeln=[]))
    gelesen = lies_datei(pfad)
    # Ungeprüft gespeichert (Excel), auch wenn Fr und La noch fehlen.
    schreibe_datei(pfad, Buchplanung(**{**gelesen.__dict__, "wahlregeln": tuple(regeln)}))
    gelesen = lies_datei(pfad)
    assert gelesen.fachangaben == tuple(angaben)
    assert gelesen.wahlregeln == tuple(regeln)

    wb = load_workbook(pfad)
    ws = wb["Fächer"]
    assert [z.value for z in ws[1]][:7] == [
        "Kürzel", "Fach", "Aufgabenfeld", "Fachkonferenzleitung",
        "Fachkonferenzleitung Kürzel", "Jg. 5", "Jg. 6"]
    # Jede Jahrgangsspalte hat die Auswahl, auch unter den Fächern.
    auswahl = ws.data_validations.dataValidation
    assert len(auswahl) == 1
    assert str(auswahl[0].sqref) == "F2:N203"
    assert wb["Wahlregeln"]["B2"].number_format == "@"


def test_eine_aeltere_datei_ohne_die_blaetter_ist_lesbar(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    del wb["Fächer"]
    del wb["Wahlregeln"]
    wb.save(pfad)
    gelesen = lies_datei(pfad)
    assert (gelesen.fachangaben, gelesen.wahlregeln) == ((), ())


def test_excel_macht_aus_5_10_ein_datum_und_aus_11_eine_zahl(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    ws = wb["Wahlregeln"]
    ws.append(["A", datetime(2026, 10, 5), "Re", 1])
    ws.append(["B", 11, "Re", "1"])
    wb.save(pfad)
    regeln = lies_datei(pfad).wahlregeln
    assert [(r.jahrgaenge, r.mindestens) for r in regeln] == [("5-10", 1), ("11", 1)]


def test_ein_leeres_fach_steht_auf_beiden_blaettern(tmp_path, stand):
    """Das Fach auf „Fächer“, seine Bestätigung auf „Fächer & Jahrgang“."""
    leer, _ = bestaetige_fach(fuege_fach_hinzu(stand, fach="Kunst"), fach="Kunst",
                              kuerzel="ABC", datum=date(2026, 9, 3))
    assert leer.fachangaben == (Fachangabe("Kunst"),)
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, leer)
    gelesen = lies_datei(pfad)
    assert gelesen.leere_faecher == (Fachzeile("Kunst", "ABC", date(2026, 9, 3)),)
    assert gelesen.fachangaben == (Fachangabe("Kunst"),)


def test_eine_aeltere_leere_fachzeile_kommt_auf_faecher(tmp_path, stand):
    """Bis 2026-12-15 stand ein Fach ohne Buch als Zeile ohne ISBN auf „Fächer &
    Jahrgang“, mit seiner Bestätigung."""
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    del wb["Fächer"]
    ws = wb["Fächer & Jahrgang"]
    ws.cell(1, ws.max_column + 1, "Fachlistenbestätigung Kürzel")
    ws.append([None, "Kunst"] + [None] * (ws.max_column - 3) + ["ABC"])
    wb.save(pfad)
    gelesen = lies_datei(pfad)
    assert gelesen.fachangaben == (Fachangabe("Kunst"),)
    assert gelesen.leere_faecher == (Fachzeile("Kunst", "ABC"),)
    # Danach steht beides auf „Fächer“.
    schreibe_datei(pfad, gelesen)
    assert lies_datei(pfad).leere_faecher == (Fachzeile("Kunst", "ABC"),)
    assert [z.value for z in load_workbook(pfad)["Fächer & Jahrgang"]["B"][1:]] == ["Religion"]


def test_ein_fach_nur_auf_faecher_bekommt_eine_fachzeile(tmp_path, stand):
    """In Excel nachgetragen: das Fach gibt es dann wie nach „Fach hinzufügen“."""
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    wb["Fächer"].append(["Sp", "Sport"])
    wb.save(pfad)
    gelesen = lies_datei(pfad)
    assert gelesen.leere_faecher == (Fachzeile("Sport"),)
    assert "Sport" in gelesen.faecher


def test_kopie_ins_naechste_jahr_nimmt_faecher_und_regeln_mit(stand):
    mit = setze_faecher(stand, angaben=_faecher(),
                        regeln=[Wahlregel("Religion/WuN", "5-11", "Re, WN", 1, 1)])
    kopie = kopiere_vorjahr(mit, schuljahr="2027/2028", abgelehnte_mitnehmen=False,
                            heute=date(2027, 6, 1))
    assert (kopie.fachangaben, kopie.wahlregeln) == (mit.fachangaben, mit.wahlregeln)
    abgeglichen = zusammenfuehren(mit, Schnappschuss(
        schuljahr="2026/2027", vorjahr="2025/2026", stand=date(2026, 9, 20), buecher=()))
    assert (abgeglichen.fachangaben, abgeglichen.wahlregeln) == (mit.fachangaben,
                                                                 mit.wahlregeln)


# ── Fächer bearbeiten ───────────────────────────────────────────────────────


def test_alle_faecher_neue_ohne_buch_bekommen_ihre_fachzeile(stand):
    neu = setze_faecher(stand, angaben=_faecher(), regeln=[])
    assert [a.fach for a in neu.fachangaben] == ["Religion", "Werte und Normen", "Informatik"]
    # Religion hat ein Buch, die beiden anderen nicht.
    assert [z.fach for z in neu.leere_faecher] == ["Werte und Normen", "Informatik"]


def test_ohne_seine_zeile_ist_ein_leeres_fach_weg_eines_mit_buch_nicht(stand):
    mit = setze_faecher(stand, angaben=_faecher(), regeln=[])
    ohne = setze_faecher(mit, angaben=[], regeln=[])
    assert ohne.fachangaben == ()
    assert ohne.leere_faecher == ()
    assert ohne.faecher == ("Religion",)


def test_eine_leere_zeile_eines_fachs_mit_buch_wird_nicht_gespeichert(stand):
    neu = setze_faecher(stand, angaben=[Fachangabe("Religion")], regeln=[])
    assert neu.fachangaben == ()


def test_ein_anders_geschriebenes_fach_wird_abgelehnt(stand):
    with pytest.raises(UngueltigeEingabe, match="Das Fach Religion gibt es schon"):
        setze_faecher(stand, angaben=[Fachangabe("religion")], regeln=[])
    with pytest.raises(UngueltigeEingabe, match="Das Fach Musik gibt es schon"):
        setze_faecher(stand, angaben=[Fachangabe("MUSIK")], regeln=[], vorhandene=["Musik"])


def test_mit_einem_fehler_wird_nichts_gespeichert(stand):
    with pytest.raises(UngueltigeEingabe, match="Die Kürzel Ch, Bi stehen bei keinem Fach"):
        setze_faecher(stand, angaben=_faecher(), regeln=[Wahlregel("NW", "11", "Ch, Bi", 1)])


def test_ein_neues_kuerzel_aendert_sich_in_den_regeln_mit(stand):
    mit = setze_faecher(stand, angaben=_faecher(),
                        regeln=[Wahlregel("Religion/WuN", "5-11", "Re, WN", 1, 1)])
    angaben = [Fachangabe("Religion", kuerzel="Rel", status=mit.fachangaben[0].status),
               *mit.fachangaben[1:]]
    neu = setze_faecher(mit, angaben=angaben, regeln=mit.wahlregeln)
    assert neu.wahlregeln[0].optionen == "Rel, WN"


def test_leerzeichen_am_rand_fallen_weg(stand):
    neu = setze_faecher(stand, angaben=[Fachangabe("  Darstellendes   Spiel ", kuerzel=" DS ")],
                        regeln=[Wahlregel(" DS ", " 5 ", " DS ", 1)])
    assert neu.fachangaben == (Fachangabe("Darstellendes Spiel", kuerzel="DS"),)
    assert neu.wahlregeln == (Wahlregel("DS", "5", "DS", 1),)


# ── Fach bearbeiten ─────────────────────────────────────────────────────────


def test_ein_fach_ersetzt_nur_die_regeln_die_es_nennen(stand):
    mit = setze_faecher(stand, angaben=_faecher(), regeln=[
        Wahlregel("Informatik", "11", "Inf", 1),
        Wahlregel("Religion/WuN", "5-11", "Re, WN", 1, 1),
        Wahlregel("Andere", "12", "WN", 1),
    ])
    angabe = Fachangabe("Religion", kuerzel="Re", aufgabenfeld="B",
                        status=_alle(WAHLPFLICHT, *range(5, 13)))
    neu = setze_fachangabe(mit, fach="Religion", angabe=angabe,
                           regeln=[Wahlregel("Religion/WuN", "5-12", "Re, WN", 1, 1)])
    assert neu.fachangabe("Religion") == angabe
    # An derselben Stelle wie vorher.
    assert [r.name for r in neu.wahlregeln] == ["Informatik", "Religion/WuN", "Andere"]
    assert neu.wahlregeln[1].jahrgaenge == "5-12"


def test_ein_fach_ohne_zeile_bekommt_eine(stand):
    angabe = Fachangabe("Religion", kuerzel="Re")
    neu = setze_fachangabe(stand, fach="Religion", angabe=angabe, regeln=[])
    assert neu.fachangaben == (angabe,)
    with pytest.raises(UngueltigeEingabe, match="kommt in dieser Datei als Fach nicht vor"):
        setze_fachangabe(stand, fach="Physik", angabe=Fachangabe("Physik"), regeln=[])


def test_ein_fehler_einer_anderen_regel_haelt_das_fach_nicht_auf(stand):
    kaputt = Buchplanung(**{**setze_faecher(stand, angaben=_faecher(), regeln=[]).__dict__,
                            "wahlregeln": (Wahlregel("Kaputt", "5-15", "Inf", 1),)})
    neu = setze_fachangabe(kaputt, fach="Religion", angabe=Fachangabe("Religion", kuerzel="Re"),
                           regeln=[Wahlregel("Religion/WuN", "5", "Re, WN", 1)])
    assert [r.name for r in neu.wahlregeln] == ["Kaputt", "Religion/WuN"]
    # Der Name einer anderen Regel ist aber vergeben.
    with pytest.raises(UngueltigeEingabe, match="„Kaputt“ steht zweimal da"):
        setze_fachangabe(kaputt, fach="Religion", angabe=Fachangabe("Religion", kuerzel="Re"),
                         regeln=[Wahlregel("Kaputt", "5", "Re", 1)])


def test_das_kuerzel_eines_fachs_aendert_sich_in_seinen_regeln_mit(stand):
    mit = setze_faecher(stand, angaben=_faecher(),
                        regeln=[Wahlregel("Religion/WuN", "5-11", "Re, WN", 1, 1)])
    neu = setze_fachangabe(mit, fach="Religion", angabe=Fachangabe("Religion", kuerzel="Rel"),
                           regeln=mit.wahlregeln)
    assert neu.wahlregeln[0].optionen == "Rel, WN"


# ── Die Fachlistenbestätigung, einmal je Fach ───────────────────────────────


def test_die_bestaetigung_steht_einmal_je_fach_auf_faecher(tmp_path, stand):
    from dataclasses import replace

    from buecherlisten.planung import bestaetigung_der_liste

    bestaetigt, _ = bestaetige_fach(stand, fach="Religion", kuerzel="ABC",
                                    datum=date(2026, 9, 3))
    assert bestaetigung_der_liste(bestaetigt, "Religion") == ("ABC", date(2026, 9, 3))
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, bestaetigt)
    # Religion hat sonst nichts auf „Fächer“: die Bestätigung bekommt eine Zeile.
    gelesen = lies_datei(pfad)
    assert gelesen.fachangaben == (Fachangabe("Religion"),)
    assert gelesen.planungszeile(RELI, "Religion", 5).kuerzel == "ABC"
    assert [z.value for z in load_workbook(pfad)["Fächer"]["B"][1:]] == ["Religion"]

    # Aus der Zeit je Zeile: zwei Kürzel - es gilt die jüngste Bestätigung.
    zweite = replace(bestaetigt.planung[0], jahrgang=6, kuerzel="XY", datum=date(2026, 10, 1))
    gemischt = Buchplanung(**{**bestaetigt.__dict__,
                              "planung": bestaetigt.planung + (zweite,)})
    assert bestaetigung_der_liste(gemischt, "Religion") == ("XY", date(2026, 10, 1))
    # Teils bestätigt: nichts.
    offen = Buchplanung(**{**bestaetigt.__dict__, "planung": bestaetigt.planung + (
        replace(zweite, kuerzel="", datum=None),)})
    assert bestaetigung_der_liste(offen, "Religion") == ("", None)
