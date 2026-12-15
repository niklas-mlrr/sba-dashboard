"""Maße, Farben, Schriften und Absatzstile der Bücherlisten-PDFs (aus der offiziellen IServ-Bücherliste).

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm

# Rückfall für die Fußzeile, falls die Anschrift der Schule nicht aus der
# Ausleihe-API zu holen ist (``GET /school/address``) — an der Aufmachung der
# offiziellen IServ-Bücherlisten-PDFs orientiert (dort im Footer geführt).
SCHOOL_NAME = "Tilman-Riemenschneider-Gymnasium Osterode am Harz"

# ── Maße aus der offiziellen IServ-Bücherliste ───────────────────────────────
# Alle Werte unten sind aus "Bücherliste Jahrgang 5.pdf" ausgemessen
# (pdfplumber, 2026-08-18) und bewusst als absolute Punkt-Angaben gepflegt:
# Kopfbereich, Überschrift und Tabellen sollen deckungsgleich mit dem Original
# sitzen. Alles unterhalb der Tabellen (Fußzeile) ist davon ausgenommen.
PAGE_W, PAGE_H = A4

LEFT_MARGIN = 72.0                          # Textkante links (Original: x0 = 72.00)
RIGHT_EDGE = 537.28                         # Textkante rechts (Original: x1 = 537.28)
RIGHT_MARGIN = PAGE_W - RIGHT_EDGE          # = 58.0 (Original ist asymmetrisch)
CONTENT_WIDTH = RIGHT_EDGE - LEFT_MARGIN    # = 465.28 — auch die Tabellenbreite

# Grundlinien (Baselines) gemessen vom Seitenoberrand.
HEADER_LABEL_FONT, HEADER_LABEL_SIZE = "Helvetica", 8.0
HEADER_LABEL_BASELINE = PAGE_H - 45.74      # "Liste für" / "gültig für"
HEADER_VALUE_FONT, HEADER_VALUE_SIZE = "Helvetica-Bold", 12.0
# "Schuljahr 26/27" / "<Fach>": Abweichend vom Original (56.02) so weit unter
# der Label-Zeile, dass sich die Zeilen bei keinem Zeichen berühren können —
# auch nicht Unterlänge ("g" in "gültig für") über Versal mit Akzent ("Ü", "Å").
# Maßgeblich sind die FontBBox-Grenzen aus den Adobe-AFM-Dateien (Einheiten
# pro 1000): tiefster Punkt Helvetica -225, höchster Helvetica-Bold 962.
HEADER_LINE_CLEARANCE = 1.0
HEADER_VALUE_BASELINE = HEADER_LABEL_BASELINE - (
    0.225 * HEADER_LABEL_SIZE + 0.962 * HEADER_VALUE_SIZE + HEADER_LINE_CLEARANCE
)                                           # = PAGE_H - 60.08
TITLE_FONT, TITLE_SIZE = "Helvetica-Bold", 24.0
TITLE_BASELINE = PAGE_H - 105.73            # "Bücherliste <Fach>"

# Mindestlücke zwischen den nebeneinander stehenden Kopf-Blöcken ("Liste für",
# "Auszufüllen durch", Rückgabe-Angaben, "gültig für"); wird sie unterschritten,
# schrumpft die große Schrift der mittleren Blöcke (siehe SubjectHeading).
MIN_HEADER_BLOCK_GAP = 6.0

# Der Fließtext-Rahmen beginnt oben auf der Seite; der Kopf-/Titelblock wird
# absolut positioniert gezeichnet und reserviert nur seine Höhe (siehe
# SubjectHeading). INTRO_TOP ist die Oberkante des Einleitungstexts.
# Oben im Rahmen beginnt auch der Text der Folgeseiten. Wie in der IServ-Liste
# ("Jahrgang 10", Seite 2, 2026-12-01 mit pdftotext ausgemessen) liegt dort die
# Oberkante der ersten Zeile 60,0 pt unter dem Seitenrand; bei der 16-pt-Überschrift
# der Abschnitte (SECTION_STYLE) sind das 55,5 pt bis zur Rahmenoberkante.
FRAME_TOP = PAGE_H - 55.5
INTRO_TOP = 714.0
HEADING_BLOCK_HEIGHT = FRAME_TOP - INTRO_TOP
# Die Fußzeile fluchtet mit dem Inhalt (LEFT_MARGIN/RIGHT_EDGE) — sie darf
# nicht breiter sein als Tabellen/Text darüber.
FOOTER_CENTER_X = (LEFT_MARGIN + RIGHT_EDGE) / 2

# Fußzeile exakt wie im Original ("Bücherliste Jahrgang 5.pdf", pdfplumber
# 2026-08-21): zwei Zeilen Helvetica 6pt in Schwarz, Grundlinien absolut vom
# Seitenunterrand aus gemessen. Obere Zeile rechtsbündig "Seite n von N",
# untere Zeile links das Erstelldatum (im Original: die URL) und rechtsbündig
# Schule + Kontext.
FOOTER_FONT, FOOTER_SIZE = "Helvetica", 6.0
FOOTER_PAGE_BASELINE = 25.692               # Grundlinie "Seite n von N"
FOOTER_INFO_BASELINE = 20.142               # Grundlinie Datum / Schule+Kontext
FOOTER_COLOR = colors.black
# Ortszusatz, den das Original hinter dem Schulnamen führt.
SCHOOL_CITY = "Osterode am Harz"

ACCENT_COLOR = colors.Color(0.6627, 0.2667, 0.2588)  # Original-Rot der Abschnittstitel
RULE_COLOR = colors.black                            # Linie unter der Kopfzeile (1.0pt schwarz)
ROW_RULE_COLOR = colors.Color(0.6667, 0.6667, 0.6667)  # Zeilentrenner (1.0pt grau)
# Zwischen den Teilzeilen einer Buchreihe (Verlagsliste, Vorgabe vom
# 2026-12-12): dünner und heller als der Zeilentrenner, nur in den Spalten,
# die sich teilen.
TEILZEILEN_RULE_COLOR = colors.Color(0.82, 0.82, 0.82)
TEILZEILEN_RULE_WIDTH = 0.5
# Zwischen „leihbar“ und „nicht leihbar“ desselben Fachs gestrichelt, wie auf
# der Verlags-Seite; zwischen Fächern durchgezogen.
TEILZEILEN_DASH = (2, 2)
GREY = colors.HexColor("#666666")
# Planung mit Antragsinformationen (app/planungsdruck.py): offen ist grau,
# abgelehnt durchgestrichen. Heller als GREY, damit es sich vom Schwarz der
# übrigen Zeilen auch gedruckt deutlich abhebt.
STIL_GRAU = "grau"
STIL_DURCH = "durch"
ANTRAG_GRAU_HEX = "#8c8c8c"

# Tabellen-Typografie exakt wie im Original: durchgehend Helvetica 10, nur die
# ISBN-Werte 8pt; Kopfzeile ist ebenfalls Helvetica 10 (nicht fett).
BODY_FONT = "Helvetica"
HEADER_FONT = "Helvetica"
CELL_FONT_SIZE = 10.0
ISBN_FONT_SIZE = 8.0
# Mindestbreite der Jahrgänge im Raster „weiterhin leihbar in“ (siehe
# _weiter_tabelle). Die umbrechenden Tabellenspalten haben keine feste
# Mindestbreite mehr - nur ihr breitestes Wort und ihren Kopf (Vorgabe vom
# 2026-11-11, siehe _aufteilen).
MIN_WRAP_COL = 20 * mm
# Mindestabstand zwischen zwei Spalten (4 pt je Seite), auch wenn der Inhalt
# die Tabellenbreite fast ausfüllt — sonst kann der rechnerisch gleichmäßig
# verteilte Rest pro Lücke gegen 0 gehen und Text ohne sichtbaren Abstand
# aneinanderstoßen (beobachtet 2026-08-18, "Klasse"-Wert direkt vor dem
# Titel). Er wird nie unterschritten (Vorgabe vom 2026-11-11: 8 pt; die
# IServ-Bücherliste hat 16 pt, ausgemessen an "Bücherliste Jahrgang 5.pdf").
MIN_GAP = 8.0
# Spalt zwischen den beiden Unterschriftslinien des Bestätigungs-Blocks.
SIGNATUR_SPALT = 14.0
# Abstand einer Tabellenzeile zur Trennlinie darüber/darunter (Original: 4pt).
CELL_VPAD = 2.0
# Siehe TOPPADDING/BOTTOMPADDING in render_table.
VPAD_SHIFT = 0.66
# Siehe ISBN-TOPPADDING in render_table.
ISBN_VSHIFT = 1.278

STYLES = getSampleStyleSheet()
# Abstände bringen die Stile nicht mit: Zwischen zwei Blöcken steht ein eigener
# Abstand (ABSATZ, UEBERSCHRIFT_ABSTAND, ABSCHNITT_ABSTAND unten; Vorgabe vom
# 2026-12-10).
INTRO_STYLE = ParagraphStyle(
    "Intro", parent=STYLES["Normal"], fontName=BODY_FONT, fontSize=10, leading=12.5,
    textColor=colors.black,
)
SECTION_STYLE = ParagraphStyle(
    "Abschnitt", parent=STYLES["Heading2"], fontName="Helvetica-Bold", fontSize=16,
    textColor=ACCENT_COLOR, spaceBefore=0, spaceAfter=0, leading=19,
)
EMPTY_STYLE = ParagraphStyle("Leer", parent=STYLES["Normal"], fontSize=9, textColor=GREY)
# Schriftgröße wie die Fließtexte ("Die folgenden Bücher können …") in den
# offiziellen IServ-Jahrgangslisten: Helvetica 10 pt. Deren Zeilenabstand
# (9,25 pt) ist aber so eng, dass Unter- und Oberlängen sich fast berühren.
# 12,2 pt: vertikale Lücke zwischen dem tiefsten Punkt einer Zeile (g, -220)
# und dem höchsten der nächsten (Ä, 901) = 12,2 - 11,21 = ~0,9 pt, also etwa
# die mittlere horizontale Lücke zwischen zwei Buchstaben bei 10 pt
# (gerendert gemessen 2026-09-16: ~0,9 pt über a-z, A-Z, äöü, ÄÖÜ, ß).
CONFIRM_STYLE = ParagraphStyle(
    "Bestaetigung", parent=STYLES["Normal"], fontName=BODY_FONT, fontSize=10, leading=12.2,
    alignment=TA_JUSTIFY,
)
SIGNATURE_LABEL_STYLE = ParagraphStyle(
    "SignaturLabel", parent=STYLES["Normal"], fontName=BODY_FONT, fontSize=8, leading=10,
)
# Cap-Height (Höhe eines Großbuchstabens) — Helvetica laut AFM: 718/1000 der
# Schriftgröße.
VERSALHOEHE = 0.718
CONFIRM_CAP_HEIGHT = CONFIRM_STYLE.fontSize * VERSALHOEHE
# Unterer Rand des Fließtext-Rahmens: Über der Fußzeile bleibt eine Zeile
# normaler Text frei (Vorgabe vom 2026-12-11, vorher fest 18 mm). Gemessen wie
# die übrigen sichtbaren Abstände: von der tiefsten Grundlinie im Rahmen bis
# zur Oberkante der Großbuchstaben von „Seite n von N“ zwei Zeilenabstände
# des Bestätigungstexts weniger seiner Versalhöhe - so weit wie zwei Zeilen
# mit einer Leerzeile dazwischen. Die tiefste Grundlinie ist die von „Ort,
# Datum“ unter der Unterschriftslinie, die unten am Rahmen hängt (siehe
# BottomAnchor): Leerraum des einzeiligen Paragraphs unter seiner Grundlinie
# = leading - fontSize.
BOTTOM_MARGIN = (
    FOOTER_PAGE_BASELINE + FOOTER_SIZE * VERSALHOEHE
    + 2 * CONFIRM_STYLE.leading - CONFIRM_CAP_HEIGHT
    - (SIGNATURE_LABEL_STYLE.leading - SIGNATURE_LABEL_STYLE.fontSize)
)
# Durchmesser der Ankreuzkreise vor dem Bestätigungstext: 1,5-mal die
# Versalhöhe der Textzeile daneben (siehe ConfirmationBlock).
CHECKBOX_SIZE = 1.5 * CONFIRM_CAP_HEIGHT
# Höhe der Kästchenmitte über der Grundlinie der ersten Textzeile: die
# optische Mitte gemischten Texts, halb zwischen der Mitte der Kleinbuchstaben
# (x-Höhe, Helvetica laut AFM 523/1000) und der der Großbuchstaben. Die Mitte
# des Zeilenabstands läge sichtbar zu hoch: unter der Grundlinie ist mehr
# Leerraum als über den Großbuchstaben.
XHOEHE = 0.523
KAESTCHEN_MITTE = CONFIRM_STYLE.fontSize * (XHOEHE + VERSALHOEHE) / 4
# Freier Platz über den Unterschriftslinien für die handschriftliche
# Unterschrift: zwei Zeilen im Zeilenabstand des Bestätigungstexts (Vorgabe
# vom 2026-12-11, nach Versuchen mit drei und 2,5 Zeilen).
SIGNATURE_LINE_HEIGHT = 2 * CONFIRM_STYLE.leading

# Umbrechende Spalten (Jahrgang, Titel, Verlag, Fach) sind Paragraphs; alle
# anderen bleiben Klartext in exakt passend berechneten Breiten (siehe
# render_table). splitLongWords=0
# verhindert, dass reportlab ein Wort mitten im Zeichen umbricht, wenn die
# zugewiesene Breite durch Rundung minimal knapper ist als das Wort selbst
# (beobachtet 2026-08-18, "Westermann" bei Erdkunde) — ein Wort, das nicht
# passt, läuft dann lieber minimal über, statt aufgetrennt zu werden.
CELL_STYLE = ParagraphStyle(
    "Zelle", parent=STYLES["Normal"], fontName=BODY_FONT, fontSize=CELL_FONT_SIZE, leading=11.5,
    splitLongWords=0,
)


# Sichtbare Abstände (Vorgabe vom 2026-12-10): gemessen von der Grundlinie der
# letzten Zeile eines Blocks bis zur Oberkante der Großbuchstaben des nächsten.
# Was ein Block über und unter seiner Schrift an Luft mitbringt, ziehen die
# Abstände ab, damit gleiche Übergänge gleich aussehen, egal welche Schrift folgt.
def luft_oben(stil: ParagraphStyle) -> float:
    """Von der Oberkante eines Absatzes bis zu der seiner Großbuchstaben:
    reportlab setzt die erste Grundlinie eine Schriftgröße tief."""
    return stil.fontSize * (1 - VERSALHOEHE)


def luft_unten(stil: ParagraphStyle) -> float:
    """Von der Grundlinie der letzten Zeile eines Absatzes bis zu seiner Unterkante."""
    return stil.leading - stil.fontSize


# Dasselbe für Tabellen: Kopfschrift unter der Oberkante, Grundlinie der letzten
# Zeile über der Unterkante (beide 4,16 pt, siehe VPAD_SHIFT in render_table).
TABELLE_LUFT_OBEN = CELL_VPAD - VPAD_SHIFT + CELL_FONT_SIZE * (1 - VERSALHOEHE)
TABELLE_LUFT_UNTEN = CELL_VPAD + VPAD_SHIFT + luft_unten(CELL_STYLE)

# Die Abstände, sichtbar gemessen.
# Absätze eines Texts: eine halbe Leerzeile (ABSATZ, je Stil leading / 2).
# Überschrift bis Kopf ihrer Tabelle: wie in der IServ-Liste ("Jahrgang 10",
# Seite 2, 2026-12-01 ausgemessen: Oberkante Tabellenkopf 21,8 pt unter der
# der Überschrift).
UEBERSCHRIFT_ABSTAND = luft_unten(SECTION_STYLE) + 3 * mm - 5.4 + TABELLE_LUFT_OBEN
# Nach der Einleitung und nach jeder Tabelle bis zum Nächsten (Überschrift,
# Bestätigung): wie Text → Überschrift in der IServ-Liste ("Jahrgang 11",
# mit pdfplumber ausgemessen), auch unter Tabellen. Enger wird er nie, auch
# nicht auf knappen Seiten.
ABSCHNITT_ABSTAND = 17.07
# Erklärzeilen der Sternchen unter einer Tabelle ("* auch für Chemie"): in der
# Schriftgröße der ISBN, eng untereinander, ohne Linien (Vorgabe 2026-11-10).
ERKLAER_STYLE = ParagraphStyle(
    "Erklaerung", parent=STYLES["Normal"], fontName=BODY_FONT, fontSize=ISBN_FONT_SIZE,
    leading=ISBN_FONT_SIZE * 1.25,
)



WIDTH_EPSILON = 0.5
