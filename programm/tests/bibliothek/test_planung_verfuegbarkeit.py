"""Erscheinen und Auslaufen einer Buchreihe beim Verlag (``verfuegbarkeit.py``).

Die Buchreihe trägt, ab wann es sie gibt und nach welchem Schuljahr nicht
mehr; daraus folgt für jede Zeile in jedem Fach: eine Einführung davor oder
danach wird abgelehnt, eine Zeile, die darüber hinaus läuft, nach dem
Schuljahr ausgemustert und genehmigt. Die Begründung ist ein fester Satz, an
dem die Regel auch erkennt, was sie zurücknehmen darf.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from buecherlisten.planung import (
    ANTRAG_ABGELEHNT,
    ANTRAG_GENEHMIGT,
    ANTRAG_OFFEN,
    SIGNATUR_SYSTEM,
    Antragsentscheidung,
    Buch,
    Buchplanung,
    Planungszeile,
    UngueltigeEingabe,
    Verfuegbarkeit,
    begruendung_auslauf,
    begruendung_erscheint,
    ersetze_isbn,
    lies_datei,
    schreibe_datei,
    setze_verfuegbarkeit,
    wende_verfuegbarkeit_an,
)

ISBN = "9783060000005"
HEUTE = date(2026, 12, 14)


def _stand(*zeilen: Planungszeile, v: Verfuegbarkeit | None = None) -> Buchplanung:
    kombinationen = tuple(sorted({(z.fach, z.jahrgang) for z in zeilen if not z.eingefuehrt_ab}))
    return Buchplanung(
        schuljahr="2026/2027", vorjahr="2025/2026",
        buecher=(Buch(isbn=ISBN, titel="Deutschbuch", verlag="Cornelsen",
                      kombinationen=kombinationen),),
        planung=zeilen, verfuegbarkeiten=(v,) if v else (),
    )


def _zeile(fach: str = "Deutsch", jahrgang: int = 5, **felder: object) -> Planungszeile:
    return Planungszeile(isbn=ISBN, fach=fach, jahrgang=jahrgang, **felder)  # type: ignore[arg-type]


def _je_jahrgang(stand: Buchplanung) -> dict[tuple[str, int, str], Planungszeile]:
    return {(z.fach, z.jahrgang, z.eingefuehrt_ab): z for z in stand.planung}


# ── Erscheinen ───────────────────────────────────────────────────────────────


def test_eine_einfuehrung_vor_dem_erscheinen_wird_abgelehnt() -> None:
    stand = wende_verfuegbarkeit_an(_stand(
        _zeile(jahrgang=7, eingefuehrt_ab="2027/2028"),
        _zeile(fach="Politik", jahrgang=8, eingefuehrt_ab="2028/2029"),
        _zeile(jahrgang=5),
        v=Verfuegbarkeit(isbn=ISBN, ab="2028/2029", ab_signatur="b.lehrer", ab_datum=HEUTE)))
    zeilen = _je_jahrgang(stand)
    frueh = zeilen[("Deutsch", 7, "2027/2028")]
    assert frueh.antrag_einfuehrung == Antragsentscheidung(
        ergebnis=ANTRAG_ABGELEHNT, signatur="b.lehrer", datum=HEUTE)
    assert frueh.begruendung_einfuehrung == begruendung_erscheint("2028/2029")
    assert frueh.begruendung_einfuehrung == (
        "Die Buchreihe erscheint laut Verlag erst zum Schuljahr 2028/2029.")
    # Ab dem Erscheinen bleibt der Antrag offen, ein eingeführter Jahrgang unberührt.
    assert zeilen[("Politik", 8, "2028/2029")].antrag_einfuehrung.status == ANTRAG_OFFEN
    assert zeilen[("Deutsch", 5, "")] == _zeile(jahrgang=5)


def test_ohne_signatur_entscheidet_das_system() -> None:
    """Aus Excel eingetragen: keine Signatur in der Spalte - dann „System“."""
    stand = wende_verfuegbarkeit_an(_stand(
        _zeile(jahrgang=7, eingefuehrt_ab="2027/2028"),
        v=Verfuegbarkeit(isbn=ISBN, ab="2028/2029")))
    assert stand.planung[0].antrag_einfuehrung.signatur == SIGNATUR_SYSTEM


def test_eine_selbst_getroffene_ablehnung_bleibt() -> None:
    eigene = Antragsentscheidung(ergebnis=ANTRAG_ABGELEHNT, signatur="mü", datum=date(2026, 10, 1))
    zeile = _zeile(jahrgang=7, eingefuehrt_ab="2027/2028", antrag_einfuehrung=eigene,
                   begruendung_einfuehrung="zu teuer")
    stand = wende_verfuegbarkeit_an(_stand(zeile, v=Verfuegbarkeit(isbn=ISBN, ab="2028/2029")))
    assert stand.planung == (zeile,)


def test_eine_genehmigte_einfuehrung_vor_dem_erscheinen_wird_abgelehnt() -> None:
    genehmigt = Antragsentscheidung(ergebnis=ANTRAG_GENEHMIGT, signatur="mü")
    stand = wende_verfuegbarkeit_an(_stand(
        _zeile(jahrgang=7, eingefuehrt_ab="2027/2028", antrag_einfuehrung=genehmigt),
        v=Verfuegbarkeit(isbn=ISBN, ab="2028/2029", ab_signatur="b.lehrer")))
    assert stand.planung[0].antrag_einfuehrung.status == ANTRAG_ABGELEHNT


# ── Auslaufen ────────────────────────────────────────────────────────────────


def test_was_ueber_das_auslaufen_hinaus_laeuft_wird_ausgemustert_und_genehmigt() -> None:
    v = Verfuegbarkeit(isbn=ISBN, nach="2027/2028", nach_signatur="b.lehrer", nach_datum=HEUTE)
    stand = wende_verfuegbarkeit_an(_stand(
        _zeile(jahrgang=5),                                          # läuft
        _zeile(jahrgang=6, ausgemustert_nach="2029/2030"),           # läuft länger
        _zeile(jahrgang=7, ausgemustert_nach="2026/2027"),           # endet vorher
        _zeile(fach="Politik", jahrgang=8, eingefuehrt_ab="2027/2028"),  # beginnt davor
        _zeile(fach="Politik", jahrgang=9, eingefuehrt_ab="2028/2029"),  # beginnt danach
        v=v))
    zeilen = _je_jahrgang(stand)
    genehmigt = Antragsentscheidung(ergebnis=ANTRAG_GENEHMIGT, signatur="b.lehrer", datum=HEUTE)
    for schluessel in (("Deutsch", 5, ""), ("Deutsch", 6, ""), ("Politik", 8, "2027/2028")):
        zeile = zeilen[schluessel]
        assert zeile.ausgemustert_nach == "2027/2028", schluessel
        assert zeile.antrag_ausmusterung == genehmigt
        assert zeile.begruendung_ausmusterung == begruendung_auslauf("2027/2028")
    assert zeilen[("Deutsch", 7, "")] == _zeile(jahrgang=7, ausgemustert_nach="2026/2027")
    spaet = zeilen[("Politik", 9, "2028/2029")]
    assert spaet.antrag_einfuehrung.status == ANTRAG_ABGELEHNT
    assert spaet.begruendung_einfuehrung == (
        "Die Buchreihe läuft beim Verlag aus und ist nach dem Schuljahr 2027/2028 "
        "nicht mehr erhältlich.")
    assert spaet.ausgemustert_nach == ""


def test_eine_vollzogene_ausmusterung_bleibt() -> None:
    zeile = _zeile(jahrgang=9, ausgemustert_nach="2023/2024")
    stand = wende_verfuegbarkeit_an(_stand(zeile, v=Verfuegbarkeit(isbn=ISBN, nach="2025/2026")))
    assert stand.planung == (zeile,)


def test_ein_auslaufen_vor_dem_vorjahr_aus_excel_aendert_nichts() -> None:
    """Das Menü nimmt es nicht an; aus Excel gelesen, mustert es nichts aus."""
    zeile = _zeile(jahrgang=5)
    stand = wende_verfuegbarkeit_an(_stand(zeile, v=Verfuegbarkeit(isbn=ISBN, nach="2020/2021")))
    assert stand.planung == (zeile,)


# ── Zurücknehmen, verschieben, wiederholen ───────────────────────────────────


def test_ohne_verfuegbarkeit_wird_zurueckgenommen_was_die_regel_gesetzt_hat() -> None:
    v = Verfuegbarkeit(isbn=ISBN, ab="2028/2029", nach="2029/2030", nach_signatur="b.lehrer")
    vorher = _stand(_zeile(jahrgang=5), _zeile(jahrgang=7, eingefuehrt_ab="2027/2028"))
    mit = wende_verfuegbarkeit_an(replace(vorher, verfuegbarkeiten=(v,)))
    assert mit != vorher
    ohne = wende_verfuegbarkeit_an(replace(mit, verfuegbarkeiten=()))
    assert ohne.planung == vorher.planung


def test_ein_verschobenes_auslaufen_zieht_die_zeilen_mit() -> None:
    zeilen = (_zeile(jahrgang=5),)
    erst = wende_verfuegbarkeit_an(_stand(*zeilen, v=Verfuegbarkeit(isbn=ISBN, nach="2027/2028")))
    dann = wende_verfuegbarkeit_an(replace(
        erst, verfuegbarkeiten=(Verfuegbarkeit(isbn=ISBN, nach="2029/2030"),)))
    assert dann.planung[0].ausgemustert_nach == "2029/2030"
    assert dann.planung[0].begruendung_ausmusterung == begruendung_auslauf("2029/2030")


def test_die_regel_ist_idempotent() -> None:
    stand = wende_verfuegbarkeit_an(_stand(
        _zeile(jahrgang=5), _zeile(jahrgang=7, eingefuehrt_ab="2027/2028"),
        _zeile(jahrgang=8, eingefuehrt_ab="2030/2031"),
        v=Verfuegbarkeit(isbn=ISBN, ab="2028/2029", nach="2029/2030")))
    assert wende_verfuegbarkeit_an(stand) is stand


def test_ohne_verfuegbarkeit_bleibt_der_stand_derselbe() -> None:
    stand = _stand(_zeile(jahrgang=5))
    assert wende_verfuegbarkeit_an(stand) is stand


# ── Eintragen ────────────────────────────────────────────────────────────────


def test_eintragen_signiert_und_datiert_nur_was_sich_aendert() -> None:
    alt = Verfuegbarkeit(isbn=ISBN, ab="2027/2028", ab_signatur="mü", ab_datum=date(2026, 1, 2))
    stand = setze_verfuegbarkeit(_stand(_zeile(), v=alt), isbn=ISBN, ab="2027/28",
                                 nach="2030/31", signatur="b.lehrer", heute=HEUTE)
    assert stand.verfuegbarkeit(ISBN) == replace(
        alt, nach="2030/2031", nach_signatur="b.lehrer", nach_datum=HEUTE)


def test_beides_leer_entfernt_die_verfuegbarkeit() -> None:
    stand = setze_verfuegbarkeit(_stand(_zeile(), v=Verfuegbarkeit(isbn=ISBN, ab="2027/2028")),
                                 isbn=ISBN, ab="", nach="", signatur="b.lehrer", heute=HEUTE)
    assert stand.verfuegbarkeiten == ()


@pytest.mark.parametrize(("ab", "nach", "signatur", "meldung"), [
    ("", "2024/2025", "b.lehrer", "frühestens nach dem Schuljahr 2025/2026"),
    ("2029/2030", "2028/2029", "b.lehrer", "erst zum Schuljahr 2029/2030"),
    ("26/27", "", "b.lehrer", "keine Schuljahresangabe"),
    ("2027/2028", "", "", "Ohne Anmeldung"),
])
def test_eintragen_prueft_die_eingabe(ab: str, nach: str, signatur: str, meldung: str) -> None:
    with pytest.raises(UngueltigeEingabe, match=meldung):
        setze_verfuegbarkeit(_stand(_zeile()), isbn=ISBN, ab=ab, nach=nach,
                             signatur=signatur, heute=HEUTE)


def test_unveraendert_braucht_keine_signatur() -> None:
    stand = _stand(_zeile(), v=Verfuegbarkeit(isbn=ISBN, ab="2027/2028"))
    assert setze_verfuegbarkeit(stand, isbn=ISBN, ab="2027/28", nach="", signatur="",
                                heute=HEUTE) is stand


def test_eine_korrigierte_isbn_nimmt_die_verfuegbarkeit_mit() -> None:
    stand = ersetze_isbn(_stand(_zeile(), v=Verfuegbarkeit(isbn=ISBN, ab="2027/2028")),
                         alt=ISBN, neu="9783161484100")
    assert [v.isbn for v in stand.verfuegbarkeiten] == ["9783161484100"]


def test_die_spalten_auf_buchreihen_ueberstehen_schreiben_und_lesen(tmp_path) -> None:
    v = Verfuegbarkeit(isbn=ISBN, ab="2027/2028", ab_signatur="b.lehrer", ab_datum=HEUTE,
                       nach="2030/2031", nach_signatur="System", nach_datum=None)
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, _stand(_zeile(), v=v))
    assert lies_datei(pfad).verfuegbarkeiten == (v,)

    import openpyxl
    kopf = [zelle.value for zelle in openpyxl.load_workbook(pfad)["Buchreihen"][1]]
    assert kopf[kopf.index("Bemerkung") + 1:] == [
        "Einführung", "Einführung Signatur", "Einführung Datum",
        "Ausmusterung nach Schuljahr", "Ausmusterung Signatur", "Ausmusterung Datum"]
