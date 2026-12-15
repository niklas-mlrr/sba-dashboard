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
from collections.abc import Iterable, Sequence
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
from buecherlisten.planung.faecher import STATUS_KURZ, fehler, hinweise, isbn_schluessel

from .buecherlisten import Liste

_RANG = {PFLICHT: 3, WAHLPFLICHT: 2, FREIWILLIG: 1}
# So heißen in IServ das Grundpaket und seine eine Option.
_OHNE_TITEL = {"", "default"}


def vorschlag_aus_iserv(listen: Iterable[Liste]) -> dict[str, dict[int, str]]:
    """Fach → {Jahrgang: Status}, aus den Jahrgangslisten.

    Jeder Jahrgang, den IServ führt; das Menü belegt davon die Spalten vor,
    die es hat.
    """
    je_fach: dict[str, dict[int, str]] = {}

    def setze(fach: str, jahrgang: int, status: str) -> None:
        name = " ".join(fach.split())
        if not name or name == OHNE_FACH:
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
                for fach in buch.faecher:
                    setze(fach, jahrgang, FREIWILLIG)
            continue
        for bereich in liste.bereiche:
            status = PFLICHT if bereich.grundpaket else WAHLPFLICHT
            for option in bereich.optionen:
                faecher = {fach for buch in option.buecher for fach in buch.faecher}
                if not faecher and not bereich.grundpaket \
                        and option.titel.strip().casefold() not in _OHNE_TITEL:
                    faecher = {option.titel}
                for fach in faecher:
                    setze(fach, jahrgang, status)
    return {
        fach: dict(sorted(je_jahrgang.items()))
        for fach, je_jahrgang in sorted(je_fach.items(), key=lambda paar: paar[0].casefold())
    }


def _zeile(angabe: Fachangabe, mit_buch: bool) -> dict[str, Any]:
    return {
        "fach": angabe.fach, "kuerzel": angabe.kuerzel, "aufgabenfeld": angabe.aufgabenfeld,
        "fkl_name": angabe.fkl_name, "fkl_kuerzel": angabe.fkl_kuerzel,
        "status": dict(angabe.status), "bemerkung": angabe.bemerkung,
        # Ein Fach mit Buchreihe lässt sich nicht entfernen, nur leeren.
        "mit_buch": mit_buch,
    }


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


def faecherkontext(stand: Buchplanung | None, listen: Sequence[Liste] = ()) -> dict[str, Any]:
    """Alles für die beiden Menüs; ohne Datei nur der Vorschlag.

    ``zeilen`` sind die Fächer auf ``Fächer`` in ihrer Reihenfolge, dahinter
    jedes Fach der Datei, das dort noch fehlt - leer, zum Ausfüllen.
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
    leer = {z.fach.casefold() for z in stand.leere_faecher}
    eingetragen = {a.fach.casefold() for a in stand.fachangaben}
    zeilen = [_zeile(a, a.fach.casefold() not in leer) for a in stand.fachangaben]
    zeilen += [_zeile(Fachangabe(fach), True) for fach in stand.faecher
               if fach != OHNE_FACH and fach.casefold() not in eingetragen]
    kontext.update({
        "zeilen": zeilen,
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


def zuordnungen_aus(stand: Buchplanung | None) -> Zuordnungen:
    """Fachkonferenzleitung und Aufgabenfeld aus dem Blatt ``Fächer``, für die Fach-PDFs.

    Ohne Namen der Leitung steht ihr Kürzel an seiner Stelle. Ein
    Aufgabenfeld „A“ heißt „Aufgabenfeld A“ (:func:`aufgabenfelder`).
    """
    if stand is None:
        return Zuordnungen()
    fkl: dict[str, str] = {}
    kollegium: dict[str, str] = {}
    for angabe in stand.fachangaben:
        leitung = angabe.fkl_name or angabe.fkl_kuerzel
        if leitung:
            fkl[angabe.fach] = leitung
            if angabe.fkl_kuerzel:
                kollegium[leitung] = angabe.fkl_kuerzel
    return Zuordnungen(fkl=fkl, kollegium=kollegium, aufgabenfeld=aufgabenfelder(stand))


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
