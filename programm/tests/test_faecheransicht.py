"""Der Vorschlag aus IServ für „Fächer bearbeiten“ (``app/faecheransicht.py``)."""
from __future__ import annotations

from datetime import date

from app.buecherlisten import Bereich, Buch, Liste, Option
from app.faecheransicht import faecherkontext, vorschlag_aus_iserv
from buecherlisten.planung import Buchplanung, Fachangabe, Planungszeile, Ruecklage, Wahlregel


def _buch(isbn: str, *faecher: str) -> Buch:
    return Buch(isbn=isbn, titel=isbn, faecher=faecher, verlag="", neupreis=None,
                leihgebuehr=None, leihbar=True, jahrgaenge=())


def _liste(jahrgang: int, paket: bool, *bereiche: Bereich) -> Liste:
    return Liste(id=jahrgang, titel=f"Jahrgang {jahrgang}", jahrgang=jahrgang, paket=paket,
                 festpreis=None, anmeldung_moeglich=False, beginn=None, ende=None,
                 zahlungsfrist=None, bank="", bereiche=bereiche)


def _grundpaket(*buecher: Buch) -> Bereich:
    return Bereich("Grundpaket", True, (Option("default", buecher),))


def test_grundpaket_pflicht_wahlbereich_wahlpflicht_individuell_freiwillig():
    listen = [
        _liste(5, True,
               _grundpaket(_buch("1", "Deutsch"), _buch("2", "Mathematik")),
               Bereich("Religion und W & N", False, (
                   Option("Religion", (_buch("3", "Religion"),)),
                   # Kein Fach am Buch: der Titel der Option ist das Fach.
                   Option("Werte & Normen", (_buch("4"),)),
                   Option("Philosophie", ()),
               ))),
        _liste(12, False, Bereich("Grundpaket", True, (
            Option("default", (_buch("5", "Mathematik"), _buch("6", "Informatik"))),))),
    ]
    vorschlag = vorschlag_aus_iserv(listen)
    assert list(vorschlag) == ["Deutsch", "Informatik", "Mathematik", "Philosophie",
                               "Religion", "Werte & Normen"]
    assert vorschlag["Deutsch"] == {5: "Pflicht"}
    assert vorschlag["Religion"] == {5: "Wahlpflicht"}
    assert vorschlag["Werte & Normen"] == {5: "Wahlpflicht"}
    assert vorschlag["Mathematik"] == {5: "Pflicht", 12: "Freiwillig"}


def test_pflicht_geht_vor_wahlpflicht():
    listen = [_liste(7, True, _grundpaket(_buch("1", "Mathematik")),
                     Bereich("Wahl", False, (Option("A", (_buch("2", "Mathematik"),)),)))]
    assert vorschlag_aus_iserv(listen)["Mathematik"] == {7: "Pflicht"}


def test_der_kontext_zeigt_auch_faecher_ohne_zeile():
    stand = Buchplanung(
        schuljahr="2026/2027", stand=date(2026, 9, 1),
        fachangaben=(Fachangabe("Kunst", kuerzel="Ku", status=((5, "Wahlpflicht"),)),),
        wahlregeln=(Wahlregel("Kunst", "5", "Ku, Mu", 1),),
    )
    kontext = faecherkontext(stand)
    assert [z["fach"] for z in kontext["zeilen"]] == ["Kunst"]
    assert kontext["fehler"] == ["Wahlregel „Kunst“: Das Kürzel Mu steht bei keinem Fach."]


def test_der_kontext_markiert_das_fach_und_seine_regeln():
    stand = Buchplanung(
        schuljahr="2026/2027", stand=date(2026, 9, 1),
        fachangaben=(Fachangabe("Kunst", kuerzel="Ku"), Fachangabe("Musik", kuerzel="Mu")),
        wahlregeln=(Wahlregel("Kunst", "5", "Ku", 1), Wahlregel("Musik", "5", "Mu", 1)),
    )
    kontext = faecherkontext(stand, markiert="kunst")
    assert {z["fach"]: z["markiert"] for z in kontext["zeilen"]} == {"Kunst": True, "Musik": False}
    assert [(r["name"], r["markiert"]) for r in kontext["regeln"]] == [
        ("Kunst", True), ("Musik", False)]


def _mit_buechern() -> Buchplanung:
    """Deutsch und Englisch mit Buch (Englisch erst künftig eingeführt), Musik
    mit Rücklage, Kunst, Sport und Chemie ohne."""
    return Buchplanung(
        schuljahr="2026/2027", stand=date(2026, 9, 1),
        planung=(Planungszeile("9783060000005", "Deutsch", 5),
                 Planungszeile("9783060000012", "Englisch", 6, eingefuehrt_ab="2027/2028")),
        ruecklagen=(Ruecklage("9783060000029", "Musik", 3),),
        fachangaben=(Fachangabe("Sport", aufgabenfeld="C"), Fachangabe("Kunst"),
                     Fachangabe("Deutsch", aufgabenfeld="A"), Fachangabe("chemie", aufgabenfeld="C"),
                     Fachangabe("Englisch", aufgabenfeld="A")),
    )


def test_die_faecher_stehen_nach_aufgabenfeld_und_fach_ohne_aufgabenfeld_zuletzt():
    zeilen = faecherkontext(_mit_buechern())["zeilen"]
    assert [(z["aufgabenfeld"], z["fach"]) for z in zeilen] == [
        ("A", "Deutsch"), ("A", "Englisch"), ("C", "chemie"), ("C", "Sport"),
        ("", "Kunst"), ("", "Musik")]


def test_gesperrt_ist_ein_fach_mit_buch_rucklage_oder_aus_iserv():
    zeilen = faecherkontext(_mit_buechern(), iserv_faecher=["SPORT"])["zeilen"]
    assert {z["fach"]: z["gesperrt"] for z in zeilen} == {
        "Deutsch": True, "Englisch": True, "Musik": True, "Sport": True,
        "chemie": False, "Kunst": False}


# ── Der Druck: Fachkonferenzleitung und Aufgabenfeld aus der Datei ───────────


def test_die_datei_gibt_leitung_kuerzel_und_aufgabenfeld_vor():
    from app.faecheransicht import zuordnungen_aus

    stand = Buchplanung(schuljahr="2026/2027", fachangaben=(
        Fachangabe("Deutsch", aufgabenfeld="A", fkl_kuerzel="Bsp"),
        Fachangabe("Kunst", fkl_kuerzel="Ku"),
        Fachangabe("Musik", aufgabenfeld="Aufgabenfeld A"),
    ))
    z = zuordnungen_aus(stand)
    assert z.fkl == {"Deutsch": "Bsp", "Kunst": "Ku"}
    assert z.kollegium == {"Bsp": "Bsp", "Ku": "Ku"}
    assert z.aufgabenfeld == {"Deutsch": "Aufgabenfeld A", "Musik": "Aufgabenfeld A"}


def test_mehrjahresbaende_nehmen_das_aufgabenfeld_aus_der_planungsdatei(monkeypatch):
    from types import SimpleNamespace

    from app import mehrjahresbaende

    stand = Buchplanung(schuljahr="2026/2027", fachangaben=(
        Fachangabe("Deutsch", aufgabenfeld="A"),))
    monkeypatch.setattr(mehrjahresbaende.buchplanung, "lies",
                        lambda einstellungen, schuljahr: SimpleNamespace(planung=stand))
    warnungen: list[str] = []
    assert mehrjahresbaende.aufgabenfelder_aus_planung(None, "2026/2027", warnungen) == {
        "Deutsch": "Aufgabenfeld A"}
    assert warnungen == []

    monkeypatch.setattr(mehrjahresbaende.buchplanung, "lies", lambda e, s: None)
    assert mehrjahresbaende.aufgabenfelder_aus_planung(None, "2026/2027", warnungen) == {}
    assert "kein Aufgabenfeld" in warnungen[-1]

    def kaputt(einstellungen, schuljahr):
        raise ValueError("Blatt fehlt")

    monkeypatch.setattr(mehrjahresbaende.buchplanung, "lies", kaputt)
    assert mehrjahresbaende.aufgabenfelder_aus_planung(None, "2026/2027", warnungen) == {}
    assert "nicht lesbar (Blatt fehlt)" in warnungen[-1]
