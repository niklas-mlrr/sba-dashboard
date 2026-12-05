"""Ein Fach ohne Buchreihe - „Fach hinzufügen“ (Vorgabe vom 2026-12-05).

Das Fach steht als eigene Zeile ohne ISBN und Jahrgang auf ``Fächer &
Jahrgang`` und trägt dort, wie jede Zeile eines Fachs, die
Fachlistenbestätigung. Mit seiner ersten Buchreihe fällt die Zeile weg.
"""
from __future__ import annotations

from datetime import date

import pytest
from openpyxl import load_workbook

from buecherlisten.planung import (
    FACH_BESTAETIGT,
    FACH_OFFEN,
    FACH_WARTEN,
    Buchplanung,
    Buchreiheneingabe,
    Fachzeile,
    Jahrgangseingabe,
    Schnappschuss,
    UngueltigeEingabe,
    bestaetige_fach,
    fach_bestaetigung,
    fach_status,
    fuege_buch_hinzu,
    fuege_fach_hinzu,
    halte_bestaetigung,
    lies_datei,
    schreibe_datei,
    sende_faecher,
    zusammenfuehren,
)
from buecherlisten.planung.anlegen import kopiere_vorjahr
from buecherlisten.planung.modelle import Buch

DEUTSCH = "9783060000005"
NEU = "9783161484100"


@pytest.fixture()
def stand() -> Buchplanung:
    return zusammenfuehren(None, Schnappschuss(
        schuljahr="2026/2027", vorjahr="2025/2026", stand=date(2026, 9, 19),
        buecher=(Buch(isbn=DEUTSCH, titel="Deutschbuch 5", verlag="Cornelsen",
                      kombinationen=(("Deutsch", 5),), leihbar_paare=(("Deutsch", 5),)),),
    ))


def _reihe() -> Buchreiheneingabe:
    return Buchreiheneingabe(titel="Kunst entdecken", verlag="Klett", neupreis=20.0,
                             leihgebuehr=None, bemerkung="")


def test_das_neue_fach_steht_ohne_buchreihe_in_der_datei(stand):
    neu = fuege_fach_hinzu(stand, fach="  Darstellendes   Spiel ")
    # Leerzeichen wie im Namen gemeint, nicht wie getippt.
    assert neu.leere_faecher == (Fachzeile(fach="Darstellendes Spiel"),)
    assert neu.faecher == ("Darstellendes Spiel", "Deutsch")
    assert neu.buecher_je_fach("Darstellendes Spiel") == ()
    assert fach_status(neu, "Darstellendes Spiel").status == FACH_OFFEN


@pytest.mark.parametrize(("name", "teil"), [
    ("", "Bitte den Namen"),
    ("   ", "Bitte den Namen"),
    ("(ohne Fach)", "kein Name für ein Fach"),
    ("Deutsch", "Das Fach Deutsch gibt es schon"),
    # Groß- und Kleinschreibung zählt nicht.
    ("deutsch", "Das Fach Deutsch gibt es schon"),
    # Die Fächer aus IServ gibt es auch dann, wenn die Datei sie nicht führt.
    ("mathematik", "Das Fach Mathematik gibt es schon"),
])
def test_ein_ungueltiger_name_wird_abgelehnt(stand, name, teil):
    with pytest.raises(UngueltigeEingabe, match=teil):
        fuege_fach_hinzu(stand, fach=name, vorhandene=["Mathematik"])


def test_ein_leeres_fach_gibt_es_nur_einmal(stand):
    neu = fuege_fach_hinzu(stand, fach="Kunst")
    with pytest.raises(UngueltigeEingabe, match="Das Fach Kunst gibt es schon"):
        fuege_fach_hinzu(neu, fach="KUNST")


def test_die_zeile_ohne_isbn_ueberlebt_schreiben_und_lesen(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    neu, _ = bestaetige_fach(fuege_fach_hinzu(stand, fach="Kunst"), fach="Kunst",
                             kuerzel="ABC", datum=date(2026, 9, 3))
    schreibe_datei(pfad, neu)

    gelesen = lies_datei(pfad)
    assert gelesen.leere_faecher == (Fachzeile("Kunst", "ABC", date(2026, 9, 3)),)
    assert gelesen.planung == neu.planung
    # In Excel: Fach und Bestätigung, ISBN und Jahrgang leer - an der Stelle des
    # Fachs im Alphabet.
    ws = load_workbook(pfad)["Fächer & Jahrgang"]
    kopf = [zelle.value for zelle in ws[1]]
    zeilen = [dict(zip(kopf, (zelle.value for zelle in zeile), strict=True))
              for zeile in ws.iter_rows(min_row=2)]
    assert [z["Fach"] for z in zeilen] == ["Deutsch", "Kunst"]
    kunst = zeilen[1]
    assert (kunst["ISBN"], kunst["Jahrgang"]) == (None, None)
    assert kunst["Fachlistenbestätigung Kürzel"] == "ABC"


def test_eine_zeile_ohne_isbn_aber_mit_jahrgang_ist_kein_fach(tmp_path, stand):
    pfad = tmp_path / "planung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    wb["Fächer & Jahrgang"].append([None, "Kunst", 7])
    wb.save(pfad)
    assert lies_datei(pfad).leere_faecher == ()


def test_ein_leeres_fach_laesst_sich_bestaetigen_senden_und_zurueckziehen(stand):
    leer = fuege_fach_hinzu(stand, fach="Kunst")

    bestaetigt, anzahl = bestaetige_fach(leer, fach="Kunst", kuerzel="ABC",
                                         datum=date(2026, 9, 3))
    assert anzahl == 1
    assert fach_status(bestaetigt, "Kunst").status == FACH_BESTAETIGT
    assert fach_bestaetigung(bestaetigt, "Kunst") == ("ABC", date(2026, 9, 3))
    # Die anderen Fächer bleiben, wie sie waren.
    assert fach_status(bestaetigt, "Deutsch").status == FACH_OFFEN

    zurueck, _ = bestaetige_fach(bestaetigt, fach="Kunst", kuerzel="", datum=None)
    assert fach_status(zurueck, "Kunst").status == FACH_OFFEN

    gesendet, faecher, _ = sende_faecher(leer, faecher=["Kunst"], abgabe=date(2026, 10, 1),
                                         heute=date(2026, 9, 20))
    assert faecher == ["Kunst"]
    status = fach_status(gesendet, "Kunst", heute=date(2026, 9, 20))
    assert (status.status, status.abgabe) == (FACH_WARTEN, date(2026, 10, 1))


def test_mit_der_ersten_buchreihe_faellt_die_zeile_weg(stand):
    leer = fuege_fach_hinzu(stand, fach="Kunst")
    neu = fuege_buch_hinzu(leer, isbn=NEU, fach="Kunst", buchreihe=_reihe(),
                           zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2028")])
    assert neu.leere_faecher == ()
    assert "Kunst" in neu.faecher
    assert [b.isbn for b in neu.buecher_je_fach("Kunst")] == [NEU]


def test_die_bestaetigung_geht_auf_die_erste_buchreihe_ueber(stand):
    bestaetigt, _ = bestaetige_fach(fuege_fach_hinzu(stand, fach="Kunst"), fach="Kunst",
                                    kuerzel="ABC", datum=date(2026, 9, 3))
    # Erst ab einem späteren Schuljahr: die Liste dieses Schuljahrs bleibt leer,
    # die Bestätigung bleibt stehen.
    spaeter = halte_bestaetigung(bestaetigt, fuege_buch_hinzu(
        bestaetigt, isbn=NEU, fach="Kunst", buchreihe=_reihe(),
        zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2028")]))
    assert fach_status(spaeter, "Kunst").status == FACH_BESTAETIGT
    assert spaeter.planungszeile(NEU, "Kunst", 7).kuerzel == "ABC"
    # Zum laufenden Schuljahr: die Liste ändert sich, die Bestätigung verfällt.
    jetzt = halte_bestaetigung(bestaetigt, fuege_buch_hinzu(
        bestaetigt, isbn=NEU, fach="Kunst", buchreihe=_reihe(),
        zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2026/2027")]))
    assert fach_status(jetzt, "Kunst").status != FACH_BESTAETIGT
    assert not jetzt.planungszeile(NEU, "Kunst", 7).kuerzel


def test_abgleich_und_kopie_ins_naechste_jahr_behalten_das_fach(stand):
    bestaetigt, _ = bestaetige_fach(fuege_fach_hinzu(stand, fach="Kunst"), fach="Kunst",
                                    kuerzel="ABC", datum=date(2026, 9, 3))
    abgeglichen = zusammenfuehren(bestaetigt, Schnappschuss(
        schuljahr="2026/2027", vorjahr="2025/2026", stand=date(2026, 9, 20), buecher=()))
    assert abgeglichen.leere_faecher == bestaetigt.leere_faecher

    kopie = kopiere_vorjahr(bestaetigt, schuljahr="2027/2028", abgelehnte_mitnehmen=False,
                            heute=date(2027, 6, 1))
    # Die Bestätigung galt der Liste des Vorjahrs.
    assert kopie.leere_faecher == (Fachzeile("Kunst"),)
