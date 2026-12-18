"""Was die Menüs „Fächer bearbeiten“ und „Fach bearbeiten“ zeigen.

Die Regeln stehen in ``buecherlisten/planung/faecher.py``; hier wird nur
zusammengestellt, was die Vorlage braucht: die Zeilen beider Blätter, die
Hinweise zum gespeicherten Stand und den Vorschlag aus IServ.

**Der Vorschlag aus IServ** belegt im Menü leere Felder vor, mehr nicht:
gespeichert wird erst mit „Speichern“, und was schon eingetragen ist, bleibt.
Je Jahrgangsliste gilt:

* Liste mit individueller Ausleihe: jedes Fach ihrer Bücher ist dort
  **Freiwillig** - eine Wahl ohne Regel.
* Paketliste: ein Fach mit Buch im Grundpaket ist **Pflicht**, eines mit Buch
  in einem Wahlbereich **Wahlpflicht**. Trägt kein Buch einer Option ein Fach,
  ist der Titel der Option das Fach („Werte & Normen“) - so kommen auch
  Fächer vor, die IServ nur als Überschrift kennt.

Steht ein Fach in einem Jahrgang mehrfach, gilt Pflicht vor Wahlpflicht vor
Freiwillig.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from buecherlisten.core.erzeugen import Zuordnungen
from buecherlisten.planung import (
    FREIWILLIG,
    OHNE_FACH,
    PFLICHT,
    STANDARD_JAHRGAENGE,
    STATUSWERTE,
    WAHLPFLICHT,
    Buchplanung,
    Fachangabe,
    Wahlregel,
    buecher_der_regeln,
    regeln_des_fachs,
)
from buecherlisten.planung.faecher import (
    STATUS_KURZ,
    fehler,
    hinweise,
    isbn_schluessel,
    ohne_pflichtangaben,
)

from .buecherlisten import Buch, Liste, Option

_RANG = {PFLICHT: 3, WAHLPFLICHT: 2, FREIWILLIG: 1}
# So heißen in IServ das Grundpaket und seine eine Option.
_OHNE_TITEL = {"", "default"}


# Die Fächer eines Buchs in einem Jahrgang. IServ kennt sie nur an der
# Buchreihe; beim Anlegen sagt die Auswahl Fach × Jahrgang, was wo gilt.
FaecherVon = Callable[[Buch, int], Iterable[str]]


def _faecher_der_reihe(buch: Buch, jahrgang: int) -> Iterable[str]:
    return buch.faecher


def _fachname(text: str) -> str:
    name = " ".join(text.split())
    return "" if name == OHNE_FACH else name


def _faecher_der_option(option: Option, jahrgang: int, faecher_von: FaecherVon,
                        wahlbereich: bool) -> frozenset[str]:
    """Die Fächer einer Option; ohne Fach an einem Buch der Titel der Option
    („Werte & Normen“) - außer im Grundpaket und bei einer Option ohne Titel."""
    faecher = {name for buch in option.buecher for fach in faecher_von(buch, jahrgang)
               if (name := _fachname(fach))}
    if not faecher and wahlbereich and option.titel.strip().casefold() not in _OHNE_TITEL:
        faecher = {_fachname(option.titel)} - {""}
    return frozenset(faecher)


def vorschlag_aus_iserv(listen: Iterable[Liste], faecher_von: FaecherVon = _faecher_der_reihe,
                        ) -> dict[str, dict[int, str]]:
    """Fach → {Jahrgang: Status}, aus den Jahrgangslisten.

    Jeder Jahrgang, den IServ führt; das Menü belegt davon die Spalten vor,
    die es hat.
    """
    je_fach: dict[str, dict[int, str]] = {}

    def setze(fach: str, jahrgang: int, status: str) -> None:
        name = _fachname(fach)
        if not name:
            return
        bisher = je_fach.setdefault(name, {}).get(jahrgang, "")
        if _RANG[status] > _RANG.get(bisher, 0):
            je_fach[name][jahrgang] = status

    for liste in listen:
        jahrgang = liste.jahrgang
        if jahrgang is None:
            continue
        if not liste.paket:
            for buch in liste.alle_buecher:
                for fach in faecher_von(buch, jahrgang):
                    setze(fach, jahrgang, FREIWILLIG)
            continue
        for bereich in liste.bereiche:
            status = PFLICHT if bereich.grundpaket else WAHLPFLICHT
            for option in bereich.optionen:
                for fach in _faecher_der_option(option, jahrgang, faecher_von,
                                                not bereich.grundpaket):
                    setze(fach, jahrgang, status)
    return {
        fach: dict(sorted(je_jahrgang.items()))
        for fach, je_jahrgang in sorted(je_fach.items(), key=lambda paar: paar[0].casefold())
    }


def _zeile(angabe: Fachangabe, gesperrt: bool) -> dict[str, Any]:
    return {
        "fach": angabe.fach, "kuerzel": angabe.kuerzel, "aufgabenfeld": angabe.aufgabenfeld,
        "fkl_kuerzel": angabe.fkl_kuerzel,
        "status": dict(angabe.status), "bemerkung": angabe.bemerkung,
        # Ein Fach mit Büchern (in der Datei oder in IServ) lässt sich weder
        # umbenennen noch entfernen, nur leeren.
        "gesperrt": gesperrt,
    }


def ordne_zeilen(zeilen: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wie die Fächer-Tabelle beim Öffnen steht: nach Aufgabenfeld, darin nach
    Fach; ein Fach ohne Aufgabenfeld hinter allen anderen.

    Nur die Anzeige - auf dem Blatt ``Fächer`` stehen sie nach Fach.
    """
    return sorted(zeilen, key=lambda z: (not z["aufgabenfeld"], z["aufgabenfeld"].casefold(),
                                         z["fach"].casefold()))


def statusauswahl() -> list[dict[str, str]]:
    """Die Einträge der Auswahl je Jahrgang: Wert und Text („WP – Wahlpflicht“).

    Die Abkürzung steht vorn, auf zwei Zeichen aufgefüllt (geschützte
    Leerzeichen, die ein ``<option>`` nicht zusammenzieht). Das Skript
    (``richteStatusEin``) füllt sie in der Schrift des Menüs genau auf die
    Breite der längsten auf - dann beginnen Abkürzungen und Striche bündig,
    und das Feld, so breit wie die längste Abkürzung, zeigt geschlossen nur
    sie. ``kurz`` und ``lang`` braucht es dafür.
    """
    breite = max(len(kurz) for kurz in STATUS_KURZ.values())

    def text(kurz: str, lang: str) -> str:
        return kurz + "\u00a0" * (breite - len(kurz)) + "\u00a0– " + lang

    return [{"wert": "", "kurz": "", "lang": "nicht unterrichtet",
             "text": text("", "nicht unterrichtet")}] + [
        {"wert": status, "kurz": STATUS_KURZ[status], "lang": status,
         "text": text(STATUS_KURZ[status], status)} for status in STATUSWERTE]


def faecherkontext(stand: Buchplanung | None, listen: Sequence[Liste] = (),
                   iserv_faecher: Iterable[str] = ()) -> dict[str, Any]:
    """Alles für die beiden Menüs; ohne Datei nur der Vorschlag.

    ``zeilen`` sind die Fächer auf ``Fächer`` und jedes Fach der Datei oder
    aus ``iserv_faecher``, das dort noch fehlt - leer, zum Ausfüllen -,
    geordnet wie :func:`ordne_zeilen`.
    Gesperrt ist ein Fach mit Büchern: mit einer Zeile auf ``Fächer &
    Jahrgang`` oder einer Rücklage, abgelehnt oder nicht, oder eines aus
    ``iserv_faecher`` (den Fächern der IServ-Bücherlisten dieses Schuljahrs).
    """
    kontext: dict[str, Any] = {
        "jahrgaenge": list(stand.jahrgangsspalten if stand else STANDARD_JAHRGAENGE),
        "statuswerte": list(STATUSWERTE),
        "statusauswahl": statusauswahl(),
        "zeilen": [], "regeln": [], "hinweise": [], "fehler": [],
        "vorschlag": vorschlag_aus_iserv(listen),
    }
    if stand is None:
        return kontext
    leer = {z.fach.casefold() for z in stand.leere_faecher} - {
        f.casefold() for f in iserv_faecher}
    eingetragen = {a.fach.casefold() for a in stand.fachangaben}
    zeilen = [_zeile(a, a.fach.casefold() not in leer) for a in stand.fachangaben]
    fehlend = {fach.casefold(): fach for fach in (*stand.faecher, *iserv_faecher)
               if fach != OHNE_FACH and fach.casefold() not in eingetragen}
    zeilen += [_zeile(Fachangabe(fach), True) for fach in fehlend.values()]
    kontext.update({
        "zeilen": ordne_zeilen(zeilen),
        "regeln": [_regel(stand, r) for r in stand.wahlregeln],
        "hinweise": hinweise(stand.fachangaben, stand.wahlregeln,
                             jahrgaenge=stand.jahrgangsspalten),
        "fehler": list(dict.fromkeys(text for _, text in fehler(
            stand.fachangaben, stand.wahlregeln, buecher_der_regeln(stand),
            stand.jahrgangsspalten))),
    })
    return kontext


def _regel(stand: Buchplanung, regel: Wahlregel) -> dict[str, Any]:
    """Eine Regel fürs Menü; ``buecher`` nennt zu jeder ISBN darin den Titel."""
    buecher = []
    for teil in re.split(r"[,;+&]", regel.optionen):
        isbn = isbn_schluessel(teil)
        if isbn:
            buch = next((b for b in stand.buecher if isbn_schluessel(b.isbn) == isbn), None)
            buecher.append({"isbn": teil.strip(),
                            "titel": buch.titel if buch else "kein Buch dieser Datei"})
    return {
        "name": regel.name, "jahrgaenge": regel.jahrgaenge, "optionen": regel.optionen,
        "mindestens": regel.mindestens, "hoechstens": regel.hoechstens,
        "bemerkung": regel.bemerkung, "buecher": buecher,
    }


def fachkontext(stand: Buchplanung | None, fach: str,
                listen: Sequence[Liste] = ()) -> dict[str, Any]:
    """Für „Fach bearbeiten“: die Zeile des Fachs, seine Regeln, seine Fehler und Hinweise.

    Seine Regeln sind die, die sein Kürzel oder eines seiner Bücher nennen
    (``regeln_des_fachs``); Fehler zeigt das Menü nur an ihnen und am Fach -
    nur die halten das Speichern auf. ``vorschlag`` ist der Status je Jahrgang
    aus IServ (oder ``None``).
    """
    kontext = faecherkontext(stand, listen)
    zeile = next((z for z in kontext["zeilen"] if z["fach"].casefold() == fach.casefold()),
                 _zeile(Fachangabe(fach), True))
    kontext.update({
        "zeile": zeile,
        "vorschlag": next((s for name, s in kontext["vorschlag"].items()
                           if name.casefold() == fach.casefold()), None),
    })
    if stand is None:
        return kontext
    eigene = regeln_des_fachs(stand, fach)
    namen = {r.name.casefold() for r in eigene}
    kontext.update({
        "regeln": [_regel(stand, r) for r in eigene],
        "hinweise": hinweise(stand.fachangaben, stand.wahlregeln, fach,
                             stand.jahrgangsspalten),
        "fehler": list(dict.fromkeys(
            text for (art, name), text
            in fehler(stand.fachangaben, stand.wahlregeln, buecher_der_regeln(stand),
                      stand.jahrgangsspalten)
            if (name.casefold() == fach.casefold() if art == "fach"
                else name.casefold() in namen))),
    })
    return kontext


def unvollstaendige_faecher(stand: Buchplanung | None, faecher: Iterable[str]) -> list[str]:
    """Die Fächer aus ``faecher`` ohne Fachkürzel oder Kürzel der Fachkonferenzleitung.

    Mit einem solchen Fach geschieht nichts, bis beides eingetragen ist: seine
    Seite zeigt nur „Fach bearbeiten“, und gedruckt wird es nicht. Ohne
    Planungsdatei gibt es nichts einzutragen, und „(ohne Fach)“ ist kein Fach.
    """
    if stand is None:
        return []
    return ohne_pflichtangaben(stand.fachangaben, [f for f in faecher if f != OHNE_FACH])


def zuordnungen_aus(stand: Buchplanung | None) -> Zuordnungen:
    """Fachkonferenzleitung und Aufgabenfeld aus dem Blatt ``Fächer``, für die Fach-PDFs.

    Die Datei kennt von der Leitung nur das Kürzel; der Druck schlägt zum
    Namen das Kürzel nach (``kollegium``), hier steht es für beides. Ein
    Aufgabenfeld „A“ heißt „Aufgabenfeld A“ (:func:`aufgabenfelder`).
    """
    if stand is None:
        return Zuordnungen()
    fkl = {a.fach: a.fkl_kuerzel for a in stand.fachangaben if a.fkl_kuerzel}
    return Zuordnungen(fkl=fkl, kollegium={k: k for k in fkl.values()},
                       aufgabenfeld=aufgabenfelder(stand))


def aufgabenfelder(stand: Buchplanung | None) -> dict[str, str]:
    """Fach → Aufgabenfeld aus dem Blatt ``Fächer``, ausgeschrieben („Aufgabenfeld A“).

    So heißen die Aufgabenfelder auch in der Mehrjahresbände-Übersicht, und
    so sortieren „A“ und „Aufgabenfeld A“ nicht getrennt.
    """
    if stand is None:
        return {}
    return {
        angabe.fach: (angabe.aufgabenfeld
                      if angabe.aufgabenfeld.casefold().startswith("aufgabenfeld")
                      else f"Aufgabenfeld {angabe.aufgabenfeld}")
        for angabe in stand.fachangaben if angabe.aufgabenfeld
    }
