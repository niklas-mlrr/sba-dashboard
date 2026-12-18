"""Fächer und Wahlregeln (Vorgabe vom 2026-12-15): die Blätter ``Fächer`` und
``Wahlregeln``, ihre Prüfung und die beiden Menüs zum Bearbeiten."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pytest
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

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


def _status(**je_jahrgang: str) -> tuple[tuple[int, str], ...]:
    """j5="Pflicht", j11="Wahlpflicht" … → die Paare (Jahrgang, Status)."""
    return tuple((int(name[1:]), wert) for name, wert in je_jahrgang.items())


def _alle(status: str, *jahrgaenge: int) -> tuple[tuple[int, str], ...]:
    return tuple((j, status) for j in jahrgaenge)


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
    assert Fachangabe("Deutsch", status=((7, "wp"), (5, "p"), (6, ""))).status == (
        (5, PFLICHT), (7, WAHLPFLICHT))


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
    texte = [t for _, t in fehler(_faecher(), [Wahlregel("R", "5-11", "Re, WN", 3)])]
    assert texte == ["Wahlregel „R“: mindestens 3, aber es gibt nur 2 Optionen."]


def test_status_und_regeln_muessen_zusammenpassen():
    """Wahlpflicht ohne Regel und ein Fach in einer Regel, das dort nicht
    Wahlpflicht ist, sind Fehler - und gehören dem Fach."""
    regeln = [
        Wahlregel("Religion/WuN", "5-10", "Re, WN", 1, 1),
        Wahlregel("Informatik 11", "11", "Inf, Re", 1),
    ]
    assert fehler(_faecher(), regeln) == [
        # Jahrgang 11: für WN steht keine Regel, für Re schon.
        (("fach", "Werte und Normen"),
         "Werte und Normen ist in Jahrgang 11 Wahlpflicht, aber keine Wahlregel nennt es dort."),
        (("fach", "Informatik"),
         "Wahlregel „Informatik 11“: Informatik ist in Jahrgang 11 nicht Wahlpflicht."),
    ]
    assert hinweise(_faecher(), regeln) == []


def test_ein_fach_in_zwei_regeln_desselben_jahrgangs():
    regeln = [Wahlregel("A", "5-6", "Re, WN", 1), Wahlregel("B", "6-11", "WN, Re", 1)]
    texte = hinweise(_faecher(), regeln)
    assert "Re steht in Jahrgang 6 in mehreren Wahlregeln: „A“, „B“." in texte
    assert "WN steht in Jahrgang 6 in mehreren Wahlregeln: „A“, „B“." in texte
    assert hinweise(_faecher(), regeln, fach="werte und normen") == [
        "WN steht in Jahrgang 6 in mehreren Wahlregeln: „A“, „B“."]
    assert [t for _, t in fehler(_faecher(), regeln)] == []


# ── Wahl zwischen Büchern eines Fachs ───────────────────────────────────────

_EN_A = "978-3-06-000001-0"
_EN_B = "9783060000027"
_BUECHER = {
    "9783060000010": frozenset({("Englisch", 11)}),
    "9783060000027": frozenset({("Englisch", 11), ("Englisch", 12)}),
}


def test_eine_regel_ueber_isbns_regelt_das_fach_ihrer_buecher():
    angaben = [Fachangabe("Englisch", kuerzel="En", status=_status(j11=WAHLPFLICHT))]
    regeln = [Wahlregel("Englisch 11", "11", f"{_EN_A}, {_EN_B}", 1, 1)]
    assert fehler(angaben, regeln, _BUECHER) == []


def test_eine_isbn_muss_in_den_jahrgaengen_der_regel_stehen():
    angaben = [Fachangabe("Englisch", kuerzel="En", status=_status(j11=WAHLPFLICHT,
                                                                   j12=WAHLPFLICHT))]
    regeln = [Wahlregel("Englisch", "11-12", f"{_EN_A}, {_EN_B}, 9783060000034", 1, 1)]
    texte = [t for _, t in fehler(angaben, regeln, _BUECHER)]
    assert f"Wahlregel „Englisch“: Das Buch {_EN_A} steht in diesem Schuljahr nicht in " \
           "Jahrgang 12." in texte
    assert "Wahlregel „Englisch“: Die ISBN 9783060000034 ist kein Buch dieser Datei." in texte


def test_ein_buch_eines_fachs_ohne_wahlpflicht_ist_ein_fehler():
    angaben = [Fachangabe("Englisch", kuerzel="En", status=_status(j11=PFLICHT))]
    regeln = [Wahlregel("Englisch 11", "11", f"{_EN_A}, {_EN_B}", 1, 1)]
    assert fehler(angaben, regeln, _BUECHER) == [(
        ("fach", "Englisch"),
        "Wahlregel „Englisch 11“: Englisch ist in Jahrgang 11 nicht Wahlpflicht.")]
    # Dieselbe ISBN, anders geschrieben, ist dieselbe Option.
    doppelt = [Wahlregel("Englisch 11", "11", f"{_EN_B}, 978-3-06-000002-7", 1, 1)]
    assert any("mehr als einmal" in t for _, t in fehler(angaben, doppelt, _BUECHER))


def test_eine_korrigierte_isbn_aendert_sich_in_den_regeln_mit():
    from buecherlisten.planung import ersetze_isbn
    from buecherlisten.planung.faecher import benenne_isbn_um

    assert benenne_isbn_um(f"{_EN_A} , La", "9783060000010", "9783060000041") == \
        "9783060000041 , La"
    stand = zusammenfuehren(None, Schnappschuss(
        schuljahr="2026/2027", vorjahr="2025/2026", stand=date(2026, 9, 19),
        buecher=(Buch(isbn=RELI, titel="Moment mal! 1", verlag="Klett",
                      kombinationen=(("Religion", 5),), leihbar_paare=(("Religion", 5),)),),
    ))
    stand = Buchplanung(**{**stand.__dict__, "wahlregeln": (
        Wahlregel("Reli", "5", f"{RELI}", 1),)})
    neu = ersetze_isbn(stand, alt=RELI, neu="9783161484100")
    assert neu.wahlregeln[0].optionen == "9783161484100"


# ── Die Datei ───────────────────────────────────────────────────────────────


def test_beide_blaetter_kommen_zurueck_wie_eingetragen(tmp_path, stand):
    angaben = [
        Fachangabe("Religion", kuerzel="Re", aufgabenfeld="B", fkl_kuerzel="Bsp",
                   status=_alle(WAHLPFLICHT, *range(5, 14)), bemerkung="ev."),
        Fachangabe("Gesundheit/Ernährung", kuerzel="GE", status=_status(j6=WAHLPFLICHT)),
    ]
    regeln = [Wahlregel("2. FS oder GE+DS", "6-10", "Fr, La, GE & DS", 1, None, "ab 6")]
    pfad = tmp_path / "planung.xlsx"
    # Ungeprüft gespeichert (wie aus Excel), auch wenn Fr und La noch fehlen.
    schreibe_datei(pfad, Buchplanung(**{**stand.__dict__, "fachangaben": tuple(angaben),
                                        "wahlregeln": tuple(regeln)}))
    gelesen = lies_datei(pfad)
    # Auf dem Blatt stehen die Fächer nach Fach, nicht in der Reihenfolge der Eingabe.
    assert gelesen.fachangaben == tuple(reversed(angaben))
    assert gelesen.wahlregeln == tuple(regeln)

    wb = load_workbook(pfad)
    ws = wb["Fächer"]
    assert [z.value for z in ws[1]][:6] == [
        "Kürzel", "Fach", "Aufgabenfeld", "Fachkonferenzleitung Kürzel", "Jg. 5", "Jg. 6"]
    # Jede Jahrgangsspalte hat die Auswahl, auch unter den Fächern.
    auswahl = ws.data_validations.dataValidation
    assert len(auswahl) == 1
    assert str(auswahl[0].sqref) == "E2:M203"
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

_RELI_REGEL = Wahlregel("Religion/WuN", "5-11", "Re, WN", 1, 1)


def _wie_aus_excel(stand: Buchplanung, angaben: list[Fachangabe],
                   regeln: list[Wahlregel]) -> Buchplanung:
    """Ungeprüft, wie es in Excel eingetragen sein kann."""
    return Buchplanung(**{**stand.__dict__, "fachangaben": tuple(angaben),
                          "wahlregeln": tuple(regeln)})


def test_alle_faecher_neue_ohne_buch_bekommen_ihre_fachzeile(stand):
    neu = setze_faecher(stand, angaben=_faecher(), regeln=[_RELI_REGEL])
    assert [a.fach for a in neu.fachangaben] == ["Religion", "Werte und Normen", "Informatik"]
    # Religion hat ein Buch, die beiden anderen nicht.
    assert [z.fach for z in neu.leere_faecher] == ["Werte und Normen", "Informatik"]


def test_ohne_seine_zeile_ist_ein_leeres_fach_weg_eines_mit_buch_nicht(stand):
    mit = setze_faecher(stand, angaben=_faecher(), regeln=[_RELI_REGEL])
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


# ── Umbenennen und Löschen: nur ein Fach ohne Bücher ─────────────────────────


def test_ein_fach_ohne_buch_laesst_sich_umbenennen_samt_bestaetigung(stand):
    leer, _ = bestaetige_fach(fuege_fach_hinzu(stand, fach="Kunst"), fach="Kunst",
                              kuerzel="ABC", datum=date(2026, 9, 3))
    leer = setze_faecher(leer, angaben=[Fachangabe("Kunst", kuerzel="Ku")], regeln=[])
    status = _status(j5=WAHLPFLICHT)
    regel = Wahlregel("Kunst/Musik", "5", "Ku, Mu", 1, 1)
    neu = setze_faecher(leer, angaben=[
        Fachangabe(" Kunst  und Design ", kuerzel="Ku", status=status),
        Fachangabe("Musik", kuerzel="Mu", status=status)], regeln=[regel],
        umbenannt=[("Kunst", "Kunst und Design")])
    assert [a.fach for a in neu.fachangaben] == ["Kunst und Design", "Musik"]
    assert neu.leere_faecher[0] == Fachzeile("Kunst und Design", "ABC", date(2026, 9, 3))
    assert "Kunst" not in neu.faecher
    # Die Regel nennt das Kürzel - sie bleibt, wie sie ist.
    assert neu.wahlregeln == (regel,)


def test_umbenennen_nur_gross_klein_geht_auch(stand):
    leer = fuege_fach_hinzu(stand, fach="kunst")
    neu = setze_faecher(leer, angaben=[Fachangabe("Kunst")], regeln=[],
                        umbenannt=[("kunst", "Kunst")])
    assert [z.fach for z in neu.leere_faecher] == ["Kunst"]


def test_ein_fach_mit_buch_laesst_sich_nicht_umbenennen(stand):
    with pytest.raises(UngueltigeEingabe, match="Religion hat Bücher .* nicht umbenennen"):
        setze_faecher(stand, angaben=[Fachangabe("Ethik")], regeln=[],
                      umbenannt=[("Religion", "Ethik")])


def test_ein_fach_aus_iserv_laesst_sich_weder_umbenennen_noch_loeschen(stand):
    leer = fuege_fach_hinzu(stand, fach="Kunst")
    with pytest.raises(UngueltigeEingabe, match="Kunst hat Bücher .* nicht umbenennen"):
        setze_faecher(leer, angaben=[Fachangabe("Design")], regeln=[],
                      vorhandene=["Kunst"], umbenannt=[("Kunst", "Design")])
    with pytest.raises(UngueltigeEingabe, match="Kunst hat Bücher in IServ .* nicht löschen"):
        setze_faecher(leer, angaben=[], regeln=[], vorhandene=["Kunst"])
    # Ohne IServ ist es weg.
    assert setze_faecher(leer, angaben=[], regeln=[]).leere_faecher == ()


def test_umbenennen_auf_ein_anderes_fach_wird_abgelehnt(stand):
    leer = fuege_fach_hinzu(stand, fach="Kunst")
    with pytest.raises(UngueltigeEingabe, match="Das Fach Religion gibt es schon"):
        setze_faecher(leer, angaben=[Fachangabe("religion")], regeln=[],
                      umbenannt=[("Kunst", "religion")])
    with pytest.raises(UngueltigeEingabe, match="kommt in dieser Datei als Fach nicht vor"):
        setze_faecher(leer, angaben=[Fachangabe("Musik")], regeln=[],
                      umbenannt=[("Sport", "Musik")])


def test_auf_einen_leeren_namen_umbenannt_sagt_der_fehler(stand):
    leer = fuege_fach_hinzu(stand, fach="Kunst")
    with pytest.raises(UngueltigeEingabe, match="Ein Fach hat keinen Namen"):
        setze_faecher(leer, angaben=[Fachangabe("", kuerzel="Ku")], regeln=[],
                      umbenannt=[("Kunst", "")])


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


def test_vor_dem_druck_brauchen_die_genannten_faecher_kuerzel_und_leitung(stand):
    with pytest.raises(UngueltigeEingabe, match="Kürzel der Fachkonferenzleitung bei Religion"):
        setze_faecher(stand, angaben=_faecher(), regeln=[_RELI_REGEL], pflicht=["Religion"])
    angaben = [replace(_faecher()[0], fkl_kuerzel="Fkl"), *_faecher()[1:]]
    neu = setze_faecher(stand, angaben=angaben, regeln=[_RELI_REGEL], pflicht=["Religion"])
    assert neu.fachangabe("Religion").fkl_kuerzel == "Fkl"


def test_eine_leere_zeile_eines_fachs_aus_iserv_kommt_nicht_auf_faecher(stand):
    neu = setze_faecher(stand, angaben=[*_faecher(), Fachangabe("Physik")],
                        regeln=[_RELI_REGEL], vorhandene=["Physik"])
    assert neu.fachangabe("Physik") is None


def test_leerzeichen_am_rand_fallen_weg(stand):
    neu = setze_faecher(stand, angaben=[Fachangabe("  Darstellendes   Spiel ", kuerzel=" DS ",
                                                   status=_status(j5=WAHLPFLICHT))],
                        regeln=[Wahlregel(" DS ", " 5 ", " DS ", 1)])
    assert neu.fachangaben == (Fachangabe("Darstellendes Spiel", kuerzel="DS",
                                          status=_status(j5=WAHLPFLICHT)),)
    assert neu.wahlregeln == (Wahlregel("DS", "5", "DS", 1),)


# ── Fach bearbeiten ─────────────────────────────────────────────────────────


def test_ein_fach_ersetzt_nur_die_regeln_die_es_nennen(stand):
    # Die beiden anderen Regeln passen nicht zu Informatik und WN - das hält
    # Religion nicht auf.
    mit = _wie_aus_excel(stand, _faecher(), [
        Wahlregel("Informatik", "11", "Inf", 1),
        _RELI_REGEL,
        Wahlregel("Andere", "12", "WN", 1),
    ])
    angabe = Fachangabe("Religion", kuerzel="Re", aufgabenfeld="B", fkl_kuerzel="Fkl",
                        status=_alle(WAHLPFLICHT, *range(5, 13)))
    neu = setze_fachangabe(mit, fach="Religion", angabe=angabe,
                           regeln=[Wahlregel("Religion/WuN", "5-12", "Re, WN", 1, 1)])
    assert neu.fachangabe("Religion") == angabe
    # An derselben Stelle wie vorher.
    assert [r.name for r in neu.wahlregeln] == ["Informatik", "Religion/WuN", "Andere"]
    assert neu.wahlregeln[1].jahrgaenge == "5-12"


def test_ein_fach_ohne_zeile_bekommt_eine(stand):
    angabe = Fachangabe("Religion", kuerzel="Re", fkl_kuerzel="Fkl")
    neu = setze_fachangabe(stand, fach="Religion", angabe=angabe, regeln=[])
    assert neu.fachangaben == (angabe,)
    physik = Fachangabe("Physik", kuerzel="Ph", fkl_kuerzel="Fkl")
    with pytest.raises(UngueltigeEingabe, match="kommt in dieser Datei als Fach nicht vor"):
        setze_fachangabe(stand, fach="Physik", angabe=physik, regeln=[])


def test_ein_fach_nur_aus_iserv_kommt_auf_faecher(stand):
    """IServ hat das Fach erst nach dem Anlegen bekommen: die Datei kennt es noch nicht."""
    physik = Fachangabe("Physik", kuerzel="Ph", fkl_kuerzel="Fkl")
    neu = setze_fachangabe(stand, fach="Physik", angabe=physik, regeln=[],
                           vorhandene=["Physik"])
    assert neu.fachangabe("Physik") == physik
    assert "Physik" in neu.faecher


def test_ein_fach_braucht_kuerzel_und_leitung(stand):
    with pytest.raises(UngueltigeEingabe, match="Es fehlt das Kürzel bei Religion. Es fehlt "
                                                "das Kürzel der Fachkonferenzleitung bei Religion."):
        setze_fachangabe(stand, fach="Religion", angabe=Fachangabe("Religion"), regeln=[])
    with pytest.raises(UngueltigeEingabe, match="^Es fehlt das Kürzel der Fachkonferenz"):
        setze_fachangabe(stand, fach="Religion", angabe=Fachangabe("Religion", kuerzel="Re"),
                         regeln=[])


def test_ein_fehler_einer_anderen_regel_haelt_das_fach_nicht_auf(stand):
    kaputt = _wie_aus_excel(stand, _faecher(), [Wahlregel("Kaputt", "5-15", "Inf", 1)])
    religion = Fachangabe("Religion", kuerzel="Re", fkl_kuerzel="Fkl",
                          status=_status(j5=WAHLPFLICHT))
    neu = setze_fachangabe(kaputt, fach="Religion", angabe=religion,
                           regeln=[Wahlregel("Religion/WuN", "5", "Re, WN", 1)])
    assert [r.name for r in neu.wahlregeln] == ["Kaputt", "Religion/WuN"]
    # Der Name einer anderen Regel ist aber vergeben.
    with pytest.raises(UngueltigeEingabe, match="„Kaputt“ steht zweimal da"):
        setze_fachangabe(kaputt, fach="Religion", angabe=religion,
                         regeln=[Wahlregel("Kaputt", "5", "Re", 1)])


def test_ein_widerspruch_am_eigenen_fach_haelt_es_auf(stand):
    with pytest.raises(UngueltigeEingabe, match="Religion ist in Jahrgang 6–11 Wahlpflicht"):
        setze_fachangabe(stand, fach="Religion",
                         angabe=replace(_faecher()[0], fkl_kuerzel="Fkl"),
                         regeln=[Wahlregel("Religion/WuN", "5", "Re, WN", 1)])


def test_das_kuerzel_eines_fachs_aendert_sich_in_seinen_regeln_mit(stand):
    mit = setze_faecher(stand, angaben=_faecher(),
                        regeln=[Wahlregel("Religion/WuN", "5-11", "Re, WN", 1, 1)])
    neu = setze_fachangabe(mit, fach="Religion",
                           angabe=Fachangabe("Religion", kuerzel="Rel", fkl_kuerzel="Fkl",
                                             status=mit.fachangaben[0].status),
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


# ── Die Jahrgangsspalten ────────────────────────────────────────────────────


def test_ein_bereich_meint_nur_die_jahrgaenge_die_es_gibt():
    assert lies_jahrgaenge("5-9", (5, 7, 9, 11)) == (5, 7, 9)
    with pytest.raises(FalscheAngabe, match="es gibt nur die Jahrgänge 5, 7, 9, 11"):
        lies_jahrgaenge("6", (5, 7, 9, 11))


def test_jahrgaenge_muessen_moeglich_und_einzeln_sein():
    from buecherlisten.planung.faecher import fehler_der_jahrgaenge

    assert fehler_der_jahrgaenge((5, 6, 7)) == []
    assert fehler_der_jahrgaenge((0, 5, 5, 14)) == [
        "Jahrgang 0, 14 gibt es nicht; möglich sind 1–13.",
        "Jahrgang 5 steht zweimal da."]


def test_die_spalten_des_blatts_sind_die_jahrgaenge(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    mit = setze_faecher(stand, angaben=[Fachangabe("Religion", kuerzel="Re",
                                                   status=_status(j4=PFLICHT, j6=PFLICHT))],
                        regeln=[], jahrgaenge=[6, 4])
    assert mit.jahrgangsspalten == (4, 6)
    schreibe_datei(pfad, mit)
    kopf = [z.value for z in load_workbook(pfad)["Fächer"][1]]
    assert [k for k in kopf if k and k.startswith("Jg.")] == ["Jg. 4", "Jg. 6"]
    gelesen = lies_datei(pfad)
    assert gelesen.jahrgangsspalten == (4, 6)
    assert gelesen.fachangabe("Religion").status == ((4, PFLICHT), (6, PFLICHT))

    # In Excel eine Spalte dazu: sie ist ein Jahrgang.
    wb = load_workbook(pfad)
    ws = wb["Fächer"]
    ws.cell(1, ws.max_column + 1, "Jg. 12")
    wb.save(pfad)
    assert lies_datei(pfad).jahrgangsspalten == (4, 6, 12)


def test_ohne_blatt_gelten_die_jahrgaenge_5_bis_13(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    del wb["Fächer"]
    wb.save(pfad)
    assert lies_datei(pfad).jahrgangsspalten == tuple(range(5, 14))


def test_eine_geloeschte_spalte_nimmt_ihre_status_mit(stand):
    mit = setze_faecher(stand, angaben=[Fachangabe("Religion", kuerzel="Re",
                                                   status=_status(j5=PFLICHT, j13=PFLICHT))],
                        regeln=[])
    ohne = setze_faecher(mit, angaben=mit.fachangaben, regeln=[], jahrgaenge=range(5, 13))
    assert ohne.fachangabe("Religion").status == ((5, PFLICHT),)
    assert ohne.jahrgangsspalten == tuple(range(5, 13))


def test_eine_regel_mit_geloeschtem_jahrgang_haelt_auf(stand):
    with pytest.raises(UngueltigeEingabe, match="es gibt nur die Jahrgänge 5–12"):
        setze_faecher(stand, angaben=_faecher(), regeln=[_RELI_REGEL, Wahlregel(
            "Oberstufe", "13", "Re", 1)], jahrgaenge=range(5, 13))
    with pytest.raises(UngueltigeEingabe, match="Jahrgang 14 gibt es nicht"):
        setze_faecher(stand, angaben=[], regeln=[], jahrgaenge=[5, 14])


# ── Excel-Tabellen (Vorgabe vom 2026-12-18) ─────────────────────────────────


_TABELLEN = {"Buchreihen": "Buchreihen", "Fächer & Jahrgang": "FaecherJahrgang",
             "Rücklage": "Ruecklage", "Fächer": "Faecher", "Wahlregeln": "Wahlregeln"}


def _tabellen(pfad) -> dict[str, dict[str, str]]:
    wb = load_workbook(pfad)
    return {ws.title: {name: str(ref) for name, ref in ws.tables.items()} for ws in wb}


def test_jedes_blatt_ausser_info_ist_eine_tabelle_so_gross_wie_sein_inhalt(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, _wie_aus_excel(stand, _faecher(), [_RELI_REGEL]))
    wb = load_workbook(pfad)
    for blatt, name in _TABELLEN.items():
        ws = wb[blatt]
        assert list(ws.tables) == [name], blatt
        tabelle = ws.tables[name]
        # Genau Kopf und Zeilen; ohne Zeilen eine leere (Excel verlangt eine).
        assert tabelle.ref == f"A1:{get_column_letter(ws.max_column)}{ws.max_row}", blatt
        assert ws.max_row >= 2
        assert not tabelle.tableStyleInfo.showRowStripes
        # Die Filter hat die Tabelle, nicht das Blatt.
        assert ws.auto_filter.ref is None
    assert wb["Info"].tables == {}
    assert wb["Fächer"].tables["Faecher"].ref.endswith("4")       # drei Fächer
    assert wb["Rücklage"].tables["Ruecklage"].ref.endswith("2")    # keine Rücklage
    assert all(zelle.value is None for zelle in wb["Rücklage"][2])


def test_die_tabelle_schrumpft_und_was_wegfaellt_ist_geloescht(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, _wie_aus_excel(stand, _faecher(), [_RELI_REGEL]))
    # In Excel unter die Tabelle geschrieben, auch eine Formel.
    wb = load_workbook(pfad)
    wb["Fächer"]["B6"] = "=B2"
    wb["Fächer"]["Q4"] = "=SUMME(B2:B4)"
    wb.save(pfad)
    schreibe_datei(pfad, _wie_aus_excel(stand, _faecher()[:1], []))
    wb = load_workbook(pfad)
    ws = wb["Fächer"]
    assert dict(ws.tables.items()) == {"Faecher": f"A1:{get_column_letter(ws.max_column)}2"}
    assert [z.value for z in ws["B"][1:]] == ["Religion"]
    assert ws.max_row == 2
    assert all(zelle.value is None for zeile in ws.iter_rows(min_row=3) for zelle in zeile)
    # Keine Regel mehr: eine leere Zeile.
    assert str(wb["Wahlregeln"].tables["Wahlregeln"].ref).endswith("2")
    # Wiederholt geschrieben bleibt es eine Tabelle je Blatt, mit demselben Namen.
    assert {blatt: list(namen) for blatt, namen in _tabellen(pfad).items()} == {
        **{blatt: [name] for blatt, name in _TABELLEN.items()}, "Info": []}


def test_ein_vergebener_tabellenname_bekommt_eine_zahl(tmp_path, stand):
    from openpyxl.worksheet.table import Table

    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    eigenes = wb.create_sheet("Eigenes")
    eigenes["A1"], eigenes["A2"] = "Kopf", "x"
    del wb["Fächer"].tables["Faecher"]
    eigenes.add_table(Table(displayName="Faecher", ref="A1:A2"))
    wb.save(pfad)
    schreibe_datei(pfad, stand)
    tabellen = _tabellen(pfad)
    assert list(tabellen["Fächer"]) == ["Faecher2"]
    assert list(tabellen["Eigenes"]) == ["Faecher"]


def test_faecher_stehen_auf_dem_blatt_nach_fach(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, _wie_aus_excel(stand, _faecher(), []))
    ws = load_workbook(pfad)["Fächer"]
    assert [z.value for z in ws["B"][1:]] == ["Informatik", "Religion", "Werte und Normen"]
