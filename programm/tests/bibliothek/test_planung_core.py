"""buecherlisten/planung: Mappe, Abgleich und die gerechneten Status - ohne Netz.

Die beiden Fragen, an denen diese Datei hängt:

1. **Überlebt Eingetragenes den Abgleich?** Eine Bemerkung, eine Rücklage
   und eine Planungszeile müssen einen Abruf aus IServ überstehen - sonst wäre
   die Datei nach dem ersten „Aktualisieren" leer.
2. **Fällt auf, wenn sich etwas ändert?** Ein neues Buch muss das Fach aus
   seiner Bestätigung werfen.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pytest

from buecherlisten.planung import (
    ANTRAG_ABGELEHNT,
    ANTRAG_GENEHMIGT,
    ANTRAG_OFFEN,
    ART_AUSMUSTERUNG,
    ART_EINFUEHRUNG,
    FACH_AUSSTEHEND,
    FACH_BESTAETIGT,
    FACH_OFFEN,
    FACH_WARTEN,
    PLANUNG_AUSGEMUSTERT,
    PLANUNG_GEPLANT,
    PLANUNG_LAEUFT_AUS,
    RANG_STANDARD,
    Aenderung,
    Antragsentscheidung,
    Buch,
    Buchplanung,
    Buchreiheneingabe,
    Fachstatus,
    Jahrgangseingabe,
    Ruecklageneingabe,
    Schnappschuss,
    UnbekanntesBuch,
    UngueltigeEingabe,
    aenderungen_im_schuljahr,
    aenderungsliste,
    alles_genehmigt,
    bestaetige_fach,
    entscheide_antrag,
    ersetze_isbn,
    fach_bestaetigung,
    fach_status,
    fuege_buch_hinzu,
    halte_bestaetigung,
    ist_wartemarke,
    lade_schnappschuss,
    lies_datei,
    lies_rang,
    naechster_rang,
    ordne_aenderungen,
    planungs_status,
    rang_text,
    reichweite,
    schreibe_datei,
    sende_faecher,
    setze_buchplanung,
    setze_buchreihe,
    setze_planung,
    setze_ruecklage,
    verbinde_fortlaufende,
    verbleib_der_buecher,
    verfallsgruende,
    wirkt_im_schuljahr,
    zu_entscheidende_antraege,
    zusammenfuehren,
)
from buecherlisten.planung.modelle import Buchbemerkung, Planungszeile

DEUTSCH = "9783060000005"
TERRA = "9783121000562"
ALT = "9783120000009"
KAUF = "9783140000000"


def _buecher() -> tuple[Buch, ...]:
    return (
        Buch(isbn=DEUTSCH, titel="Deutschbuch 5", verlag="Cornelsen",
             kombinationen=(("Deutsch", 5),), leihbar_paare=(("Deutsch", 5),),
             neupreis=22.5, leihgebuehr=5.0),
        # Ein Mehrjahresband in zwei Fächern: vier Zeilen auf "Fächer & Jahrgang".
        Buch(isbn=TERRA, titel="Terra 5/6", verlag="Klett",
             kombinationen=(("Erdkunde", 5), ("Erdkunde", 6),
                            ("Politik", 5), ("Politik", 6)),
             leihbar_paare=(("Erdkunde", 5), ("Erdkunde", 6), ("Politik", 5), ("Politik", 6)),
             neupreis=25.0, leihgebuehr=5.0),
        # Nur im Vorjahr und leihbar: das ist der Fall "ausgemustert", für den
        # eine Fachschaft Exemplare zurücklegen lassen möchte.
        Buch(isbn=ALT, titel="Chemie heute 9", verlag="Westermann",
             kombinationen=(("Chemie", 9),), leihbar_paare=(("Chemie", 9),),
             neupreis=30.0),
        # Kein Leihbuch: die Familien kaufen es selbst.
        Buch(isbn=KAUF, titel="Wörterbuch Latein", verlag="Langenscheidt",
             kombinationen=(("Latein", 7),), neupreis=19.9),
    )


def _schnappschuss(buecher=None, **felder) -> Schnappschuss:
    return Schnappschuss(
        schuljahr=felder.pop("schuljahr", "2026/2027"),
        vorjahr=felder.pop("vorjahr", "2025/2026"),
        buecher=buecher if buecher is not None else _buecher(),
        stand=felder.pop("stand", date(2026, 9, 19)),
        **felder,
    )


@pytest.fixture()
def stand() -> Buchplanung:
    return zusammenfuehren(None, _schnappschuss())


def _mit_bemerkung(stand, isbn, text):
    return replace(stand, bemerkungen=stand.bemerkungen + (Buchbemerkung(isbn, text),))


# ── Der Aufbau der Datei ─────────────────────────────────────────────────────


def test_die_achsen_gruppieren_wie_erwartet(stand):
    # Jedes Buch hat genau einen Verlag.
    assert stand.verlage == ("Cornelsen", "Klett", "Langenscheidt", "Westermann")
    # Ein Buch mit zwei Fächern steht in beiden.
    assert stand.faecher == ("Chemie", "Deutsch", "Erdkunde", "Latein", "Politik")
    assert [b.isbn for b in stand.buecher_je_fach("Politik")] == [TERRA]
    assert stand.jahrgaenge == (5, 6, 7, 9)
    # Die Paare, nicht das Kreuzprodukt: Terra steht viermal, nicht achtmal.
    assert stand.zeilen_des_buchs(stand.buch(TERRA)) == (
        ("Erdkunde", 5), ("Erdkunde", 6), ("Politik", 5), ("Politik", 6),
    )


def test_schreiben_und_lesen_ergibt_denselben_stand(tmp_path, stand):
    stand = _mit_bemerkung(stand, DEUTSCH, "Preis beim Verlag erfragt")
    stand = setze_ruecklage(stand, isbn=ALT, fach="Chemie", anzahl=5,
                            kuerzel="FK", datum=date(2026, 9, 2),
                            bemerkung="für die Sammlung")
    stand = setze_planung(stand, isbn=ALT, fach="Chemie", jahrgang=9,
                          ausgemustert_nach="2026/2027",
                          bemerkung_ausmusterung="FK 12.05.2026")
    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2027/2028", bemerkung_einfuehrung="Probeklasse")
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC",
                               datum=date(2026, 9, 3))

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    gelesen = lies_datei(pfad)

    assert gelesen.schuljahr == "2026/2027"
    assert gelesen.vorjahr == "2025/2026"
    assert gelesen.stand == date(2026, 9, 19)
    assert {b.isbn for b in gelesen.buecher} == {DEUTSCH, TERRA, ALT, KAUF}

    assert gelesen.bemerkung(DEUTSCH).bemerkung == "Preis beim Verlag erfragt"
    ruecklage = gelesen.ruecklage(ALT, "Chemie")
    assert (ruecklage.anzahl, ruecklage.bemerkung) == (5, "für die Sammlung")
    zeile = gelesen.planungszeile(ALT, "Chemie", 9)
    assert (zeile.ausgemustert_nach, zeile.bemerkung_einfuehrung,
            zeile.bemerkung_ausmusterung) == ("2026/2027", "", "FK 12.05.2026")
    geplant = gelesen.planungszeile(DEUTSCH, "Deutsch", 7)
    assert (geplant.eingefuehrt_ab, geplant.bemerkung_einfuehrung,
            geplant.bemerkung_ausmusterung) == ("2027/2028", "Probeklasse", "")
    bestaetigt = gelesen.planungszeile(DEUTSCH, "Deutsch", 5)
    assert (bestaetigt.kuerzel, bestaetigt.datum) == ("ABC", date(2026, 9, 3))


def test_buecher_kommen_mit_ihren_kombinationen_zurueck(tmp_path, stand):
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    gelesen = lies_datei(pfad)

    terra = gelesen.buch(TERRA)
    assert terra.faecher == ("Erdkunde", "Politik")
    assert terra.jahrgaenge == (5, 6)
    assert terra.jahrgaenge_im_fach("Politik") == (5, 6)
    assert terra.neupreis == 25.0
    assert terra.leihgebuehr == 5.0

    # Jedes Buch steht auf "Buchreihen" - auch das nur im Vorjahr geführte und
    # das Kaufbuch.
    assert gelesen.buch(ALT).neupreis == 30.0
    assert gelesen.leihbar(KAUF) is False
    assert gelesen.leihbar(ALT) is True


def test_eine_planung_ohne_heutiges_vorkommen_bleibt_erhalten(tmp_path, stand):
    """Einführung in einen Jahrgang, den das Buch noch gar nicht führt."""
    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2028/2029")
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    gelesen = lies_datei(pfad)

    zeile = gelesen.planungszeile(DEUTSCH, "Deutsch", 7)
    assert zeile.eingefuehrt_ab == "2028/2029"
    assert planungs_status(zeile, gelesen.schuljahr) == PLANUNG_GEPLANT
    # Der geplante Jahrgang wird dadurch **kein** eingeführter: er trägt eine
    # Einführung. Daran hängt, dass das Planungsmenü sie dort noch ändern lässt.
    assert gelesen.buch(DEUTSCH).jahrgaenge == (5,)
    assert gelesen.zeilen_des_buchs(gelesen.buch(DEUTSCH)) == (("Deutsch", 5), ("Deutsch", 7))


def test_ein_jahrgang_ohne_einfuehrung_gilt_als_eingefuehrt(tmp_path, stand):
    """Nur mit Ausmusterung, ohne Einführung: eingeführt, die Einführung gesperrt."""
    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=6,
                          ausgemustert_nach="2027/2028")
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    gelesen = lies_datei(pfad)
    assert gelesen.buch(DEUTSCH).kombinationen == (("Deutsch", 5), ("Deutsch", 6))


def test_das_menue_verlangt_fuer_einen_geplanten_jahrgang_die_einfuehrung(stand):
    """Sonst würde ein geplanter Jahrgang durch ein geleertes Feld still eingeführt."""
    with pytest.raises(UngueltigeEingabe, match="Jahrgang 7 das Schuljahr der Einführung"):
        setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
            Jahrgangseingabe(jahrgang=5),
            Jahrgangseingabe(jahrgang=7, ausgemustert_nach="2029/2030"),
        ])
    # Ein eingeführter Jahrgang braucht keine.
    neu = setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2029/2030")])
    assert neu.planungszeile(DEUTSCH, "Deutsch", 5).ausgemustert_nach == "2029/2030"


def test_eine_geleerte_planungszeile_kommt_nicht_als_leere_zeile_zurueck(tmp_path, stand):
    """Sonst ließe sich ein versehentlich angelegter Jahrgang nie mehr loswerden."""
    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2028/2029")
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)

    geleert = setze_planung(lies_datei(pfad), isbn=DEUTSCH, fach="Deutsch", jahrgang=7)
    schreibe_datei(pfad, geleert)
    gelesen = lies_datei(pfad)

    assert gelesen.planungszeile(DEUTSCH, "Deutsch", 7) is None
    assert gelesen.zeilen_des_buchs(gelesen.buch(DEUTSCH)) == (("Deutsch", 5),)


def test_in_excel_geaenderter_titel_ist_das_soll(tmp_path, stand):
    """Die Datei ist das Soll: ein in Excel überschriebener Titel bleibt stehen."""
    from openpyxl import load_workbook

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)

    wb = load_workbook(str(pfad))
    ws = wb["Buchreihen"]
    ws.cell(2, 1).value = "Von Hand verbogen"
    wb.save(str(pfad))

    # Der nächste Abgleich lässt ihn stehen; was IServ sagt, zeigt der Vergleich.
    neu = zusammenfuehren(lies_datei(pfad), _schnappschuss())
    assert any(b.titel == "Von Hand verbogen" for b in neu.buecher)


def test_die_alten_blaetter_verschwinden(tmp_path, stand):
    """Eine Datei des Aufbaus bis 2026-09-20 behält keine zweite Bücherliste."""
    from openpyxl import Workbook

    pfad = tmp_path / "Buchplanung.xlsx"
    wb = Workbook()
    wb.worksheets[0].title = "Preise je Verlag"
    for name in ("Bücher je Fach", "Bücher je Jahrgang", "Fachbestätigung"):
        wb.create_sheet(name)
    wb.save(str(pfad))

    schreibe_datei(pfad, stand)

    from openpyxl import load_workbook
    assert load_workbook(str(pfad)).sheetnames == [
        "Buchreihen", "Fächer & Jahrgang", "Rücklage", "Fächer", "Wahlregeln", "Info",
    ]


# ── Der Abgleich ─────────────────────────────────────────────────────────────


def test_eintragungen_ueberleben_den_abgleich(stand):
    stand = _mit_bemerkung(stand, DEUTSCH, "Preis beim Verlag erfragt")
    stand = setze_ruecklage(stand, isbn=ALT, fach="Chemie", anzahl=5)
    stand = setze_planung(stand, isbn=TERRA, fach="Erdkunde", jahrgang=7,
                          eingefuehrt_ab="2027/2028")
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))

    neu = zusammenfuehren(stand, _schnappschuss())

    assert neu.bemerkung(DEUTSCH).bemerkung == "Preis beim Verlag erfragt"
    assert neu.ruecklage(ALT, "Chemie").anzahl == 5
    assert neu.planungszeile(TERRA, "Erdkunde", 7).eingefuehrt_ab == "2027/2028"
    assert neu.planungszeile(DEUTSCH, "Deutsch", 5).kuerzel == "ABC"


def test_ein_aus_iserv_verschwundenes_buch_bleibt_in_der_datei(stand):
    """Verschwindet ein Buch aus IServ, ist das eine Abweichung - kein Aufräumen."""
    stand = _mit_bemerkung(stand, ALT, "läuft aus")
    stand = setze_ruecklage(stand, isbn=ALT, fach="Chemie", anzahl=5)
    ohne_alt = tuple(b for b in _buecher() if b.isbn != ALT)

    neu = zusammenfuehren(stand, _schnappschuss(ohne_alt))

    assert neu.buch(ALT) == stand.buch(ALT)
    assert neu.bemerkung(ALT).bemerkung == "läuft aus"
    assert neu.ruecklage(ALT, "Chemie").anzahl == 5
    assert not neu.warnungen


def test_ein_neues_buch_aus_iserv_wird_aufgenommen(stand):
    dazu = Buch(isbn=NEU, titel="Neu 7", verlag="Klett", kombinationen=(("Deutsch", 7),))
    neu = zusammenfuehren(stand, _schnappschuss(_buecher() + (dazu,)))
    assert neu.buch(NEU) == dazu


def test_faecher_und_jahrgaenge_bleiben_die_der_datei(stand):
    """Ein neuer Jahrgang in IServ wird markiert, nicht übernommen - und ein
    weggefallener nicht still ausgemustert."""
    anders = tuple(replace(b, kombinationen=(("Deutsch", 6),), ausgemustert=(("Deutsch", 5),))
                   if b.isbn == DEUTSCH else b for b in _buecher())
    neu = zusammenfuehren(stand, _schnappschuss(anders))
    assert neu.buch(DEUTSCH).kombinationen == (("Deutsch", 5),)
    assert not neu.planungszeile(DEUTSCH, "Deutsch", 5).ausgemustert_nach


def test_fehlendes_vorjahr_ist_kein_fehler_sondern_eine_warnung(stand):
    neu = zusammenfuehren(stand, _schnappschuss(warnungen=("Das Vorjahr fehlt.",)))
    assert "Das Vorjahr fehlt." in neu.warnungen


# ── Die gerechneten Status ───────────────────────────────────────────────────


def test_ein_neues_buch_wirft_das_fach_aus_seiner_bestaetigung(stand):
    stand, anzahl = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    assert anzahl == 1
    assert fach_status(stand, "Deutsch").status == FACH_BESTAETIGT

    zusaetzlich = _buecher() + (
        Buch(isbn="9783060000012", titel="Deutschbuch 6", verlag="Cornelsen",
             kombinationen=(("Deutsch", 6),), leihbar_paare=(("Deutsch", 6),), neupreis=23.0),
    )
    neu = zusammenfuehren(stand, _schnappschuss(zusaetzlich))
    # Ganz oder gar nicht: eine Liste mit einer unbestätigten Zeile ist offen.
    assert fach_status(neu, "Deutsch") == Fachstatus(FACH_OFFEN)


def test_ein_offener_antrag_zum_schuljahr_haelt_die_bestaetigung_auf(stand):
    stand = setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5),
        Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2026/2027", neu=True),
        Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2026/2027", neu=True),
        # Eine spätere Einführung ändert die Liste dieses Jahres nicht.
        Jahrgangseingabe(jahrgang=8, eingefuehrt_ab="2027/2028", neu=True),
    ])
    status = fach_status(stand, "Deutsch")
    assert status == Fachstatus(FACH_AUSSTEHEND, 2)
    assert status.text == "2 Anträge ausstehend"
    with pytest.raises(UngueltigeEingabe, match="2 Anträge ausstehend"):
        bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    # Abgelehnt ist entschieden: es hält nichts mehr auf.
    for jahrgang, ergebnis in ((6, ANTRAG_GENEHMIGT), (7, ANTRAG_ABGELEHNT)):
        stand = entscheide_antrag(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=jahrgang,
                                  art=ART_EINFUEHRUNG, ergebnis=ergebnis, signatur="SL")
    assert fach_status(stand, "Deutsch").text == "offen"
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    assert fach_status(stand, "Deutsch").status == FACH_BESTAETIGT


def test_ein_offener_antrag_nach_dem_vorjahr_zaehlt_auch(stand):
    stand = setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2025/2026"),
    ])
    assert fach_status(stand, "Deutsch").text == "1 Antrag ausstehend"


def test_bestaetigung_gilt_nur_dem_eigenen_fach(stand):
    """Terra steht in Erdkunde und Politik - Erdkunde bestätigt nicht für Politik."""
    stand, anzahl = bestaetige_fach(stand, fach="Erdkunde", kuerzel="ABC", datum=date(2026, 9, 3))
    assert anzahl == 2
    assert fach_status(stand, "Erdkunde").status == FACH_BESTAETIGT
    assert fach_status(stand, "Politik").status == FACH_OFFEN


def test_leeres_kuerzel_nimmt_die_bestaetigung_zurueck(stand):
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    zurueck, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="", datum=None)
    assert fach_status(zurueck, "Deutsch").status == FACH_OFFEN
    assert not zurueck.planungszeile(DEUTSCH, "Deutsch", 5).bestaetigt


def test_fach_ohne_bestaetigung_ist_offen(stand):
    assert fach_status(stand, "Erdkunde").status == FACH_OFFEN


@pytest.mark.parametrize(("zeile", "erwartet"), [
    (Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                   eingefuehrt_ab="2028/2029"), PLANUNG_GEPLANT),
    (Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                   ausgemustert_nach="2026/2027"), PLANUNG_LAEUFT_AUS),
    (Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                   ausgemustert_nach="2025/2026"), PLANUNG_AUSGEMUSTERT),
    # Erst künftig eingeführt und im selben Jahr wieder ausgemustert: noch geplant.
    (Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5, eingefuehrt_ab="2028/2029",
                   ausgemustert_nach="2028/2029"), PLANUNG_GEPLANT),
])
def test_planungsstatus_wird_gegen_das_schuljahr_gerechnet(zeile, erwartet):
    assert planungs_status(zeile, "2026/2027") == erwartet


@pytest.mark.parametrize(("zeile", "erwartet"), [
    (None, True),                                                        # im Einsatz
    (Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                   ausgemustert_nach="2029/2030"), True),                # läuft aus
    (Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                   eingefuehrt_ab="2028/2029"), False),                  # geplant
    (Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                   ausgemustert_nach="2025/2026"), False),               # ausgemustert
])
def test_wirkt_im_schuljahr_trennt_da_von_nicht_da(zeile, erwartet):
    """"läuft aus" heißt: dieses Jahr noch da, ausgemustert wird erst danach."""
    assert wirkt_im_schuljahr(zeile, "2026/2027") is erwartet


# ── Das Planungsmenü: alle Zeilen eines Buchs in einem Fach ──────────────────


def test_setze_buchplanung_schreibt_mehrere_jahrgaenge_und_entfernt_fehlende(stand):
    neu = setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2029/2030",
                         bemerkung_ausmusterung="FK"),
        Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2028/2029"),
        Jahrgangseingabe(jahrgang=8, eingefuehrt_ab="2029/2030"),
    ], ruecklage=Ruecklageneingabe(anzahl=4, bemerkung="für die Sammlung"))
    assert neu.planungszeile(DEUTSCH, "Deutsch", 5).ausgemustert_nach == "2029/2030"
    assert neu.planungszeile(DEUTSCH, "Deutsch", 8).eingefuehrt_ab == "2029/2030"
    assert neu.ruecklage(DEUTSCH, "Deutsch").anzahl == 4

    # Jahrgang 8 nicht mehr mitgeschickt: das Menü zeigt den ganzen Stand, also
    # heißt "fehlt" hier "gelöscht".
    ohne = setze_buchplanung(neu, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2029/2030"),
        Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2028/2029"),
    ])
    assert ohne.planungszeile(DEUTSCH, "Deutsch", 8) is None


def test_derselbe_jahrgang_zweimal_wird_abgelehnt(stand):
    with pytest.raises(UngueltigeEingabe, match="zweimal"):
        setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
            Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2028/2029"),
            Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2028/29"),
        ])


def test_zwei_zeilen_eines_jahrgangs_duerfen_sich_nicht_ueberschneiden(stand):
    with pytest.raises(UngueltigeEingabe, match="überschneiden"):
        setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
            Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2028/2029"),
            Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2029/2030"),
        ])
    # Die eingeführte Zeile läuft, solange sie keine Ausmusterung hat.
    with pytest.raises(UngueltigeEingabe, match="überschneiden"):
        setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
            Jahrgangseingabe(jahrgang=5, bisher_ab=""),
            Jahrgangseingabe(jahrgang=5, eingefuehrt_ab="2026/2027", leihbar=False, neu=True),
        ])


def test_die_ausmusterung_darf_nicht_vor_der_einfuehrung_liegen(stand):
    """ASJ < ESJ ist nicht eintragbar (Entscheidung 2026-11-04); ASJ = ESJ schon."""
    with pytest.raises(UngueltigeEingabe, match="wenn es erst ab 2028/2029 eingeführt"):
        setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
            Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2028/2029",
                             ausgemustert_nach="2027/2028"),
        ])
    with pytest.raises(UngueltigeEingabe, match="wenn es erst ab 2028/2029 eingeführt"):
        setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                      eingefuehrt_ab="2028/2029", ausgemustert_nach="2027/28")
    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2028/2029", ausgemustert_nach="2028/2029")
    assert not stand.planungszeile(DEUTSCH, "Deutsch", 7, "2028/2029").verkehrt


# ── „leihbar“ je Zeile ───────────────────────────────────────────────────────


def _teile_deutsch(stand):
    """Wie das Menü „leihbar“ an Deutsch 5 umschaltet: die alte Zeile endet mit
    dem Vorjahr, die neue beginnt mit dem Schuljahr."""
    return setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2025/2026", leihbar=True, bisher_ab=""),
        Jahrgangseingabe(jahrgang=5, eingefuehrt_ab="2026/2027", leihbar=False, neu=True),
    ])


def test_leihbar_steht_je_zeile(stand):
    assert stand.planungszeile(DEUTSCH, "Deutsch", 5).leihbar
    assert not stand.planungszeile(KAUF, "Latein", 7).leihbar
    assert stand.leihbar(DEUTSCH) and not stand.leihbar(KAUF)
    # Nur eine Zeile umschalten, ohne die anderen anzufassen.
    neu = setze_planung(stand, isbn=TERRA, fach="Politik", jahrgang=6, leihbar=False)
    assert not neu.planungszeile(TERRA, "Politik", 6).leihbar
    assert neu.planungszeile(TERRA, "Politik", 5).leihbar
    assert neu.planungszeile(TERRA, "Erdkunde", 6).leihbar
    # ``None`` lässt den Wert stehen.
    assert setze_planung(neu, isbn=TERRA, fach="Politik", jahrgang=6,
                         ausgemustert_nach="2030/2031").planungszeile(TERRA, "Politik", 6).leihbar \
        is False


def test_ein_wechsel_von_leihbar_sind_zwei_zeilen(tmp_path, stand):
    neu = _teile_deutsch(stand)
    alt, jetzt = neu.zeilen_des_paars(DEUTSCH, "Deutsch", 5)
    assert (alt.eingefuehrt_ab, alt.ausgemustert_nach, alt.leihbar) == ("", "2025/2026", True)
    assert (jetzt.eingefuehrt_ab, jetzt.ausgemustert_nach, jetzt.leihbar) \
        == ("2026/2027", "", False)
    # Die maßgebliche Zeile ist die, die dieses Schuljahr wirkt.
    assert neu.planungszeile(DEUTSCH, "Deutsch", 5) == jetzt
    assert neu.planungszeile(DEUTSCH, "Deutsch", 5, "") == alt
    assert planungs_status(alt, neu.schuljahr) == PLANUNG_AUSGEMUSTERT
    assert wirkt_im_schuljahr(jetzt, neu.schuljahr)
    # Das Buch bleibt in der Bücherliste, jetzt als Kaufbuch.
    assert neu.korrekturen_fuer_iserv()[DEUTSCH]["borrowable"] == {5: False}
    assert neu.leihbar(DEUTSCH)  # die alte Zeile war leihbar: Rücklage bleibt möglich

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, neu)
    gelesen = lies_datei(pfad)
    assert gelesen.zeilen_des_paars(DEUTSCH, "Deutsch", 5) == (alt, jetzt)
    assert gelesen.buch(DEUTSCH).kombinationen == (("Deutsch", 5),)
    # Ein Abgleich lässt beide stehen.
    assert zusammenfuehren(gelesen, _schnappschuss()).zeilen_des_paars(
        DEUTSCH, "Deutsch", 5) == (alt, jetzt)


def test_ein_wechsel_von_leihbar_ist_ein_antrag_mit_partner(stand):
    neu = _teile_deutsch(stand)
    antraege = [a for a in aenderungen_im_schuljahr(neu) if a.isbn == DEUTSCH]
    assert sorted((a.art, a.schuljahr, a.leihbar) for a in antraege) == [
        (ART_AUSMUSTERUNG, "2025/2026", True), (ART_EINFUEHRUNG, "2026/2027", False)]
    verbleib = verbleib_der_buecher(neu, antraege)
    # Weder ganz neu noch ganz weg: das Buch bleibt in der Liste.
    assert not verbleib[(DEUTSCH, ART_EINFUEHRUNG)].ganz
    assert not verbleib[(DEUTSCH, ART_AUSMUSTERUNG)].ganz
    # Entschieden wird je Zeile - über die Einführung gewählt.
    entschieden = entscheide_antrag(neu, isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                                    art=ART_AUSMUSTERUNG, ergebnis="genehmigt", signatur="SL",
                                    eingefuehrt_ab="", heute=date(2026, 10, 1))
    assert entschieden.planungszeile(DEUTSCH, "Deutsch", 5, "").antrag_ausmusterung.status \
        == ANTRAG_GENEHMIGT
    assert entschieden.planungszeile(DEUTSCH, "Deutsch", 5, "2026/2027") \
        .antrag_ausmusterung.status == ANTRAG_OFFEN


def test_rueckgaengig_macht_aus_zwei_zeilen_wieder_eine(stand):
    """Das Menü entfernt die neue Zeile und gibt der alten ihre Ausmusterung zurück."""
    geteilt = _teile_deutsch(stand)
    zurueck = setze_buchplanung(geteilt, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="", leihbar=True, bisher_ab=""),
    ])
    assert zurueck.zeilen_des_paars(DEUTSCH, "Deutsch", 5) == (
        stand.planungszeile(DEUTSCH, "Deutsch", 5),)


def test_eine_ausgemusterte_zeile_behaelt_ihren_wert_wenn_die_neue_umschaltet(stand):
    geteilt = _teile_deutsch(stand)
    # Die neue Zeile beginnt dieses Schuljahr: einfach umschalten.
    neu = setze_buchplanung(geteilt, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2025/2026", bisher_ab=""),
        Jahrgangseingabe(jahrgang=5, eingefuehrt_ab="2026/2027", leihbar=True,
                         bisher_ab="2026/2027"),
    ])
    assert [z.leihbar for z in neu.zeilen_des_paars(DEUTSCH, "Deutsch", 5)] == [True, True]


def _zeilen_von_deutsch_5(*zeilen: Planungszeile) -> Buchplanung:
    stand = zusammenfuehren(None, _schnappschuss())
    andere = tuple(z for z in stand.planung if (z.isbn, z.jahrgang) != (DEUTSCH, 5))
    return replace(stand, planung=andere + zeilen)


def _z(ab="", nach="", leihbar=True, **felder) -> Planungszeile:
    return Planungszeile(DEUTSCH, "Deutsch", 5, eingefuehrt_ab=ab, ausgemustert_nach=nach,
                         leihbar=leihbar, **felder)


def test_lueckenlos_anschliessende_zeilen_gleicher_leihbarkeit_werden_eine():
    genehmigt = Antragsentscheidung("genehmigt", "SL", date(2026, 10, 1))
    stand = _zeilen_von_deutsch_5(
        _z(nach="2025/2026", bemerkung_einfuehrung="von Anfang an",
           bemerkung_ausmusterung="alt", antrag_ausmusterung=genehmigt),
        _z(ab="2026/2027", nach="2029/2030", bemerkung_einfuehrung="neu",
           bemerkung_ausmusterung="zum Schluss", kuerzel="FK",
           antrag_einfuehrung=genehmigt, antrag_ausmusterung=genehmigt))
    (zeile,) = verbinde_fortlaufende(stand).zeilen_des_paars(DEUTSCH, "Deutsch", 5)
    assert (zeile.eingefuehrt_ab, zeile.ausgemustert_nach, zeile.leihbar) \
        == ("", "2029/2030", True)
    # Die Anträge zum Wechsel fallen weg, die Ausmusterung der späteren bleibt.
    assert zeile.antrag_ausmusterung == genehmigt
    assert zeile.antrag_einfuehrung == Antragsentscheidung()
    # Die Bemerkungen zum Wechsel gehen nicht verloren: sie stehen vor der
    # zur Ausmusterung der späteren Zeile.
    assert (zeile.bemerkung_einfuehrung, zeile.bemerkung_ausmusterung, zeile.kuerzel) \
        == ("von Anfang an", "alt / neu / zum Schluss", "FK")


def test_eine_kette_wird_ganz_verbunden():
    stand = _zeilen_von_deutsch_5(_z(nach="2025/2026"), _z(ab="2026/27", nach="2026/2027"),
                                  _z(ab="2027/2028"))
    (zeile,) = verbinde_fortlaufende(stand).zeilen_des_paars(DEUTSCH, "Deutsch", 5)
    assert (zeile.eingefuehrt_ab, zeile.ausgemustert_nach) == ("", "")


@pytest.mark.parametrize("spaeter", [
    _z(ab="2026/2027", leihbar=False),      # anderes Häkchen: ein echter Wechsel
    _z(ab="2027/2028"),                     # ein Jahr Lücke
])
def test_ein_wechsel_oder_eine_luecke_bleiben_zwei_zeilen(spaeter):
    stand = _zeilen_von_deutsch_5(_z(nach="2025/2026"), spaeter)
    assert verbinde_fortlaufende(stand) is stand


def test_eine_alte_datei_bekommt_leihbar_je_zeile_aus_buchreihen(tmp_path, stand):
    from openpyxl import load_workbook

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    # Den Aufbau bis 2026-10-10 nachstellen: „leihbar“ auf „Buchreihen“, nicht
    # auf „Fächer & Jahrgang“.
    wb = load_workbook(pfad)
    reihen, paare = wb["Buchreihen"], wb["Fächer & Jahrgang"]
    spalte = [c.value for c in paare[1]].index("leihbar") + 1
    paare.delete_cols(spalte)
    reihen.cell(1, reihen.max_column + 1, "leihbar")
    isbn_spalte = [c.value for c in reihen[1]].index("ISBN") + 1
    for nummer in range(2, reihen.max_row + 1):
        isbn = reihen.cell(nummer, isbn_spalte).value
        reihen.cell(nummer, reihen.max_column, "nein" if isbn in (KAUF, TERRA) else "ja")
    wb.save(pfad)

    gelesen = lies_datei(pfad)
    assert gelesen.planungszeile(DEUTSCH, "Deutsch", 5).leihbar
    assert not gelesen.planungszeile(TERRA, "Politik", 6).leihbar
    assert not gelesen.planungszeile(KAUF, "Latein", 7).leihbar

    schreibe_datei(pfad, gelesen)
    wb = load_workbook(pfad)
    assert "leihbar" not in [c.value for c in wb["Buchreihen"][1]]
    assert [c.value for c in wb["Fächer & Jahrgang"][1]][:4] == ["ISBN", "Fach", "Jahrgang", "leihbar"]
    assert lies_datei(pfad).planungszeile(DEUTSCH, "Deutsch", 5).leihbar


def test_bestaetigung_bleibt_bei_einer_aenderung_fuer_ein_kuenftiges_jahr(stand):
    """Was erst 2029 greift, ändert die Liste nicht, die 2026 bestätigt wurde."""
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    neu = halte_bestaetigung(stand, setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2029/2030"),
        # Eine neue Zeile für später übernimmt die Bestätigung des Fachs.
        Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2027/2028", neu=True),
    ]))
    for jahrgang in (5, 6):
        zeile = neu.planungszeile(DEUTSCH, "Deutsch", jahrgang)
        assert (zeile.kuerzel, zeile.datum) == ("ABC", date(2026, 9, 3))
    assert verfallsgruende(stand, neu, "Deutsch") == ()
    assert fach_status(neu, "Deutsch").status == FACH_BESTAETIGT


@pytest.mark.parametrize(("eingabe", "status", "grund"), [
    # Ab sofort weg: zugleich ein offener Antrag, der das Bestätigen aufhält …
    (Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2025/2026"), FACH_AUSSTEHEND,
     "Jg. 5: Ausmusterung nach 2025/2026 (leihbar)"),
    # Ein eingeführter Jahrgang wird nicht nachträglich „erst geplant“: seine
    # Einführung ist vollzogen (tests/bibliothek/test_planung_vollzogen.py).
])
def test_bestaetigung_faellt_weg_wenn_sich_das_laufende_schuljahr_aendert(
        stand, eingabe, status, grund):
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    geaendert = setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[eingabe])
    assert verfallsgruende(stand, geaendert, "Deutsch") == (grund,)
    neu = halte_bestaetigung(stand, geaendert)
    assert not any(z.bestaetigt for z in neu.planung_des_fachs("Deutsch"))
    assert fach_status(neu, "Deutsch").status == status


def test_eine_bemerkung_laesst_die_bestaetigung_stehen(stand):
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    neu = halte_bestaetigung(stand, setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, bemerkung_ausmusterung="noch offen"),
    ]))
    assert fach_status(neu, "Deutsch").status == FACH_BESTAETIGT


def test_ein_verschobener_eintrag_laesst_die_bestaetigung_verfallen(stand):
    """Eine Ausmusterung nach dem Vorjahr, die auf später verschoben wird, ändert die Liste."""
    stand = setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2025/2026"),
    ])
    stand = entscheide_antrag(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                              art=ART_AUSMUSTERUNG, ergebnis=ANTRAG_GENEHMIGT, signatur="SL")
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    geaendert = setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2026/2027"),
    ])
    assert verfallsgruende(stand, geaendert, "Deutsch") == (
        "Jg. 5: Ausmusterung nach 2025/2026 (leihbar) (entfernt)",)
    assert fach_status(halte_bestaetigung(stand, geaendert), "Deutsch").status == FACH_OFFEN


def test_das_menue_weist_ein_fremdes_fach_ab(stand):
    with pytest.raises(UngueltigeEingabe, match="gehört nicht zum Fach"):
        setze_buchplanung(stand, isbn=DEUTSCH, fach="Chemie",
                          zeilen=[Jahrgangseingabe(jahrgang=5)])


# ── Was nicht eingetragen werden darf ────────────────────────────────────────


def test_unbekannte_isbn_wird_abgelehnt(stand):
    with pytest.raises(UnbekanntesBuch):
        setze_planung(stand, isbn="9780000000000", fach="Deutsch", jahrgang=5,
                      eingefuehrt_ab="2027/2028")


def test_ausmusterung_vor_der_einfuehrung_wird_abgelehnt(stand):
    with pytest.raises(UngueltigeEingabe):
        setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                      eingefuehrt_ab="2027/2028", ausgemustert_nach="2026/2027")


def test_auch_ein_kaufbuch_wird_eingefuehrt_und_ausgemustert(stand):
    """Ausgemustert wird die Bücherliste, nicht der Bestand der Schule.

    Bis 2026-09-20 wies ``setze_planung`` die Ausmusterung eines Kaufbuchs ab.
    Das verwechselte zwei Dinge: auch ein Buch, das die Familien selbst kaufen,
    steht bis zu einem Schuljahr auf der Liste und danach nicht mehr.
    """
    neu = setze_planung(stand, isbn=KAUF, fach="Latein", jahrgang=7,
                        ausgemustert_nach="2026/2027")
    neu = setze_planung(neu, isbn=KAUF, fach="Latein", jahrgang=8,
                        eingefuehrt_ab="2027/2028", ausgemustert_nach="2028/2029")
    zeile = neu.planungszeile(KAUF, "Latein", 7)
    assert planungs_status(zeile, neu.schuljahr) == PLANUNG_LAEUFT_AUS
    spaeter = neu.planungszeile(KAUF, "Latein", 8)
    assert (spaeter.eingefuehrt_ab, spaeter.ausgemustert_nach) == ("2027/2028", "2028/2029")


def test_fuer_ein_kaufbuch_gibt_es_keine_ruecklage(stand):
    """Was die Schule nie besessen hat, kann sie nicht zurücklegen."""
    with pytest.raises(UngueltigeEingabe, match="lässt sich nichts zurücklegen"):
        setze_ruecklage(stand, isbn=KAUF, fach="Latein", anzahl=3)


def test_eine_leere_ruecklage_bleibt_auch_beim_kaufbuch_erlaubt(stand):
    """Sonst ließe sich ein Wunsch von vor dieser Regel nie wieder löschen."""
    assert setze_ruecklage(stand, isbn=KAUF, fach="Latein", anzahl=None) is not None


def test_ein_ehemals_leihbares_buch_darf_eine_ruecklage_haben(stand):
    """ALT kommt nur noch im Vorjahr vor - genau dafür gibt es die Rücklage."""
    neu = setze_ruecklage(stand, isbn=ALT, fach="Chemie", anzahl=5)
    assert neu.ruecklage(ALT, "Chemie").anzahl == 5


def test_schuljahr_ohne_schraegstrich_wird_abgelehnt(stand):
    with pytest.raises(UngueltigeEingabe):
        setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                      eingefuehrt_ab="2027")


def test_planung_fuer_ein_fremdes_fach_wird_abgelehnt(stand):
    with pytest.raises(UngueltigeEingabe):
        setze_planung(stand, isbn=DEUTSCH, fach="Chemie", jahrgang=5,
                      eingefuehrt_ab="2027/2028")


def test_ruecklage_fuer_ein_fremdes_fach_wird_abgelehnt(stand):
    with pytest.raises(UngueltigeEingabe):
        setze_ruecklage(stand, isbn=DEUTSCH, fach="Chemie", anzahl=3)


def test_ruecklage_bekommt_ohne_angabe_den_status_gewuenscht(stand):
    neu = setze_ruecklage(stand, isbn=ALT, fach="Chemie", anzahl=4)
    assert neu.ruecklage(ALT, "Chemie").status == "gewünscht"


# ── Laden aus IServ ──────────────────────────────────────────────────────────


class _ZweiJahre:
    """Ein IServ, in dem sich das Vorjahr vom laufenden Jahr unterscheidet."""

    # (ISBN, Titel, Fächer, Preis, leihbar)
    LISTEN = {
        "2026/2027": {5: [(DEUTSCH, "Deutschbuch 5", ["Deutsch"], 22.5, True)]},
        "2025/2026": {5: [(DEUTSCH, "Deutschbuch 5", ["Deutsch"], 21.0, True)],
                      9: [(ALT, "Chemie heute 9", ["Chemie"], 30.0, True),
                          (KAUF, "Wörterbuch Latein", ["Latein"], 19.9, False)]},
    }

    class _Schuljahre:
        # Kennung und Anzeigename sind verschieden - wie im echten IServ.
        def get_current(self):
            return {"id": "2026/2027", "name": "Schuljahr 26/27"}

        def get_by_id(self, kennung):
            return {"id": kennung, "name": "Schuljahr 26/27"}

        def get_booklists(self, kennung):
            if kennung not in _ZweiJahre.LISTEN:
                raise LookupError(f"Schuljahr {kennung} gibt es nicht.")
            return [{"id": 100 + g, "grade": g} for g in sorted(_ZweiJahre.LISTEN[kennung])]

        def get_booklist(self, kennung, listen_id):
            grade = listen_id - 100
            return {"sections": [{"options": [{"items": [
                {"borrowable": leihbar, "series": isbn,
                 "series_data": {"isbn": isbn, "title": titel, "subjectsFlat": faecher,
                                 "publisher": "Cornelsen", "price": preis, "fee": 5.0}}
                for isbn, titel, faecher, preis, leihbar in _ZweiJahre.LISTEN[kennung][grade]
            ]}]}]}

    def __init__(self):
        self.schoolyears = self._Schuljahre()


def test_schnappschuss_legt_beide_schuljahre_uebereinander():
    schnappschuss = lade_schnappschuss(_ZweiJahre(), heute=date(2026, 9, 19))

    # Die Kennung, nicht der Name: mit ihr adressiert IServ das Schuljahr, und
    # nur sie lässt sich mit "Einführung" und "Ausmusterung" vergleichen.
    assert schnappschuss.schuljahr == "2026/2027"
    assert schnappschuss.name == "Schuljahr 26/27"
    assert schnappschuss.vorjahr == "2025/2026"
    je_isbn = {buch.isbn: buch for buch in schnappschuss.buecher}
    assert je_isbn[DEUTSCH].kombinationen == (("Deutsch", 5),)
    # Leihbar und nur im Vorjahr: bleibt in der Datei, es liegt im Bestand.
    assert je_isbn[ALT].kombinationen == (("Chemie", 9),)
    # Kein Leihbuch und aus der Liste verschwunden: nichts mehr zu planen.
    assert KAUF not in je_isbn
    assert not schnappschuss.warnungen


def test_fehlendes_vorjahr_bricht_den_abruf_nicht_ab():
    schnappschuss = lade_schnappschuss(_ZweiJahre(), vorjahr="2019/2020",
                                       heute=date(2026, 9, 19))
    assert {b.isbn for b in schnappschuss.buecher} == {DEUTSCH}
    assert any("2019/2020" in warnung for warnung in schnappschuss.warnungen)


# ── Korrekturen an der Buchreihe ─────────────────────────────────────────────


def _reihe(buch: Buch, **felder) -> Buchreiheneingabe:
    return Buchreiheneingabe(**{
        "titel": buch.titel, "verlag": buch.verlag,
        "neupreis": buch.neupreis, "leihgebuehr": buch.leihgebuehr, **felder,
    })


def test_titel_und_preis_werden_geaendert(stand):
    buch = stand.buch(DEUTSCH)
    neu = setze_buchreihe(stand, isbn=DEUTSCH,
                          eingabe=_reihe(buch, titel="Deutschbuch 5 (NRW)", neupreis=24.0))

    geaendert = neu.buch(DEUTSCH)
    assert geaendert.titel == "Deutschbuch 5 (NRW)"
    assert geaendert.neupreis == 24.0
    # Für das PDF gelten die Werte der Datei - für jedes Buch, alle Felder.
    assert neu.korrekturen_fuer_iserv()[DEUTSCH] == {
        "title": "Deutschbuch 5 (NRW)", "publisher": "Cornelsen", "price": 24.0,
        "fee": 5.0, "borrowable": {5: True}}
    assert set(neu.korrekturen_fuer_iserv()) == {b.isbn for b in neu.buecher}


def test_ein_leerer_preis_ist_leer(stand):
    """Bis 2026-09-25 hieß ein leerer Preis „wie in IServ“; die Datei kennt IServ nicht mehr."""
    buch = stand.buch(DEUTSCH)
    neu = setze_buchreihe(stand, isbn=DEUTSCH, eingabe=_reihe(buch, leihgebuehr=None))
    assert neu.buch(DEUTSCH).leihgebuehr is None


@pytest.mark.parametrize("felder, teil", [
    ({"titel": "  "}, "Titel"),
    ({"verlag": ""}, "Verlag"),
    ({"neupreis": -1.0}, "Neupreis"),
])
def test_ungueltige_buchreihe_wird_abgelehnt(stand, felder, teil):
    buch = stand.buch(DEUTSCH)
    with pytest.raises(UngueltigeEingabe, match=teil):
        setze_buchreihe(stand, isbn=DEUTSCH, eingabe=_reihe(buch, **felder))


def test_die_buchreihe_steht_ohne_kommentar_in_der_datei(tmp_path, stand):
    from openpyxl import load_workbook

    buch = stand.buch(ALT)
    stand = setze_buchreihe(stand, isbn=ALT,
                            eingabe=_reihe(buch, verlag="Westermann Schulbuch", neupreis=31.0))
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)

    ws = load_workbook(str(pfad))["Buchreihen"]
    kopf = {ws.cell(1, s).value: s for s in range(1, ws.max_column + 1)}
    (zeile,) = [z for z in range(2, ws.max_row + 1) if ws.cell(z, kopf["ISBN"]).value == ALT]
    assert ws.cell(zeile, kopf["Verlag"]).value == "Westermann Schulbuch"
    assert all(ws.cell(zeile, s).comment is None for s in kopf.values())

    gelesen = lies_datei(pfad).buch(ALT)
    assert (gelesen.verlag, gelesen.neupreis) == ("Westermann Schulbuch", 31.0)


def test_ein_alter_kommentar_faellt_weg_und_der_wert_bleibt(tmp_path, stand):
    """Bis 2026-09-25 trug eine korrigierte Zelle „in IServ: …“ als Kommentar."""
    from openpyxl import load_workbook
    from openpyxl.comments import Comment

    stand = setze_buchreihe(stand, isbn=ALT, eingabe=_reihe(stand.buch(ALT), titel="Chemie 9"))
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(str(pfad))
    ws = wb["Buchreihen"]
    for zeile in range(2, ws.max_row + 1):
        if ws.cell(zeile, 1).value == "Chemie 9":
            ws.cell(zeile, 1).comment = Comment("in IServ: Chemie heute 9", "Dashboard")
    wb.save(str(pfad))

    gelesen = lies_datei(pfad)
    assert gelesen.buch(ALT).titel == "Chemie 9"
    schreibe_datei(pfad, gelesen)
    ws = load_workbook(str(pfad))["Buchreihen"]
    assert not any(zelle.comment for reihe in ws.iter_rows() for zelle in reihe)


def test_der_abgleich_behaelt_die_werte_der_datei(stand):
    """Die Datei ist das Soll: ein neuer IServ-Preis ändert sie nicht."""
    stand = setze_buchreihe(stand, isbn=DEUTSCH, eingabe=_reihe(
        stand.buch(DEUTSCH), titel="Deutschbuch 5 NRW"))
    frisch = tuple(replace(b, neupreis=23.9) if b.isbn == DEUTSCH else b for b in _buecher())
    buch = zusammenfuehren(stand, _schnappschuss(frisch)).buch(DEUTSCH)
    assert (buch.titel, buch.neupreis) == ("Deutschbuch 5 NRW", 22.5)


def test_die_alte_korrekturen_mappe_verliert_ihr_blatt(tmp_path, stand):
    """Das Blatt "Korrekturen" gab es nur am 2026-09-24 für einige Stunden."""
    from openpyxl import load_workbook

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(str(pfad))
    wb.create_sheet("Korrekturen")
    wb.save(str(pfad))

    schreibe_datei(pfad, lies_datei(pfad))
    assert "Korrekturen" not in load_workbook(str(pfad)).sheetnames


# ── Ein Buch in ein Fach aufnehmen ───────────────────────────────────────────

NEU = "9783161484100"


def _einfuehrung(*jahrgaenge: int, ab: str = "2027/2028") -> list[Jahrgangseingabe]:
    return [Jahrgangseingabe(jahrgang=j, eingefuehrt_ab=ab) for j in jahrgaenge]


def test_ein_buch_aus_einem_anderen_fach_kommt_ueber_seine_jahrgaenge_dazu(stand):
    terra = stand.buch(TERRA)
    neu = fuege_buch_hinzu(stand, isbn="978-3-12-100056-2", fach="Deutsch",
                           buchreihe=_reihe(terra), zeilen=_einfuehrung(7, 8))

    assert [b.isbn for b in neu.buecher_je_fach("Deutsch")] == [DEUTSCH, TERRA]
    assert neu.planungszeile(TERRA, "Deutsch", 7).eingefuehrt_ab == "2027/2028"
    assert planungs_status(neu.planungszeile(TERRA, "Deutsch", 8), neu.schuljahr) \
        == PLANUNG_GEPLANT
    # Dasselbe Buch, keine Kopie, mit denselben Werten.
    assert len(neu.buecher) == len(stand.buecher)
    assert neu.buch(TERRA) == terra
    # Für später eingeführt: die Liste dieses Schuljahrs bleibt, wie sie
    # bestätigt wurde, und die neue Zeile übernimmt die Bestätigung …
    bestaetigt, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=date(2026, 9, 3))
    nachher = halte_bestaetigung(bestaetigt, fuege_buch_hinzu(
        bestaetigt, isbn=TERRA, fach="Deutsch", buchreihe=_reihe(terra), zeilen=_einfuehrung(7)))
    assert fach_status(nachher, "Deutsch").status == FACH_BESTAETIGT
    assert nachher.planungszeile(TERRA, "Deutsch", 7).kuerzel == "ABC"
    # … zum laufenden Schuljahr eingeführt verfällt sie, und der Antrag steht aus.
    nachher = halte_bestaetigung(bestaetigt, fuege_buch_hinzu(
        bestaetigt, isbn=TERRA, fach="Deutsch", buchreihe=_reihe(terra),
        zeilen=_einfuehrung(7, ab="2026/2027")))
    assert fach_status(nachher, "Deutsch").text == "1 Antrag ausstehend"
    assert not nachher.planungszeile(DEUTSCH, "Deutsch", 5).bestaetigt


def test_eine_abweichende_buchreihe_gilt(stand):
    terra = stand.buch(TERRA)
    neu = fuege_buch_hinzu(stand, isbn=TERRA, fach="Deutsch",
                           buchreihe=_reihe(terra, neupreis=26.0), zeilen=_einfuehrung(7))
    assert neu.buch(TERRA).neupreis == 26.0


def test_eine_neue_isbn_legt_das_buch_an(stand):
    neu = fuege_buch_hinzu(
        stand, isbn="3-16-148410-X", fach="Deutsch",
        buchreihe=Buchreiheneingabe(titel="Neues Deutschbuch 7", verlag="Klett",
                                    neupreis=24.999, leihgebuehr=None),
        zeilen=_einfuehrung(7),
    )
    buch = neu.buch(NEU)          # als ISBN-13
    assert buch is not None
    assert (buch.titel, buch.verlag, buch.neupreis, buch.leihgebuehr) == (
        "Neues Deutschbuch 7", "Klett", 25.0, None)
    assert buch.kombinationen == ()
    assert NEU in [b.isbn for b in neu.buecher_je_fach("Deutsch")]

    geaendert = setze_buchreihe(neu, isbn=NEU, eingabe=_reihe(buch, titel="Deutschbuch 7"))
    assert geaendert.buch(NEU).titel == "Deutschbuch 7"


@pytest.mark.parametrize(("isbn", "zeilen", "teil"), [
    (NEU, [], "mindestens einen Jahrgang"),
    (NEU, [Jahrgangseingabe(jahrgang=7)], "Schuljahr der Einführung"),
    (NEU, _einfuehrung(7, 7), "zweimal"),
    (NEU, _einfuehrung(20), "kein Jahrgang"),
    (NEU, _einfuehrung(7, ab="2027"), "keine Schuljahresangabe"),
    ("9783161484101", _einfuehrung(7), "keine gültige ISBN"),
    # Eine leere ISBN ist kein Fehler mehr: das Buch steht dann unter „ISBN folgt“.
    (DEUTSCH, _einfuehrung(7), "gehört schon zum Fach Deutsch"),
])
def test_ungueltiges_hinzufuegen_wird_abgelehnt(stand, isbn, zeilen, teil):
    with pytest.raises(UngueltigeEingabe, match=teil):
        fuege_buch_hinzu(stand, isbn=isbn, fach="Deutsch",
                         buchreihe=Buchreiheneingabe(titel="X", verlag="Y"), zeilen=zeilen)


def test_ein_im_menue_angelegtes_buch_uebersteht_datei_und_abgleich(tmp_path, stand):
    stand = fuege_buch_hinzu(stand, isbn=NEU, fach="Deutsch",
                             buchreihe=Buchreiheneingabe(titel="Neu 7", verlag="Klett"),
                             zeilen=_einfuehrung(7))
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    gelesen = lies_datei(pfad)
    assert gelesen.buch(NEU).titel == "Neu 7"

    neu = zusammenfuehren(gelesen, _schnappschuss())
    assert neu.buch(NEU) is not None
    assert neu.planungszeile(NEU, "Deutsch", 7).eingefuehrt_ab == "2027/2028"
    assert not neu.warnungen

    # Führt IServ das Buch inzwischen selbst, bleiben Werte und Planung die der Datei.
    aus_iserv = Buch(isbn=NEU, titel="Neu 7 (IServ)", verlag="Klett",
                     kombinationen=(("Deutsch", 7),), leihbar_paare=(("Deutsch", 7),))
    uebergeben = zusammenfuehren(neu, _schnappschuss(_buecher() + (aus_iserv,)))
    assert (uebergeben.buch(NEU).titel, uebergeben.leihbar(NEU)) == ("Neu 7", False)
    assert uebergeben.planungszeile(NEU, "Deutsch", 7).eingefuehrt_ab == "2027/2028"


def test_ein_von_hand_angelegtes_buch_ohne_jahrgang_verschwindet(stand):
    stand = fuege_buch_hinzu(stand, isbn=NEU, fach="Deutsch",
                             buchreihe=Buchreiheneingabe(titel="Neu 7", verlag="Klett"),
                             zeilen=_einfuehrung(7))
    ohne = setze_buchplanung(stand, isbn=NEU, fach="Deutsch", zeilen=[])
    assert ohne.buch(NEU) is None
    # Ein Buch aus IServ bleibt dagegen, auch ohne Planung.
    assert setze_buchplanung(stand, isbn=DEUTSCH, fach="Deutsch", zeilen=[]).buch(DEUTSCH)


def test_ein_buch_aus_iserv_ohne_jahrgang_verschwindet_auch(tmp_path, stand):
    """Ohne Jahrgang gehört ein Buch zu keinem Fach mehr - egal, woher es stammt.

    Entfernen lässt sich nur ein Jahrgang mit einer Einführung zu diesem
    Schuljahr oder später (seit 2026-12-04; eine ins Vorjahr oder früher ist
    eingeführt); bei einem Buch aus IServ ist das einer, dem jemand in Excel
    eine Einführung eingetragen hat - im Menü ginge das nicht mehr.
    """
    stand = _vollzogen(stand, Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=5,
                                            eingefuehrt_ab="2026/2027", leihbar=True))
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    gelesen = lies_datei(pfad)

    ohne = setze_buchplanung(gelesen, isbn=DEUTSCH, fach="Deutsch", zeilen=[])
    assert ohne.buch(DEUTSCH) is None


def test_eine_alte_datei_mit_den_spalten_wird_gelesen_und_verliert_sie(tmp_path, stand):
    """Bis 2026-09-25 standen „in IServ“ und „in der Bücherliste“ in der Datei."""
    from openpyxl import load_workbook

    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2028/2029")
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(str(pfad))
    for blatt, spalte, wert in (("Buchreihen", "in IServ", "ja"),
                                ("Fächer & Jahrgang", "in der Bücherliste", "nein")):
        ws = wb[blatt]
        neu = ws.max_column + 1
        ws.cell(1, neu).value = spalte
        for zeile in range(2, ws.max_row + 1):
            ws.cell(zeile, neu).value = wert
    wb.save(str(pfad))

    gelesen = lies_datei(pfad)
    # Es zählt allein die Einführung, nicht das "nein" der alten Spalte.
    assert gelesen.buch(DEUTSCH).kombinationen == (("Deutsch", 5),)
    assert gelesen.zeilen_des_buchs(gelesen.buch(DEUTSCH)) == (("Deutsch", 5), ("Deutsch", 7))

    schreibe_datei(pfad, gelesen)
    wb = load_workbook(str(pfad))
    assert "in IServ" not in [z.value for z in wb["Buchreihen"][1]]
    assert "in der Bücherliste" not in [z.value for z in wb["Fächer & Jahrgang"][1]]


def test_je_schuljahr_steht_seine_bemerkung_direkt_dahinter(tmp_path, stand):
    """Seit 2026-12-04: „Einführung Bemerkung“ und „Ausmusterung Bemerkung“
    statt einer gemeinsamen „Bemerkung“ am Ende der Zeile."""
    from openpyxl import load_workbook

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    kopf = [z.value for z in load_workbook(str(pfad))["Fächer & Jahrgang"][1]]
    assert "Bemerkung" not in kopf
    assert kopf[kopf.index("Einführung") + 1] == "Einführung Bemerkung"
    assert kopf[kopf.index("Ausmusterung nach Schuljahr") + 1] == "Ausmusterung Bemerkung"


def test_die_bemerkung_einer_alten_datei_wandert_zu_ihrem_schuljahr(tmp_path, stand):
    """Bis 2026-12-04 hatte jede Zeile eine „Bemerkung“. Sie gehört zur
    Einführung - es sei denn, die Zeile hat nur eine Ausmusterung."""
    from openpyxl import load_workbook

    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2028/2029", ausgemustert_nach="2030/2031")
    stand = setze_planung(stand, isbn=ALT, fach="Chemie", jahrgang=9,
                          ausgemustert_nach="2026/2027")
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(str(pfad))
    ws = wb["Fächer & Jahrgang"]
    kopf = [z.value for z in ws[1]]
    # Die alte Mappe: ohne die beiden neuen Spalten, mit „Bemerkung“ am Ende.
    for name in ("Ausmusterung Bemerkung", "Einführung Bemerkung"):
        ws.delete_cols(kopf.index(name) + 1)
        kopf.remove(name)
    ws.cell(1, len(kopf) + 1).value = "Bemerkung"
    for nummer in range(2, ws.max_row + 1):
        isbn, jahrgang = ws.cell(nummer, 1).value, ws.cell(nummer, 3).value
        ws.cell(nummer, len(kopf) + 1).value = f"zu {isbn} {jahrgang}"
    wb.save(str(pfad))

    gelesen = lies_datei(pfad)
    geplant = gelesen.planungszeile(DEUTSCH, "Deutsch", 7)
    assert (geplant.bemerkung_einfuehrung, geplant.bemerkung_ausmusterung) \
        == (f"zu {DEUTSCH} 7", "")
    auslaufend = gelesen.planungszeile(ALT, "Chemie", 9)
    assert (auslaufend.bemerkung_einfuehrung, auslaufend.bemerkung_ausmusterung) \
        == ("", f"zu {ALT} 9")
    # Eine eingeführte Zeile ohne beides: die Bemerkung steht bei der Einführung.
    eingefuehrt = gelesen.planungszeile(DEUTSCH, "Deutsch", 5)
    assert eingefuehrt.bemerkung_einfuehrung == f"zu {DEUTSCH} 5"

    schreibe_datei(pfad, gelesen)
    kopf = [z.value for z in load_workbook(str(pfad))["Fächer & Jahrgang"][1]]
    assert "Bemerkung" not in kopf and "Einführung Bemerkung" in kopf
    assert lies_datei(pfad).planungszeile(ALT, "Chemie", 9) == auslaufend


# ── Leihbar ──────────────────────────────────────────────────────────────────


def test_leihbar_wird_geaendert_und_uebersteht_datei_und_abgleich(tmp_path, stand):
    neu = setze_planung(stand, isbn=KAUF, fach="Latein", jahrgang=7, leihbar=True)
    assert neu.leihbar(KAUF)
    # Jetzt darf die Fachschaft auch zurücklegen.
    setze_ruecklage(neu, isbn=KAUF, fach="Latein", anzahl=3)

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, neu)
    gelesen = lies_datei(pfad)
    assert gelesen.planungszeile(KAUF, "Latein", 7).leihbar
    assert gelesen.korrekturen_fuer_iserv()[KAUF]["borrowable"] == {7: True}

    abgeglichen = zusammenfuehren(gelesen, _schnappschuss())
    assert abgeglichen.planungszeile(KAUF, "Latein", 7).leihbar
    # Die Buchreihe zu ändern lässt „leihbar“ stehen.
    ohne = setze_buchreihe(abgeglichen, isbn=KAUF, eingabe=_reihe(stand.buch(KAUF)))
    assert ohne.leihbar(KAUF)


def test_ein_neues_buch_nimmt_leihbar_je_jahrgang_aus_dem_menue(stand):
    neu = fuege_buch_hinzu(stand, isbn=NEU, fach="Deutsch",
                           buchreihe=Buchreiheneingabe(titel="Neu", verlag="Klett"),
                           zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2028",
                                                    leihbar=True),
                                   Jahrgangseingabe(jahrgang=8, eingefuehrt_ab="2027/2028")])
    assert neu.planungszeile(NEU, "Deutsch", 7).leihbar
    assert not neu.planungszeile(NEU, "Deutsch", 8).leihbar


# ── Die Änderungsliste: Anträge genehmigen oder ablehnen ────────────────────


def _vollzogen(stand: Buchplanung, zeile: Planungszeile) -> Buchplanung:
    """Eine Zeile, wie sie das Anlegen oder Excel schreibt: im Menü ließe sich
    Vollzogenes nicht mehr eintragen (``test_planung_vollzogen.py``)."""
    paar = (zeile.isbn, zeile.fach, zeile.jahrgang)
    andere = tuple(z for z in stand.planung if (z.isbn, z.fach, z.jahrgang) != paar)
    # Mit Einführung ist das Paar nicht mehr „seit jeher“ eingeführt.
    buecher = tuple(replace(b, kombinationen=tuple(
        k for k in b.kombinationen if not (zeile.eingefuehrt_ab and (b.isbn, *k) == paar)))
        for b in stand.buecher)
    return replace(stand, planung=andere + (zeile,), buecher=buecher)


def _mit_antraegen(stand: Buchplanung) -> Buchplanung:
    """Je eine Einführung und Ausmusterung an und hinter den Grenzen der Liste."""
    for jahrgang, ab, nach in (
            (7, "2026/2027", ""),           # Einführung im laufenden Jahr: drin
            (9, "2027/2028", "2027/2028"),  # beides: zwei Anträge
    ):
        stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=jahrgang,
                              eingefuehrt_ab=ab, ausgemustert_nach=nach)
    # Einführung im Vorjahr: vollzogen, raus.
    stand = _vollzogen(stand, Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=8,
                                            eingefuehrt_ab="2025/2026", leihbar=True))
    stand = setze_planung(stand, isbn=TERRA, fach="Erdkunde", jahrgang=5,
                          ausgemustert_nach="2025/2026")  # nach dem Vorjahr: drin
    # Vorvoriges Jahr: raus.
    return _vollzogen(stand, Planungszeile(isbn=TERRA, fach="Erdkunde", jahrgang=6,
                                           ausgemustert_nach="2024/2025", leihbar=True))


def test_die_aenderungsliste_nimmt_einfuehrungen_ab_jetzt_und_ausmusterungen_ab_vorjahr(stand):
    liste = aenderungen_im_schuljahr(_mit_antraegen(stand))
    assert [(a.fach, a.jahrgang, a.art, a.schuljahr) for a in liste] == [
        ("Deutsch", 7, ART_EINFUEHRUNG, "2026/2027"),
        ("Deutsch", 9, ART_EINFUEHRUNG, "2027/2028"),
        ("Deutsch", 9, ART_AUSMUSTERUNG, "2027/2028"),
        ("Erdkunde", 5, ART_AUSMUSTERUNG, "2025/2026"),
    ]
    assert all(a.status == ANTRAG_OFFEN for a in liste)
    assert liste[0].titel == "Deutschbuch 5"


def test_die_aenderungsliste_ist_nach_fach_und_darin_nach_buch_sortiert(stand):
    """Ein Buch in zwei Fächern steht unter beiden, mit den Anträgen des Fachs."""
    stand = setze_planung(stand, isbn=TERRA, fach="Politik", jahrgang=5,
                          ausgemustert_nach="2026/2027")
    stand = setze_planung(stand, isbn=ALT, fach="Chemie", jahrgang=9,
                          ausgemustert_nach="2026/2027")
    stand = setze_planung(stand, isbn=TERRA, fach="Erdkunde", jahrgang=6,
                          ausgemustert_nach="2026/2027")
    stand = setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2027/2028")
    assert [(a.fach, a.titel, a.jahrgang) for a in aenderungen_im_schuljahr(stand)] == [
        ("Chemie", "Chemie heute 9", 9),
        ("Deutsch", "Deutschbuch 5", 7),
        ("Erdkunde", "Terra 5/6", 6),
        ("Politik", "Terra 5/6", 5),
    ]


# ── Ganz neu, ganz weg: die kräftigen Kästen der Änderungsliste ──────────────


def _verbleib(stand: Buchplanung, isbn: str, art: str):
    return verbleib_der_buecher(stand, aenderungen_im_schuljahr(stand))[(isbn, art)]


def _ausmustern(stand, isbn, *paare, nach="2026/2027"):
    for fach, jahrgang in paare:
        stand = setze_planung(stand, isbn=isbn, fach=fach, jahrgang=jahrgang, ausgemustert_nach=nach)
    return stand


def test_ein_buch_in_keiner_liste_ist_ganz_neu(stand):
    neu = fuege_buch_hinzu(stand, isbn=NEU, fach="Deutsch",
                           buchreihe=Buchreiheneingabe(titel="Neu", verlag="Klett"),
                           zeilen=_einfuehrung(7))
    assert _verbleib(neu, NEU, ART_EINFUEHRUNG).ganz
    # Auch ab diesem Schuljahr: der Jahrgang, in den es kommt, zählt nicht.
    jetzt = setze_planung(neu, isbn=NEU, fach="Deutsch", jahrgang=7, eingefuehrt_ab="2026/2027")
    assert _verbleib(jetzt, NEU, ART_EINFUEHRUNG).ganz


def test_ein_buch_aus_einer_anderen_liste_ist_nicht_ganz_neu(stand):
    # Terra kommt in Politik 7 dazu; es zählen alle Listen, auch die von Erdkunde.
    stand = setze_planung(stand, isbn=TERRA, fach="Politik", jahrgang=7, eingefuehrt_ab="2027/2028")
    verbleib = _verbleib(stand, TERRA, ART_EINFUEHRUNG)
    assert not verbleib.ganz
    assert verbleib.grund == "steht schon in der Bücherliste Erdkunde 5, 6; Politik 5, 6"


def test_ganz_weg_erst_wenn_jede_liste_einen_antrag_hat(stand):
    nur_erdkunde = _ausmustern(stand, TERRA, ("Erdkunde", 5), ("Erdkunde", 6))
    verbleib = _verbleib(nur_erdkunde, TERRA, ART_AUSMUSTERUNG)
    assert (verbleib.ganz, verbleib.grund) == (
        False, "bleibt in der Bücherliste Politik 5, 6 (kein Antrag)")
    ueberall = _ausmustern(nur_erdkunde, TERRA, ("Politik", 5), ("Politik", 6))
    assert _verbleib(ueberall, TERRA, ART_AUSMUSTERUNG).ganz
    # Schon nach dem Vorjahr ausgemustert zählt mit: auch das ist ein Antrag.
    assert _verbleib(_ausmustern(stand, ALT, ("Chemie", 9), nach="2025/2026"),
                     ALT, ART_AUSMUSTERUNG).ganz


def test_eine_abgelehnte_ausmusterung_laesst_das_buch_in_der_liste(stand):
    stand = _ausmustern(stand, ALT, ("Chemie", 9))
    stand = entscheide_antrag(stand, isbn=ALT, fach="Chemie", jahrgang=9, art=ART_AUSMUSTERUNG,
                              ergebnis="abgelehnt", signatur="MÜ")
    verbleib = _verbleib(stand, ALT, ART_AUSMUSTERUNG)
    assert (verbleib.ganz, verbleib.grund) == (
        False, "bleibt in der Bücherliste Chemie 9 (Ausmusterung abgelehnt)")


def test_eine_einfuehrung_anderswo_haelt_das_buch_ausser_sie_ist_abgelehnt(stand):
    stand = _ausmustern(stand, ALT, ("Chemie", 9))
    stand = setze_planung(stand, isbn=ALT, fach="Chemie", jahrgang=10, eingefuehrt_ab="2027/2028")
    verbleib = _verbleib(stand, ALT, ART_AUSMUSTERUNG)
    assert (verbleib.ganz, verbleib.grund) == (False, "hat auch einen Antrag zur Einführung")
    stand = entscheide_antrag(stand, isbn=ALT, fach="Chemie", jahrgang=10, art=ART_EINFUEHRUNG,
                              ergebnis="abgelehnt", signatur="MÜ")
    assert _verbleib(stand, ALT, ART_AUSMUSTERUNG).ganz


def _antraege(art, titel, *jahrgaenge, fach="Mathematik", leihbar=True):
    """Anträge eines Buchs: je (Jahrgang, Jahr der Angabe) einer."""
    return [Aenderung(isbn=titel, titel=titel, verlag="Klett", fach=fach, jahrgang=jg, art=art,
                      schuljahr=f"{jahr}/{jahr + 1}", entscheidung=Antragsentscheidung(),
                      leihbar=leihbar)
            for jg, jahr in jahrgaenge]


def test_die_rangfolge_steht_in_der_url_und_ein_klick_stellt_sie_um():
    assert lies_rang("") == RANG_STANDARD == (("jg", False), ("wechsel", False))
    assert lies_rang("wechsel-ab") == (("wechsel", True), ("jg", False))
    # Unbekanntes und Doppeltes ergeben die Standardreihenfolge.
    assert lies_rang("quatsch") == lies_rang("jg,jg") == lies_rang("jg-rauf") == RANG_STANDARD
    assert rang_text(lies_rang("wechsel-ab,jg")) == "wechsel-ab,jg"
    # Wie bei den Bücherlisten: vorn dreht der Klick die Richtung, sonst rückt
    # das Kriterium aufsteigend nach vorn.
    assert naechster_rang(RANG_STANDARD, "jg") == (("jg", True), ("wechsel", False))
    assert naechster_rang((("jg", True), ("wechsel", True)), "wechsel") \
        == (("wechsel", False), ("jg", True))


def test_ein_abschnitt_ist_was_vor_dem_wechsel_geht_und_mit_ihm_kommt():
    alle = [*_antraege(ART_AUSMUSTERUNG, "Lambacher 5", (5, 2026)),
            *_antraege(ART_EINFUEHRUNG, "Neu 5", (5, 2027)),
            # Ein Jahr später: ein anderer Wechsel, also ein eigener Abschnitt.
            *_antraege(ART_EINFUEHRUNG, "Später 5", (5, 2028))]
    erster, zweiter = ordne_aenderungen(alle)
    assert (erster.jahrgang, erster.wechsel, [a.titel for a in erster.ausmusterungen],
            [a.titel for a in erster.einfuehrungen]) == (5, 2027, ["Lambacher 5"], ["Neu 5"])
    assert erster.mit_partner and (zweiter.wechsel, zweiter.mit_partner) == (2028, False)


def test_nach_fach_dann_nach_der_rangfolge_aus_jahrgang_und_jahr():
    alle = [*_antraege(ART_EINFUEHRUNG, "A", (6, 2027)),
            *_antraege(ART_EINFUEHRUNG, "B", (7, 2028)),
            *_antraege(ART_EINFUEHRUNG, "C", (8, 2027)),
            *_antraege(ART_EINFUEHRUNG, "Deutsch", (5, 2030), fach="Deutsch")]

    def folge(rang):
        return [(a.fach, a.jahrgang, a.wechsel) for a in ordne_aenderungen(alle, rang)]

    assert folge(RANG_STANDARD) == [("Deutsch", 5, 2030), ("Mathematik", 6, 2027),
                                    ("Mathematik", 7, 2028), ("Mathematik", 8, 2027)]
    assert folge(lies_rang("wechsel")) == [("Deutsch", 5, 2030), ("Mathematik", 6, 2027),
                                           ("Mathematik", 8, 2027), ("Mathematik", 7, 2028)]
    assert folge(lies_rang("jg-ab")) == [("Deutsch", 5, 2030), ("Mathematik", 8, 2027),
                                         ("Mathematik", 7, 2028), ("Mathematik", 6, 2027)]


def test_im_jahrgang_erst_von_oben_dann_nur_hier_dann_nach_unten():
    """Jg. 6: oben 1, oben 2, nur 6, unten 3, unten 1 - und bei Gleichstand gilt oben."""
    alle = [*_antraege(ART_EINFUEHRUNG, "nach unten 1", (6, 2027), (7, 2027)),
            *_antraege(ART_EINFUEHRUNG, "nur 6", (6, 2027)),
            *_antraege(ART_EINFUEHRUNG, "nach unten 3", (6, 2027), (9, 2027)),
            *_antraege(ART_EINFUEHRUNG, "von oben 2", (4, 2027), (6, 2027)),
            *_antraege(ART_EINFUEHRUNG, "von oben 1", (5, 2027), (6, 2027)),
            # beidseitig mit Abstand 1: Gleichstand, zählt nach oben
            *_antraege(ART_EINFUEHRUNG, "beides 1", (5, 2027), (6, 2027), (7, 2027)),
            # der nächstgelegene zählt, nicht der äußerste: oben 1 (Jg. 5), nicht 3
            *_antraege(ART_EINFUEHRUNG, "3, 5 und 6", (3, 2027), (5, 2027), (6, 2027))]
    sechs = next(a for a in ordne_aenderungen(alle) if a.jahrgang == 6)
    assert [a.titel for a in sechs.einfuehrungen] == [
        "3, 5 und 6", "beides 1", "von oben 1", "von oben 2", "nur 6", "nach unten 3", "nach unten 1"]


def test_bei_absteigendem_jahrgang_ist_oben_der_hoehere():
    alle = [*_antraege(ART_EINFUEHRUNG, "mit 7", (6, 2027), (7, 2027)),
            *_antraege(ART_EINFUEHRUNG, "mit 5", (5, 2027), (6, 2027))]
    sechs = next(a for a in ordne_aenderungen(alle, lies_rang("jg-ab")) if a.jahrgang == 6)
    assert [a.titel for a in sechs.einfuehrungen] == ["mit 7", "mit 5"]
    assert reichweite(alle[0], alle, jahrgang_absteigend=True) == (0, 1)
    assert reichweite(alle[0], alle) == (2, -1)


def test_bei_gleicher_reichweite_leihbuch_vor_kaufbuch_dann_titel():
    alle = [*_antraege(ART_AUSMUSTERUNG, "Atlas", (5, 2026), leihbar=False),
            *_antraege(ART_AUSMUSTERUNG, "Zahlenbuch", (5, 2026)),
            *_antraege(ART_AUSMUSTERUNG, "Lambacher", (5, 2026))]
    (abschnitt,) = ordne_aenderungen(alle)
    assert [a.titel for a in abschnitt.ausmusterungen] == ["Lambacher", "Zahlenbuch", "Atlas"]


def test_die_aenderungsliste_eines_stands_rechnet_mit_den_angaben_der_buchreihe(stand):
    stand = setze_planung(stand, isbn=KAUF, fach="Latein", jahrgang=7,
                          ausgemustert_nach="2026/2027")
    (abschnitt,) = aenderungsliste(stand)
    (antrag,) = abschnitt.ausmusterungen
    assert (antrag.titel, antrag.leihbar, antrag.neupreis, abschnitt.wechsel) \
        == ("Wörterbuch Latein", False, 19.9, 2027)


def test_ein_antrag_wird_genehmigt_und_steht_mit_kuerzel_und_datum_in_der_datei(tmp_path, stand):
    stand = entscheide_antrag(_mit_antraegen(stand), isbn=DEUTSCH, fach="Deutsch", jahrgang=9,
                              art=ART_AUSMUSTERUNG, ergebnis="Genehmigt", signatur=" MÜ ",
                              begruendung="Nur ein Jahr gebraucht", heute=date(2026, 9, 30))
    zeile = stand.planungszeile(DEUTSCH, "Deutsch", 9)
    assert zeile.antrag_ausmusterung.status == ANTRAG_GENEHMIGT
    assert (zeile.antrag_ausmusterung.signatur, zeile.antrag_ausmusterung.datum) \
        == ("MÜ", date(2026, 9, 30))
    # Die Einführung derselben Zeile ist ein eigener Antrag.
    assert zeile.antrag_einfuehrung.status == ANTRAG_OFFEN

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    from openpyxl import load_workbook
    ws = load_workbook(str(pfad))["Fächer & Jahrgang"]
    kopf = [z.value for z in ws[1]]
    assert kopf[3:16] == [
        "leihbar",
        "Einführung", "Einführung Bemerkung", "Antrag Einführung",
        "Antrag Einführung Signatur", "Antrag Einführung Datum", "Begründung Einführung",
        "Ausmusterung nach Schuljahr", "Ausmusterung Bemerkung", "Antrag Ausmusterung",
        "Antrag Ausmusterung Signatur", "Antrag Ausmusterung Datum", "Begründung Ausmusterung",
    ]
    assert zeile.begruendung_ausmusterung == "Nur ein Jahr gebraucht"
    assert zeile.begruendung_einfuehrung == ""
    gelesen = lies_datei(pfad).planungszeile(DEUTSCH, "Deutsch", 9)
    assert gelesen == zeile


def test_eine_alte_datei_wird_mit_kuerzel_gelesen_und_bekommt_signatur(tmp_path, stand):
    """Bis 2026-11-04 hießen die Spalten „Antrag … Kürzel“ und „Kürzel“/„Datum“."""
    from openpyxl import load_workbook

    stand = entscheide_antrag(_mit_antraegen(stand), isbn=DEUTSCH, fach="Deutsch", jahrgang=9,
                              art=ART_AUSMUSTERUNG, ergebnis="genehmigt", signatur="b.lehrer",
                              heute=date(2026, 9, 30))
    stand = replace(stand, planung=tuple(
        replace(z, kuerzel="FK", datum=date(2026, 10, 1)) if z.fach == "Deutsch" else z
        for z in stand.planung))
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    # Eine Datei von damals: ohne „Fächer“, die Bestätigung je Zeile unter
    # „Kürzel“/„Datum“.
    del wb["Fächer"]
    ws = wb["Fächer & Jahrgang"]
    alt = {"Antrag Ausmusterung Signatur": "Antrag Ausmusterung Kürzel",
           "Antrag Einführung Signatur": "Antrag Einführung Kürzel"}
    for zelle in ws[1]:
        zelle.value = alt.get(zelle.value, zelle.value)
    spalte = ws.max_column + 1
    ws.cell(1, spalte, "Kürzel")
    ws.cell(1, spalte + 1, "Datum")
    for nummer in range(2, ws.max_row + 1):
        if ws.cell(nummer, 2).value == "Deutsch":
            ws.cell(nummer, spalte, "FK")
            ws.cell(nummer, spalte + 1, date(2026, 10, 1))
    wb.save(pfad)

    gelesen = lies_datei(pfad)
    zeile = gelesen.planungszeile(DEUTSCH, "Deutsch", 9)
    assert zeile.antrag_ausmusterung.signatur == "b.lehrer"
    assert (zeile.kuerzel, zeile.datum) == ("FK", date(2026, 10, 1))

    schreibe_datei(pfad, gelesen)
    wb = load_workbook(pfad)
    kopf = [z.value for z in wb["Fächer & Jahrgang"][1]]
    assert "Antrag Ausmusterung Kürzel" not in kopf and "Kürzel" not in kopf
    assert "Fachlistenbestätigung Kürzel" not in kopf
    # Die Bestätigung steht jetzt einmal je Fach auf „Fächer“.
    faecher = {z[1].value: (z[-2].value, z[-1].value) for z in wb["Fächer"].iter_rows(min_row=2)}
    assert faecher["Deutsch"] == ("FK", datetime(2026, 10, 1))
    assert lies_datei(pfad).planungszeile(DEUTSCH, "Deutsch", 9) == zeile


def test_die_signatur_einer_ruecklage_bleibt_stehen(tmp_path, stand):
    """Gesetzt wird sie noch von nichts; was in der Datei steht, bleibt."""
    from openpyxl import load_workbook

    stand = setze_ruecklage(stand, isbn=ALT, fach="Chemie", anzahl=3, status="gewünscht")
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, stand)
    wb = load_workbook(pfad)
    ws = wb["Rücklage"]
    kopf = [z.value for z in ws[1]]
    assert kopf == ["ISBN", "Fach", "Anzahl", "Kürzel", "Datum", "Status", "Signatur",
                    "Bemerkung"]
    ws.cell(2, kopf.index("Signatur") + 1, "b.lehrer")
    wb.save(pfad)

    gelesen = lies_datei(pfad)
    assert gelesen.ruecklagen[0].signatur == "b.lehrer"
    schreibe_datei(pfad, gelesen)
    assert lies_datei(pfad).ruecklagen[0].signatur == "b.lehrer"


def test_ablehnen_und_zuruecksetzen(stand):
    stand = _mit_antraegen(stand)
    stand = entscheide_antrag(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                              art=ART_EINFUEHRUNG, ergebnis="abgelehnt", signatur="MÜ")
    assert stand.planungszeile(DEUTSCH, "Deutsch", 7).antrag_einfuehrung.status \
        == ANTRAG_ABGELEHNT
    stand = entscheide_antrag(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                              art=ART_EINFUEHRUNG, ergebnis="")
    assert stand.planungszeile(DEUTSCH, "Deutsch", 7).antrag_einfuehrung.leer


def test_nur_die_begruendung_laesst_die_entscheidung_stehen(stand):
    stand = entscheide_antrag(_mit_antraegen(stand), isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                              art=ART_EINFUEHRUNG, ergebnis="genehmigt", signatur="MÜ")
    stand = entscheide_antrag(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                              art=ART_EINFUEHRUNG, ergebnis=None, begruendung="neuer Lehrplan")
    zeile = stand.planungszeile(DEUTSCH, "Deutsch", 7)
    assert zeile.antrag_einfuehrung.status == ANTRAG_GENEHMIGT
    assert (zeile.begruendung_einfuehrung, zeile.begruendung_ausmusterung) \
        == ("neuer Lehrplan", "")


@pytest.mark.parametrize(("felder", "teil"), [
    ({"jahrgang": 7, "art": ART_EINFUEHRUNG, "ergebnis": "genehmigt"}, "Signatur"),
    ({"jahrgang": 7, "art": ART_EINFUEHRUNG, "ergebnis": "vielleicht", "signatur": "MÜ"},
     "keine Entscheidung"),
    ({"jahrgang": 7, "art": ART_AUSMUSTERUNG, "ergebnis": "genehmigt", "signatur": "MÜ"},
     "keine Ausmusterung"),
    ({"jahrgang": 5, "art": ART_EINFUEHRUNG, "ergebnis": "genehmigt", "signatur": "MÜ"},
     "keine Einführung"),
    ({"jahrgang": 7, "art": "umbenennung", "ergebnis": "genehmigt", "signatur": "MÜ"},
     "keine Art"),
])
def test_ungueltige_entscheidung_wird_abgelehnt(stand, felder, teil):
    with pytest.raises(UngueltigeEingabe, match=teil):
        entscheide_antrag(_mit_antraegen(stand), isbn=DEUTSCH, fach="Deutsch", **felder)


def _genehmigt(stand: Buchplanung) -> Buchplanung:
    stand = _mit_antraegen(stand)
    for art in (ART_EINFUEHRUNG, ART_AUSMUSTERUNG):
        stand = entscheide_antrag(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=9, art=art,
                                  ergebnis="genehmigt", signatur="MÜ", begruendung="Grund")
    return stand


def test_ein_geaendertes_schuljahr_setzt_nur_seinen_antrag_zurueck(stand):
    stand = setze_buchplanung(_genehmigt(stand), isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(5),
        Jahrgangseingabe(7, eingefuehrt_ab="2026/2027"),
        Jahrgangseingabe(8, eingefuehrt_ab="2025/2026"),
        Jahrgangseingabe(9, eingefuehrt_ab="2027/28", ausgemustert_nach="2028/2029"),
    ])
    zeile = stand.planungszeile(DEUTSCH, "Deutsch", 9)
    # "2027/28" ist dasselbe Schuljahr wie "2027/2028": die Einführung bleibt genehmigt.
    assert zeile.antrag_einfuehrung.status == ANTRAG_GENEHMIGT
    assert zeile.antrag_ausmusterung.leer
    assert (zeile.begruendung_einfuehrung, zeile.begruendung_ausmusterung) == ("Grund", "Grund")


def test_bemerkung_und_listenbestaetigung_lassen_die_entscheidung_stehen(stand):
    stand = setze_buchplanung(_genehmigt(stand), isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(5),
        Jahrgangseingabe(7, eingefuehrt_ab="2026/2027"),
        Jahrgangseingabe(8, eingefuehrt_ab="2025/2026"),
        Jahrgangseingabe(9, eingefuehrt_ab="2027/2028", ausgemustert_nach="2027/2028",
                         bemerkung_ausmusterung="neu"),
    ])
    # Bestätigen geht erst, wenn die Einführung zum laufenden Schuljahr entschieden ist.
    stand = entscheide_antrag(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                              art=ART_EINFUEHRUNG, ergebnis="genehmigt", signatur="MÜ")
    stand, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="FK", datum=date(2026, 10, 1))
    zeile = stand.planungszeile(DEUTSCH, "Deutsch", 9)
    assert zeile.antrag_einfuehrung.status == ANTRAG_GENEHMIGT
    assert zeile.antrag_ausmusterung.status == ANTRAG_GENEHMIGT
    assert (zeile.kuerzel, zeile.bemerkung_ausmusterung, zeile.begruendung_ausmusterung) \
        == ("FK", "neu", "Grund")


def test_ein_geaendertes_leihbar_setzt_die_entscheidungen_zurueck(stand):
    """Über ein Leihbuch wurde entschieden, nicht über ein Kaufbuch (2026-10-30)."""
    stand = setze_buchplanung(_genehmigt(stand), isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(5),
        Jahrgangseingabe(7, eingefuehrt_ab="2026/2027"),
        Jahrgangseingabe(8, eingefuehrt_ab="2025/2026"),
        Jahrgangseingabe(9, eingefuehrt_ab="2027/2028", ausgemustert_nach="2027/2028",
                         leihbar=True),
    ])
    zeile = stand.planungszeile(DEUTSCH, "Deutsch", 9)
    assert zeile.antrag_einfuehrung.leer and zeile.antrag_ausmusterung.leer
    assert (zeile.begruendung_einfuehrung, zeile.begruendung_ausmusterung) == ("Grund", "Grund")


def test_ein_im_menue_entfernter_jahrgang_nimmt_seine_begruendung_mit(stand):
    stand = setze_buchplanung(_genehmigt(stand), isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(5),
        Jahrgangseingabe(7, eingefuehrt_ab="2026/2027"),
        Jahrgangseingabe(8, eingefuehrt_ab="2025/2026"),
    ])
    assert stand.planungszeile(DEUTSCH, "Deutsch", 9) is None


def test_eine_datei_ohne_antragsspalten_liest_alles_als_offen(tmp_path, stand):
    from openpyxl import load_workbook

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, _mit_antraegen(stand))
    wb = load_workbook(str(pfad))
    ws = wb["Fächer & Jahrgang"]
    for spalte in range(ws.max_column, 0, -1):
        if str(ws.cell(1, spalte).value).startswith("Antrag") \
                or str(ws.cell(1, spalte).value).startswith("Begründung"):
            ws.delete_cols(spalte)
    wb.save(str(pfad))

    gelesen = lies_datei(pfad)
    assert len(aenderungen_im_schuljahr(gelesen)) == 4
    assert all(a.status == ANTRAG_OFFEN for a in aenderungen_im_schuljahr(gelesen))
    schreibe_datei(pfad, gelesen)
    assert "Antrag Einführung" in [z.value for z in load_workbook(str(pfad))["Fächer & Jahrgang"][1]]


def test_ein_unbekannter_text_in_der_antragsspalte_bleibt_und_gilt_als_offen(tmp_path, stand):
    from openpyxl import load_workbook

    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, _mit_antraegen(stand))
    wb = load_workbook(str(pfad))
    ws = wb["Fächer & Jahrgang"]
    kopf = [z.value for z in ws[1]]
    for zeile in range(2, ws.max_row + 1):
        if ws.cell(zeile, 1).value == DEUTSCH and ws.cell(zeile, 3).value == 7:
            ws.cell(zeile, kopf.index("Antrag Einführung") + 1).value = "vertagt"
    wb.save(str(pfad))

    gelesen = lies_datei(pfad)
    antrag = gelesen.planungszeile(DEUTSCH, "Deutsch", 7).antrag_einfuehrung
    assert (antrag.ergebnis, antrag.status) == ("vertagt", ANTRAG_OFFEN)


# ── Entscheidungen 2026-10-10 ────────────────────────────────────────────────

def test_bestaetigen_braucht_ein_datum(stand):
    with pytest.raises(UngueltigeEingabe, match="Datum"):
        bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=None)


def test_mit_einfuehrung_und_ausmusterung_erst_geplant_dann_laeuft_aus():
    zeile = Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                          eingefuehrt_ab="2027/2028", ausgemustert_nach="2029/2030")
    assert planungs_status(zeile, "2026/2027") == PLANUNG_GEPLANT
    assert planungs_status(zeile, "2027/2028") == PLANUNG_LAEUFT_AUS
    assert planungs_status(zeile, "2029/2030") == PLANUNG_LAEUFT_AUS
    assert planungs_status(zeile, "2030/2031") == PLANUNG_AUSGEMUSTERT


def test_alles_genehmigt_zaehlt_nur_antraege_der_aenderungsliste():
    genehmigt = Antragsentscheidung(ergebnis=ANTRAG_GENEHMIGT, signatur="b.lehrer")
    # Eine längst vollzogene Einführung ist kein Antrag; ohne Antrag ist nichts offen.
    alt = Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=7, eingefuehrt_ab="2020/2021")
    assert zu_entscheidende_antraege(alt, "2026/2027") == ()
    assert alles_genehmigt(alt, "2026/2027")
    # Ausmusterung nach dem Vorjahr steht noch auf der Liste.
    zeile = replace(alt, ausgemustert_nach="2025/2026")
    assert zu_entscheidende_antraege(zeile, "2026/2027") == (ART_AUSMUSTERUNG,)
    assert not alles_genehmigt(zeile, "2026/2027")
    assert alles_genehmigt(replace(zeile, antrag_ausmusterung=genehmigt), "2026/2027")
    # Beide Anträge: erst genehmigt, wenn beide es sind.
    beide = Planungszeile(isbn=DEUTSCH, fach="Deutsch", jahrgang=7, eingefuehrt_ab="2027/2028",
                          ausgemustert_nach="2029/2030", antrag_einfuehrung=genehmigt)
    assert not alles_genehmigt(beide, "2026/2027")
    assert alles_genehmigt(replace(beide, antrag_ausmusterung=genehmigt), "2026/2027")


# ── Ein Buch ohne ISBN (2026-10-30) ──────────────────────────────────────────


def test_ein_buch_ohne_isbn_bekommt_einen_platzhalter(tmp_path, stand):
    eins = fuege_buch_hinzu(stand, isbn="", fach="Deutsch",
                            buchreihe=Buchreiheneingabe(titel="Neu A", verlag="Klett"),
                            zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2028")])
    zwei = fuege_buch_hinzu(eins, isbn="  ", fach="Latein",
                            buchreihe=Buchreiheneingabe(titel="Neu B", verlag="Klett"),
                            zeilen=[Jahrgangseingabe(jahrgang=8, eingefuehrt_ab="2027/2028")])
    assert [b.isbn for b in zwei.buecher if b.isbn.startswith("OHNE-ISBN-")] == [
        "OHNE-ISBN-1", "OHNE-ISBN-2"]
    # Über seinen Platzhalter kommt dasselbe Buch in ein weiteres Fach - kein drittes.
    drei = fuege_buch_hinzu(zwei, isbn="OHNE-ISBN-1", fach="Chemie",
                            buchreihe=Buchreiheneingabe(titel="Neu A", verlag="Klett"),
                            zeilen=[Jahrgangseingabe(jahrgang=9, eingefuehrt_ab="2027/2028")])
    assert len(drei.buecher) == len(zwei.buecher)
    # Die Datei hält es, und ein Abgleich verwirft es nicht.
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, drei)
    gelesen = lies_datei(pfad)
    assert gelesen.planungszeile("OHNE-ISBN-1", "Chemie", 9).eingefuehrt_ab == "2027/2028"
    assert zusammenfuehren(gelesen, _schnappschuss()).buch("OHNE-ISBN-2").titel == "Neu B"


def test_die_isbn_wird_nachgetragen_und_alles_zieht_mit(stand):
    stand = fuege_buch_hinzu(stand, isbn="", fach="Deutsch",
                             buchreihe=Buchreiheneingabe(titel="Neu", verlag="Klett",
                                                         bemerkung="kommt im Juli"),
                             zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2028")])
    stand = entscheide_antrag(stand, isbn="OHNE-ISBN-1", fach="Deutsch", jahrgang=7,
                              art=ART_EINFUEHRUNG, ergebnis="genehmigt", signatur="SL")
    neu = ersetze_isbn(stand, alt="OHNE-ISBN-1", neu="978-3-16-148410-0")
    assert neu.buch("OHNE-ISBN-1") is None
    zeile = neu.planungszeile("9783161484100", "Deutsch", 7)
    assert zeile.antrag_einfuehrung.status == ANTRAG_GENEHMIGT
    assert neu.bemerkung("9783161484100").bemerkung == "kommt im Juli"


def test_eine_isbn_laesst_sich_nur_gueltig_und_nur_neu_nachtragen(stand):
    stand = fuege_buch_hinzu(stand, isbn="", fach="Deutsch",
                             buchreihe=Buchreiheneingabe(titel="Neu", verlag="Klett"),
                             zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2028")])
    with pytest.raises(UngueltigeEingabe, match="gehört schon zu „Deutschbuch 5“"):
        ersetze_isbn(stand, alt="OHNE-ISBN-1", neu=DEUTSCH)
    with pytest.raises(UngueltigeEingabe, match="keine gültige ISBN"):
        ersetze_isbn(stand, alt="OHNE-ISBN-1", neu="12345")
    with pytest.raises(UngueltigeEingabe, match="gehört schon zu „Neu“"):
        ersetze_isbn(stand, alt=DEUTSCH, neu="OHNE-ISBN-1")


def test_eine_vertippte_isbn_wird_korrigiert_und_alles_zieht_mit(stand):
    """Wie in IServ lässt sich auch eine echte ISBN ändern (Entscheidung 2026-11-12)."""
    stand = entscheide_antrag(
        setze_planung(stand, isbn=DEUTSCH, fach="Deutsch", jahrgang=7,
                      eingefuehrt_ab="2027/2028"),
        isbn=DEUTSCH, fach="Deutsch", jahrgang=7, art=ART_EINFUEHRUNG,
        ergebnis="genehmigt", signatur="SL")
    neu = ersetze_isbn(stand, alt=DEUTSCH, neu="978-3-16-148410-0")
    assert neu.buch(DEUTSCH) is None
    assert neu.buch("9783161484100").titel == "Deutschbuch 5"
    assert not any(z.isbn == DEUTSCH for z in neu.planung)
    zeile = neu.planungszeile("9783161484100", "Deutsch", 7)
    assert zeile.antrag_einfuehrung.status == ANTRAG_GENEHMIGT
    # Dieselbe ISBN, nur anders geschrieben, ändert nichts.
    assert ersetze_isbn(stand, alt=DEUTSCH, neu="978-3-06-000000-5") is stand


# ── Warten auf Rücklauf (Vorgabe vom 2026-12-02) ─────────────────────────

HEUTE = date(2026, 12, 2)


def _wartend(stand, abgabe=None, fach="Deutsch"):
    neu, gesetzt, uebersprungen = sende_faecher(stand, faecher=[fach], abgabe=abgabe, heute=HEUTE)
    assert gesetzt == [fach] and uebersprungen == {}
    return neu


@pytest.mark.parametrize("text, ist", [
    ("Warten auf Rücklauf", True), ("warten auf rückmeldung", True),
    ("15.12.2026", True), ("2026-12-15", True), ("15.12.26", True),
    ("ABC", False), ("Mü", False), ("", False), ("  ", False),
])
def test_wartemarke_erkennt_datum_und_text_aber_kein_kuerzel(text, ist):
    assert ist_wartemarke(text) is ist


def test_ohne_abgabedatum_steht_der_text_im_kuerzel_und_der_tag_im_datum(stand):
    neu = _wartend(stand)
    zeile = neu.planungszeile(DEUTSCH, "Deutsch", 5)
    assert (zeile.kuerzel, zeile.datum) == ("Warten auf Rücklauf", HEUTE)
    status = fach_status(neu, "Deutsch", HEUTE)
    assert (status.status, status.text) == (FACH_WARTEN, "Warten auf Rücklauf")
    assert (status.abgabe, status.gesendet, status.tage) == (None, HEUTE, None)


def test_mit_abgabedatum_steht_es_im_kuerzel_und_das_label_zaehlt_tage(stand):
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    assert neu.planungszeile(DEUTSCH, "Deutsch", 5).kuerzel == "15.12.2026"
    erwartet = {
        date(2026, 12, 2): "Rücklauf in spätestens 13 Tagen",
        date(2026, 12, 14): "Rücklauf spätestens morgen",
        # Der Abgabetag zählt noch mit.
        date(2026, 12, 15): "Rücklauf spätestens heute",
        # Danach ist er seit heute (1 Tag drüber), dann seit N Tagen überfällig.
        date(2026, 12, 16): "Rücklauf seit heute überfällig",
        date(2026, 12, 17): "Rücklauf seit 2 Tagen überfällig",
        date(2026, 12, 20): "Rücklauf seit 5 Tagen überfällig",
    }
    for heute, text in erwartet.items():
        assert fach_status(neu, "Deutsch", heute).text == text


def test_warten_gilt_nie_als_bestaetigt(stand):
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    assert not any(z.bestaetigt for z in neu.planung_des_fachs("Deutsch"))
    assert all(z.wartet for z in neu.planung_des_fachs("Deutsch"))
    assert fach_bestaetigung(neu, "Deutsch") == ("", None)


@pytest.mark.parametrize("kuerzel", ["15.12.2026", "Warten auf Rücklauf"])
def test_die_bestaetigung_kann_das_warten_nicht_ausloesen(stand, kuerzel):
    with pytest.raises(UngueltigeEingabe, match="kein Kürzel"):
        bestaetige_fach(stand, fach="Deutsch", kuerzel=kuerzel, datum=date(2026, 12, 2))


def test_bestaetigen_loest_das_warten_ab_und_zurueckziehen_macht_das_fach_offen(stand):
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    bestaetigt, _ = bestaetige_fach(neu, fach="Deutsch", kuerzel="ABC", datum=HEUTE)
    assert fach_status(bestaetigt, "Deutsch").status == FACH_BESTAETIGT
    zurueck, _ = bestaetige_fach(neu, fach="Deutsch", kuerzel="", datum=None)
    assert fach_status(zurueck, "Deutsch").status == FACH_OFFEN


def test_ein_neuer_druck_ueberschreibt_die_werte(stand):
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    wieder, gesetzt, _ = sende_faecher(neu, faecher=["Deutsch"], abgabe=None,
                                       heute=date(2026, 12, 9))
    assert gesetzt == ["Deutsch"]
    zeile = wieder.planungszeile(DEUTSCH, "Deutsch", 5)
    assert (zeile.kuerzel, zeile.datum) == ("Warten auf Rücklauf", date(2026, 12, 9))


def test_gesendet_laesst_bestaetigte_und_offene_antraege_in_ruhe(stand):
    bestaetigt, _ = bestaetige_fach(stand, fach="Deutsch", kuerzel="ABC", datum=HEUTE)
    mit_antrag = setze_buchplanung(bestaetigt, isbn=ALT, fach="Chemie", zeilen=[
        Jahrgangseingabe(jahrgang=8, eingefuehrt_ab="2026/2027", leihbar=True, neu=True)])
    neu, gesetzt, uebersprungen = sende_faecher(
        mit_antrag, faecher=["Deutsch", "Chemie", "Latein", "Unbekannt"], abgabe=None, heute=HEUTE)
    assert gesetzt == ["Latein"]
    assert uebersprungen == {
        "Deutsch": "ist bestätigt", "Chemie": "1 Antrag ausstehend",
        "Unbekannt": "kommt in der Planungsdatei nicht vor"}
    assert fach_status(neu, "Deutsch").status == FACH_BESTAETIGT


def test_warten_ueberlebt_den_excel_rundlauf(tmp_path, stand):
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, neu)
    gelesen = lies_datei(pfad)
    zeile = gelesen.planungszeile(DEUTSCH, "Deutsch", 5)
    assert (zeile.kuerzel, zeile.datum) == ("15.12.2026", HEUTE)
    status = fach_status(gelesen, "Deutsch", HEUTE)
    assert (status.status, status.text) == (FACH_WARTEN, "Rücklauf in spätestens 13 Tagen")


def test_ein_datum_als_excel_zelle_im_kuerzel_gilt_als_abgabedatum(tmp_path, stand):
    """Wer in Excel das Kürzel als Datum tippt, bekommt eine Datumszelle."""
    import openpyxl
    pfad = tmp_path / "Buchplanung.xlsx"
    schreibe_datei(pfad, _wartend(stand))
    wb = openpyxl.load_workbook(pfad)
    blatt = wb["Fächer"]
    kopf = {zelle.value: zelle.column for zelle in blatt[1]}
    for zeile in blatt.iter_rows(min_row=2):
        if zeile[kopf["Fach"] - 1].value == "Deutsch":
            zeile[kopf["Fachlistenbestätigung Kürzel"] - 1].value = date(2026, 12, 20)
    wb.save(pfad)
    assert fach_status(lies_datei(pfad), "Deutsch", HEUTE).text == "Rücklauf in spätestens 18 Tagen"


def test_eintragung_fuer_das_laufende_jahr_beendet_das_warten_ohne_warnung(stand):
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    geaendert = setze_buchplanung(neu, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5),
        Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2026/2027", neu=True)])
    nachher = halte_bestaetigung(neu, geaendert)
    assert fach_status(nachher, "Deutsch").status == FACH_AUSSTEHEND
    assert all(z.kuerzel == "" and z.datum is None for z in nachher.planung_des_fachs("Deutsch"))


def test_ein_neuer_offener_antrag_fuer_das_laufende_jahr_beendet_das_warten(stand):
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    geaendert = fuege_buch_hinzu(
        neu, isbn=TERRA, fach="Deutsch", buchreihe=Buchreiheneingabe(
            titel="Terra 5/6", verlag="Klett", neupreis=25.0, leihgebuehr=5.0),
        zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2026/2027", leihbar=True, neu=True)])
    nachher = halte_bestaetigung(neu, geaendert)
    assert fach_status(nachher, "Deutsch").text == "1 Antrag ausstehend"
    assert not any(z.kuerzel for z in nachher.planung_des_fachs("Deutsch"))


def test_eintragung_fuer_kommende_jahre_laesst_das_warten_stehen(stand):
    """Ein Antrag für 2028/2029 ist offen, betrifft aber die Liste dieses Jahres nicht."""
    neu = _wartend(stand, abgabe=date(2026, 12, 15))
    geaendert = setze_buchplanung(neu, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, ausgemustert_nach="2029/2030"),
        Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2028/2029", neu=True),
    ])
    nachher = halte_bestaetigung(neu, geaendert)
    status = fach_status(nachher, "Deutsch", HEUTE)
    assert (status.status, status.text) == (FACH_WARTEN, "Rücklauf in spätestens 13 Tagen")
    # Die neue Zeile übernimmt Abgabedatum und Druckdatum des Fachs.
    zeile = nachher.planungszeile(DEUTSCH, "Deutsch", 6)
    assert (zeile.kuerzel, zeile.datum) == ("15.12.2026", HEUTE)
    # Eine Bemerkung ändert ebenfalls nichts.
    bemerkt = halte_bestaetigung(neu, setze_buchplanung(neu, isbn=DEUTSCH, fach="Deutsch", zeilen=[
        Jahrgangseingabe(jahrgang=5, bemerkung_ausmusterung="prüfen")]))
    assert fach_status(bemerkt, "Deutsch").status == FACH_WARTEN
