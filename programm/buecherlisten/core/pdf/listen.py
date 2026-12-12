"""Spalten und Listenarten (Fach, Verlag, Jahrgang, IServ-Stand).

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from .masse import (
    CELL_FONT_SIZE,
    ISBN_FONT_SIZE,
)


@dataclass(frozen=True)
class Spalte:
    """Eine Tabellenspalte. ``umbruch``: darf umbrechen (mindestens eine je
    Tabelle); die anderen stehen einzeilig.

    ``kurz`` ist der Kopf, mit dem die Spalte zuerst gemessen wird; lang
    geschrieben wird er nur, wenn danach noch Platz ist (siehe render_table).
    """

    key: str
    kopf: str
    umbruch: bool = False
    kurz: str | None = None
    schrift: float = CELL_FONT_SIZE
    rechts: bool = False


# Die Spalte heißt "Jahrgang" (Vorgabe vom 2026-11-10, vorher "Klasse"); der
# Schlüssel ``klasse`` bleibt. Sie bricht um wie Titel und Verlag (Vorgabe
# vom 2026-11-11), nur an gewöhnlichen Leerzeichen: app/planungsdruck.py setzt
# geschützte, wo nicht umbrochen werden darf („7 (ab 2027/2028)“), und
# erzwingt den Umbruch vor und hinter einem Jahrgang mit Jahreszusatz - der
# steht allein in seinen Zeilen (ZEILENUMBRUCH, Vorgabe vom 2026-11-10).
KLASSE = Spalte("klasse", "Jahrgang", umbruch=True, kurz="Jg.")
TITEL = Spalte("titel", "Titel", umbruch=True)
VERLAG = Spalte("verlag", "Verlag", umbruch=True)
ISBN = Spalte("isbn", "ISBN", schrift=ISBN_FONT_SIZE)
NEUPREIS = Spalte("neupreis", "Neupreis", rechts=True)
LEIHGEBUEHR = Spalte("leihgebuehr", "Leihgebühr", kurz="Leihgeb.", rechts=True)


# Die Rücklagen einer Fachschaft (Exemplare je Buchreihe) - nur in den
# Tabellen der leihbaren Buchreihen aus der Planungsdatei, und nur in einer, in
# der mindestens eine Buchreihe eine hat (Vorgabe vom 2026-11-10;
# app/planungsdruck.py füllt ``ruecklage``). Letzte Spalte.
RUECKLAGEN = Spalte("ruecklage", "Rücklagen", kurz="Rückl.", rechts=True)

FACH = Spalte("fach", "Fach", umbruch=True)
# „ja“ oder „nein“ je Teilzeile der Verlagsliste (Vorgabe vom 2026-12-12); eng
# „Leihb.“ wie „Leihgeb.“.
LEIHBAR = Spalte("leihbar", "Leihbar", kurz="Leihb.")


@dataclass(frozen=True)
class Listenart:
    """Was eine Fach-, Verlags- und Jahrgangsliste unterscheidet: Texte und Spalten.

    Kopf, Schrift, Abstände und Tabellenbild sind für alle gleich; die Texte
    enthalten ``{name}`` für das Fach, den Verlag oder "Jahrgang N".
    """

    einleitung: str
    leer_leih: str
    leer_kauf: str
    spalten: tuple[Spalte, ...]
    # Sternchen für Buchreihen mehrerer Fächer und Jahrgänge, mit Hinweis
    # unter der Einleitung und Erklärzeilen unter der Tabelle - nur mit
    # "IServ-Stand benutzen" (siehe iserv_fach_liste, _sternchen).
    sternchen: bool = False
    # Die Fach-Liste aus der Planungsdatei (nicht IServ): ihre Einleitung
    # nennt das Schuljahr, und die Hinweise vor den Tabellen gelten für sie.
    planung: bool = False
    # Was die Anmerkungen zu Anträgen angeben, nach Auswahl im Druckmenü
    # („Bearbeitungsdatum“, „Bearbeitender“, „Begründung“; ANMERKUNGEN_HINWEIS).
    anmerkung_angaben: tuple[str, ...] = ()
    # Die Einleitung einer Liste ohne leihbare und ohne selbst anzuschaffende
    # Buchreihe (etwa ein Fach aus „Fach hinzufügen“); leer heißt: dieselbe wie
    # sonst. Mit Prüfauftrag gilt sie nicht.
    einleitung_leer: str = ""
    # Eine Tabelle statt leihbarer und selbst anzuschaffender (die Verlagsliste,
    # Vorgabe vom 2026-12-12): ihre Buchreihen stehen unter "leih", ihre
    # Überschrift ist diese.
    eine_tabelle: str = ""


_ZWEITE_TABELLE = "Bücher, die selbst anzuschaffen sind, werden gesondert in der zweiten Tabelle ausgewiesen."
FACH_LISTE = Listenart(
    "{folgende_buchreihen} {sind} derzeit für das Fach {name} im {schuljahr} vorgesehen.",
    "Keine leihbaren Buchreihen in diesem Fach.",
    "Keine selbst anzuschaffenden Buchreihen in diesem Fach.",
    (KLASSE, TITEL, VERLAG, ISBN, NEUPREIS, LEIHGEBUEHR),
    planung=True,
    # Ohne leihbare und selbst anzuschaffende Buchreihe (Vorgabe vom 2026-12-05).
    einleitung_leer="Für das Fach {name} sind im {schuljahr} derzeit keine Buchreihen vorgesehen.",
)
# Verlag (Vorgabe vom 2026-12-12): der Verlag steht im Kopf; eine Tabelle, eine
# Zeile je Buchreihe, ISBN und Preise gleich hinter dem Titel, dahinter Fach,
# Leihbar und Jahrgang in Teilzeilen wie auf der Verlags-Seite.
VERLAG_LISTE = Listenart(
    "{folgende_buchreihen} des Verlags {name} {sind} derzeit im {schuljahr} vorgesehen.",
    "Keine Buchreihen dieses Verlags.",
    "",
    (TITEL, ISBN, NEUPREIS, LEIHGEBUEHR, FACH, LEIHBAR, KLASSE),
    planung=True,
    einleitung_leer="Für den Verlag {name} sind im {schuljahr} derzeit keine Buchreihen vorgesehen.",
    eine_tabelle="Buchreihen",
)
# Jahrgang: Spalten wie in der IServ-Druckversion. Titel, Fach und Verlag
# brechen um, aber nur, wo es Zeilen spart ("Werte und Normen" hielt sonst die
# ganze Spalte breit und brach dafür die Hälfte der Titel um; siehe _aufteilen).
JAHRGANG_LISTE = Listenart(
    "Die folgenden Bücher können für den {name} über die Schule ausgeliehen werden. "
    + _ZWEITE_TABELLE,
    "Keine leihbaren Buchreihen in diesem Jahrgang.",
    "Keine selbst anzuschaffenden Buchreihen in diesem Jahrgang.",
    (TITEL, FACH, VERLAG, ISBN, NEUPREIS, LEIHGEBUEHR),
)


def iserv_fach_liste(schoolyear_name: str, listen_anzahl: int) -> Listenart:
    """Die Fachliste mit "IServ-Stand benutzen" (Vorgabe vom 2026-11-10).

    Der Satz vor den Tabellen ersetzt die Einleitung ganz. Einzahl oder
    Mehrzahl richtet sich nach der Anzahl der Bücherlisten des Schuljahrs,
    nicht danach, in wie vielen davon das Fach vorkommt.
    """
    fuehren = "führt" if listen_anzahl == 1 else "führen"
    # ``einleitung`` wird mit str.format gefüllt: geschweifte Klammern im
    # Schuljahr dürfen dort nicht als Platzhalter gelten.
    schuljahr = schoolyear_name.replace("{", "{{").replace("}", "}}")
    return replace(
        FACH_LISTE,
        einleitung=(f"{{folgende_buchreihen}} {fuehren} die {iserv_quelle(listen_anzahl)} "
                    f"für das Fach {{name}} im {schuljahr}."),
        # Ein Fach, das nur die Planungsdatei kennt (Vorgabe vom 2026-12-05).
        einleitung_leer=(f"Die {iserv_quelle(listen_anzahl)} {fuehren} für das Fach "
                         f"{{name}} im {schuljahr} keine Buchreihen."),
        sternchen=True,
        planung=False,
    )


def iserv_verlag_liste(schoolyear_name: str, listen_anzahl: int) -> Listenart:
    """Die Verlagsliste mit "IServ-Stand benutzen" (Vorgabe vom 2026-12-12),
    im Wortlaut wie :func:`iserv_fach_liste`."""
    fuehren = "führt" if listen_anzahl == 1 else "führen"
    schuljahr = schoolyear_name.replace("{", "{{").replace("}", "}}")
    return replace(
        VERLAG_LISTE,
        einleitung=(f"{{folgende_buchreihen}} des Verlags {{name}} {fuehren} die "
                    f"{iserv_quelle(listen_anzahl)} im {schuljahr}."),
        einleitung_leer=(f"Die {iserv_quelle(listen_anzahl)} {fuehren} im {schuljahr} keine "
                         "Buchreihen des Verlags {name}."),
        planung=False,
    )


def iserv_quelle(listen_anzahl: int) -> str:
    """Quelle unten links in der Fußzeile der PDFs mit "IServ-Stand benutzen".

    "Erstellt: <Datum>" rückt dafür eine Zeile höher, auf die Grundlinie von
    "Seite n von N" (Vorgabe vom 2026-11-10). Einzahl wie in der Einleitung
    (:func:`iserv_fach_liste`): nur bei genau einer Bücherliste im Schuljahr.
    """
    return "IServ-Bücherliste" if listen_anzahl == 1 else "IServ-Bücherlisten"


# Quelle unten links in der Fußzeile aller Bücherlisten-PDFs ohne "IServ-Stand
# benutzen": sie zeigen den Stand der Buchplanung (Excel-Datei), nicht IServ
# (Vorgabe vom 2026-11-10). Immer Einzahl; gleiche Stelle und gleiche
# Verschiebung wie bei iserv_quelle().
PLANUNG_QUELLE = "Planungsbücherliste"
