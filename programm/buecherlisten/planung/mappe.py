"""Die Buchplanung als Exceldatei lesen und schreiben.

Die Datei ist der **Rückfall**: fällt das Dashboard aus - etwa nach einem
IServ-Update -, liegt der Stand weiter auf dem Gruppenlaufwerk und ist ohne
dieses Programm lesbar. Sie hat sechs Blätter, und jedes trägt genau einen
Schlüssel:

======================  ==========================  =========================
Blatt                   Schlüssel                   eintragbar
======================  ==========================  =========================
``Buchreihen``          ISBN                        Bemerkung
``Fächer & Jahrgang``   (ISBN, Fach, Jahrgang,      leihbar, Einführung,
                        Einführung)                 Ausmusterung, je
                                                    Schuljahr eine Bemerkung,
                                                    je Antrag Entscheidung,
                                                    Signatur, Datum,
                                                    Begründung
``Rücklage``            (ISBN, Fach)                Anzahl, Kürzel, Datum,
                                                    Status, Signatur,
                                                    Bemerkung
``Fächer``              Fach                        alles: Kürzel,
                                                    Aufgabenfeld,
                                                    Kürzel der Fach-
                                                    konferenzleitung,
                                                    je Jahrgang der Status,
                                                    Bemerkung,
                                                    Fachlistenbestätigung
                                                    Kürzel und Datum
``Wahlregeln``          Regel                       alles: Jahrgänge,
                                                    Optionen, mindestens,
                                                    höchstens, Bemerkung
``Info``                -                           nichts
======================  ==========================  =========================

``Fächer`` und ``Wahlregeln`` (seit 2026-12-15, ``faecher.py``) werden von
Hand ausgefüllt und fehlen in älteren Dateien; dann sind sie leer und kommen
beim nächsten Speichern dazu. Die Spalte ``Fachkonferenzleitung`` (der Name)
wird nicht mehr gelesen und fällt beim nächsten Schreiben weg: es genügt das
Kürzel.

Bis 2026-09-20 standen die Bücher dreimal in der Mappe, einmal je Achse
(Verlag, Fach, Jahrgang), dazu ein eigenes Blatt für die Fachbestätigung. Die
Titel stehen jetzt **einmal**, auf ``Buchreihen``; die beiden anderen Blätter
tragen nur noch ihren Schlüssel und das, was dazu eingetragen wird. Die
Bestätigung der Fachkonferenzleitung steht seit 2026-12-15 einmal je Fach auf
``Fächer`` (``Fachlistenbestätigung Kürzel``/``… Datum``) und gilt beim Lesen
für jede Zeile des Fachs. Bis dahin stand sie in jeder Zeile auf ``Fächer &
Jahrgang`` (bis 2026-11-04 unter ``Kürzel``/``Datum``); eine solche Datei wird
so gelesen (``_ALTE_KOEPFE``), und beim nächsten Speichern zieht die
Bestätigung um. Bis 2026-12-04 hatte jede Zeile eine
Spalte ``Bemerkung`` am Ende; seither steht hinter Einführung und Ausmusterung
je eine eigene (``Einführung Bemerkung``, ``Ausmusterung Bemerkung``). Eine
ältere Datei wird gelesen, als stünde ihre Bemerkung bei der Einführung - hat
die Zeile nur eine Ausmusterung, bei der (``_alte_bemerkung``).

Jedes Blatt außer ``Info`` ist eine Excel-Tabelle mit Filter in jeder Spalte
(seit 2026-12-18, :func:`_als_tabelle`), genau so groß wie das, was dasteht.
``Fächer`` steht nach Fach sortiert.

Ein Fach ohne Buchreihe steht nur auf ``Fächer``. Bis
2026-12-15 stand es auf ``Fächer & Jahrgang`` als Zeile mit Fach, aber ohne
ISBN und ohne Jahrgang; eine solche Zeile wird weiter gelesen
(``Fachzeile``).

Unverändert gilt die Regel, die die Mappe widerspruchsfrei hält:

    Aus jedem Blatt wird nur seine eigene Eintragungs-Spalte zurückgelesen;
    alles andere wird bei jedem Schreiben neu gesetzt.

Die Ausnahme ist ``Buchreihen``: seit 2026-09-25 ist die Datei das Soll, und
Titel, Verlag und Preise werden gelesen, wie sie dort stehen - der
Abgleich überschreibt sie nicht. Was IServ davon abweichend nennt, zeigt das
Dashboard im Vergleich, nicht die Datei. Bis dahin trug eine im Menü
korrigierte Zelle den IServ-Wert als Kommentar („in IServ: 22,50 €“); ein
solcher Kommentar wird nicht mehr gelesen und fällt beim Schreiben weg.
Dieselbe Regel des vollständigen Neuschreibens liegt schon
``mehrjahresbaende/core/mappe.py`` zugrunde, das sein Blatt ebenfalls immer
vollständig neu schreibt, statt einzelne Zellen zu flicken.

Gelesen wird über die **Spaltenüberschriften** in Zeile 1, nicht über feste
Buchstaben: wer in Excel eine Spalte einfügt, soll danach nicht stillschweigend
die falsche Spalte beschrieben bekommen.

Kein Schloss, kein ``mtime``-Vergleich, kein Backup: das steht im Dashboard
(``app/buchplanung.py``), wie schon bei den beiden anderen Mappen.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from bestand.core import atomic_save_workbook

from .faecher import STANDARD_JAHRGAENGE, STATUSWERTE
from .modelle import (
    LEGENDE,
    OHNE_FACH,
    OHNE_VERLAG,
    Antragsentscheidung,
    Buch,
    Buchbemerkung,
    Buchplanung,
    Fachangabe,
    Fachzeile,
    Planungszeile,
    Ruecklage,
    Verfuegbarkeit,
    Wahlregel,
    bestaetigung_der_liste,
    zeitfolge,
)

BLATT_BUECHER = "Buchreihen"
BLATT_FACH_JAHRGANG = "Fächer & Jahrgang"
BLATT_RUECKLAGE = "Rücklage"
BLATT_FAECHER = "Fächer"
BLATT_WAHLREGELN = "Wahlregeln"
BLATT_INFO = "Info"

BLAETTER: tuple[str, ...] = (
    BLATT_BUECHER, BLATT_FACH_JAHRGANG, BLATT_RUECKLAGE, BLATT_FAECHER, BLATT_WAHLREGELN,
    BLATT_INFO,
)
# Ohne diese ist die Datei keine Buchplanung; die übrigen sind jünger.
_PFLICHTBLAETTER: tuple[str, ...] = (
    BLATT_BUECHER, BLATT_FACH_JAHRGANG, BLATT_RUECKLAGE, BLATT_INFO,
)

# Die Blätter des Aufbaus bis 2026-09-20. Sie werden beim Schreiben entfernt:
# eine Mappe, in der dieselben Bücher zusätzlich in einer alten Fassung stehen,
# ist schlimmer als eine ohne sie - man sähe ihr nicht an, welche gilt.
# "Korrekturen" gab es nur am 2026-09-24 für wenige Stunden; die Korrekturen
# stehen seither auf "Buchreihen" selbst.
_ALTE_BLAETTER: tuple[str, ...] = (
    "Preise je Verlag", "Bücher je Fach", "Bücher je Jahrgang", "Fachbestätigung",
    "Korrekturen",
)


class MappeUnlesbar(ValueError):
    """Die Datei hat nicht den Aufbau einer Buchplanungs-Mappe."""


# ── Die Spalten je Blatt ─────────────────────────────────────────────────────
#
# (Überschrift, Breite, eintragbar). "Eintragbar" färbt die Spalte hell ein und
# ist zugleich die Liste dessen, was beim Lesen zurückkommt.

SPALTE_EINFUEHRUNG = "Einführung"
SPALTE_AUSMUSTERUNG = "Ausmusterung nach Schuljahr"
SPALTE_AUSMUSTERUNG_KURZ = "Ausmusterung"
# Je Schuljahr eine Bemerkung, direkt hinter ihm (seit 2026-12-04). Bis dahin
# gab es eine gemeinsame Spalte „Bemerkung“ am Ende der Zeile.
SPALTE_BEMERKUNG_EINFUEHRUNG = "Einführung Bemerkung"
SPALTE_BEMERKUNG_AUSMUSTERUNG = "Ausmusterung Bemerkung"
_ALTE_BEMERKUNG = "Bemerkung"
SPALTE_ANTRAG_EINFUEHRUNG = "Antrag Einführung"
SPALTE_ANTRAG_AUSMUSTERUNG = "Antrag Ausmusterung"
# Je Antrag eine Begründung (seit 2026-11-06). Bis dahin gab es eine
# gemeinsame Spalte „Begründung“; sie wird nicht mehr gelesen und fällt beim
# nächsten Schreiben weg (sie war zu dem Zeitpunkt überall leer).
SPALTE_BEGRUENDUNG_EINFUEHRUNG = "Begründung Einführung"
SPALTE_BEGRUENDUNG_AUSMUSTERUNG = "Begründung Ausmusterung"
SPALTE_LEIHBAR = "leihbar"
# Der IServ-Name dessen, der entschieden hat - nicht von Hand eingetippt.
SIGNATUR = "Signatur"
# Was in „Liste bestätigen“ eingegeben wird (bis 2026-11-04 „Kürzel“/„Datum“).
SPALTE_BESTAETIGUNG_KUERZEL = "Fachlistenbestätigung Kürzel"
SPALTE_BESTAETIGUNG_DATUM = "Fachlistenbestätigung Datum"
SPALTE_FKL_KUERZEL = "Fachkonferenzleitung Kürzel"
SPALTE_MINDESTENS = "mindestens"
SPALTE_HOECHSTENS = "höchstens"


def jahrgangsspalte(jahrgang: int) -> str:
    return f"Jg. {jahrgang}"


def _jahrgang_der_spalte(name: str) -> int | None:
    """„Jg. 7“ (auch „Jg 7“, „Jahrgang 7“) → 7; jede andere Überschrift → ``None``."""
    treffer = re.fullmatch(r"(?i)\s*(?:jg\.?|jahrgang)\s*(\d{1,2})\s*", name)
    return int(treffer.group(1)) if treffer else None

_SPALTEN: dict[str, tuple[tuple[str, float, bool], ...]] = {
    BLATT_BUECHER: (
        ("Titel", 44, False),
        ("Fach", 24, False),
        ("Jahrgang", 12, False),
        ("Verlag", 24, False),
        ("ISBN", 18, False),
        ("Neupreis", 12, False),
        ("Leihpreis", 12, False),
        ("Bemerkung", 30, True),
        # Erscheinen und Auslaufen beim Verlag (``verfuegbarkeit.py``), je mit
        # Signatur (IServ-Name) und Datum dessen, der es eingetragen hat.
        (SPALTE_EINFUEHRUNG, 13, True),
        (f"{SPALTE_EINFUEHRUNG} {SIGNATUR}", 12, True),
        (f"{SPALTE_EINFUEHRUNG} Datum", 12, True),
        (SPALTE_AUSMUSTERUNG, 24, True),
        (f"{SPALTE_AUSMUSTERUNG_KURZ} {SIGNATUR}", 12, True),
        (f"{SPALTE_AUSMUSTERUNG_KURZ} Datum", 12, True),
    ),
    BLATT_FACH_JAHRGANG: (
        ("ISBN", 18, False),
        ("Fach", 22, False),
        ("Jahrgang", 10, False),
        # Je Zeile, nicht je Buchreihe (seit 2026-10-10): in IServ steht
        # „leihbar“ am Eintrag der Jahrgangsliste.
        (SPALTE_LEIHBAR, 9, True),
        (SPALTE_EINFUEHRUNG, 13, True),
        (SPALTE_BEMERKUNG_EINFUEHRUNG, 30, True),
        # Je Antrag vier Spalten, hinter dem Schuljahr, über das entschieden
        # wird, und seiner Bemerkung: Entscheidung, Signatur (IServ-Name),
        # Datum, Begründung.
        (SPALTE_ANTRAG_EINFUEHRUNG, 17, True),
        (f"{SPALTE_ANTRAG_EINFUEHRUNG} {SIGNATUR}", 12, True),
        (f"{SPALTE_ANTRAG_EINFUEHRUNG} Datum", 12, True),
        (SPALTE_BEGRUENDUNG_EINFUEHRUNG, 30, True),
        (SPALTE_AUSMUSTERUNG, 24, True),
        (SPALTE_BEMERKUNG_AUSMUSTERUNG, 30, True),
        (SPALTE_ANTRAG_AUSMUSTERUNG, 19, True),
        (f"{SPALTE_ANTRAG_AUSMUSTERUNG} {SIGNATUR}", 12, True),
        (f"{SPALTE_ANTRAG_AUSMUSTERUNG} Datum", 12, True),
        (SPALTE_BEGRUENDUNG_AUSMUSTERUNG, 30, True),
    ),
    BLATT_RUECKLAGE: (
        ("ISBN", 18, False),
        ("Fach", 22, False),
        ("Anzahl", 10, True),
        ("Kürzel", 10, True),
        ("Datum", 12, True),
        ("Status", 16, True),
        (SIGNATUR, 12, True),
        ("Bemerkung", 30, True),
    ),
    BLATT_WAHLREGELN: (
        ("Regel", 28, True),
        ("Jahrgänge", 11, True),
        ("Optionen", 36, True),
        (SPALTE_MINDESTENS, 11, True),
        (SPALTE_HOECHSTENS, 11, True),
        ("Bemerkung", 30, True),
    ),
}

def _faecher_spalten(jahrgaenge: tuple[int, ...]) -> tuple[tuple[str, float, bool], ...]:
    """Die Spalten von ``Fächer``: von Hand ausgefüllt, jede eintragbar. Die
    Jahrgänge sind die der Datei (``Buchplanung.jahrgangsspalten``)."""
    return (
        ("Kürzel", 9, True),
        ("Fach", 24, True),
        ("Aufgabenfeld", 13, True),
        (SPALTE_FKL_KUERZEL, 12, True),
        *((jahrgangsspalte(j), 12, True) for j in jahrgaenge),
        ("Bemerkung", 30, True),
        # Die Freigabe der Fachliste, je Fach einmal (``bestaetigung_der_liste``).
        (SPALTE_BESTAETIGUNG_KUERZEL, 12, True),
        (SPALTE_BESTAETIGUNG_DATUM, 12, True),
    )


# So viele Zeilen unter den Fächern bekommen die Auswahl des Status mit, damit
# sie auch beim Weiterschreiben in Excel aufklappt.
_STATUS_VORRAT = 200

# Die Überschriften bis 2026-11-04 - eine ältere Datei wird mit ihnen gelesen
# und bekommt beim nächsten Speichern die neuen.
_ALTE_KOEPFE: dict[str, str] = {
    f"{SPALTE_ANTRAG_EINFUEHRUNG} {SIGNATUR}": f"{SPALTE_ANTRAG_EINFUEHRUNG} Kürzel",
    f"{SPALTE_ANTRAG_AUSMUSTERUNG} {SIGNATUR}": f"{SPALTE_ANTRAG_AUSMUSTERUNG} Kürzel",
    SPALTE_BESTAETIGUNG_KUERZEL: "Kürzel",
    SPALTE_BESTAETIGUNG_DATUM: "Datum",
}


def _wert(zeile: dict[str, object], spalte: str) -> object:
    """Der Wert der Spalte - in einer älteren Datei unter ihrer alten Überschrift."""
    if spalte in zeile or spalte not in _ALTE_KOEPFE:
        return zeile.get(spalte)
    return zeile.get(_ALTE_KOEPFE[spalte])

# Aus der Mehrjahresbände-Mappe übernommen, damit die drei Dateien der
# Schulbuchausleihe gleich aussehen.
_SCHRIFT = Font(name="Calibri", size=11)
_FETT = Font(name="Calibri", size=11, bold=True)
_KOPF_FUELLUNG = PatternFill(fill_type="solid", start_color="FFD9D9D9", end_color="FFD9D9D9")
_EINTRAG_FUELLUNG = PatternFill(fill_type="solid", start_color="FFFFF6D5", end_color="FFFFF6D5")
_LEER = PatternFill(fill_type=None)

_DUENN = Side(style="thin")
_RAHMEN = Border(left=_DUENN, right=_DUENN, top=_DUENN, bottom=_DUENN)
_LINKS = Alignment(horizontal="left", vertical="center", wrap_text=False)
_MITTE = Alignment(horizontal="center", vertical="center")

_DATUMSFORMAT = "DD.MM.YYYY"
_EUROFORMAT = '#,##0.00\\ "€"'
_EUROSPALTEN = ("Neupreis", "Leihpreis")

_JA = "ja"
_NEIN = "nein"


# ── Kleine Umwandlungen ──────────────────────────────────────────────────────


def _text(roh: object) -> str:
    if roh is None:
        return ""
    if isinstance(roh, datetime):
        return roh.date().isoformat()
    return str(roh).strip()


def _zahl(roh: object) -> float | None:
    if roh is None or isinstance(roh, bool):
        return None
    if isinstance(roh, (int, float)):
        return float(roh)
    text = str(roh).strip().replace("€", "").replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _ja(roh: object) -> bool:
    if isinstance(roh, bool):
        return roh
    return _text(roh).casefold() in (_JA, "x", "1", "wahr", "true")


def _ganzzahl(roh: object) -> int | None:
    wert = _zahl(roh)
    if wert is None:
        return None
    return int(round(wert))


def _datum(roh: object) -> date | None:
    if isinstance(roh, datetime):
        return roh.date()
    if isinstance(roh, date):
        return roh
    text = _text(roh)
    if not text:
        return None
    for form in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
        try:
            return datetime.strptime(text, form).date()
        except ValueError:
            continue
    return None


# ── Lesen ────────────────────────────────────────────────────────────────────


def _kopf(ws: Worksheet) -> dict[str, int]:
    """Überschrift → Spaltennummer, aus Zeile 1."""
    kopf: dict[str, int] = {}
    for spalte in range(1, (ws.max_column or 0) + 1):
        name = _text(ws.cell(1, spalte).value)
        if name and name not in kopf:
            kopf[name] = spalte
    return kopf


def _zeilen(ws: Worksheet) -> list[dict[str, object]]:
    """Alle Datenzeilen als {Überschrift: Wert}; leere Zeilen fallen weg."""
    kopf = _kopf(ws)
    if not kopf:
        return []
    heraus: list[dict[str, object]] = []
    for nummer in range(2, (ws.max_row or 1) + 1):
        werte: dict[str, object] = {
            name: ws.cell(nummer, spalte).value for name, spalte in kopf.items()}
        if any(_text(wert) for wert in werte.values()):
            heraus.append(werte)
    return heraus


def lies_mappe(wb: Workbook) -> Buchplanung:
    """Liest den ganzen Stand aus einer geöffneten Mappe.

    Die Bücher stehen auf ``Buchreihen``, ihre (Fach, Jahrgang)-Paare auf
    ``Fächer & Jahrgang``. Die Spalten ``Fach`` und ``Jahrgang`` auf
    ``Buchreihen`` sind nur die Zusammenfassung dieser Paare und werden nicht
    gelesen - sie stehen dort, damit ein Buch auch ohne das zweite Blatt
    einzuordnen ist.

    Zu den Paaren des Buchs (``kombinationen``) zählen nur die Zeilen **ohne**
    Einführung: dort ist das Buch schon eingeführt. Eine Zeile mit Einführung
    ist geplant - auch dann, wenn ihr Schuljahr schon erreicht ist. Bis
    2026-09-25 hielt das eine eigene Spalte ``in der Bücherliste`` fest; eine
    Datei, die sie noch hat, wird genauso gelesen.

    Jede Zeile wird gelesen, auch eine ohne jede Eintragung: sie trägt
    ``leihbar``. Bis 2026-10-10 stand ``leihbar`` je Buch auf ``Buchreihen``;
    fehlt die Spalte auf ``Fächer & Jahrgang``, gilt für jede Zeile eines Buchs
    der alte Wert, und beim nächsten Speichern steht er an der neuen Stelle.
    Steht dieselbe Zeile (ISBN, Fach, Jahrgang, Einführung) zweimal da, gilt
    die erste.

    Ein Buch ohne jede Zeile auf ``Fächer & Jahrgang`` wird nicht gelesen,
    samt Bemerkung und Rücklagen: es gehört zu keinem Fach mehr, und wer seine
    Zeilen in Excel löscht, will es los sein. Beim nächsten Speichern fällt es
    auch aus der Datei.
    """
    fehlend = [name for name in _PFLICHTBLAETTER if name not in wb.sheetnames]
    if fehlend:
        raise MappeUnlesbar(
            "Der Datei fehlen die Blätter: " + ", ".join(fehlend) + "."
        )

    buch_roh = _zeilen(wb[BLATT_BUECHER])
    planung_roh = _zeilen(wb[BLATT_FACH_JAHRGANG])
    ruecklage_roh = _zeilen(wb[BLATT_RUECKLAGE])

    mit_leihbar = SPALTE_LEIHBAR in _kopf(wb[BLATT_FACH_JAHRGANG])
    leihbar_alt = {_text(zeile.get("ISBN")): _ja(zeile.get(SPALTE_LEIHBAR)) for zeile in buch_roh}

    fachangaben = _lies_fachangaben(wb)
    # Steht die Bestätigung auf „Fächer“, gilt sie für jede Zeile des Fachs;
    # sonst ist die Datei älter und trägt sie je Zeile.
    je_fach = _lies_bestaetigungen(wb)

    def bestaetigung(fach: str, zeile: dict[str, object]) -> tuple[str, date | None]:
        if je_fach is not None:
            return je_fach.get(fach.casefold(), ("", None))
        return (_text(_wert(zeile, SPALTE_BESTAETIGUNG_KUERZEL)),
                _datum(_wert(zeile, SPALTE_BESTAETIGUNG_DATUM)))

    kombinationen: dict[str, set[tuple[str, int]]] = {}
    planung: list[Planungszeile] = []
    # Ein Fach auf „Fächer“ ohne Buchreihe trägt dort die Bestätigung seiner
    # leeren Liste; eines mit Buchreihe fällt in ``Buchplanung`` wieder weg.
    leere_faecher: list[Fachzeile] = [
        Fachzeile(angabe.fach, *bestaetigung(angabe.fach, {})) for angabe in fachangaben
    ] if je_fach is not None else []
    gesehen: set[tuple[str, str, int, object]] = set()
    for zeile in planung_roh:
        isbn = _text(zeile.get("ISBN"))
        fach = _text(zeile.get("Fach")) or OHNE_FACH
        jahrgang = _ganzzahl(zeile.get("Jahrgang"))
        if not isbn and jahrgang is None and _text(zeile.get("Jahrgang")) == "" \
                and _text(zeile.get("Fach")):
            # Ein Fach ohne Buchreihe in einer Datei, die es noch nicht auf
            # „Fächer“ führt: nur der Name, dazu die Fachlistenbestätigung.
            leere_faecher.append(Fachzeile(fach, *bestaetigung(fach, zeile)))
            continue
        if not isbn or jahrgang is None:
            continue
        kuerzel, datum = bestaetigung(fach, zeile)
        eintrag = Planungszeile(
            isbn=isbn,
            fach=fach,
            jahrgang=jahrgang,
            leihbar=_ja(zeile.get(SPALTE_LEIHBAR)) if mit_leihbar else leihbar_alt.get(isbn, False),
            eingefuehrt_ab=_text(zeile.get(SPALTE_EINFUEHRUNG)),
            ausgemustert_nach=_text(zeile.get(SPALTE_AUSMUSTERUNG)),
            kuerzel=kuerzel,
            datum=datum,
            **_lies_bemerkungen(zeile),
            antrag_einfuehrung=_lies_antrag(zeile, SPALTE_ANTRAG_EINFUEHRUNG),
            antrag_ausmusterung=_lies_antrag(zeile, SPALTE_ANTRAG_AUSMUSTERUNG),
            begruendung_einfuehrung=_text(zeile.get(SPALTE_BEGRUENDUNG_EINFUEHRUNG)),
            begruendung_ausmusterung=_text(zeile.get(SPALTE_BEGRUENDUNG_AUSMUSTERUNG)),
        )
        if eintrag.schluessel in gesehen:
            continue
        gesehen.add(eintrag.schluessel)
        if not eintrag.eingefuehrt_ab:
            kombinationen.setdefault(isbn, set()).add((fach, jahrgang))
        planung.append(eintrag)

    mit_zeilen = {eintrag.isbn for eintrag in planung}
    buecher = tuple(
        Buch(
            isbn=isbn,
            titel=_text(zeile.get("Titel")),
            verlag=_text(zeile.get("Verlag")) or OHNE_VERLAG,
            kombinationen=tuple(sorted(kombinationen.get(isbn, set()),
                                       key=lambda paar: (paar[0].casefold(), paar[1]))),
            neupreis=_zahl(zeile.get("Neupreis")),
            leihgebuehr=_zahl(zeile.get("Leihpreis")),
        )
        for zeile in buch_roh
        for isbn in (_text(zeile.get("ISBN")),) if isbn
        # Ein Buch ohne jede Zeile auf „Fächer & Jahrgang“ gehört zu keinem Fach
        # mehr: wer seine Zeilen in Excel löscht, will es los sein.
        if isbn in mit_zeilen
    )
    ohne_zeilen = {_text(zeile.get("ISBN")) for zeile in buch_roh} - mit_zeilen

    bemerkungen = tuple(
        eintrag for eintrag in (
            Buchbemerkung(
                isbn=_text(zeile.get("ISBN")),
                bemerkung=_text(zeile.get("Bemerkung")),
            )
            for zeile in buch_roh if _text(zeile.get("ISBN"))
        ) if not eintrag.leer and eintrag.isbn not in ohne_zeilen
    )

    verfuegbarkeiten = tuple(
        eintrag for eintrag in (
            _lies_verfuegbarkeit(zeile) for zeile in buch_roh if _text(zeile.get("ISBN"))
        ) if not eintrag.leer and eintrag.isbn not in ohne_zeilen
    )

    ruecklagen = tuple(
        eintrag for eintrag in (
            Ruecklage(
                isbn=_text(zeile.get("ISBN")),
                fach=_text(zeile.get("Fach")) or OHNE_FACH,
                anzahl=_ganzzahl(zeile.get("Anzahl")),
                status=_text(zeile.get("Status")),
                kuerzel=_text(zeile.get("Kürzel")),
                datum=_datum(zeile.get("Datum")),
                bemerkung=_text(zeile.get("Bemerkung")),
                signatur=_text(zeile.get(SIGNATUR)),
            )
            for zeile in ruecklage_roh if _text(zeile.get("ISBN"))
        ) if not eintrag.leer and eintrag.isbn not in ohne_zeilen
    )

    schuljahr, vorjahr, stand = _lies_info(wb)
    return Buchplanung(
        schuljahr=schuljahr, vorjahr=vorjahr, stand=stand, buecher=buecher,
        bemerkungen=bemerkungen, planung=tuple(planung), ruecklagen=ruecklagen,
        leere_faecher=tuple(leere_faecher), verfuegbarkeiten=verfuegbarkeiten,
        fachangaben=fachangaben, wahlregeln=_lies_wahlregeln(wb),
        jahrgangsspalten=_lies_jahrgangsspalten(wb),
    )


def _lies_bestaetigungen(wb: Workbook) -> dict[str, tuple[str, date | None]] | None:
    """Fach (klein) → Kürzel und Datum der Fachlistenbestätigung, vom Blatt ``Fächer``.

    ``None``, wenn das Blatt die Spalten nicht hat: dann steht die Bestätigung
    noch je Zeile auf ``Fächer & Jahrgang``.
    """
    if BLATT_FAECHER not in wb.sheetnames \
            or SPALTE_BESTAETIGUNG_KUERZEL not in _kopf(wb[BLATT_FAECHER]):
        return None
    return {
        " ".join(_text(zeile.get("Fach")).split()).casefold(): (
            _text(zeile.get(SPALTE_BESTAETIGUNG_KUERZEL)),
            _datum(zeile.get(SPALTE_BESTAETIGUNG_DATUM)))
        for zeile in _zeilen(wb[BLATT_FAECHER]) if _text(zeile.get("Fach"))
    }


def _lies_jahrgangsspalten(wb: Workbook) -> tuple[int, ...]:
    """Die Jahrgänge: die Spalten ``Jg. N`` auf ``Fächer``, aufsteigend.

    Ohne das Blatt sind es :data:`STANDARD_JAHRGAENGE`; ein Blatt ohne eine
    solche Spalte hat keine Jahrgänge.
    """
    if BLATT_FAECHER not in wb.sheetnames:
        return STANDARD_JAHRGAENGE
    gefunden = {_jahrgang_der_spalte(name) for name in _kopf(wb[BLATT_FAECHER])}
    return tuple(sorted(j for j in gefunden if j is not None))


def _lies_fachangaben(wb: Workbook) -> tuple[Fachangabe, ...]:
    """Das Blatt ``Fächer``; eine Zeile ohne Fach zählt nicht."""
    if BLATT_FAECHER not in wb.sheetnames:
        return ()
    spalten = {name: j for name in _kopf(wb[BLATT_FAECHER])
               if (j := _jahrgang_der_spalte(name)) is not None}
    return tuple(
        Fachangabe(
            fach=" ".join(_text(zeile.get("Fach")).split()),
            kuerzel=_text(zeile.get("Kürzel")),
            aufgabenfeld=_text(zeile.get("Aufgabenfeld")),
            fkl_kuerzel=_text(zeile.get(SPALTE_FKL_KUERZEL)),
            status=tuple((j, _text(zeile.get(name))) for name, j in spalten.items()),
            bemerkung=_text(zeile.get("Bemerkung")),
        )
        for zeile in _zeilen(wb[BLATT_FAECHER]) if _text(zeile.get("Fach"))
    )


def _lies_wahlregeln(wb: Workbook) -> tuple[Wahlregel, ...]:
    if BLATT_WAHLREGELN not in wb.sheetnames:
        return ()
    return tuple(
        Wahlregel(
            name=_text(zeile.get("Regel")),
            jahrgaenge=_jahrgangstext(zeile.get("Jahrgänge")),
            optionen=_text(zeile.get("Optionen")),
            mindestens=_ganzzahl(zeile.get(SPALTE_MINDESTENS)),
            hoechstens=_ganzzahl(zeile.get(SPALTE_HOECHSTENS)),
            bemerkung=_text(zeile.get("Bemerkung")),
        )
        for zeile in _zeilen(wb[BLATT_WAHLREGELN])
    )


def _jahrgangstext(roh: object) -> str:
    """Die Jahrgänge einer Regel als Text.

    Excel macht aus „5-10“ beim Tippen den 5. Oktober und aus „11“ eine Zahl.
    Das Datum wird zurück zu Tag-Monat: ein Bereich von Jahrgängen ist nie
    ein Tag im Jahr.
    """
    if isinstance(roh, (datetime, date)):
        return f"{roh.day}-{roh.month}"
    if isinstance(roh, float) and roh.is_integer():
        return str(int(roh))
    return _text(roh)


def _lies_verfuegbarkeit(zeile: dict[str, object]) -> Verfuegbarkeit:
    """Erscheinen und Auslaufen einer Buchreihe; fehlen die Spalten, ist beides leer."""
    return Verfuegbarkeit(
        isbn=_text(zeile.get("ISBN")),
        ab=_text(zeile.get(SPALTE_EINFUEHRUNG)),
        ab_signatur=_text(zeile.get(f"{SPALTE_EINFUEHRUNG} {SIGNATUR}")),
        ab_datum=_datum(zeile.get(f"{SPALTE_EINFUEHRUNG} Datum")),
        nach=_text(zeile.get(SPALTE_AUSMUSTERUNG)),
        nach_signatur=_text(zeile.get(f"{SPALTE_AUSMUSTERUNG_KURZ} {SIGNATUR}")),
        nach_datum=_datum(zeile.get(f"{SPALTE_AUSMUSTERUNG_KURZ} Datum")),
    )


def _lies_bemerkungen(zeile: dict[str, object]) -> dict[str, str]:
    """Die Bemerkungen zur Einführung und zur Ausmusterung einer Zeile.

    Fehlen beide Spalten, ist die Datei älter als 2026-12-04 und hat eine
    gemeinsame ``Bemerkung`` (:func:`_alte_bemerkung`).
    """
    if SPALTE_BEMERKUNG_EINFUEHRUNG in zeile or SPALTE_BEMERKUNG_AUSMUSTERUNG in zeile:
        return {
            "bemerkung_einfuehrung": _text(zeile.get(SPALTE_BEMERKUNG_EINFUEHRUNG)),
            "bemerkung_ausmusterung": _text(zeile.get(SPALTE_BEMERKUNG_AUSMUSTERUNG)),
        }
    return _alte_bemerkung(zeile)


def _alte_bemerkung(zeile: dict[str, object]) -> dict[str, str]:
    """Die gemeinsame Bemerkung einer älteren Datei - bei der Einführung.

    Nur wenn die Zeile eine Ausmusterung und keine Einführung hat, gehört
    sie zur Ausmusterung: dann kann sie nur von der handeln.
    """
    text = _text(zeile.get(_ALTE_BEMERKUNG))
    if (_text(zeile.get(SPALTE_AUSMUSTERUNG))
            and not _text(zeile.get(SPALTE_EINFUEHRUNG))):
        return {"bemerkung_einfuehrung": "", "bemerkung_ausmusterung": text}
    return {"bemerkung_einfuehrung": text, "bemerkung_ausmusterung": ""}


def _lies_antrag(zeile: dict[str, object], spalte: str) -> Antragsentscheidung:
    """Entscheidung, Signatur und Datum eines Antrags - fehlen die Spalten, ist er offen."""
    return Antragsentscheidung(
        ergebnis=_text(zeile.get(spalte)),
        signatur=_text(_wert(zeile, f"{spalte} {SIGNATUR}")),
        datum=_datum(zeile.get(f"{spalte} Datum")),
    )


def _schreibe_antrag(spalte: str, antrag: Antragsentscheidung | None) -> dict[str, object]:
    if antrag is None:
        return {spalte: "", f"{spalte} {SIGNATUR}": "", f"{spalte} Datum": None}
    return {spalte: antrag.ergebnis, f"{spalte} {SIGNATUR}": antrag.signatur,
            f"{spalte} Datum": antrag.datum}


def _lies_info(wb: Workbook) -> tuple[str, str, date | None]:
    """Schuljahr, Vorjahr und Stand aus dem Blatt ``Info`` (Schlüssel in Spalte A)."""
    ws = wb[BLATT_INFO]
    werte: dict[str, object] = {}
    for nummer in range(1, (ws.max_row or 1) + 1):
        schluessel = _text(ws.cell(nummer, 1).value)
        if schluessel:
            werte.setdefault(schluessel, ws.cell(nummer, 2).value)
    return (
        _text(werte.get("Schuljahr")),
        _text(werte.get("Vorjahr")),
        _datum(werte.get("Stand")),
    )


def lies_datei(pfad: Path) -> Buchplanung:
    """Öffnet die Datei und liest ihren Stand."""
    return lies_mappe(load_workbook(str(pfad), data_only=True))


# ── Schreiben ────────────────────────────────────────────────────────────────


def _leeren(ws: Worksheet) -> None:
    for verbund in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(verbund))
    if ws.max_row:
        ws.delete_rows(1, ws.max_row)
    ws.column_dimensions.clear()
    ws.row_dimensions.clear()
    ws.auto_filter.ref = None
    ws.freeze_panes = None
    ws.data_validations.dataValidation.clear()
    # Die Tabelle entsteht neu, so groß wie das, was jetzt dasteht (_als_tabelle).
    for name in list(ws.tables):
        del ws.tables[name]


Spalten = tuple[tuple[str, float, bool], ...]


def _schreibe_kopf(ws: Worksheet, spalten: Spalten) -> None:
    for nummer, (name, breite, _) in enumerate(spalten, start=1):
        zelle = ws.cell(1, nummer)
        zelle.value = name
        zelle.font = _FETT
        zelle.fill = _KOPF_FUELLUNG
        zelle.border = _RAHMEN
        zelle.alignment = _MITTE
        ws.column_dimensions[get_column_letter(nummer)].width = breite
    ws.freeze_panes = "A2"


def _schreibe_zeile(ws: Worksheet, spalten: Spalten, nummer: int,
                    werte: dict[str, object]) -> None:
    for spalte, (name, _, eintragbar) in enumerate(spalten, start=1):
        wert = werte.get(name)
        zelle = ws.cell(nummer, spalte)
        zelle.value = wert if wert != "" else None
        zelle.font = _SCHRIFT
        zelle.border = _RAHMEN
        zelle.fill = _EINTRAG_FUELLUNG if eintragbar else _LEER
        # Ein Kommentar „in IServ: …“ aus der Zeit bis 2026-09-25 fällt weg.
        zelle.comment = None
        zelle.alignment = _LINKS
        if isinstance(wert, date):
            zelle.number_format = _DATUMSFORMAT
        elif name in _EUROSPALTEN and wert is not None:
            zelle.number_format = _EUROFORMAT


# Der Name der Excel-Tabelle je Blatt: ohne Leerzeichen und Sonderzeichen,
# in der Mappe eindeutig.
_TABELLENNAMEN = {
    BLATT_BUECHER: "Buchreihen",
    BLATT_FACH_JAHRGANG: "FaecherJahrgang",
    BLATT_RUECKLAGE: "Ruecklage",
    BLATT_FAECHER: "Faecher",
    BLATT_WAHLREGELN: "Wahlregeln",
}


def _tabellenname(ws: Worksheet, blatt: str) -> str:
    """Der Name der Tabelle - mit Zahl dahinter, wenn ein anderes Blatt ihn schon trägt."""
    vergeben = {name.casefold() for andere in ws.parent.worksheets if andere is not ws
                for name in andere.tables}
    name = basis = _TABELLENNAMEN[blatt]
    nummer = 1
    while name.casefold() in vergeben:
        nummer += 1
        name = f"{basis}{nummer}"
    return name


def _als_tabelle(ws: Worksheet, blatt: str, spalten: Spalten, anzahl: int) -> None:
    """Macht Kopf und Zeilen zu einer Excel-Tabelle mit Filter in jeder Spalte.

    Sie umfasst genau die geschriebenen Zeilen; was vorher darunter stand, hat
    :func:`_leeren` gelöscht, also bleibt beim Schrumpfen nichts ohne Tabelle
    stehen. Excel verlangt mindestens eine Datenzeile: ohne Einträge ist sie
    leer. Ohne Streifen - die Farben der Zellen (eintragbar oder nicht) gelten.
    """
    letzte = 1 + max(anzahl, 1)
    if anzahl == 0:
        _schreibe_zeile(ws, spalten, 2, {})
    tabelle = Table(displayName=_tabellenname(ws, blatt),
                    ref=f"A1:{get_column_letter(len(spalten))}{letzte}")
    tabelle.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False,
                                            showColumnStripes=False)
    ws.add_table(tabelle)


def _schreibe_blatt(ws: Worksheet, blatt: str, zeilen: list[dict[str, object]],
                    spalten: Spalten | None = None) -> None:
    spalten = _SPALTEN[blatt] if spalten is None else spalten
    _leeren(ws)
    _schreibe_kopf(ws, spalten)
    for versatz, werte in enumerate(zeilen):
        _schreibe_zeile(ws, spalten, 2 + versatz, werte)
    _als_tabelle(ws, blatt, spalten, len(zeilen))


def _nach_titel(stand: Buchplanung) -> list[Buch]:
    return sorted(stand.buecher, key=lambda b: (b.titel.casefold(), b.isbn))


def _buchzeilen(stand: Buchplanung) -> list[dict[str, object]]:
    zeilen: list[dict[str, object]] = []
    for buch in _nach_titel(stand):
        eintrag = stand.bemerkung(buch.isbn)
        verfuegbar = stand.verfuegbarkeit(buch.isbn) or Verfuegbarkeit(isbn=buch.isbn)
        zeilen.append({
            "Titel": buch.titel,
            "Fach": buch.fach_anzeige,
            "Jahrgang": buch.jahrgang_anzeige,
            "Verlag": buch.verlag or OHNE_VERLAG,
            "ISBN": buch.isbn,
            "Neupreis": buch.neupreis,
            "Leihpreis": buch.leihgebuehr,
            "Bemerkung": eintrag.bemerkung if eintrag else "",
            SPALTE_EINFUEHRUNG: verfuegbar.ab,
            f"{SPALTE_EINFUEHRUNG} {SIGNATUR}": verfuegbar.ab_signatur,
            f"{SPALTE_EINFUEHRUNG} Datum": verfuegbar.ab_datum,
            SPALTE_AUSMUSTERUNG: verfuegbar.nach,
            f"{SPALTE_AUSMUSTERUNG_KURZ} {SIGNATUR}": verfuegbar.nach_signatur,
            f"{SPALTE_AUSMUSTERUNG_KURZ} Datum": verfuegbar.nach_datum,
        })
    return zeilen


def _planungszeilen(stand: Buchplanung) -> list[dict[str, object]]:
    """Jede Planungszeile eines Buchs der Datei - sortiert nach Fach, Jahrgang,
    Titel und, bei mehreren Zeilen eines Paars, nach der Einführung.

    Ein Fach ohne Buchreihe steht nur auf ``Fächer``, und die
    Fachlistenbestätigung steht dort einmal je Fach (:func:`_fachzeilen`)."""
    titel = {buch.isbn: buch.titel.casefold() for buch in stand.buecher}
    zeilen: list[dict[str, object]] = []

    def reihenfolge(z: Planungszeile) -> tuple:
        return (z.fach.casefold(), z.jahrgang, titel[z.isbn], z.isbn, zeitfolge(z))

    for zeile in sorted((z for z in stand.planung if z.isbn in titel), key=reihenfolge):
        zeilen.append({
            "ISBN": zeile.isbn,
            "Fach": zeile.fach,
            "Jahrgang": zeile.jahrgang,
            SPALTE_LEIHBAR: _JA if zeile.leihbar else _NEIN,
            SPALTE_EINFUEHRUNG: zeile.eingefuehrt_ab,
            SPALTE_BEMERKUNG_EINFUEHRUNG: zeile.bemerkung_einfuehrung,
            **_schreibe_antrag(SPALTE_ANTRAG_EINFUEHRUNG, zeile.antrag_einfuehrung),
            SPALTE_BEGRUENDUNG_EINFUEHRUNG: zeile.begruendung_einfuehrung,
            SPALTE_AUSMUSTERUNG: zeile.ausgemustert_nach,
            SPALTE_BEMERKUNG_AUSMUSTERUNG: zeile.bemerkung_ausmusterung,
            **_schreibe_antrag(SPALTE_ANTRAG_AUSMUSTERUNG, zeile.antrag_ausmusterung),
            SPALTE_BEGRUENDUNG_AUSMUSTERUNG: zeile.begruendung_ausmusterung,
        })
    return zeilen


def _ruecklagenzeilen(stand: Buchplanung) -> list[dict[str, object]]:
    """Nur die Rücklagen, die es gibt - hier steht kein Buch ohne Wunsch.

    Das Blatt ist die Liste der Wünsche, nicht der Bücher: eine Zeile je Buch
    und Fach wäre dieselbe Aufstellung wie ``Fächer & Jahrgang``, nur mit einer
    leeren Spalte daneben.
    """
    titel = {buch.isbn: buch.titel.casefold() for buch in stand.buecher}
    zeilen: list[dict[str, object]] = []
    for eintrag in sorted(stand.ruecklagen,
                          key=lambda r: (r.fach.casefold(), titel.get(r.isbn, ""), r.isbn)):
        zeilen.append({
            "ISBN": eintrag.isbn,
            "Fach": eintrag.fach,
            "Anzahl": eintrag.anzahl,
            "Kürzel": eintrag.kuerzel,
            "Datum": eintrag.datum,
            "Status": eintrag.status,
            SIGNATUR: eintrag.signatur,
            "Bemerkung": eintrag.bemerkung,
        })
    return zeilen


def _fachzeilen(stand: Buchplanung) -> list[dict[str, object]]:
    """Die Fächer nach Fach sortiert, je mit ihrer Fachlistenbestätigung.

    Ein bestätigtes oder wartendes Fach, zu dem sonst nichts eingetragen ist,
    bekommt auch eine Zeile: die Bestätigung braucht eine.
    """
    eingetragen = {angabe.fach.casefold() for angabe in stand.fachangaben}
    angaben = list(stand.fachangaben) + [
        Fachangabe(fach) for fach in stand.faecher
        if fach != OHNE_FACH and fach.casefold() not in eingetragen
        and bestaetigung_der_liste(stand, fach)[0]
    ]
    zeilen: list[dict[str, object]] = []
    for angabe in sorted(angaben, key=lambda a: (a.fach.casefold(), a.fach)):
        kuerzel, datum = bestaetigung_der_liste(stand, angabe.fach)
        zeilen.append({
            "Kürzel": angabe.kuerzel,
            "Fach": angabe.fach,
            "Aufgabenfeld": angabe.aufgabenfeld,
            SPALTE_FKL_KUERZEL: angabe.fkl_kuerzel,
            **{jahrgangsspalte(j): angabe.status_in(j) for j in stand.jahrgangsspalten},
            "Bemerkung": angabe.bemerkung,
            SPALTE_BESTAETIGUNG_KUERZEL: kuerzel,
            SPALTE_BESTAETIGUNG_DATUM: datum,
        })
    return zeilen


def _regelzeilen(stand: Buchplanung) -> list[dict[str, object]]:
    return [
        {
            "Regel": regel.name,
            "Jahrgänge": regel.jahrgaenge,
            "Optionen": regel.optionen,
            SPALTE_MINDESTENS: regel.mindestens,
            SPALTE_HOECHSTENS: regel.hoechstens,
            "Bemerkung": regel.bemerkung,
        }
        for regel in stand.wahlregeln
    ]


def _schreibe_faecher(ws: Worksheet, stand: Buchplanung) -> None:
    """``Fächer`` mit einer Auswahl des Status in jeder Jahrgangsspalte.

    Die Auswahl warnt bei einem anderen Text, statt ihn abzuweisen: „P“ oder
    „WP“ zu tippen geht schneller, und beim Lesen wird daraus der Status.
    """
    zeilen = _fachzeilen(stand)
    spalten = _faecher_spalten(stand.jahrgangsspalten)
    _schreibe_blatt(ws, BLATT_FAECHER, zeilen, spalten)
    if not stand.jahrgangsspalten:
        return
    namen = [name for name, _, _ in spalten]
    erste = get_column_letter(namen.index(jahrgangsspalte(stand.jahrgangsspalten[0])) + 1)
    letzte = get_column_letter(namen.index(jahrgangsspalte(stand.jahrgangsspalten[-1])) + 1)
    auswahl = DataValidation(
        type="list", formula1='"' + ",".join(STATUSWERTE) + '"', allow_blank=True,
        showErrorMessage=True, errorStyle="warning", errorTitle="Status",
        error="Möglich sind Pflicht, Wahlpflicht, Freiwillig oder leer.",
    )
    auswahl.add(f"{erste}2:{letzte}{len(zeilen) + 1 + _STATUS_VORRAT}")
    ws.add_data_validation(auswahl)


def _schreibe_regeln(ws: Worksheet, stand: Buchplanung) -> None:
    """``Wahlregeln``; die Jahrgänge bleiben Text, sonst wird „5-10“ ein Datum."""
    _schreibe_blatt(ws, BLATT_WAHLREGELN, _regelzeilen(stand))
    for zeile in range(2, len(stand.wahlregeln) + 2):
        ws.cell(zeile, 2).number_format = "@"


def _schreibe_info(ws: Worksheet, stand: Buchplanung) -> None:
    _leeren(ws)
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 80

    def zeile(nummer: int, schluessel: str, wert: object, fett: bool = False) -> None:
        links = ws.cell(nummer, 1)
        links.value = schluessel
        links.font = _FETT if fett else _SCHRIFT
        rechts = ws.cell(nummer, 2)
        rechts.value = wert
        rechts.font = _SCHRIFT
        rechts.alignment = _LINKS
        if isinstance(wert, date):
            rechts.number_format = _DATUMSFORMAT

    zeile(1, "Schulbuchausleihe", "Bücherlisten und Planung", fett=True)
    zeile(2, "Schuljahr", stand.schuljahr)
    zeile(3, "Vorjahr", stand.vorjahr)
    zeile(4, "Stand", stand.stand)
    zeile(6, "Eintragen", "Diese Datei ist das Soll: Titel, Verlag, Preise, leihbar, "
                          "Fächer und Jahrgänge bleiben beim Abgleich, wie sie hier "
                          "stehen; nur neue Bücher kommen aus IServ dazu. „leihbar“ "
                          "steht je Fach und Jahrgang auf „Fächer & Jahrgang“.")
    zeile(7, "Bücher", "Aus dem laufenden Schuljahr alle, aus dem Vorjahr die "
                       "leihbaren - nur die liegen im Bestand der Schule. Wechselt "
                       "„leihbar“, endet die alte Zeile mit dem Vorjahr, und eine "
                       "neue beginnt mit dem Schuljahr.")
    zeile(8, "Abweichungen", "Was IServ anders führt, zeigt das Dashboard beim "
                             "Öffnen der Bücherlisten. IServ selbst "
                             "bleibt unverändert.")
    zeile(9, "Jahrgänge", "Ohne Einführung ist ein Jahrgang eingeführt, mit Einführung "
                          "geplant. Ein Buch ohne jeden Jahrgang fällt aus der Datei.")
    zeile(10, "Anträge", "Jede Einführung und Ausmusterung ist ein Antrag: „genehmigt“ "
                         "oder „abgelehnt“ mit Signatur (IServ-Name) und Datum, leer "
                         "heißt offen. Ändert "
                         "sich das Schuljahr, fällt die Entscheidung weg. Jeder "
                         "Antrag hat seine eigene Begründung.")
    zeile(11, "Verlag", "„Einführung“ und „Ausmusterung nach Schuljahr“ auf „Buchreihen“ "
                        "sagen, ab wann und bis wann es die Buchreihe beim Verlag gibt. "
                        "Eine Einführung davor oder danach wird abgelehnt, jede spätere "
                        "Zeile nach diesem Schuljahr ausgemustert und genehmigt.")
    zeile(12, "Fächer", "Von Hand auszufüllen: je Fach Kürzel, Aufgabenfeld, "
                        "Kürzel der Fachkonferenzleitung und je Jahrgang (die "
                        "Spalten „Jg. N“ sind die Jahrgänge) Pflicht, Wahlpflicht oder "
                        "Freiwillig; leer heißt: in diesem Schuljahr nicht unterrichtet. "
                        "Wahlpflicht braucht eine Wahlregel, Freiwillig nicht - ein Jahrgang "
                        "mit einem freiwilligen Fach wird individuell ausgeliehen. Dort "
                        "steht auch die Fachlistenbestätigung, einmal je Fach.")
    zeile(13, "Wahlregeln", "Optionen durch Komma getrennt, die Fächer einer Option mit + "
                            "oder & verbunden, je über ihr Kürzel (etwa „Fr, La, GE + DS“). "
                            "„mindestens“ und „höchstens“ zählen Optionen; „höchstens“ leer "
                            "heißt ohne Obergrenze. Jahrgänge wie „5-10“ oder „11“.")
    zeile(14, "Legende", "", fett=True)
    for versatz, (marke, text) in enumerate(LEGENDE):
        zeile(15 + versatz, marke, text)
    naechste = 15 + len(LEGENDE) + 1
    for versatz, warnung in enumerate(stand.warnungen):
        zeile(naechste + versatz, "Hinweis" if versatz == 0 else "", warnung)


def schreibe_mappe(wb: Workbook, stand: Buchplanung) -> None:
    """Schreibt alle Blätter neu - Werte und Gestaltung.

    Bewusst vollständig und nicht zellweise: die Bücher wechseln, Spalten
    können hinzukommen, und ein halb aktualisiertes Blatt wäre die Fassung,
    der man am wenigsten ansieht, woran man ist.
    """
    for name in BLAETTER:
        if name not in wb.sheetnames:
            wb.create_sheet(name)
    _schreibe_blatt(wb[BLATT_BUECHER], BLATT_BUECHER, _buchzeilen(stand))
    _schreibe_blatt(wb[BLATT_FACH_JAHRGANG], BLATT_FACH_JAHRGANG, _planungszeilen(stand))
    _schreibe_blatt(wb[BLATT_RUECKLAGE], BLATT_RUECKLAGE, _ruecklagenzeilen(stand))
    _schreibe_faecher(wb[BLATT_FAECHER], stand)
    _schreibe_regeln(wb[BLATT_WAHLREGELN], stand)
    _schreibe_info(wb[BLATT_INFO], stand)
    for name in _ALTE_BLAETTER:
        if name in wb.sheetnames:
            wb.remove(wb[name])
    for versatz, name in enumerate(BLAETTER):
        wb.move_sheet(name, offset=versatz - wb.sheetnames.index(name))


def neue_mappe() -> Workbook:
    """Eine leere Mappe mit allen Blättern in ihrer Reihenfolge."""
    wb = Workbook()
    wb.worksheets[0].title = BLAETTER[0]
    for name in BLAETTER[1:]:
        wb.create_sheet(name)
    return wb


def schreibe_datei(pfad: Path, stand: Buchplanung, *,
                   backup_ordner: Path | None = None) -> Path | None:
    """Schreibt den Stand nach ``pfad`` - atomar, mit optionaler Sicherung."""
    if pfad.is_file():
        wb = load_workbook(str(pfad))
        schreibe_mappe(wb, stand)
        return atomic_save_workbook(wb, pfad, backup_dir=backup_ordner)
    wb = neue_mappe()
    schreibe_mappe(wb, stand)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(pfad))
    return None
