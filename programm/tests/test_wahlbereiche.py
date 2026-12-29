"""Grundpaket und Wahlbereiche nach den Wahlregeln (``app/wahlbereiche.py``)."""
from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
from test_faecheransicht import _grundpaket, _liste

from app.buecherlisten import (
    Bereich,
    Buch,
    Buecherlisten,
    Option,
    liste_aus_datei,
    listen_aus_datei,
    ohne_vergleich,
    vergleiche_mit_iserv,
)
from app.wahlbereiche import Einordnung, ordne_ein
from buecherlisten.planung import Buch as PlanBuch
from buecherlisten.planung import Buchplanung, Fachangabe, Planungszeile, Wahlregel

_FAECHER = {"De": "Deutsch", "Bi": "Biologie", "Ch": "Chemie", "Ph": "Physik",
            "If": "Informatik", "Re": "Religion", "WN": "Werte und Normen", "En": "Englisch"}


def _isbn(name: str) -> str:
    """Eine feste ISBN je Buchname; der Anfang des Namens ist das Fachkürzel."""
    return "978" + "".join(f"{ord(c):03d}" for c in f"{name:<4}")[:10]


def _zeile(name: str) -> Buch:
    return Buch(isbn=_isbn(name), titel=name, faecher=(_FAECHER[name[:2]],), verlag="V",
                neupreis=None, leihgebuehr=None, leihbar=True, jahrgaenge=(11,))


def _bereich(titel: str, **optionen: str) -> Bereich:
    return Bereich(titel, False, tuple(
        Option(name.replace("_", " + "), tuple(map(_zeile, buecher.split())))
        for name, buecher in optionen.items()))


def _stand(buecher: str, regeln: list[Wahlregel], **status: str) -> Buchplanung:
    namen = buecher.split()
    return Buchplanung(
        schuljahr="2026/2027", stand=date(2026, 9, 1),
        buecher=tuple(PlanBuch(isbn=_isbn(n), titel=n, verlag="V") for n in namen),
        planung=tuple(Planungszeile(isbn=_isbn(n), fach=_FAECHER[n[:2]], jahrgang=11)
                      for n in namen),
        fachangaben=tuple(Fachangabe(_FAECHER[k], kuerzel=k, status=((11, s),))
                          for k, s in status.items()),
        wahlregeln=tuple(regeln))


def _ordne(stand: Buchplanung, *bereiche: Bereich, paket: bool = True) -> Einordnung:
    liste = _liste(11, paket, *bereiche)
    v = vergleiche_mit_iserv(Buecherlisten("26/27", (liste,), "2026/2027"), stand,
                             abgelehnte_gelten_nicht=True)
    return ordne_ein(v, *liste_aus_datei(v, liste))


def _bild(e: Einordnung) -> dict[str, dict[str, str]]:
    """Bereich → Option → Bücher; „+“ gehört hierher, „-“ gehört nicht
    hierher, „*“ fehlt ganz; an Überschriften ebenso, „~“ für eine Änderung."""
    zeichen = {"einfuehrung": "+", "ausmusterung": "-", "aenderung": "~", "": ""}

    def buch(b: Buch) -> str:
        return ("*" if b.farben.aufgabe == "einfuehrung" else zeichen[b.farben.stelle]) + b.titel

    return {zeichen[b.art] + b.titel: {
        zeichen[o.art] + o.titel: " ".join(map(buch, o.buecher)) for o in b.optionen}
        for b in e.liste.bereiche}


_RELIGION = Wahlregel("Religion", "11", "Re, WN", 1, 1)
_REL = {"De": "P", "Re": "WP", "WN": "WP"}


def test_gleichwertige_liste_bleibt_ohne_vorschlag():
    e = _ordne(_stand("De Re WN", [_RELIGION], **_REL), _grundpaket(_zeile("De")),
               _bereich("Reli oder WuN", Kirche="Re", Philo="WN"))
    assert _bild(e) == {"Grundpaket": {"default": "De"},
                        "Reli oder WuN": {"Kirche": "Re", "Philo": "WN"}}
    assert (e.abweichend, e.hinweise, e.rest) == (False, (), ())


def test_anders_aufgeteilt_aber_gleichwertig_bleibt():
    """Zwei Regeln in einem Wahlbereich mit allen Kombinationen: dieselbe Wahl."""
    regeln = [_RELIGION, Wahlregel("Nawi", "11", "Bi, Ch", 1, 1)]
    e = _ordne(_stand("Re WN Bi Ch", regeln, Re="WP", WN="WP", Bi="WP", Ch="WP"),
               _bereich("Alles", a="Re Bi", b="Re Ch", c="WN Bi", d="WN Ch"))
    assert not e.abweichend and _bild(e) == {
        "Alles": {"a": "Re Bi", "b": "Re Ch", "c": "WN Bi", "d": "WN Ch"}}


def test_wahlbuch_im_grundpaket_und_pflichtbuch_im_wahlbereich():
    e = _ordne(_stand("De Re WN", [_RELIGION], **_REL), _grundpaket(_zeile("Re")),
               _bereich("Religion", Religion="De", WN="WN"))
    assert _bild(e) == {"Grundpaket": {"default": "-Re +De"},
                        "~Religion": {"~Religion": "-De +Re", "WN": "WN"}}
    assert e.abweichend
    # In einer Tabelle steht jedes Buch einmal und ohne Stelle.
    gesamt = e.liste.gesamtbuecher
    assert sorted(b.titel for b in gesamt) == ["De", "Re", "WN"]
    assert not any(b.farben.stelle for b in gesamt)


def test_fehlender_wahlbereich_ist_neu_und_die_buecher_kommen_aus_dem_grundpaket():
    e = _ordne(_stand("De Re WN", [_RELIGION], **_REL),
               _grundpaket(_zeile("De"), _zeile("Re"), _zeile("WN")))
    assert _bild(e) == {
        "Grundpaket": {"default": "De -Re -WN"},
        "+Religion": {"+Religion": "+Re", "+Werte und Normen": "+WN"}}


def test_ueberfluessiger_wahlbereich_und_ueberfluessige_option():
    e = _ordne(_stand("De Re WN", [_RELIGION], **_REL),
               _bereich("Sprache", Deutsch="De", nichts=""),
               _bereich("Religion", Religion="Re", WN="WN", beide="Re WN"))
    assert _bild(e) == {
        "Grundpaket": {"default": "+De"},
        "-Sprache": {"-Deutsch": "-De", "-nichts": ""},
        "~Religion": {"Religion": "Re", "WN": "WN", "-beide": "-Re -WN"}}


def test_ein_ganz_fehlendes_buch_steht_an_seiner_stelle_ohne_vorschlag():
    e = _ordne(_stand("De Re Re2 WN", [_RELIGION], **_REL),
               _bereich("Religion", Kirche="Re", WN=""))
    assert _bild(e) == {"Grundpaket": {"default": "*De"},
                        "Religion": {"Kirche": "Re *Re2", "WN": "*WN"}}
    assert (e.abweichend, e.rest) == (False, ())


_NAWI = Wahlregel("Nawi", "11", "Bi, Ch, Ph, If", 3, 4)
_WP4 = {"Bi": "WP", "Ch": "WP", "Ph": "WP", "If": "WP"}


def test_ein_fach_ohne_buch_steht_in_klammern():
    """Vorgabe vom 2026-12-29: 3 bis 4 aus Bi, Ch, Ph, If, If ohne Buch."""
    e = _ordne(_stand("Bi Ch Ph", [_NAWI], **_WP4), _grundpaket())
    assert [o.titel for o in e.liste.wahlbereiche[0].optionen] == [
        "Biologie + Chemie + Physik + (Informatik)", "Biologie + Chemie + Informatik",
        "Biologie + Physik + Informatik", "Chemie + Physik + Informatik"]
    assert e.hinweise == ()


def test_nur_ein_fach_mit_buch_nennt_trotzdem_jede_auswahl():
    """Jahrgang 11, 2026/27: Bücher nur in Chemie. Zusammengefasst wird nur, was
    dazukommen kann, nicht alles mit denselben Büchern."""
    e = _ordne(_stand("Ch", [_NAWI], **_WP4), _grundpaket())
    assert [o.titel for o in e.liste.wahlbereiche[0].optionen] == [
        "Biologie + Chemie + Physik + (Informatik)", "Biologie + Chemie + Informatik",
        "Biologie + Physik + Informatik", "Chemie + Physik + Informatik"]


_DREI = {"Bio_Chemie_If": "Bi Ch", "Bio_Physik_If": "Bi Ph", "Chemie_Physik_If": "Ch Ph"}


def test_ein_titel_ohne_das_fach_ohne_buch_laesst_es_nicht_waehlen():
    """Bi, Ch, Ph und If zusammen: nur wählbar, wenn ein Titel Informatik nennt."""
    stand = _stand("Bi Ch Ph", [_NAWI], **_WP4)
    e = _ordne(stand, _bereich("Nawi", Bio_Chemie_Physik="Bi Ch Ph", **_DREI))
    assert _bild(e) == {"~Nawi": {
        "~Bio + Chemie + Physik": "Bi Ch Ph", "Bio + Chemie + If": "Bi Ch",
        "Bio + Physik + If": "Bi Ph", "Chemie + Physik + If": "Ch Ph"}}
    assert e.liste.wahlbereiche[0].optionen[0].hinweis == (
        "Vorschlag: Biologie + Chemie + Physik + (Informatik)")
    # In Klammern genannt oder als eigene Option: beides richtig, ebenso Titel,
    # die keine Fächer nennen.
    for optionen in ({"Bio_Chemie_Physik_(If)": "Bi Ch Ph", **_DREI},
                     {"Bi_Ch_Ph": "Bi Ch Ph", "Bi_Ch_Ph_If": "Bi Ch Ph", **_DREI},
                     {"A": "Bi Ch Ph", "B": "Bi Ch", "C": "Bi Ph", "D": "Ch Ph"}):
        assert not _ordne(stand, _bereich("Nawi", **optionen)).abweichend, optionen


def test_eine_eigene_option_mit_allen_faechern_bleibt_neben_einer_aenderung():
    drei = {**_DREI, "Bio_Chemie_If": "Bi"}
    e = _ordne(_stand("Bi Ch Ph", [_NAWI], **_WP4),
               _bereich("Nawi", Bi_Ch_Ph="Bi Ch Ph", Bi_Ch_Ph_If="Bi Ch Ph", **drei))
    assert _bild(e) == {"~Nawi": {
        "Bi + Ch + Ph": "Bi Ch Ph", "Bi + Ch + Ph + If": "Bi Ch Ph",
        "~Bio + Chemie + If": "Bi +Ch", "Bio + Physik + If": "Bi Ph",
        "Chemie + Physik + If": "Ch Ph"}}


def test_noch_nicht_an_allen_stellen():
    regel = Wahlregel("Nawi", "11", "Bi, Ch, Ph", 2, 2)
    e = _ordne(_stand("Bi Ch Ph", [regel], Bi="WP", Ch="WP", Ph="WP"),
               _bereich("Nawi", Bi_Ch="Bi Ch", Bi_Ph="Ph", Ch_Ph="Ch Ph"))
    assert _bild(e) == {"~Nawi": {"Bi + Ch": "Bi Ch", "~Bi + Ph": "Ph +Bi", "Ch + Ph": "Ch Ph"}}


def test_genau_fuenf_optionen_werden_vorgeschlagen_mehr_nicht():
    fuenf = Wahlregel("Nawi", "11", "Bi, Ch, Ph, If", 3)
    e = _ordne(_stand("Bi Ch Ph If", [fuenf], **_WP4), _grundpaket(_zeile("Bi")))
    assert len(e.liste.wahlbereiche[0].optionen) == 5 and not e.hinweise
    sechs = Wahlregel("Nawi", "11", "Bi, Ch, Ph, If", 2, 2)
    e = _ordne(_stand("Bi Ch Ph If", [sechs], **_WP4), _grundpaket(_zeile("Bi")))
    # Kein Vorschlag: was da ist, bleibt unmarkiert, was fehlt, steht unten.
    assert _bild(e) == {"Grundpaket": {"default": "Bi"}}
    assert sorted(b.titel for b in e.rest) == ["Ch", "If", "Ph"]
    assert e.abweichend and "6 Möglichkeiten" in e.hinweise[0]
    assert "individuell" in e.hinweise[0]


def test_sehr_viele_moeglichkeiten_werden_nicht_ausgerechnet():
    regel = Wahlregel("Viel", "11", ", ".join(f"F{i}" for i in range(30)), 1)
    stand = replace(_stand("", [regel]), fachangaben=tuple(
        Fachangabe(f"Fach {i}", kuerzel=f"F{i}", status=((11, "WP"),)) for i in range(30)))
    e = _ordne(stand, _grundpaket())
    assert str(2 ** 30 - 1) in e.hinweise[0]


def test_wahl_zwischen_buechern_die_uebrigen_kommen_ins_grundpaket():
    regel = Wahlregel("Englisch", "11", f"{_isbn('En1')}, {_isbn('En2')}", 1, 1)
    e = _ordne(_stand("En1 En2 EnAH", [regel], En="WP"),
               _grundpaket(_zeile("En1"), _zeile("En2")))
    assert _bild(e) == {"Grundpaket": {"default": "-En1 -En2 *EnAH"},
                        "+Englisch": {"+En1": "+En1", "+En2": "+En2"}}


def test_zwei_regeln_mit_demselben_buch_werden_ein_wahlbereich():
    regeln = [Wahlregel("A", "11", "Bi, Ch", 1, 1), Wahlregel("B", "11", "Bi, Ph", 1, 1)]
    e = _ordne(_stand("Bi Ch Ph", regeln, Bi="WP", Ch="WP", Ph="WP"), _grundpaket())
    (bereich,) = e.liste.wahlbereiche
    assert bereich.titel == "A / B"
    assert [{b.titel for b in o.buecher} for o in bereich.optionen] == [
        {"Bi"}, {"Bi", "Ph"}, {"Ch", "Bi"}, {"Ch", "Ph"}]


def test_ein_schuljahr_ohne_iserv_zeigt_die_einteilung_ohne_farben():
    stand = _stand("De Re WN", [_RELIGION], **_REL)
    v = ohne_vergleich(stand, abgelehnte_gelten_nicht=True)
    (liste,) = listen_aus_datei(stand)
    e = ordne_ein(v, *liste_aus_datei(v, liste))
    assert _bild(e) == {"Grundpaket": {"default": "De"},
                        "Religion": {"Religion": "Re", "Werte und Normen": "WN"}}
    assert e.liste.paket and not e.abweichend


def test_eine_spaeter_geplante_buchreihe_steht_bei_ihrem_fach():
    stand = _stand("De Re WN De2 Re2", [_RELIGION], **_REL)
    stand = replace(stand, planung=tuple(
        replace(z, eingefuehrt_ab="2028/2029") if z.isbn in {_isbn("De2"), _isbn("Re2")} else z
        for z in stand.planung))
    e = _ordne(stand, _grundpaket(_zeile("De")), _bereich("Religion", Re="Re", WN="WN"))
    assert _bild(e) == {"Grundpaket": {"default": "De De2"},
                        "Religion": {"Re": "Re Re2", "WN": "WN"}}
    assert not e.abweichend


@pytest.mark.parametrize(("stand", "paket", "hinweis"), [
    (_stand("De", []), True, ""),                                     # ohne Status
    (_stand("De Re", [], De="P", Re="F"), False, ""),                 # individuell
    (_stand("De Re", [], De="P", Re="F"), True, "Freiwillig in Jahrgang 11: Religion"),
    (_stand("De Re", [], De="P", Re="WP"), True, "keine Wahlregel nennt es"),
])
def test_ohne_pruefbare_angaben_bleibt_die_liste(stand, paket, hinweis):
    e = _ordne(stand, _grundpaket(_zeile("De")), paket=paket)
    assert _bild(e) == {"Grundpaket": {"default": "De"}}
    assert hinweis in "".join(e.hinweise) and bool(e.hinweise) == bool(hinweis)
