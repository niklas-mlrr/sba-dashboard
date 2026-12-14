"""Erscheinen und Auslaufen einer Buchreihe beim Verlag - und was daraus folgt.

Auf ``Buchreihen`` steht je Buch, ab wann es den Titel gibt (``Einführung``)
und nach welchem Schuljahr nicht mehr (``Ausmusterung nach Schuljahr``), je
mit Signatur und Datum (:class:`~buecherlisten.planung.modelle.Verfuegbarkeit`).
Eingetragen wird das im Buchmenü der Verlags-Ansicht oder direkt in Excel.

Daraus folgt für jede Planungszeile des Buchs, über alle Fächer und Jahrgänge
(:func:`wende_verfuegbarkeit_an`):

* Eine geplante Einführung **vor** dem Erscheinen wird abgelehnt.
* Eine Zeile, die **über** das Auslaufen hinaus läuft, wird nach diesem
  Schuljahr ausgemustert, und die Ausmusterung ist genehmigt.
* Eine geplante Einführung **nach** dem Auslaufen wird abgelehnt.

Die Begründung ist jedes Mal ein fester Satz (:func:`begruendung_erscheint`,
:func:`begruendung_auslauf`); an ihm erkennt die Regel auch, was sie selbst
gesetzt hat, und nimmt es zurück, wenn der Wert der Buchreihe wegfällt oder
sich verschiebt. Was schon vollzogen ist (eine Einführung vor diesem, eine
Ausmusterung vor dem Vorjahr), bleibt, wie es ist; ebenso eine Entscheidung,
die jemand selbst getroffen hat.

Die Regel läuft beim Lesen und vor jedem Speichern
(``app/buchplanung.py``): ein Eintrag in Excel wirkt damit sofort, und was im
Fach-Menü später dazukommt, fällt ebenso unter sie.
"""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

from .abgleich import UngueltigeEingabe
from .modelle import (
    ANTRAG_ABGELEHNT,
    ANTRAG_GENEHMIGT,
    ANTRAG_OFFEN,
    SIGNATUR_SYSTEM,
    Antragsentscheidung,
    Buchplanung,
    Planungszeile,
    UngueltigesSchuljahr,
    Verfuegbarkeit,
    ausmusterung_vergangen,
    ist_eingefuehrt,
    kennung_von,
    schuljahr_aus_eingabe,
    schuljahr_zahl,
)

_ERSCHEINT = "Die Buchreihe erscheint laut Verlag erst zum Schuljahr {}."
_AUSLAUF = "Die Buchreihe läuft beim Verlag aus und ist nach dem Schuljahr {} nicht mehr erhältlich."


def _muster(vorlage: str) -> re.Pattern[str]:
    return re.compile("^" + re.escape(vorlage).replace(r"\{\}", r"(\S+)") + "$")


_ERSCHEINT_MUSTER = _muster(_ERSCHEINT)
_AUSLAUF_MUSTER = _muster(_AUSLAUF)


def begruendung_erscheint(ab: str) -> str:
    """Der Satz, mit dem eine Einführung vor dem Erscheinen abgelehnt wird."""
    return _ERSCHEINT.format(ab)


def begruendung_auslauf(nach: str) -> str:
    """Der Satz zu einer Ausmusterung oder Ablehnung wegen des Auslaufens."""
    return _AUSLAUF.format(nach)


def _jahr(angabe: str) -> int | None:
    if not angabe:
        return None
    try:
        return schuljahr_zahl(angabe)
    except UngueltigesSchuljahr:
        return None


def _ist_eigene(begruendung: str) -> bool:
    text = begruendung.strip()
    return bool(_ERSCHEINT_MUSTER.match(text) or _AUSLAUF_MUSTER.match(text))


def von_verfuegbarkeit(zeile: Planungszeile, art: str) -> bool:
    """Hat die Regel diesen Antrag der Zeile entschieden? (``art``: Einführung/Ausmusterung)"""
    return _ist_eigene(zeile.begruendung(art)) and zeile.antrag(art).status != ANTRAG_OFFEN


def _auslaufjahr(begruendung: str) -> int | None:
    treffer = _AUSLAUF_MUSTER.match(begruendung.strip())
    return _jahr(treffer.group(1)) if treffer else None


def _entscheidung(ergebnis: str, signatur: str, datum: date | None) -> Antragsentscheidung:
    return Antragsentscheidung(ergebnis=ergebnis, signatur=signatur or SIGNATUR_SYSTEM,
                               datum=datum)


# ── Die Regel ────────────────────────────────────────────────────────────────


def _nimm_zurueck(zeile: Planungszeile, schuljahr: str) -> Planungszeile:
    """Was die Regel gesetzt hat, wieder offen - sie setzt es danach neu, wo es noch gilt.

    Erkannt wird es an der Begründung. Eine Ausmusterung wird nur
    zurückgenommen, solange sie noch nicht vollzogen ist; die Zeile läuft
    danach weiter (was vorher dort stand, kennt die Datei nicht mehr).
    """
    if (zeile.antrag_einfuehrung.status == ANTRAG_ABGELEHNT
            and _ist_eigene(zeile.begruendung_einfuehrung)
            and not ist_eingefuehrt(zeile, schuljahr)):
        zeile = replace(zeile, antrag_einfuehrung=Antragsentscheidung(),
                        begruendung_einfuehrung="")
    auslauf = _auslaufjahr(zeile.begruendung_ausmusterung)
    if (auslauf is not None and zeile.ende == auslauf
            and zeile.antrag_ausmusterung.status == ANTRAG_GENEHMIGT
            and not ausmusterung_vergangen(zeile, schuljahr)):
        zeile = replace(zeile, ausgemustert_nach="", antrag_ausmusterung=Antragsentscheidung(),
                        begruendung_ausmusterung="")
    return zeile


def _abzulehnen(zeile: Planungszeile, v: Verfuegbarkeit, schuljahr: str
                ) -> tuple[str, str, date | None] | None:
    """Warum die Einführung dieser Zeile nicht stattfinden kann - oder ``None``."""
    if not zeile.eingefuehrt_ab or ist_eingefuehrt(zeile, schuljahr) or zeile.beginn is None:
        return None
    ab, nach = _jahr(v.ab), _jahr(v.nach)
    if ab is not None and zeile.beginn < ab:
        return begruendung_erscheint(v.ab), v.ab_signatur, v.ab_datum
    if nach is not None and zeile.beginn > nach:
        return begruendung_auslauf(v.nach), v.nach_signatur, v.nach_datum
    return None


def _wende_an(zeile: Planungszeile, v: Verfuegbarkeit | None, schuljahr: str) -> Planungszeile:
    vorher = zeile
    zeile = _nimm_zurueck(zeile, schuljahr)
    if v is None:
        return vorher if zeile == vorher else zeile
    ablehnung = _abzulehnen(zeile, v, schuljahr)
    if ablehnung is not None:
        grund, signatur, datum = ablehnung
        # Eine Ablehnung, die jemand selbst entschieden hat, bleibt.
        if zeile.antrag_einfuehrung.status != ANTRAG_ABGELEHNT:
            zeile = replace(zeile, begruendung_einfuehrung=grund,
                            antrag_einfuehrung=_entscheidung(ANTRAG_ABGELEHNT, signatur, datum))
    nach = _jahr(v.nach)
    jetzt = _jahr(schuljahr)
    if (nach is not None and jetzt is not None and nach >= jetzt - 1
            and zeile.antrag_einfuehrung.status != ANTRAG_ABGELEHNT
            and not ausmusterung_vergangen(zeile, schuljahr)
            and (zeile.ende is None or zeile.ende > nach)):
        zeile = replace(
            zeile, ausgemustert_nach=kennung_von(nach),
            antrag_ausmusterung=_entscheidung(ANTRAG_GENEHMIGT, v.nach_signatur, v.nach_datum),
            begruendung_ausmusterung=begruendung_auslauf(kennung_von(nach)))
    # Dieselbe Zeile, wenn sich nichts geändert hat: Zurücknehmen und neu
    # Setzen ergeben bei unverändertem Wert wieder das Alte.
    return vorher if zeile == vorher else zeile


def wende_verfuegbarkeit_an(stand: Buchplanung) -> Buchplanung:
    """Bringt jede Planungszeile auf den Stand der Verfügbarkeit ihrer Buchreihe.

    Idempotent: zweimal angewendet ändert sich nichts mehr. Ohne jede
    Verfügbarkeit nimmt sie nur zurück, was sie früher gesetzt hat.
    """
    je_isbn = {v.isbn: v for v in stand.verfuegbarkeiten}
    planung = tuple(_wende_an(z, je_isbn.get(z.isbn), stand.schuljahr) for z in stand.planung)
    if all(neu is alt for neu, alt in zip(planung, stand.planung, strict=True)):
        return stand
    return replace(stand, planung=planung)


# ── Eintragen ────────────────────────────────────────────────────────────────


def _gleich(eins: str, anderes: str) -> bool:
    jahr = _jahr(eins)
    return jahr == _jahr(anderes) if jahr is not None else eins.strip() == anderes.strip()


def _gepruefter_wert(feld: str, wert: str) -> str:
    if not wert.strip():
        return ""
    try:
        return schuljahr_aus_eingabe(wert)
    except UngueltigesSchuljahr as exc:
        raise UngueltigeEingabe(f"Feld „{feld}“: {exc}") from exc


def aendert_verfuegbarkeit(stand: Buchplanung, isbn: str, ab: str, nach: str) -> bool:
    """Ändert die Eingabe die Verfügbarkeit des Buchs? Dann braucht sie eine Signatur."""
    v = stand.verfuegbarkeit(isbn) or Verfuegbarkeit(isbn=isbn)
    return not (_gleich(ab, v.ab) and _gleich(nach, v.nach))


def setze_verfuegbarkeit(
    stand: Buchplanung, *, isbn: str, ab: str, nach: str, signatur: str, heute: date,
) -> Buchplanung:
    """Trägt Erscheinen und Auslaufen eines Buchs ein - mit Signatur und Datum.

    Ein unveränderter Wert behält Signatur und Datum. Ein neuer braucht eine
    Signatur und gilt ab ``heute``. Das Auslaufen lässt sich frühestens nach
    dem Vorjahr eintragen (wie jede Ausmusterung), und nicht vor dem
    Erscheinen. Beide leer: die Buchreihe hat keine Verfügbarkeit mehr.
    """
    bisher = stand.verfuegbarkeit(isbn) or Verfuegbarkeit(isbn=isbn)
    neu = bisher
    if not _gleich(ab, bisher.ab):
        wert = _gepruefter_wert("Einführung", ab)
        neu = replace(neu, ab=wert, ab_signatur=signatur.strip() if wert else "",
                      ab_datum=heute if wert else None)
    if not _gleich(nach, bisher.nach):
        wert = _gepruefter_wert("Ausmusterung nach Schuljahr", nach)
        jetzt = _jahr(stand.schuljahr)
        if wert and jetzt is not None and schuljahr_zahl(wert) < jetzt - 1:
            raise UngueltigeEingabe(
                f"Ausgemustert werden kann frühestens nach dem Schuljahr "
                f"{kennung_von(jetzt - 1)}, nicht nach {wert}.")
        neu = replace(neu, nach=wert, nach_signatur=signatur.strip() if wert else "",
                      nach_datum=heute if wert else None)
    if neu == bisher:
        return stand
    if not signatur.strip():
        raise UngueltigeEingabe(
            "Ohne Anmeldung lässt sich das nicht eintragen: es fehlt die Signatur.")
    ab_jahr, nach_jahr = _jahr(neu.ab), _jahr(neu.nach)
    if ab_jahr is not None and nach_jahr is not None and nach_jahr < ab_jahr:
        raise UngueltigeEingabe(
            f"Die Buchreihe kann nicht nach {neu.nach} auslaufen, wenn sie erst "
            f"zum Schuljahr {neu.ab} erscheint.")
    andere = tuple(v for v in stand.verfuegbarkeiten if v.isbn != isbn)
    return replace(stand, verfuegbarkeiten=andere + (() if neu.leer else (neu,)))
