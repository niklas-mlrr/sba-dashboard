"""Der Vorschlag aus IServ für „Fächer bearbeiten“ (``app/faecheransicht.py``)."""
from __future__ import annotations

from datetime import date

from app.buecherlisten import Bereich, Buch, Liste, Option
from app.faecheransicht import fachkontext, faecherkontext, vorschlag_aus_iserv
from buecherlisten.planung import Buchplanung, Fachangabe, Wahlregel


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
    assert vorschlag["Deutsch"][0] == "Pflicht"
    assert vorschlag["Religion"][0] == "Wahlpflicht"
    assert vorschlag["Werte & Normen"][0] == "Wahlpflicht"
    assert vorschlag["Mathematik"] == ["Pflicht", "", "", "", "", "", "", "Freiwillig", ""]


def test_pflicht_geht_vor_wahlpflicht():
    listen = [_liste(7, True, _grundpaket(_buch("1", "Mathematik")),
                     Bereich("Wahl", False, (Option("A", (_buch("2", "Mathematik"),)),)))]
    assert vorschlag_aus_iserv(listen)["Mathematik"][2] == "Pflicht"


def test_der_kontext_zeigt_auch_faecher_ohne_zeile():
    stand = Buchplanung(
        schuljahr="2026/2027", stand=date(2026, 9, 1),
        fachangaben=(Fachangabe("Kunst", kuerzel="Ku", status=("Wahlpflicht",)),),
        wahlregeln=(Wahlregel("Kunst", "5", "Ku, Mu", 1),),
    )
    kontext = faecherkontext(stand)
    assert [z["fach"] for z in kontext["zeilen"]] == ["Kunst"]
    assert kontext["fehler"] == ["Wahlregel „Kunst“: Das Kürzel Mu steht bei keinem Fach."]
    fach = fachkontext(stand, "kunst")
    assert fach["zeile"]["kuerzel"] == "Ku"
    assert [r["name"] for r in fach["regeln"]] == ["Kunst"]


# ── Der Druck: Fachkonferenzleitung und Aufgabenfeld aus der Datei ───────────


def test_die_datei_gibt_leitung_kuerzel_und_aufgabenfeld_vor():
    from app.faecheransicht import zuordnungen_aus

    stand = Buchplanung(schuljahr="2026/2027", fachangaben=(
        Fachangabe("Deutsch", aufgabenfeld="A", fkl_name="Anna Beispiel", fkl_kuerzel="Bsp"),
        Fachangabe("Kunst", fkl_kuerzel="Ku"),
        Fachangabe("Musik", aufgabenfeld="Aufgabenfeld A"),
    ))
    z = zuordnungen_aus(stand)
    assert z.datei_fkl == {"Deutsch": "Anna Beispiel", "Kunst": "Ku"}
    assert z.datei_kollegium == {"Anna Beispiel": "Bsp", "Ku": "Ku"}
    assert z.datei_aufgabenfeld == {"Deutsch": "Aufgabenfeld A", "Musik": "Aufgabenfeld A"}


def test_die_website_wird_nur_fuer_luecken_gefragt(monkeypatch):
    from buecherlisten.core import erzeugen

    gefragt: list[str] = []

    def website(name: str, antwort: dict[str, str]):
        def hole() -> dict[str, str]:
            gefragt.append(name)
            return antwort
        return hole

    monkeypatch.setattr(erzeugen, "fetch_fkl_mapping",
                        website("fkl", {"Deutsch": "Alt", "Kunst": "Karl Kunst"}))
    monkeypatch.setattr(erzeugen, "fetch_kollegium_kuerzel_mapping",
                        website("kollegium", {"Karl Kunst": "Kk"}))
    vorgabe = erzeugen.Zuordnungen(datei_fkl={"Deutsch": "Anna Beispiel"},
                                   datei_kollegium={"Anna Beispiel": "Bsp"})

    fkl, kollegium = erzeugen._bestaetigungs_zuordnungen(vorgabe, [], ["Deutsch"])
    assert gefragt == []
    assert (fkl, kollegium) == ({"Deutsch": "Anna Beispiel"}, {"Anna Beispiel": "Bsp"})

    fkl, kollegium = erzeugen._bestaetigungs_zuordnungen(vorgabe, [], ["Deutsch", "Kunst"])
    assert gefragt == ["fkl", "kollegium"]
    assert fkl == {"Deutsch": "Anna Beispiel", "Kunst": "Karl Kunst"}
    assert kollegium == {"Karl Kunst": "Kk", "Anna Beispiel": "Bsp"}
