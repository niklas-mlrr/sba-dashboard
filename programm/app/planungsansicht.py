"""Der gespeicherte Planungsstand, fertig für die Bücherlisten-Vorlagen - ohne HTTP.

Die Bücherlisten-Seiten (``app/api/buecherliste.py``) zeigen die
Buchplanungs-Datei und das Planungsmenü je Buch. Was die Vorlagen dafür
brauchen, entsteht hier aus einer :class:`Buchplanung`: je Buch und Fach die
Zeilen des Menüs, die Rücklagen, die Vorschläge für „Buchreihe hinzufügen“ und
der Status je Fach.

Die Status werden nicht aus der Datei gelesen, sondern hier gerechnet - mit
denselben Funktionen, mit denen auch die API sie rechnet
(``buecherlisten/planung/modelle.py``).

Der Kontext ist ein ``dict``, weil die Vorlagen ihn so lesen und
``_buchplanung.html`` Teile davon als JSON ausgibt.
"""
from __future__ import annotations

from typing import Any

from buecherlisten.core.daten import format_isbn, ist_platzhalter_isbn
from buecherlisten.planung import (
    ANTRAG_GENEHMIGT,
    ART_AUSMUSTERUNG,
    ART_EINFUEHRUNG,
    OHNE_VERLAG,
    PLANUNG_AUSGEMUSTERT,
    Buchplanung,
    Planungszeile,
    UngueltigesSchuljahr,
    ausmusterung_vergangen,
    fach_bestaetigung,
    fach_status,
    ist_eingefuehrt,
    planungs_status,
    planungs_zusatz,
    schuljahr_zahl,
    vom_system_entschieden,
    von_verfuegbarkeit,
    zu_entscheidende_antraege,
)
from buecherlisten.planung.modelle import zeitfolge

# Die bisherigen Importnamen bleiben verfügbar; der Vertrag gehört nicht zur Anzeige.
from .planungsstand import eintrag_stand as eintrag_stand
from .planungsstand import fach_stand as fach_stand
from .planungsstand import verlag_stand


def leerer_kontext(schuljahr: str, *, fehler: str | None = None) -> dict[str, Any]:
    """Der Kontext ohne Datei: die Seiten zeigen dann IServ und ggf. ``fehler``."""
    return {
        "schuljahr": schuljahr, "mtime": None, "fehler": fehler, "warnungen": [],
        "fach_je_name": {}, "planung_je_isbn_und_fach": {},
        "ruecklage_je_isbn": {}, "bemerkung_je_isbn": {},
        "vorjahr": "", "planungsjahr": "", "leihbar_isbns": set(),
        "verlage": [], "buecher": [], "isbns": set(),
        "eintrag": lambda isbn, fach: None, "fachstand": lambda fach: None,
        "verlagsstand": lambda isbn: None, "verfuegbarkeit_je_isbn": {},
    }


def verkehrte_zeitraeume(planung: Buchplanung) -> str | None:
    """Die Meldung für Zeilen, die vor ihrer Einführung ausgemustert sind - aus
    Excel; im Menü lässt sich das nicht eintragen. Die Seite zeigt sie beim
    Laden im Fehlermenü, die Liste bleibt trotzdem nutzbar."""
    titel = {buch.isbn: buch.titel for buch in planung.buecher}
    stellen = [
        f"„{titel.get(z.isbn, z.isbn)}“ in {z.fach}, Jahrgang {z.jahrgang} "
        f"(ab {z.eingefuehrt_ab}, nach {z.ausgemustert_nach})"
        for z in planung.planung if z.verkehrt]
    if not stellen:
        return None
    return ("In der Datei ist die Ausmusterung vor der Einführung eingetragen: "
            + "; ".join(stellen) + ". Bitte im Buchmenü oder in Excel korrigieren.")


def planungskontext(planung: Buchplanung, *, schuljahr: str, mtime: float) -> dict[str, Any]:
    """Alles, was die Bücherlisten-Vorlagen über den gespeicherten Stand wissen.

    ``schuljahr`` ist die IServ-**Kennung** ("2026/2027"), nicht der
    Anzeigename: sie ist der Schlüssel der Datei und geht von der Seite
    unverändert in jede Eintragung zurück. ``mtime`` geht ebenso zurück - an ihr
    erkennt der Server, ob jemand anderes die Datei inzwischen geändert hat.
    """
    bemerkungen = {b.isbn: b.bemerkung for b in planung.bemerkungen}
    return {
        "schuljahr": schuljahr,
        "mtime": mtime,
        "fehler": verkehrte_zeitraeume(planung),
        "warnungen": list(planung.warnungen),
        "fach_je_name": _faecher(planung),
        "planung_je_isbn_und_fach": _zeilen_je_isbn_und_fach(planung),
        "ruecklage_je_isbn": _ruecklagen(planung),
        # Die Spalte „Bemerkung“ auf „Buchreihen“ - eine je Buch.
        "bemerkung_je_isbn": bemerkungen,
        "vorjahr": planung.vorjahr,
        # Das Schuljahr der Datei: das Menü führt damit eine neue Zeile ein,
        # wenn „leihbar“ an einer alten umgeschaltet wird.
        "planungsjahr": planung.schuljahr,
        # Bücher, für die es eine Rücklage geben kann (eine Zeile ist leihbar).
        "leihbar_isbns": {buch.isbn for buch in planung.buecher if planung.leihbar(buch.isbn)},
        "verlage": [v for v in planung.verlage if v != OHNE_VERLAG],
        "buecher": _vorschlaege(planung, bemerkungen),
        # Die Bücher der Datei: nur ihre Zeilen haben ein Planungsmenü.
        "isbns": {buch.isbn for buch in planung.buecher},
        # Was die Menüs beim Öffnen gesehen haben (``vorher`` beim Speichern).
        "eintrag": lambda isbn, fach: eintrag_stand(planung, isbn, fach),
        "verlagsstand": lambda isbn: verlag_stand(planung, isbn),
        # Erscheinen und Auslaufen beim Verlag, je Buch, samt dem, was daraus folgt.
        "verfuegbarkeit_je_isbn": _verfuegbarkeiten(planung),
        "fachstand": lambda fach: fach_stand(planung, fach),
    }


def _zeilen_je_isbn_und_fach(planung: Buchplanung) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Die Zeilen des Planungsmenüs, je Buch und Fach.

    Je Fach eigene Zeilen: die Fach-Ansicht zeigt nur, was ihr Fach angeht, und
    die Fachkonferenzleitung bestätigt nur ihre eigenen.
    """
    try:
        jetzt = schuljahr_zahl(planung.schuljahr)
    except UngueltigesSchuljahr:
        jetzt = 0
    zeilen: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for buch in planung.buecher:
        je_fach: dict[str, list[dict[str, Any]]] = {}
        for fach, jahrgang in planung.zeilen_des_buchs(buch):
            massgeblich = planung.massgebliche_zeile(buch.isbn, fach, jahrgang)
            for zeile in planung.zeilen_des_paars(buch.isbn, fach, jahrgang):
                status = planungs_status(zeile, planung.schuljahr)
                je_fach.setdefault(fach, []).append({
                    "jahrgang": jahrgang,
                    # ``aktuell`` heißt: das Buch ist dort schon eingeführt -
                    # ohne Einführung (so kommen die Paare aus einem Abgleich
                    # an) oder mit einer ins Vorjahr oder früher, auch „vor …“
                    # (``ist_eingefuehrt``, Vorgabe vom 2026-12-04). Zu
                    # entscheiden ist nur noch die Ausmusterung; im Menü steht
                    # die Jahreszahl, ohne sie „eingeführt“. Ein geplanter
                    # Jahrgang lässt sich ganz ändern und entfernen.
                    "aktuell": ist_eingefuehrt(zeile, planung.schuljahr),
                    # Ebenso vollzogen: eine Ausmusterung vor dem Vorjahr. Ihr
                    # Schuljahr und ihre Bemerkung stehen nur noch zum Lesen da.
                    "ausmusterung_vergangen": ausmusterung_vergangen(zeile, planung.schuljahr),
                    "leihbar": zeile.leihbar,
                    # Schaltet man „leihbar“ an einer Zeile um, die schon vor
                    # diesem Schuljahr galt, endet sie mit dem Vorjahr und eine
                    # neue beginnt (``static/buchplanung.js``). Eine
                    # ausgemusterte Zeile lässt sich nicht mehr umschalten.
                    "alt": zeile.beginn is None or zeile.beginn < jetzt,
                    "gesperrt": status == PLANUNG_AUSGEMUSTERT,
                    "eingefuehrt_ab": zeile.eingefuehrt_ab,
                    "ausgemustert_nach": zeile.ausgemustert_nach,
                    "kuerzel": zeile.kuerzel,
                    "datum": zeile.datum,
                    "bemerkung_einfuehrung": zeile.bemerkung_einfuehrung,
                    "bemerkung_ausmusterung": zeile.bemerkung_ausmusterung,
                    "status": status,
                    # Die beiden Hälften der Zeile im Menü: oben der Antrag auf
                    # Einführung, unten der auf Ausmusterung (``_haelften``).
                    "haelften": _haelften(zeile, planung.schuljahr),
                    # Der Zusatz „(ab …)“/„(bis …)“ in der Bücherliste kommt von
                    # der Zeile, die für dieses Schuljahr spricht.
                    "zusatz": planungs_zusatz(zeile, planung.schuljahr)
                    if zeile is massgeblich else "",
                    # Die Entscheidungen der Änderungsliste - im Menü nur zum Lesen.
                    # Vom Programm genehmigt (Signatur „System“) steht ein Antrag
                    # nur da, wenn er auf der Änderungsliste stünde: Einführung ab
                    # diesem Schuljahr, Ausmusterung nach dem Vorjahr oder später.
                    **{
                        f"antrag_{art}": {"status": antrag.status, "signatur": antrag.signatur,
                                          "datum": antrag.datum,
                                          "begruendung": zeile.begruendung(art)}
                        for aenderbar in (zu_entscheidende_antraege(zeile, planung.schuljahr),)
                        for art in (ART_EINFUEHRUNG, ART_AUSMUSTERUNG)
                        if zeile.schuljahr_des_antrags(art)
                        and (art in aenderbar or not vom_system_entschieden(zeile, art))
                        for antrag in (zeile.antrag(art),)
                    },
                })
        zeilen[buch.isbn] = je_fach
    return zeilen


def _haelften(zeile: Planungszeile, schuljahr: str) -> tuple[str, str]:
    """Wie die obere und die untere Hälfte einer Zeile im Buchmenü aussehen.

    Oben richtet sich nach dem Antrag auf Einführung, unten nach dem auf
    Ausmusterung - je ``genehmigt`` (in der Farbe des Status hinterlegt),
    ``offen`` (weiß) oder ``abgelehnt`` (hinterlegt und grau überdeckt). Hat
    die Zeile nur einen Antrag, gilt er für beide Hälften; ohne einen ist an
    ihr nichts offen, und sie gilt als genehmigt (Entscheidung 2026-10-10).
    """
    antraege = [zeile.antrag(art).status
                for art in zu_entscheidende_antraege(zeile, schuljahr)]
    if not antraege:
        return ANTRAG_GENEHMIGT, ANTRAG_GENEHMIGT
    return antraege[0], antraege[-1]


def _verfuegbarkeiten(planung: Buchplanung) -> dict[str, dict[str, Any]]:
    """Je Buch mit Verfügbarkeit: die Werte und die Zeilen, die sie entschieden hat.

    ``folgen`` nennt je Zeile, was die Regel gesetzt hat - abgelehnte
    Einführungen und genehmigte Ausmusterungen -, für das Buchmenü der
    Verlags-Ansicht.
    """
    heraus: dict[str, dict[str, Any]] = {}
    for v in planung.verfuegbarkeiten:
        folgen = []
        for zeile in sorted((z for z in planung.planung if z.isbn == v.isbn),
                            key=lambda z: (z.fach.casefold(), z.jahrgang, zeitfolge(z))):
            if von_verfuegbarkeit(zeile, ART_EINFUEHRUNG):
                folgen.append({"fach": zeile.fach, "jahrgang": zeile.jahrgang,
                               "text": f"Einführung ab {zeile.eingefuehrt_ab} abgelehnt"})
            if von_verfuegbarkeit(zeile, ART_AUSMUSTERUNG):
                folgen.append({"fach": zeile.fach, "jahrgang": zeile.jahrgang,
                               "text": f"ausgemustert nach {zeile.ausgemustert_nach}"})
        heraus[v.isbn] = {
            "ab": v.ab, "ab_signatur": v.ab_signatur, "ab_datum": v.ab_datum,
            "nach": v.nach, "nach_signatur": v.nach_signatur, "nach_datum": v.nach_datum,
            "folgen": folgen,
        }
    return heraus


def _ruecklagen(planung: Buchplanung) -> dict[str, dict[str, Any]]:
    """Die Rücklagen je Buch und Fach."""
    ruecklagen: dict[str, dict[str, Any]] = {}
    for wunsch in planung.ruecklagen:
        ruecklagen.setdefault(wunsch.isbn, {})[wunsch.fach] = {
            "anzahl": wunsch.anzahl, "status": wunsch.status,
            "kuerzel": wunsch.kuerzel, "datum": wunsch.datum,
            "bemerkung": wunsch.bemerkung,
        }
    return ruecklagen


def _vorschlaege(planung: Buchplanung, bemerkungen: dict[str, str]) -> list[dict[str, Any]]:
    """Die Vorschläge für „Buchreihe hinzufügen“: jedes Buch der Datei.

    Mit dem, was das Menü bei einem Treffer übernimmt.
    """
    return [
        {"isbn": buch.isbn, "isbn_anzeige": format_isbn(buch.isbn), "titel": buch.titel,
         "platzhalter": ist_platzhalter_isbn(buch.isbn),
         "verlag": "" if buch.verlag == OHNE_VERLAG else buch.verlag,
         "neupreis": buch.neupreis, "leihgebuehr": buch.leihgebuehr,
         "leihbar": planung.leihbar(buch.isbn),
         "bemerkung": bemerkungen.get(buch.isbn, ""),
         "faecher": sorted({fach for fach, _ in buch.kombinationen}
                           | {z.fach for z in planung.planung if z.isbn == buch.isbn},
                           key=str.casefold)}
        for buch in sorted(planung.buecher, key=lambda b: b.titel.casefold())
    ]


def _faecher(planung: Buchplanung) -> dict[str, dict[str, Any]]:
    """Status und Bestätigung der Fachkonferenzleitung je Fach.

    ``text`` steht im Label („2 Anträge ausstehend“), ``status`` wählt dessen Farbe.
    """
    faecher: dict[str, dict[str, Any]] = {}
    for fach in planung.faecher:
        status = fach_status(planung, fach)
        kuerzel, datum = fach_bestaetigung(planung, fach)
        faecher[fach] = {
            "status": status.status, "text": status.text, "ausstehend": status.ausstehend,
            "kuerzel": kuerzel, "datum": datum,
            # Nur bei „Warten auf Rücklauf“: Abgabedatum und Tag des Drucks.
            "abgabe": status.abgabe, "gesendet": status.gesendet,
        }
    return faecher
