"""buecherlisten/planung/anlegen.py: die drei Wege zu einer neuen Planungsdatei - ohne Netz.

Vorgabe vom 2026-12-04: Kopie der Vorjahresdatei, oder aus den Bücherlisten
in IServ (dieses Schuljahr oder das Vorjahr als Stand) mit Rückblick, seit
wann jedes Buch in seinem Jahrgang steht.
"""
from __future__ import annotations

from datetime import date

import pytest
from ausleihe.exceptions import NotFoundError

from buecherlisten.planung import (
    ANTRAG_ABGELEHNT,
    ANTRAG_GENEHMIGT,
    PLANUNG_IM_EINSATZ,
    SIGNATUR_SYSTEM,
    Antragsentscheidung,
    Buch,
    Buchbemerkung,
    Buchplanung,
    Jahresstand,
    Jahrgangseingabe,
    Planungszeile,
    Ruecklage,
    UngueltigeAuswahl,
    frueheste_kennungen,
    ist_eingefuehrt,
    jahresstand,
    kandidaten,
    kopiere_vorjahr,
    lade_verlauf,
    lies_datei,
    neue_mappe,
    plane_aus_iserv,
    planungs_status,
    pruefe_auswahl,
    schreibe_mappe,
    schuljahr_zahl,
    setze_buchplanung,
    vor_schuljahr,
)

HEUTE = date(2026, 12, 4)
GENEHMIGT = Antragsentscheidung(ergebnis=ANTRAG_GENEHMIGT, signatur=SIGNATUR_SYSTEM, datum=HEUTE)
ABGELEHNT = Antragsentscheidung(ergebnis=ANTRAG_ABGELEHNT, signatur="MÜ", datum=HEUTE)


# ── „vor …“ und eingeführt ───────────────────────────────────────────────────


def test_vor_ist_ein_schuljahr_vor_dem_genannten():
    assert vor_schuljahr("2022/2023") == "vor 2022/2023"
    assert schuljahr_zahl("vor 2022/2023") == 2021
    assert schuljahr_zahl("Vor 2022/23") == 2021


def test_eingefuehrt_ist_ohne_einfuehrung_und_bis_zum_vorjahr():
    def zeile(ab: str) -> Planungszeile:
        return Planungszeile(isbn="1", fach="Mathe", jahrgang=5, eingefuehrt_ab=ab)

    assert ist_eingefuehrt(zeile(""), "2026/2027")
    assert ist_eingefuehrt(zeile("vor 2022/2023"), "2026/2027")
    assert ist_eingefuehrt(zeile("2025/2026"), "2026/2027")
    assert not ist_eingefuehrt(zeile("2026/2027"), "2026/2027")
    assert not ist_eingefuehrt(zeile("2027/2028"), "2026/2027")
    assert planungs_status(zeile("vor 2022/2023"), "2026/2027") == PLANUNG_IM_EINSATZ


def test_eine_eingefuehrte_zeile_mit_jahr_bleibt_wenn_das_menue_sie_nicht_schickt():
    buch = Buch(isbn="1", titel="A", verlag="V")
    alt = Planungszeile(isbn="1", fach="Mathe", jahrgang=5, eingefuehrt_ab="vor 2022/2023",
                        leihbar=True, antrag_einfuehrung=GENEHMIGT)
    neu = Planungszeile(isbn="1", fach="Mathe", jahrgang=6, eingefuehrt_ab="2026/2027")
    stand = Buchplanung(schuljahr="2026/2027", buecher=(buch,), planung=(alt, neu))
    nachher = setze_buchplanung(stand, isbn="1", fach="Mathe", zeilen=[
        Jahrgangseingabe(jahrgang=6, eingefuehrt_ab="2026/2027", bisher_ab="2026/2027")])
    assert alt in nachher.planung


def test_vor_uebersteht_schreiben_und_lesen(tmp_path):
    zeile = Planungszeile(isbn="9783000000001", fach="Mathe", jahrgang=5,
                          eingefuehrt_ab="vor 2022/2023", leihbar=True,
                          antrag_einfuehrung=GENEHMIGT)
    stand = Buchplanung(schuljahr="2026/2027", vorjahr="2025/2026", stand=HEUTE,
                        buecher=(Buch(isbn="9783000000001", titel="A", verlag="V"),),
                        planung=(zeile,))
    pfad = tmp_path / "p.xlsx"
    wb = neue_mappe()
    schreibe_mappe(wb, stand)
    wb.save(pfad)
    gelesen = lies_datei(pfad)
    assert gelesen.planung == (zeile,)
    assert gelesen.buecher[0].kombinationen == ()


# ── 1. Kopie ─────────────────────────────────────────────────────────────────


def _vorjahresdatei() -> Buchplanung:
    def z(isbn, jahrgang, **werte) -> Planungszeile:
        return Planungszeile(isbn=isbn, fach="Mathe", jahrgang=jahrgang, kuerzel="MÜ",
                             datum=date(2026, 3, 1), **werte)

    return Buchplanung(
        schuljahr="2025/2026", vorjahr="2024/2025", stand=date(2026, 3, 1),
        buecher=tuple(Buch(isbn=i, titel=i, verlag="V") for i in "ABCDE"),
        planung=(
            z("A", 5, leihbar=True),                                  # läuft
            z("B", 5, ausgemustert_nach="2024/2025",                  # vor zwei Jahren weg
              antrag_ausmusterung=GENEHMIGT),
            z("C", 6, ausgemustert_nach="2025/2026",                  # nach dem Vorjahr weg
              antrag_ausmusterung=GENEHMIGT, leihbar=True),
            z("D", 7, eingefuehrt_ab="2026/2027",                     # abgelehnt
              antrag_einfuehrung=ABGELEHNT),
            z("E", 8, ausgemustert_nach="2024/2025",                  # Ausmusterung abgelehnt
              antrag_ausmusterung=ABGELEHNT, begruendung_ausmusterung="nein"),
            z("A", 9, ausgemustert_nach="2023/2024",                  # alte Zeile, Buch läuft
              antrag_ausmusterung=GENEHMIGT),
        ),
        bemerkungen=(Buchbemerkung("A", "bleibt"), Buchbemerkung("B", "fällt weg")),
        ruecklagen=(Ruecklage(isbn="C", fach="Mathe", anzahl=5),
                    Ruecklage(isbn="B", fach="Mathe", anzahl=2)),
    )


def test_die_kopie_laesst_vor_zwei_jahren_ausgemusterte_buecher_weg():
    neu = kopiere_vorjahr(_vorjahresdatei(), schuljahr="2026/2027",
                          abgelehnte_mitnehmen=True, heute=HEUTE)
    assert neu.schuljahr == "2026/2027" and neu.vorjahr == "2025/2026" and neu.stand == HEUTE
    assert [b.isbn for b in neu.buecher] == ["A", "C", "D", "E"]
    assert [b.isbn for b in neu.bemerkungen] == ["A"]
    assert [r.isbn for r in neu.ruecklagen] == ["C"]
    # Die alte Zeile eines laufenden Buchs bleibt: die Datei soll wissen, dass
    # es in diesem Jahrgang ausgemustert ist.
    assert any((z.isbn, z.jahrgang) == ("A", 9) for z in neu.planung)


def test_die_kopie_leert_die_fachbestaetigung():
    neu = kopiere_vorjahr(_vorjahresdatei(), schuljahr="2026/2027",
                          abgelehnte_mitnehmen=True, heute=HEUTE)
    assert all(not z.kuerzel and z.datum is None for z in neu.planung)


def test_die_kopie_nimmt_abgelehnte_antraege_nach_wahl_mit():
    mit = kopiere_vorjahr(_vorjahresdatei(), schuljahr="2026/2027",
                          abgelehnte_mitnehmen=True, heute=HEUTE)
    assert any(z.isbn == "D" for z in mit.planung)
    e = next(z for z in mit.planung if z.isbn == "E")
    assert e.ausgemustert_nach == "2024/2025" and e.antrag_ausmusterung == ABGELEHNT

    ohne = kopiere_vorjahr(_vorjahresdatei(), schuljahr="2026/2027",
                           abgelehnte_mitnehmen=False, heute=HEUTE)
    assert not any(z.isbn == "D" for z in ohne.planung)
    assert "D" not in {b.isbn for b in ohne.buecher}
    e = next(z for z in ohne.planung if z.isbn == "E")
    assert (e.ausgemustert_nach, e.begruendung_ausmusterung) == ("", "")
    assert e.antrag_ausmusterung.leer


# ── 2./3.: Rückblick in IServ ───────────────────────────────────────────────


def _jahr(kennung: str, eintraege: dict[tuple[str, int], bool],
          faecher: dict[str, set[str]] | None = None) -> Jahresstand:
    isbns = {isbn for isbn, _ in eintraege}
    return Jahresstand(
        kennung=kennung, leihbar=eintraege,
        faecher={isbn: frozenset((faecher or {}).get(isbn, {"Mathe"})) for isbn in isbns},
        reihen={isbn: {"title": f"Titel {isbn}", "publisher": "V", "price": 20, "fee": 5}
                for isbn in isbns})


def _verlauf() -> tuple[Jahresstand, ...]:
    """Fünf Schuljahre, das neueste zuerst; 2022/2023 ist das älteste in IServ."""
    return (
        _jahr("2026/2027", {("A", 5): True, ("B", 6): True, ("C", 7): False, ("F", 8): False}),
        _jahr("2025/2026", {("A", 5): True, ("B", 6): True, ("C", 7): True, ("D", 9): True,
                            ("E", 9): False}),
        _jahr("2024/2025", {("A", 5): True, ("B", 6): False, ("C", 7): True, ("D", 9): True}),
        _jahr("2023/2024", {("A", 5): True, ("C", 7): True}),
        _jahr("2022/2023", {("A", 5): True}),
    )


def _zeilen(stand: Buchplanung, isbn: str) -> list[tuple]:
    return sorted((z.fach, z.jahrgang, z.leihbar, z.eingefuehrt_ab, z.ausgemustert_nach)
                  for z in stand.planung if z.isbn == isbn)


def test_der_rueckblick_traegt_das_erste_jahr_ohne_unterbrechung_ein():
    stand = plane_aus_iserv(_verlauf(), schuljahr="2026/2027", mit_ausmusterungen=True,
                            auswahl={}, heute=HEUTE)
    assert stand.schuljahr == "2026/2027" and stand.vorjahr == "2025/2026"
    # Seit dem ältesten abrufbaren Jahr dabei: „vor <ältestes + 1>“.
    assert _zeilen(stand, "A") == [("Mathe", 5, True, "vor 2023/2024", "")]
    # Bis 2024/2025 ein Kaufbuch: als Leihbuch seit 2025/2026.
    assert _zeilen(stand, "B") == [("Mathe", 6, True, "2025/2026", "")]
    # Neu in diesem Schuljahr.
    assert _zeilen(stand, "F") == [("Mathe", 8, False, "2026/2027", "")]


def test_alle_einfuehrungen_und_ausmusterungen_sind_vom_system_genehmigt():
    stand = plane_aus_iserv(_verlauf(), schuljahr="2026/2027", mit_ausmusterungen=True,
                            auswahl={}, heute=HEUTE)
    for zeile in stand.planung:
        assert zeile.antrag_einfuehrung == GENEHMIGT
        if zeile.ausgemustert_nach:
            assert zeile.antrag_ausmusterung == GENEHMIGT


def test_im_vorjahr_leihbar_und_jetzt_weg_ist_nach_dem_vorjahr_ausgemustert():
    stand = plane_aus_iserv(_verlauf(), schuljahr="2026/2027", mit_ausmusterungen=True,
                            auswahl={}, heute=HEUTE)
    assert _zeilen(stand, "D") == [("Mathe", 9, True, "2024/2025", "2025/2026")]
    # Ein Kaufbuch des Vorjahrs lag nie im Regal und kommt nicht mit.
    assert _zeilen(stand, "E") == []
    # Leihbuch zu Kaufbuch: die alte Zeile endet, die neue beginnt.
    assert _zeilen(stand, "C") == [("Mathe", 7, False, "2026/2027", ""),
                                   ("Mathe", 7, True, "2023/2024", "2025/2026")]


def test_aus_dem_vorjahr_als_stand_gibt_es_keine_ausmusterungen():
    verlauf = _verlauf()[1:]
    stand = plane_aus_iserv(verlauf, schuljahr="2026/2027", mit_ausmusterungen=False,
                            auswahl={}, heute=HEUTE)
    assert {b.isbn for b in stand.buecher} == {"A", "B", "C", "D", "E"}
    assert not any(z.ausgemustert_nach for z in stand.planung)
    assert _zeilen(stand, "D") == [("Mathe", 9, True, "2024/2025", "")]
    assert _zeilen(stand, "A") == [("Mathe", 5, True, "vor 2023/2024", "")]


def test_der_verlauf_hoert_auf_wenn_nichts_mehr_zurueckreicht_oder_ein_jahr_fehlt():
    verlauf = {j.kennung: j for j in _verlauf()}
    geholt: list[str] = []

    def hole(kennung: str) -> Jahresstand | None:
        geholt.append(kennung)
        return verlauf.get(kennung)

    kennungen = frueheste_kennungen("2026/2027")
    jahre = lade_verlauf(hole, kennungen)
    assert [j.kennung for j in jahre] == list(verlauf)
    assert geholt[-1] == "2021/2022"          # fehlt: Ende

    # Reicht nichts über 2024/2025 zurück, wird 2023/2024 gar nicht erst geholt.
    kurz = {k: j for k, j in verlauf.items()}
    kurz["2024/2025"] = _jahr("2024/2025", {("X", 5): True})
    geholt.clear()
    jahre = lade_verlauf(lambda k: (geholt.append(k), kurz.get(k))[1], kennungen)
    assert [j.kennung for j in jahre] == ["2026/2027", "2025/2026", "2024/2025"]


def test_frueheste_kennungen_nimmt_die_schuljahre_aus_iserv():
    assert frueheste_kennungen("2026/2027", ["2027/2028", "2021/2022", "2024/2025"]) == [
        "2026/2027", "2024/2025", "2021/2022"]


# ── Fach je Jahrgang ─────────────────────────────────────────────────────────


def _zwei_faecher() -> tuple[Jahresstand, ...]:
    faecher = {"P": {"Mathe", "Physik"}, "Q": {"Mathe", "Physik"}, "R": {"Mathe"}}
    return (
        _jahr("2026/2027", {("P", 9): True, ("P", 10): True, ("Q", 9): True,
                            ("R", 7): True, ("R", 8): True}, faecher),
        _jahr("2025/2026", {("P", 9): True}, faecher),
    )


def test_gefragt_wird_nur_bei_mehreren_faechern_und_mehreren_jahrgaengen():
    je_isbn = {k.isbn: k for k in kandidaten(_zwei_faecher(), mit_ausmusterungen=True)}
    assert je_isbn["P"].braucht_auswahl
    assert not je_isbn["Q"].braucht_auswahl      # zwei Fächer, ein Jahrgang
    assert not je_isbn["R"].braucht_auswahl      # ein Fach, zwei Jahrgänge


def test_die_auswahl_legt_fest_welches_fach_in_welchem_jahrgang_gilt():
    stand = plane_aus_iserv(_zwei_faecher(), schuljahr="2026/2027", mit_ausmusterungen=True,
                            auswahl={"P": [("Mathe", 9), ("Physik", 9), ("Physik", 10)]},
                            heute=HEUTE)
    # Der Rückblick gilt je Jahrgang, für jedes dort gewählte Fach.
    assert _zeilen(stand, "P") == [("Mathe", 9, True, "vor 2026/2027", ""),
                                   ("Physik", 9, True, "vor 2026/2027", ""),
                                   ("Physik", 10, True, "2026/2027", "")]
    # Ohne Frage gilt jedes Fach in jedem Jahrgang.
    assert {(f, j) for f, j, *_ in _zeilen(stand, "Q")} == {("Mathe", 9), ("Physik", 9)}


def test_ein_jahrgang_ohne_fach_wird_abgewiesen():
    with pytest.raises(UngueltigeAuswahl, match="Jahrgang 10"):
        plane_aus_iserv(_zwei_faecher(), schuljahr="2026/2027", mit_ausmusterungen=True,
                        auswahl={"P": [("Mathe", 9)]}, heute=HEUTE)
    with pytest.raises(UngueltigeAuswahl, match="gibt es bei diesem Buch nicht"):
        plane_aus_iserv(_zwei_faecher(), schuljahr="2026/2027", mit_ausmusterungen=True,
                        auswahl={"P": [("Mathe", 9), ("Mathe", 10), ("Chemie", 9)]},
                        heute=HEUTE)


def test_ein_fach_ohne_jahrgang_wird_abgewiesen():
    # Vorgabe vom 2026-12-11: jedes Fach braucht mindestens einen Jahrgang.
    with pytest.raises(UngueltigeAuswahl, match="Für Physik ist kein Jahrgang"):
        plane_aus_iserv(_zwei_faecher(), schuljahr="2026/2027", mit_ausmusterungen=True,
                        auswahl={"P": [("Mathe", 9), ("Mathe", 10)]}, heute=HEUTE)


def test_die_vorauswahl_gibt_jedem_fach_einen_jahrgang():
    # Die Vorjahresdatei kennt das Buch nur in Mathe: Physik kreuzt alle Jahrgänge an.
    vorher = Buchplanung(schuljahr="2025/2026", planung=(
        Planungszeile(isbn="P", fach="Mathe", jahrgang=9),
        Planungszeile(isbn="P", fach="Mathe", jahrgang=10),
    ))
    p = next(k for k in kandidaten(_zwei_faecher(), mit_ausmusterungen=True,
                                   vorjahresplanung=vorher) if k.isbn == "P")
    assert p.vorauswahl == (("Mathe", 9), ("Mathe", 10), ("Physik", 9), ("Physik", 10))
    assert pruefe_auswahl(p, p.vorauswahl) == p.vorauswahl


def test_die_vorauswahl_kommt_aus_der_vorjahresdatei():
    vorher = Buchplanung(schuljahr="2025/2026", planung=(
        Planungszeile(isbn="P", fach="Physik", jahrgang=10),
        Planungszeile(isbn="P", fach="Mathe", jahrgang=9),
    ))
    p = next(k for k in kandidaten(_zwei_faecher(), mit_ausmusterungen=True,
                                   vorjahresplanung=vorher) if k.isbn == "P")
    assert p.vorauswahl == (("Mathe", 9), ("Physik", 10))
    ohne = next(k for k in kandidaten(_zwei_faecher(), mit_ausmusterungen=True)
                if k.isbn == "P")
    assert set(ohne.vorauswahl) == set(ohne.alle_paare)


# ── Aus IServ geholt ─────────────────────────────────────────────────────────


class _Schuljahre:
    def __init__(self, listen: dict[str, dict[int, list[tuple[str, bool, list[str]]]]]):
        self._listen = listen

    def get_booklists(self, kennung):
        if kennung not in self._listen:
            raise NotFoundError(f"Nicht gefunden: /schoolyears/{kennung}/booklists/")
        return [{"id": jahrgang, "grade": jahrgang} for jahrgang in self._listen[kennung]]

    def get_booklist(self, kennung, listen_id):
        items = [{"series": isbn, "borrowable": leihbar,
                  "series_data": {"isbn": isbn, "title": isbn,
                                  "subjectsFlat": faecher}}
                 for isbn, leihbar, faecher in self._listen[kennung][listen_id]]
        return {"sections": [{"options": [{"items": items}]}]}


class _Client:
    def __init__(self, listen):
        self.schoolyears = _Schuljahre(listen)


def test_jahresstand_liest_leihbar_je_jahrgang_und_die_faecher():
    client = _Client({"2026/2027": {5: [("A", True, ["Mathe", "Physik"])],
                                    6: [("A", False, ["Mathe", "Physik"])]}})
    jahr = jahresstand(client, "2026/2027")
    assert jahr is not None
    assert dict(jahr.leihbar) == {("A", 5): True, ("A", 6): False}
    assert jahr.faecher["A"] == frozenset({"Mathe", "Physik"})
    assert jahresstand(client, "2020/2021") is None


def test_jahresstand_verschluckt_keinen_programmfehler():
    """Nur ein Fehler des IServ-Clients beendet den Rückblick (seit 2026-12-10)."""
    class _Kaputt:
        def get_booklists(self, kennung):
            raise TypeError("Programmfehler")

    client = _Client({})
    client.schoolyears = _Kaputt()
    with pytest.raises(TypeError):
        jahresstand(client, "2026/2027")
