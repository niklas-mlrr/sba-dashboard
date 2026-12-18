"""Fächer und Wahlregeln beim Anlegen aus IServ (``app/anlegevorschlag.py``)."""
from __future__ import annotations

from datetime import date

from test_faecheransicht import _buch, _grundpaket, _liste

from app.anlegevorschlag import (
    anlegekontext,
    fehlende_angaben,
    optionstext,
    regeln_aus_iserv,
)
from app.buecherlisten import Bereich, Option
from app.faecheransicht import _faecher_der_reihe
from buecherlisten.planung import Buch, Buchplanung, Fachangabe, Planungszeile


def _bereich(titel: str, *optionen: tuple[str, tuple]) -> Bereich:
    return Bereich(titel, False, tuple(Option(name, buecher) for name, buecher in optionen))


def _regeln(*listen):
    return regeln_aus_iserv(listen, _faecher_der_reihe)


def test_genau_eine_option_aus_faechern_ueber_mehrere_jahrgaenge():
    religion = _bereich("Religion", ("ev. Religion", (_buch("1", "Religion"),)),
                        # Kein Buch: der Titel der Option ist das Fach.
                        ("Werte und Normen", ()))
    regeln, offen = _regeln(_liste(5, True, religion), _liste(6, True, religion),
                            _liste(7, False, religion))
    assert offen == []
    assert len(regeln) == 1
    regel = regeln[0]
    # Jahrgang 7 ist eine individuelle Liste: dort gibt es keine Wahlbereiche.
    assert (regel.name, regel.jahrgaenge, regel.anzahl) == ("Religion", (5, 6), 1)
    assert optionstext(regel.optionen, {"religion": "Re"}) == "Re, Werte und Normen"


def test_eine_option_mit_mehreren_faechern_ist_ein_buendel():
    (regel,), _ = _regeln(_liste(6, True, _bereich(
        "2. Fremdsprache", ("Französisch", (_buch("1", "Französisch"),)),
        ("Latein", (_buch("2", "Latein"),)),
        ("GE und DS", (_buch("3", "Gesundheit/Ernährung"), _buch("4", "Darstellendes Spiel"))),
    )))
    assert optionstext(regel.optionen, {"gesundheit/ernährung": "GE",
                                        "darstellendes spiel": "DS", "französisch": "Fr",
                                        "latein": "La"}) == "Fr, La, DS + GE"
    assert regel.anzahl == 1


def test_alle_kombinationen_von_k_aus_n_sind_k_aus_n():
    (regel,), offen = _regeln(_liste(11, True, _bereich(
        "Naturwissenschaften",
        ("Bio + Chemie", (_buch("1", "Biologie"), _buch("2", "Chemie"))),
        ("Bio + Physik", (_buch("3", "Biologie"), _buch("4", "Physik"))),
        ("Chemie + Physik", (_buch("5", "Chemie"), _buch("6", "Physik"))),
    )))
    assert offen == []
    assert regel.anzahl == 2
    assert optionstext(regel.optionen, {}) == "Biologie, Chemie, Physik"


def test_die_wahl_zwischen_buechern_eines_fachs_geht_ueber_die_isbns():
    (regel,), _ = _regeln(_liste(11, True, _bereich(
        "Englisch", ("Green Line", (_buch("9783120000009", "Englisch"),)),
        ("Context", (_buch("9783060000005", "Englisch"), _buch("9783140000000", "Englisch"))),
    )))
    assert optionstext(regel.optionen, {"englisch": "En"}) == (
        "9783120000009, 9783060000005 + 9783140000000")


def test_ein_nicht_eindeutiger_wahlbereich_wird_keine_regel():
    regeln, offen = _regeln(_liste(11, True, _bereich(
        "Naturwissenschaften",
        ("A", (_buch("1", "Biologie"), _buch("2", "Chemie"))),
        ("B", (_buch("3", "Biologie"), _buch("4", "Physik"))),
    )), _liste(8, True, _bereich("Leer", ("", ()))))
    assert regeln == []
    assert offen == [
        "Jahrgang 11, Wahlbereich „Naturwissenschaften“: A (Biologie + Chemie); "
        "B (Biologie + Physik) - daraus ließ sich keine Regel ablesen. Bitte von Hand "
        "eintragen.",
        "Jahrgang 8, Wahlbereich „Leer“: ohne Fach - daraus ließ sich keine Regel ablesen. "
        "Bitte von Hand eintragen."]


def test_zwei_verschiedene_regeln_gleichen_namens_tragen_ihre_jahrgaenge():
    alt = _bereich("Religion", ("Re", (_buch("1", "Religion"),)), ("WN", ()))
    neu = _bereich("Religion", ("Re", (_buch("1", "Religion"),)), ("Philosophie", ()))
    regeln, _ = _regeln(_liste(5, True, alt), _liste(6, True, alt), _liste(11, True, neu))
    assert [(r.name, r.jahrgaenge) for r in regeln] == [
        ("Religion (5-6)", (5, 6)), ("Religion (11)", (11,))]


def test_der_kontext_nimmt_die_kuerzel_des_vorjahrs_und_die_faecher_der_datei():
    listen = [
        _liste(5, True, _grundpaket(_buch("9783060000005", "Deutsch")),
               _bereich("Religion", ("Re", (_buch("9783120000009", "Religion"),)),
                        ("Werte und Normen", ()))),
        _liste(6, False, _grundpaket(_buch("9783121000562", "Erdkunde", "Politik"))),
    ]
    # Die Auswahl hat Terra in Jahrgang 6 nur Erdkunde gegeben.
    stand = Buchplanung(schuljahr="2026/2027", stand=date(2026, 9, 1), buecher=(
        Buch("9783060000005", "Deutschbuch", "Cornelsen"),
        Buch("9783120000009", "Moment mal", "Klett"), Buch("9783121000562", "Terra", "Klett")),
        planung=(
        Planungszeile("9783060000005", "Deutsch", 5),
        Planungszeile("9783120000009", "Religion", 5),
        Planungszeile("9783121000562", "Erdkunde", 6)))
    vorjahr = Buchplanung(schuljahr="2025/2026", fachangaben=(
        Fachangabe("Religion", kuerzel="Re", aufgabenfeld="B", fkl_kuerzel="Bsp",
                   bemerkung="nicht mitnehmen"),))
    kontext = anlegekontext(listen, stand, vorjahr)
    assert kontext["jahrgaenge"] == [5, 6]
    zeilen = {z["fach"]: z for z in kontext["zeilen"]}
    # Wie in „Fächer bearbeiten“: nach Aufgabenfeld, ohne Aufgabenfeld dahinter.
    assert list(zeilen) == ["Religion", "Deutsch", "Erdkunde", "Werte und Normen"]
    # Ein Fach mit Büchern bleibt; „Werte und Normen“ kennt IServ nur als Option.
    assert {f for f, z in zeilen.items() if z["gesperrt"]} == {"Religion", "Deutsch", "Erdkunde"}
    assert zeilen["Deutsch"]["status"] == {5: "Pflicht"}
    assert zeilen["Erdkunde"]["status"] == {6: "Freiwillig"}
    assert (zeilen["Religion"]["kuerzel"], zeilen["Religion"]["aufgabenfeld"],
            zeilen["Religion"]["fkl_kuerzel"], zeilen["Religion"]["bemerkung"]) == (
        "Re", "B", "Bsp", "")
    (regel,) = kontext["regeln"]
    assert (regel["name"], regel["jahrgaenge"], regel["optionen"], regel["mindestens"],
            regel["hoechstens"]) == ("Religion", "5", "Re, Werte und Normen", 1, 1)
    assert regel["teile"] == [[["fach", "Religion"]], [["fach", "Werte und Normen"]]]


def test_beim_anlegen_braucht_jedes_fach_beide_kuerzel():
    angaben = [Fachangabe("Deutsch", kuerzel="De", fkl_kuerzel="Bsp"),
               Fachangabe("Kunst", kuerzel=" ", aufgabenfeld="A"),
               Fachangabe("Musik", kuerzel="Mu")]
    assert fehlende_angaben(["Deutsch", "Kunst", "Musik"], angaben) == [
        "Es fehlt das Kürzel bei Kunst.",
        "Es fehlt das Kürzel der Fachkonferenzleitung bei Kunst, Musik."]
    assert fehlende_angaben(["Deutsch"], angaben[:1]) == []
    # Ein Fach ohne Bücher darf dazukommen, mit beiden Kürzeln.
    sport = Fachangabe("Sport", kuerzel="Sp", fkl_kuerzel="Bsp")
    assert fehlende_angaben(["Deutsch"], [angaben[0], sport]) == []
    assert "noch einmal beginnen" in fehlende_angaben(["Deutsch", "Sport"], angaben[:1])[0]
