"""app/druckauftrag.py: die Regeln eines PDF-Drucks ohne Request und ohne IServ.

Die PDF-Routen selbst prüfen tests/test_planung_http.py und
tests/test_buecherlisten.py über HTTP; hier stehen die Fälle, die dort nur
mit viel Aufbau erreichbar wären.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.druckauftrag import Druckauftrag, Hinweis, waehle_druckgruppen
from buecherlisten.core.daten import Buecherdaten

LEER: dict[str, list[dict]] = {"leih": [], "kauf": []}


def _auftrag(ansicht: str = "fach", *, einzeln: bool = False, **abfrage: str) -> Druckauftrag:
    return Druckauftrag.aus_abfrage(abfrage, ansicht, einzeln=einzeln)  # type: ignore[arg-type]


def _daten(*faecher: str) -> Buecherdaten:
    return Buecherdaten(schuljahr_id="2026/2027", schuljahr_name="Schuljahr 26/27",
                        je_fach={fach: LEER for fach in faecher})


# ── Druckauftrag.aus_abfrage ─────────────────────────────────────────────────

def test_ohne_angaben_druckt_das_fach_die_planungsdatei() -> None:
    auftrag = _auftrag()
    assert auftrag.aus_planung
    assert not (auftrag.iserv_stand or auftrag.gesendet or auftrag.doppelseitig)
    assert auftrag.angaben == ()
    assert auftrag.rueckgabe_bis == ""


def test_iserv_stand_gilt_nur_beim_fach_und_ohne_planungsangaben() -> None:
    auftrag = _auftrag(iserv_stand="1", gesendet="1", bestaetigung="1",
                       antrag_datum="1")
    assert auftrag.iserv_stand and not auftrag.aus_planung
    assert not auftrag.gesendet
    assert not auftrag.bestaetigung_im_pdf
    assert auftrag.angaben == ()


def test_gesendet_gilt_nur_mit_genehmigungsaufforderung() -> None:
    assert not _auftrag(gesendet="1").gesendet
    assert _auftrag(gesendet="1", bestaetigung="1").gesendet

    # Beim Verlag gibt es keine Genehmigungsaufforderung, auch ohne IServ-Stand.
    verlag = _auftrag("verlag", bestaetigung="1", gesendet="1")
    assert verlag.aus_planung
    assert not verlag.bestaetigung_im_pdf and not verlag.gesendet


def test_der_verlag_druckt_ohne_iserv_stand_die_planungsdatei() -> None:
    """Wie das Fach (Vorgabe vom 2026-12-12): mit Häkchen IServ, wie es ist,
    ohne die Planungsdatei samt Antragsangaben. Der Jahrgang hat keinen Stand."""
    mit = _auftrag("verlag", iserv_stand="1", antrag_datum="1")
    assert mit.iserv_stand and not mit.aus_planung and mit.angaben == ()
    ohne = _auftrag("verlag", antrag_datum="1")
    assert not ohne.iserv_stand and ohne.aus_planung
    assert ohne.angaben == ("Bearbeitungsdatum",)
    jahrgang = _auftrag("jahrgang", iserv_stand="1")
    assert not jahrgang.iserv_stand and not jahrgang.aus_planung


def test_leerzeichen_zaehlen_nicht_als_angabe() -> None:
    assert not _auftrag(iserv_stand="  ").iserv_stand


def test_antragsangaben_kommen_aus_den_haekchen() -> None:
    auftrag = _auftrag(antrag_datum="1", antrag_begruendung="1")
    assert auftrag.details.datum and auftrag.details.begruendung
    assert not auftrag.details.bearbeiter
    assert auftrag.angaben == auftrag.details.angaben != ()


def test_abgabedatum_aus_dem_datumsfeld_steht_deutsch_im_pdf() -> None:
    auftrag = _auftrag(bestaetigung="1", rueckgabe_bis="2026-12-18")
    assert auftrag.abgabe == date(2026, 12, 18)
    assert auftrag.rueckgabe_bis == "18.12.2026"
    assert auftrag.bestaetigung_im_pdf


def test_freier_text_als_abgabe_bleibt_wie_er_ist() -> None:
    auftrag = _auftrag(rueckgabe_bis="nach den Ferien")
    assert auftrag.abgabe is None
    assert auftrag.rueckgabe_bis == "nach den Ferien"


def test_doppelseitig_nur_in_der_uebersicht() -> None:
    assert _auftrag(doppelseitig="1").doppelseitig
    assert not _auftrag(einzeln=True, doppelseitig="1").doppelseitig


def test_schuelerliste_nur_beim_jahrgang() -> None:
    assert _auftrag("jahrgang", schuelerliste="1").schuelerliste
    assert not _auftrag("fach", schuelerliste="1").schuelerliste


def test_individuell_liest_das_auswahlfeld_der_ansicht() -> None:
    assert _auftrag("fach", faecher_auswahl="individuell").individuell
    assert _auftrag("verlag", verlage_auswahl="individuell").individuell
    assert not _auftrag("verlag", faecher_auswahl="individuell").individuell


# ── pruefe_gesendet ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("herkunft", ["same-origin", "none"])
def test_gesendet_von_der_eigenen_seite_ist_erlaubt(herkunft: str) -> None:
    assert _auftrag(gesendet="1", bestaetigung="1").pruefe_gesendet(herkunft) is None


@pytest.mark.parametrize("herkunft", ["cross-site", "same-site", ""])
def test_gesendet_von_anderswo_ist_403(herkunft: str) -> None:
    hinweis = _auftrag(gesendet="1", bestaetigung="1").pruefe_gesendet(herkunft)
    assert hinweis is not None and hinweis.status == 403


def test_ohne_gesendet_ist_die_herkunft_egal() -> None:
    assert _auftrag().pruefe_gesendet("cross-site") is None


def test_gesendet_mit_unlesbarem_abgabedatum_ist_400() -> None:
    hinweis = _auftrag(gesendet="1", bestaetigung="1",
                       rueckgabe_bis="Montag").pruefe_gesendet("same-origin")
    assert hinweis is not None and hinweis.status == 400
    assert "Montag" in hinweis.text
    # Ohne Bestätigung wird nichts gesetzt, also ist es egal.
    assert _auftrag(gesendet="1", rueckgabe_bis="Montag").pruefe_gesendet("same-origin") is None


# ── waehle_druckgruppen ──────────────────────────────────────────────────────

def test_alle_ohne_sperre_in_der_reihenfolge_der_daten() -> None:
    ergebnis = waehle_druckgruppen(_auftrag(), _daten("Deutsch", "Biologie"),
                                   ["Deutsch", "Biologie"], "split", {}, wort="Fach")
    assert ergebnis == (["Biologie", "Deutsch"], "split")


def test_bei_alle_fallen_gesperrte_faecher_weg() -> None:
    ergebnis = waehle_druckgruppen(_auftrag(), _daten("Deutsch", "Biologie"),
                                   ["Biologie", "Deutsch"], "alphabet", {"Deutsch": 2},
                                   wort="Fach")
    assert ergebnis == (["Biologie"], "alphabet")


def test_bei_alle_und_nur_gesperrten_faechern_gibt_es_keine_aufforderung() -> None:
    ergebnis = waehle_druckgruppen(_auftrag(), _daten("Deutsch"), ["Deutsch"], "alphabet",
                                   {"Deutsch": 1}, wort="Fach")
    assert isinstance(ergebnis, Hinweis) and ergebnis.status == 409
    assert "Alle Fächer" in ergebnis.text


@pytest.mark.parametrize("auftrag", [
    _auftrag(faecher_auswahl="individuell"),
    _auftrag(einzeln=True),
])
def test_ausdruecklich_gewaehltes_gesperrtes_fach_ist_409(auftrag: Druckauftrag) -> None:
    ergebnis = waehle_druckgruppen(auftrag, _daten("Deutsch", "Biologie"),
                                   ["Biologie", "Deutsch"], "alphabet", {"Deutsch": 1},
                                   wort="Fach")
    assert isinstance(ergebnis, Hinweis) and ergebnis.status == 409
    assert "offen: Deutsch." in ergebnis.text


def test_ein_fach_das_die_quelle_nicht_kennt_faellt_weg() -> None:
    ergebnis = waehle_druckgruppen(_auftrag(), _daten("Deutsch"), ["deutsch", "Latein"],
                                   "alphabet", {}, wort="Fach")
    assert ergebnis == (["Deutsch"], "alphabet")


@pytest.mark.parametrize(("iserv", "quelle"), [("", "in der Planungsdatei"), ("1", "in IServ")])
def test_nur_unbekannte_faecher_nennen_die_quelle(iserv: str, quelle: str) -> None:
    ergebnis = waehle_druckgruppen(_auftrag(iserv_stand=iserv), _daten("Deutsch"), ["Latein"],
                                   "alphabet", {}, wort="Fach")
    assert isinstance(ergebnis, Hinweis) and ergebnis.status == 400
    assert quelle in ergebnis.text


def test_unbekannte_reihenfolge_wird_alphabet() -> None:
    ergebnis = waehle_druckgruppen(_auftrag(), _daten("Deutsch"), ["Deutsch"], "quer", {},
                                   wort="Fach")
    assert ergebnis == (["Deutsch"], "alphabet")


def test_aufgabenfeld_gibt_es_nur_beim_fach() -> None:
    daten = Buecherdaten(schuljahr_id="2026/2027", schuljahr_name="Schuljahr 26/27",
                         je_fach={}, je_verlag={"Klett": LEER})
    fach = waehle_druckgruppen(_auftrag(), _daten("Deutsch"), ["Deutsch"], "aufgabenfeld", {},
                               wort="Fach")
    verlag = waehle_druckgruppen(_auftrag("verlag"), daten, ["Klett"], "aufgabenfeld", {},
                                 wort="Verlag")
    assert fach == (["Deutsch"], "aufgabenfeld")
    assert verlag == (["Klett"], "alphabet")


def test_ein_verlag_den_die_gedruckte_quelle_nicht_kennt_faellt_weg() -> None:
    """Wie beim Fach (Vorgabe vom 2026-12-12): ein Verlag nur in IServ (bzw. nur
    in der Datei) hat in der anderen Quelle keine Liste."""
    daten = Buecherdaten(schuljahr_id="2026/2027", schuljahr_name="Schuljahr 26/27",
                         je_fach={}, je_verlag={"Klett": LEER})
    ergebnis = waehle_druckgruppen(_auftrag("verlag"), daten, ["Klett", "Duden"], "alphabet",
                                   {}, wort="Verlag")
    assert ergebnis == (["Klett"], "alphabet")
    allein = waehle_druckgruppen(_auftrag("verlag", iserv_stand="1"), daten, ["Duden"],
                                 "alphabet", {}, wort="Verlag")
    assert isinstance(allein, Hinweis) and allein.status == 400
    assert allein.text == "Für die ausgewählten Verlage gibt es in IServ keine Bücherliste."


def test_leere_auswahl_ist_400() -> None:
    ergebnis = waehle_druckgruppen(_auftrag("verlag"), _daten(), [], "alphabet", {},
                                   wort="Verlag")
    assert ergebnis == Hinweis("Keine gültige Auswahl", "Es ist nichts ausgewählt.", 400)
