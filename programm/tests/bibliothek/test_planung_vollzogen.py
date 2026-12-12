"""Vollzogenes im Planungsmenü - und welche Schuljahre eine Eingabe annimmt.

Eine Einführung vor dem Schuljahr der Datei und eine Ausmusterung vor dem
Vorjahr sind vollzogen (Vorgabe vom 2026-12-12): Schuljahr und Bemerkung
stehen im Menü nur zum Lesen da, der Server lehnt eine Änderung ab, und ihre
Entscheidung steht im Tooltip statt unter der Zeile. Neu eingetragen wird eine
Einführung frühestens zum Schuljahr der Datei, eine Ausmusterung frühestens
nach dem Vorjahr - alles Frühere stünde ohne Antrag da, an der Änderungsliste
vorbei. Ein Schuljahr darf als „2026/27“ oder „2026/2027“ kommen und wird als
„2026/2027“ gespeichert; „26/27“ wird nicht erkannt.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from app.api.gemeinsam import vorlagen
from app.planungsansicht import planungskontext
from buecherlisten.planung import (
    ANTRAG_GENEHMIGT,
    Antragsentscheidung,
    Buch,
    Buchplanung,
    Planungszeile,
    UngueltigesSchuljahr,
    ausmusterung_vergangen,
    schuljahr_aus_eingabe,
)
from buecherlisten.planung.abgleich import (
    Buchreiheneingabe,
    Jahrgangseingabe,
    UngueltigeEingabe,
    fuege_buch_hinzu,
    setze_buchplanung,
    setze_planung,
)

ISBN = "9783060000005"
FACH = "Deutsch"


def _zeile(jahrgang: int, ab: str = "", nach: str = "", **felder) -> Planungszeile:
    return Planungszeile(isbn=ISBN, fach=FACH, jahrgang=jahrgang, eingefuehrt_ab=ab,
                         ausgemustert_nach=nach, leihbar=True, **felder)


def _stand(*zeilen: Planungszeile) -> Buchplanung:
    return Buchplanung(
        schuljahr="2026/2027", vorjahr="2025/2026",
        buecher=(Buch(isbn=ISBN, titel="Deutschbuch", verlag="Cornelsen",
                      kombinationen=((FACH, 5),)),),
        planung=(_zeile(5),) + zeilen,
    )


def _speichere(stand: Buchplanung, *zeilen: Jahrgangseingabe) -> Buchplanung:
    alle = (Jahrgangseingabe(jahrgang=5, bisher_ab=""),) + zeilen
    return setze_buchplanung(stand, isbn=ISBN, fach=FACH, zeilen=alle)


def _zeilen(stand: Buchplanung) -> list[tuple[int, str, str, str, str]]:
    return sorted((z.jahrgang, z.eingefuehrt_ab, z.ausgemustert_nach, z.bemerkung_einfuehrung,
                   z.bemerkung_ausmusterung) for z in stand.planung if z.jahrgang != 5)


GENEHMIGT = Antragsentscheidung(ergebnis=ANTRAG_GENEHMIGT, signatur="MÜ", datum=date(2025, 3, 4))
# Eingeführt zum Vorjahr, von einem Menschen genehmigt, mit Bemerkung.
VERGANGEN = _zeile(6, "2025/2026", bemerkung_einfuehrung="Probeklasse",
                   antrag_einfuehrung=GENEHMIGT, begruendung_einfuehrung="neuer Lehrplan")


# ── Schuljahre aus einer Eingabe ─────────────────────────────────────────────


@pytest.mark.parametrize(("eingabe", "gespeichert"), [
    ("2026/2027", "2026/2027"), ("2026/27", "2026/2027"), (" 2026 / 27 ", "2026/2027"),
    ("2099/2100", "2099/2100"), ("2099/00", "2099/2100"),
])
def test_ein_schuljahr_wird_vereinheitlicht(eingabe: str, gespeichert: str) -> None:
    assert schuljahr_aus_eingabe(eingabe) == gespeichert


@pytest.mark.parametrize(("eingabe", "meldung"), [
    ("2026/2030", "auf 2026 folgt 2027"), ("2026/1999", "auf 2026 folgt 2027"),
    ("2026/28", "auf 2026 folgt 2027"), ("2026", "keine Schuljahresangabe"),
    ("26/27", "keine Schuljahresangabe"), ("99/00", "keine Schuljahresangabe"),
    ("2026-2027", "keine Schuljahresangabe"), ("vor 2026/2027", "keine Schuljahresangabe"),
    ("202/203", "keine Schuljahresangabe"), ("1999/2000", "2000 bis 2099"),
    ("0001/02", "2000 bis 2099"),
])
def test_ein_falsches_schuljahr_wird_abgelehnt(eingabe: str, meldung: str) -> None:
    with pytest.raises(UngueltigesSchuljahr, match=meldung):
        schuljahr_aus_eingabe(eingabe)


def test_das_menue_speichert_ein_kurzes_schuljahr_ausgeschrieben() -> None:
    neu = _speichere(_stand(), Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/28",
                                                ausgemustert_nach="2030/31", neu=True))
    assert _zeilen(neu) == [(7, "2027/2028", "2030/2031", "", "")]


def test_ein_falsches_schuljahr_nennt_das_feld() -> None:
    with pytest.raises(UngueltigeEingabe, match="Feld „Einführung“: „2027/2029“"):
        _speichere(_stand(), Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2029", neu=True))


# ── Frühestens: Einführung zum Schuljahr, Ausmusterung nach dem Vorjahr ──────


@pytest.mark.parametrize("ab", ["2025/2026", "2019/20", "vor 2026/2027"])
def test_eine_neue_einfuehrung_in_der_vergangenheit_wird_abgelehnt(ab: str) -> None:
    with pytest.raises(UngueltigeEingabe, match="Einführung|frühestens zum Schuljahr 2026/2027"):
        _speichere(_stand(), Jahrgangseingabe(jahrgang=7, eingefuehrt_ab=ab, neu=True))


def test_eine_geplante_einfuehrung_laesst_sich_nicht_in_die_vergangenheit_ziehen() -> None:
    stand = _stand(_zeile(7, "2027/2028"))
    neu = _speichere(stand, Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2026/2027",
                                             bisher_ab="2027/2028"))
    assert _zeilen(neu) == [(7, "2026/2027", "", "", "")]
    with pytest.raises(UngueltigeEingabe, match="frühestens zum Schuljahr 2026/2027"):
        _speichere(stand, Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2025/2026",
                                           bisher_ab="2027/2028"))


def test_ausgemustert_wird_fruehestens_nach_dem_vorjahr() -> None:
    neu = setze_buchplanung(_stand(), isbn=ISBN, fach=FACH, zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2025/26", bisher_ab="")])
    assert neu.planungszeile(ISBN, FACH, 5, "").ausgemustert_nach == "2025/2026"
    with pytest.raises(UngueltigeEingabe, match="frühestens nach dem Schuljahr 2025/2026"):
        setze_buchplanung(_stand(), isbn=ISBN, fach=FACH, zeilen=[
            Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2024/2025", bisher_ab="")])


def test_die_einzelne_zeile_und_ein_neues_buch_pruefen_dasselbe() -> None:
    with pytest.raises(UngueltigeEingabe, match="frühestens nach dem Schuljahr 2025/2026"):
        setze_planung(_stand(), isbn=ISBN, fach=FACH, jahrgang=5, ausgemustert_nach="2010/2011")
    with pytest.raises(UngueltigeEingabe, match="frühestens zum Schuljahr 2026/2027"):
        fuege_buch_hinzu(_stand(), isbn="", fach=FACH,
                         buchreihe=Buchreiheneingabe(titel="Neues Buch", verlag="Klett"),
                         zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2020/2021")])


# ── Vollzogen: bleibt, wie es ist ────────────────────────────────────────────


def test_eine_vergangene_einfuehrung_kommt_unveraendert_zurueck() -> None:
    """So schickt das Menü sie: der verdeckte Wert, die Bemerkung mit ``\\n``
    statt ``\\r\\n`` aus Excel - das ist keine Änderung."""
    stand = _stand(replace(VERGANGEN, bemerkung_einfuehrung="Probe-\r\nklasse"))
    neu = _speichere(stand, Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2025/2026",
                                             bemerkung_einfuehrung="Probe-\nklasse",
                                             ausgemustert_nach="2027/2028",
                                             bisher_ab="2025/2026"))
    zeile = neu.planungszeile(ISBN, FACH, 6, "2025/2026")
    assert zeile.bemerkung_einfuehrung == "Probe-\r\nklasse"
    assert zeile.ausgemustert_nach == "2027/2028"
    # Die Entscheidung über die Einführung bleibt stehen.
    assert zeile.antrag_einfuehrung == GENEHMIGT


@pytest.mark.parametrize("eingabe", [
    {"eingefuehrt_ab": "2024/2025"},
    {"eingefuehrt_ab": "2027/2028"},
    {"bemerkung_einfuehrung": "anders"},
    {"bemerkung_einfuehrung": ""},
])
def test_eine_vergangene_einfuehrung_laesst_sich_nicht_aendern(eingabe: dict) -> None:
    felder = {"eingefuehrt_ab": "2025/2026", "bemerkung_einfuehrung": "Probeklasse", **eingabe}
    with pytest.raises(UngueltigeEingabe, match="seit 2025/2026 eingeführt"):
        _speichere(_stand(VERGANGEN),
                   Jahrgangseingabe(jahrgang=6, bisher_ab="2025/2026", **felder))


def test_auch_ohne_einfuehrung_bleibt_ihre_bemerkung() -> None:
    with pytest.raises(UngueltigeEingabe, match="Jahrgang 5 ist schon eingeführt"):
        setze_buchplanung(_stand(), isbn=ISBN, fach=FACH, zeilen=[
            Jahrgangseingabe(jahrgang=5, bemerkung_einfuehrung="neu", bisher_ab="")])


def test_eine_vergangene_ausmusterung_laesst_sich_nicht_aendern() -> None:
    alt = _zeile(6, "2020/2021", "2023/2024", bemerkung_ausmusterung="neue Auflage")
    assert ausmusterung_vergangen(alt, "2026/2027")
    assert not ausmusterung_vergangen(_zeile(6, "", "2025/2026"), "2026/2027")
    stand = _stand(alt)
    gleich = dict(jahrgang=6, eingefuehrt_ab="2020/2021", ausgemustert_nach="2023/2024",
                  bemerkung_ausmusterung="neue Auflage", bisher_ab="2020/2021")
    assert _zeilen(_speichere(stand, Jahrgangseingabe(**gleich))) == [
        (6, "2020/2021", "2023/2024", "", "neue Auflage")]
    for anders in ({"ausgemustert_nach": "2026/2027"}, {"bemerkung_ausmusterung": "x"}):
        with pytest.raises(UngueltigeEingabe, match="nach 2023/2024 ausgemustert"):
            _speichere(stand, Jahrgangseingabe(**{**gleich, **anders}))


def test_leihbar_umschalten_an_einer_vergangenen_einfuehrung_bleibt_moeglich() -> None:
    """Das Menü teilt die Zeile: die alte endet mit dem Vorjahr, die neue beginnt jetzt."""
    neu = _speichere(_stand(VERGANGEN),
                     Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2025/2026",
                                      bemerkung_einfuehrung="Probeklasse",
                                      ausgemustert_nach="2025/2026", bisher_ab="2025/2026"),
                     Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2026/2027", leihbar=False,
                                      neu=True))
    assert _zeilen(neu) == [(6, "2025/2026", "2025/2026", "Probeklasse", ""),
                            (6, "2026/2027", "", "", "")]


# ── Das Menü ─────────────────────────────────────────────────────────────────


def _menuezeile(*zeilen: Planungszeile, jahrgang: int = 6) -> str:
    stand = _stand(*zeilen)
    kontext = planungskontext(stand, schuljahr=stand.schuljahr, mtime=0.0)
    zeile = next(z for z in kontext["planung_je_isbn_und_fach"][ISBN][FACH]
                 if z["jahrgang"] == jahrgang)
    modul = vorlagen.env.get_template("_buchplanung.html").make_module({})
    html = str(modul.jahrgangszeile(kontext, stand.buecher[0], zeile, FACH))
    return " ".join(html.split())


def test_eine_vergangene_einfuehrung_steht_als_text_mit_tooltip() -> None:
    html = _menuezeile(VERGANGEN)
    tooltip = ('title="Einführung genehmigt am 04.03.2025 durch MÜ'
               ' - Begründung: neuer Lehrplan"')
    # Der Tooltip steht auf Schuljahr und Bemerkung.
    assert html.count(tooltip) == 2
    # Schuljahr und Bemerkung: Text ohne Feld, anklickbar, mit der Entscheidung im Tooltip.
    assert ('<span class="planung-gesperrt klein grau" data-gesperrt="einfuehrung" '
            f'tabindex="0" {tooltip}>2025/2026</span>') in html
    assert ('<span class="planung-gesperrt klein grau planung-gesperrt-bemerkung" '
            f'data-gesperrt="einfuehrung" tabindex="0" {tooltip}><span>Probeklasse</span></span>'
            ) in html
    assert 'data-planung-feld="bemerkung_einfuehrung" value="Probeklasse"' in html
    assert 'type="hidden" data-planung-feld="bemerkung_einfuehrung"' in html
    assert "<textarea" in html and html.count("<textarea") == 1  # nur die Ausmusterung
    # Unter der Zeile steht die Entscheidung nur verborgen - bis zum Klick.
    assert ('<tr class="planung-entscheidung nur-gesperrt"><td colspan="7">'
            '<div class="entscheidungen"> <div class="entscheidung entscheidung-genehmigt '
            'entscheidung-gesperrt" data-art="einfuehrung"><span>Einführung</span>') in html


def test_neben_einer_vergangenen_einfuehrung_bleibt_die_ausmusterung_sichtbar() -> None:
    zeile = _zeile(6, "2025/2026", "2026/2027", antrag_einfuehrung=GENEHMIGT,
                   antrag_ausmusterung=GENEHMIGT)
    html = _menuezeile(zeile)
    assert '<tr class="planung-entscheidung">' in html
    assert ('<div class="entscheidung entscheidung-genehmigt entscheidung-gesperrt" '
            'data-art="einfuehrung">') in html
    assert '<div class="entscheidung entscheidung-genehmigt" data-art="ausmusterung">' in html
    # Die Ausmusterung ist offen: Feld und Textfeld.
    assert 'type="text" class="planung-feld planung-feld-schuljahr" ' \
           'data-planung-feld="ausgemustert_nach" value="2026/2027"' in html


def test_ohne_entscheidung_ohne_tooltip_und_ohne_zeile_darunter() -> None:
    html = _menuezeile(_zeile(6, "2025/2026"))
    assert "title=" not in html.split('data-planung-feld="ausgemustert_nach"')[0]
    assert "planung-entscheidung" not in html
    # Eine leere Bemerkung ist nichts zum Anklicken.
    leer = html.split("planung-gesperrt-bemerkung")[1].split(">")[0]
    assert "tabindex" not in leer


def test_eine_vergangene_ausmusterung_steht_ebenso_als_text() -> None:
    html = _menuezeile(_zeile(6, "2020/2021", "2023/2024", bemerkung_ausmusterung="weg",
                              antrag_ausmusterung=GENEHMIGT))
    assert 'data-gesperrt="ausmusterung" tabindex="0" title="Ausmusterung genehmigt am ' \
           '04.03.2025 durch MÜ">2023/2024</span>' in html
    assert 'type="hidden" data-planung-feld="ausgemustert_nach" value="2023/2024"' in html
    assert "<textarea" not in html and 'type="text"' not in html
    assert 'class="planung-entscheidung nur-gesperrt"' in html


def test_eine_geplante_einfuehrung_bleibt_ein_feld() -> None:
    html = _menuezeile(_zeile(6, "2026/2027", antrag_einfuehrung=GENEHMIGT))
    assert "planung-gesperrt" not in html
    assert html.count("<textarea") == 2
    assert '<tr class="planung-entscheidung">' in html
