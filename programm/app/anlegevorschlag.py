"""Fächer und Wahlregeln beim Anlegen - was vorbelegt wird.

Legt das Menü „Planungsdatei anlegen“ die Datei aus den Bücherlisten an
(Weg 2 und 3), kommen nach der Frage nach Fach und Jahrgang die Blätter
``Fächer`` und ``Wahlregeln``: vorbelegt von hier, auszufüllen im Menü,
geschrieben erst mit der Datei.

**Fächer**: jedes Fach der neuen Datei und jedes, das IServ nur als Titel
einer Option kennt („Werte & Normen“). Der Status je Jahrgang kommt aus den
Listen (:func:`~app.faecheransicht.vorschlag_aus_iserv`), mit den Fächern je
Jahrgang, die die Auswahl Fach × Jahrgang ergeben hat. Kürzel, Aufgabenfeld
und das Kürzel der Fachkonferenzleitung kommen aus der Datei des Vorjahrs,
wenn es sie gibt. Die Spalten sind die Jahrgänge, für die IServ eine Liste hat.
Im Menü kommen Fächer und Jahrgänge dazu oder weg wie in „Fächer
bearbeiten“; nur ein Fach mit Büchern bleibt (:func:`faecher_mit_buch`).

Beim Anlegen als Kopie zeigt derselbe Schritt die Blätter des Vorjahrs
(:func:`kopiekontext`).

**Wahlregeln**: je Wahlbereich einer Paketliste eine. In IServ wählt man je
Wahlbereich genau eine Option; was das für die Fächer heißt, hängt an den
Fächern der Optionen (:func:`regel_des_bereichs`):

* jede Option andere Fächer, keine zwei teilen eines: „genau eine aus …“, eine
  Option mit mehreren Fächern ist ein Bündel („Fr, La, GE + DS“);
* die Optionen sind genau alle Kombinationen von k aus n Fächern („Bi + Ch“,
  „Bi + Ph“, „Ch + Ph“): „k aus n“ über die einzelnen Fächer;
* alle Optionen dasselbe eine Fach: die Wahl zwischen seinen Büchern, über
  die ISBNs.

Alles andere ist nicht eindeutig: die Regel wird nicht vorgeschlagen, das
Menü nennt den Wahlbereich, und sie ist von Hand einzutragen - sonst steht
das Fach auf Wahlpflicht ohne Regel, und die Datei lässt sich nicht anlegen.
Ein Wahlbereich, der in mehreren Jahrgängen gleich ist, wird eine Regel.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from buecherlisten.planung import (
    MOEGLICHE_JAHRGAENGE,
    OHNE_FACH,
    STATUSWERTE,
    Buchplanung,
    Fachangabe,
    buecher_der_regeln,
)
from buecherlisten.planung.faecher import (
    fehlende_pflichtangaben,
    isbn_schluessel,
    jahrgangsbereich,
)

from .buecherlisten import Bereich, Buch, Liste
from .faecheransicht import (
    FaecherVon,
    _faecher_der_option,
    faecherkontext,
    ordne_zeilen,
    statusauswahl,
    vorschlag_aus_iserv,
)

# Ein Teil einer Option: ("fach", Name) oder ("isbn", ISBN).
Teil = tuple[str, str]


@dataclass(frozen=True)
class Regelvorschlag:
    """Eine Regel aus einem Wahlbereich, die Optionen noch über die Fachnamen.

    Das Kürzel kommt erst im Menü dazu; ``anzahl`` ist mindestens und
    höchstens zugleich.
    """

    name: str
    jahrgaenge: tuple[int, ...]
    optionen: tuple[tuple[Teil, ...], ...]
    anzahl: int


def faecher_mit_buch(stand: Buchplanung) -> list[str]:
    """Die Fächer der neuen Datei mit Büchern - die bleiben, wie sie heißen."""
    leer = {z.fach.casefold() for z in stand.leere_faecher}
    return [fach for fach in stand.faecher if fach != OHNE_FACH and fach.casefold() not in leer]


def kopiekontext(stand: Buchplanung) -> dict[str, Any]:
    """Der Schritt „Fächer und Wahlregeln“ beim Anlegen als Kopie: die Blätter
    des Vorjahrs, wie „Fächer bearbeiten“ sie zeigte, und ohne Vorschlag aus IServ."""
    return {**faecherkontext(stand), "vorschlag": {}, "offen": []}


def faecher_aus_datei(stand: Buchplanung) -> FaecherVon:
    """Die Fächer eines Buchs je Jahrgang, wie die neue Datei sie führt.

    Ein Buch, das sie nicht kennt, nimmt die Fächer seiner Buchreihe.
    """
    paare = buecher_der_regeln(stand)

    def faecher_von(buch: Buch, jahrgang: int) -> Iterable[str]:
        gefunden = paare.get(isbn_schluessel(buch.isbn) or buch.isbn)
        if gefunden is None:
            return buch.faecher
        return [fach for fach, j in gefunden if j == jahrgang and fach != OHNE_FACH]

    return faecher_von


def _fach_teile(faecher: Iterable[str]) -> tuple[Teil, ...]:
    return tuple(("fach", fach) for fach in sorted(faecher, key=str.casefold))


def regel_des_bereichs(bereich: Bereich, jahrgang: int, faecher_von: FaecherVon,
                       ) -> tuple[tuple[tuple[Teil, ...], ...], int] | None:
    """Optionen und Anzahl der Regel zu einem Wahlbereich - ``None``, wenn nicht eindeutig."""
    je_option = [_faecher_der_option(option, jahrgang, faecher_von, True)
                 for option in bereich.optionen]
    if not je_option or not all(je_option):
        return None
    if len(set(je_option)) == len(je_option):
        if sum(map(len, je_option)) == len(frozenset().union(*je_option)):
            return tuple(_fach_teile(f) for f in je_option), 1
        alle = frozenset().union(*je_option)
        k = len(je_option[0])
        if all(len(f) == k for f in je_option) and set(je_option) == {
                frozenset(kombination) for kombination in combinations(alle, k)}:
            return tuple(_fach_teile((fach,)) for fach in sorted(alle, key=str.casefold)), k
        return None
    if len(set(je_option)) == 1 and len(je_option[0]) == 1 and len(je_option) > 1 \
            and all(option.buecher for option in bereich.optionen):
        return tuple(tuple(("isbn", buch.isbn) for buch in option.buecher)
                     for option in bereich.optionen), 1
    return None


def regeln_aus_iserv(listen: Iterable[Liste], faecher_von: FaecherVon,
                     ) -> tuple[list[Regelvorschlag], list[str]]:
    """Die Regeln aus den Wahlbereichen der Paketlisten, und was sich nicht fassen ließ.

    Gleiche Wahlbereiche mehrerer Jahrgänge sind eine Regel. Heißen zwei
    verschiedene gleich, stehen ihre Jahrgänge im Namen.
    """
    gesammelt: dict[tuple[str, tuple[tuple[Teil, ...], ...], int], list[int]] = {}
    offen: list[str] = []
    for liste in listen:
        if liste.jahrgang is None or not liste.paket:
            continue
        for bereich in liste.wahlbereiche:
            name = " ".join(bereich.titel.split()) or "Wahlbereich"
            regel = regel_des_bereichs(bereich, liste.jahrgang, faecher_von)
            if regel is None:
                offen.append(_offen(name, liste.jahrgang, bereich, faecher_von))
                continue
            gesammelt.setdefault((name, *regel), []).append(liste.jahrgang)
    namen = [name for name, _, _ in gesammelt]
    return [
        Regelvorschlag(
            name=name if namen.count(name) == 1
            else f"{name} ({jahrgangsbereich(jahrgaenge).replace('–', '-')})",
            jahrgaenge=tuple(sorted(jahrgaenge)), optionen=optionen, anzahl=anzahl)
        for (name, optionen, anzahl), jahrgaenge in gesammelt.items()
    ], offen


def _offen(name: str, jahrgang: int, bereich: Bereich, faecher_von: FaecherVon) -> str:
    """Die Meldung zu einem Wahlbereich ohne Regel: jede Option mit ihren Fächern."""
    teile = []
    for option in bereich.optionen:
        faecher = sorted(_faecher_der_option(option, jahrgang, faecher_von, True),
                         key=str.casefold)
        titel = " ".join(option.titel.split())
        teile.append(f"{titel} ({' + '.join(faecher) or 'ohne Fach'})" if titel
                     else " + ".join(faecher) or "ohne Fach")
    return (f"Jahrgang {jahrgang}, Wahlbereich „{name}“: {'; '.join(teile)} - daraus ließ "
            "sich keine Regel ablesen. Bitte von Hand eintragen.")


def _faecher_des_vorschlags(stand: Buchplanung, status: Mapping[str, Mapping[int, str]],
                            ) -> list[str]:
    """Die Fächer der neuen Datei und die, die IServ nur als Option kennt."""
    namen = {fach.casefold(): fach for fach in stand.faecher if fach != OHNE_FACH}
    for fach in status:
        namen.setdefault(fach.casefold(), fach)
    return sorted(namen.values(), key=str.casefold)


def optionstext(teile: Sequence[Sequence[Teil]], kuerzel: Mapping[str, str]) -> str:
    """„Fr, La, GE + DS“: je Fach sein Kürzel (``kuerzel``: Fach klein → Kürzel),
    ohne Kürzel noch der Name; eine ISBN, wie sie ist."""
    return ", ".join(
        " + ".join(kuerzel.get(wert.casefold()) or wert if art == "fach" else wert
                   for art, wert in option)
        for option in teile)


def anlegekontext(listen: Sequence[Liste], stand: Buchplanung,
                  vorjahr: Buchplanung | None) -> dict[str, Any]:
    """Was der Schritt „Fächer und Wahlregeln“ des Anlegens zeigt.

    Gebaut wie der Kontext von „Fächer bearbeiten“ (``faecherkontext``), dazu
    ``offen``: die Wahlbereiche ohne Regel. Jede vorgeschlagene Regel trägt
    ``teile``, damit das Menü die Kürzel einsetzen kann, wenn sie sich ändern.
    """
    faecher_von = faecher_aus_datei(stand)
    status = vorschlag_aus_iserv(listen, faecher_von)
    jahrgaenge = sorted({liste.jahrgang for liste in listen
                         if liste.jahrgang in MOEGLICHE_JAHRGAENGE})
    je_fach = {name.casefold(): werte for name, werte in status.items()}
    alt = {a.fach.casefold(): a for a in (vorjahr.fachangaben if vorjahr else ())}
    mit_buch = {fach.casefold() for fach in faecher_mit_buch(stand)}
    zeilen: list[dict[str, Any]] = []
    for fach in _faecher_des_vorschlags(stand, status):
        vorher = alt.get(fach.casefold())
        zeilen.append({
            "fach": fach, "kuerzel": vorher.kuerzel if vorher else "",
            "aufgabenfeld": vorher.aufgabenfeld if vorher else "",
            "fkl_kuerzel": vorher.fkl_kuerzel if vorher else "",
            "status": {j: s for j, s in je_fach.get(fach.casefold(), {}).items()
                       if j in jahrgaenge},
            "bemerkung": "", "gesperrt": fach.casefold() in mit_buch,
        })
    kuerzel = {z["fach"].casefold(): z["kuerzel"] for z in zeilen if z["kuerzel"]}
    vorschlaege, offen = regeln_aus_iserv(listen, faecher_von)
    titel = {isbn_schluessel(b.isbn): b.titel for b in stand.buecher}
    regeln = [{
        "name": r.name, "jahrgaenge": jahrgangsbereich(r.jahrgaenge).replace("–", "-"),
        "optionen": optionstext(r.optionen, kuerzel),
        "mindestens": r.anzahl, "hoechstens": r.anzahl, "bemerkung": "",
        "buecher": [{"isbn": wert, "titel": titel.get(isbn_schluessel(wert),
                                                      "kein Buch dieser Datei")}
                    for option in r.optionen for art, wert in option if art == "isbn"],
        "teile": [[list(teil) for teil in option] for option in r.optionen],
    } for r in vorschlaege]
    return {
        "jahrgaenge": jahrgaenge, "statuswerte": list(STATUSWERTE),
        "statusauswahl": statusauswahl(), "zeilen": ordne_zeilen(zeilen), "regeln": regeln,
        "offen": offen, "hinweise": [], "fehler": [],
    }


def fehlende_angaben(mit_buch: Sequence[str], angaben: Sequence[Fachangabe]) -> list[str]:
    """Was beim Anlegen noch fehlt: jedes Fach mit Kürzel und Kürzel der Leitung.

    ``mit_buch`` sind die Fächer der neuen Datei mit Büchern: sie lassen sich
    im Menü weder umbenennen noch entfernen und müssen dastehen. Fächer
    dazu und weg nimmt das Menü wie „Fächer bearbeiten“. Aufgabenfeld, Status
    und Bemerkung dürfen leer sein.
    """
    heraus = []
    genannt = {a.fach.casefold() for a in angaben}
    if any(fach.casefold() not in genannt for fach in mit_buch):
        heraus.append("Die Fächer passen nicht mehr zu den Büchern der neuen Datei. Bitte das "
                      "Anlegen noch einmal beginnen.")
    return heraus + fehlende_pflichtangaben(angaben)
