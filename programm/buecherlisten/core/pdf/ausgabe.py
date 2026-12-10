"""Fußzeile, Canvas und das Schreiben der PDFs.

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
)

from .listen import (
    FACH_LISTE,
    Listenart,
)
from .masse import (
    BOTTOM_MARGIN,
    CONTENT_WIDTH,
    FOOTER_COLOR,
    FOOTER_FONT,
    FOOTER_INFO_BASELINE,
    FOOTER_PAGE_BASELINE,
    FOOTER_SIZE,
    FRAME_TOP,
    LEFT_MARGIN,
    PAGE_H,
    RIGHT_EDGE,
    RIGHT_MARGIN,
    SCHOOL_CITY,
    SCHOOL_NAME,
)
from .story import (
    subject_story,
)


def footer_context(
    subject_or_label: str, schoolyear_name: str, *,
    school_name: str | None = None, school_city: str | None = None,
) -> str:
    """Rechtsbündiger Fußzeilentext, Wort für Wort wie im Original-PDF
    aufgebaut ("<Schule>, <Ort> – Bücherliste <Kontext> (Schuljahr 26/27)") —
    nur der Kontext ist hier das Fach bzw. "Fächer" statt "Jahrgang X".

    Schule und Ort kommen aus der Ausleihe-API (``GET /school/address``); ohne
    Angabe bleibt es bei SCHOOL_NAME/SCHOOL_CITY."""
    return (
        f"{school_name or SCHOOL_NAME}, {school_city or SCHOOL_CITY} – "
        f"Bücherliste {subject_or_label} ({schoolyear_name})"
    )


def make_footer(
    center_text: str, *, page_offset_holder: list | None = None, blank_pages: set[int] | None = None,
    quelle: str | None = None,
) -> Callable[[Canvas, BaseDocTemplate], None]:
    """onPage-Callback: Fußzeile wie in den offiziellen IServ-Bücherlisten.

    Gezeichnet wird hier noch nichts — die Fußzeile nennt "Seite n von N", und
    N steht erst fest, wenn das Dokument fertig gesetzt ist. Der Callback legt
    darum nur die Angaben der aktuellen Seite auf dem Canvas ab; `FooterCanvas`
    zeichnet sie am Ende des Builds nach (siehe dort).

    `page_offset_holder` ist ein einelementiger mutabler Fach-eigener
    Zwischenspeicher (`[None]`): wird beim ersten Aufruf mit der aktuellen
    (dokumentweiten) `doc.page` belegt, sodass die angezeigte Seitenzahl für
    dieses Fach wieder bei 1 beginnt, statt über das gesamte kombinierte PDF
    durchzuzählen (siehe write_combined_confirmation_pdf).

    `blank_pages` (--duplex) listet die von `_PadToEvenPages` erzwungenen
    Leerseiten dieses Dokuments — auf ihnen wird gar nichts gezeichnet, auch
    keine Fußzeile, damit sie beim doppelseitigen Druck wirklich komplett
    leer (weiß) bleiben.

    `quelle` (z. B. iserv_quelle()) steht unten links; "Erstellt: <Datum>"
    rückt dann eine Zeile höher (siehe draw_footer)."""
    generated = datetime.now().strftime("%d.%m.%Y")

    def _draw(c: Canvas, doc: BaseDocTemplate) -> None:
        if blank_pages is not None and doc.page in blank_pages:
            return
        if page_offset_holder is not None:
            if page_offset_holder[0] is None:
                page_offset_holder[0] = doc.page
            page_num = doc.page - page_offset_holder[0] + 1
        else:
            page_num = doc.page
        # Gruppenschlüssel für "von N": im kombinierten Bestätigungs-PDF zählt
        # jedes Fach eigenständig, und dort ist center_text je Fach verschieden.
        c._footer_spec = (center_text, page_num, generated, quelle)

    return _draw


def draw_footer(
    c: Canvas, page_num: int, total_pages: int, center_text: str, generated: str,
    quelle: str | None = None,
) -> None:
    """Zeichnet die zweizeilige Fußzeile an den aus dem Original übernommenen
    absoluten Grundlinien (FOOTER_PAGE_BASELINE / FOOTER_INFO_BASELINE).

    Mit ``quelle`` steht links unten die Quelle und "Erstellt: <Datum>" eine
    Zeile darüber, neben "Seite n von N" (Vorgabe vom 2026-11-10)."""
    c.saveState()
    c.setFillColor(FOOTER_COLOR)
    c.setFont(FOOTER_FONT, FOOTER_SIZE)
    c.drawRightString(RIGHT_EDGE, FOOTER_PAGE_BASELINE, f"Seite {page_num} von {total_pages}")
    if quelle:
        c.drawString(LEFT_MARGIN, FOOTER_PAGE_BASELINE, f"Erstellt: {generated}")
        c.drawString(LEFT_MARGIN, FOOTER_INFO_BASELINE, quelle)
    else:
        c.drawString(LEFT_MARGIN, FOOTER_INFO_BASELINE, f"Erstellt: {generated}")
    c.drawRightString(RIGHT_EDGE, FOOTER_INFO_BASELINE, center_text)
    c.restoreState()


class FooterCanvas(Canvas):
    """Canvas, der die Fußzeilen erst nach dem Setzen des Dokuments zeichnet.

    Nötig für "Seite n von N": die Gesamtseitenzahl ist während des Builds noch
    unbekannt. Jede Seite wird darum zunächst zwischengespeichert; `save()`
    stellt sie einzeln wieder her, zeichnet die Fußzeile (jetzt mit bekanntem
    N) und gibt sie erst dann aus.

    N ist die Seitenzahl der jeweiligen Fußzeilen-Gruppe (`center_text`), damit
    im kombinierten Bestätigungs-PDF jedes Fach für sich zählt. Seiten ohne
    hinterlegte Angaben (`--duplex`-Leerseiten) bleiben leer und zählen nicht
    mit."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_states: list[dict] = []
        self._footer_specs: list[tuple | None] = []
        self._footer_spec: tuple | None = None

    def showPage(self) -> None:
        self._footer_specs.append(self._footer_spec)
        self._footer_spec = None
        self._saved_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        # Lokale Kopien: __dict__.update() unten überschreibt die Attribute
        # mit dem Stand der jeweiligen Seite.
        states, specs = self._saved_states, self._footer_specs
        totals: dict[str, int] = {}
        for spec in specs:
            if spec is not None:
                totals[spec[0]] = max(totals.get(spec[0], 0), spec[1])
        for state, spec in zip(states, specs, strict=True):
            self.__dict__.update(state)
            if spec is not None:
                center_text, page_num, generated, quelle = spec
                draw_footer(self, page_num, totals[center_text], center_text, generated, quelle)
            super().showPage()
        super().save()


def _ziel(path: str | Path | BinaryIO) -> str | BinaryIO:
    return path if hasattr(path, "write") else str(path)  # type: ignore[return-value]


def write_pdf(
    path: str | Path | BinaryIO, story: list, title: str, footer_center: str, *,
    blank_pages: set[int] | None = None, quelle: str | None = None,
) -> None:
    # BaseDocTemplate statt SimpleDocTemplate: dessen Frame hat 6pt Innenrand,
    # der den Inhalt gegenüber den Seitenrändern verschiebt. Hier soll der Text
    # exakt auf LEFT_MARGIN/RIGHT_EDGE sitzen → Frame-Padding auf 0.
    doc = BaseDocTemplate(
        _ziel(path),
        pagesize=A4,
        leftMargin=LEFT_MARGIN,
        rightMargin=RIGHT_MARGIN,
        topMargin=PAGE_H - FRAME_TOP,
        bottomMargin=BOTTOM_MARGIN,
        title=title,
    )
    frame = Frame(
        LEFT_MARGIN, BOTTOM_MARGIN, CONTENT_WIDTH, FRAME_TOP - BOTTOM_MARGIN,
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="content",
    )
    doc.addPageTemplates(
        [PageTemplate(id="fach", frames=[frame],
                      onPage=make_footer(footer_center, blank_pages=blank_pages, quelle=quelle))]
    )
    doc.build(story, canvasmaker=FooterCanvas)


def write_je_fach_pdf(
    path: str | Path | BinaryIO, subjects: list[str], schoolyear_name: str,
    story_fuer: Callable[[int, str, set[int]], list], *, title: str,
    school_name: str | None = None, school_city: str | None = None, quelle: str | None = None,
) -> None:
    """Ein PDF mit mehreren Fächern, in dem jedes Fach seine Seiten selbst zählt.

    Je Fach ein eigenes PageTemplate: die Seitenzahl beginnt je Fach bei 1,
    und die Fußzeile nennt das jeweilige Fach statt "Fächer". ``story_fuer``
    bekommt Index, Fach und die gemeinsame Menge der Leerseiten und liefert
    die Story dieses Fachs.
    """
    doc = BaseDocTemplate(
        _ziel(path), pagesize=A4, leftMargin=LEFT_MARGIN, rightMargin=RIGHT_MARGIN,
        topMargin=PAGE_H - FRAME_TOP, bottomMargin=BOTTOM_MARGIN, title=title,
    )
    # Eine gemeinsame blank_pages-Menge über das ganze (kombinierte) Dokument
    # hinweg — Seitenzahlen sind dokumentweit eindeutig, auch über die
    # per-Fach-PageTemplates hinweg, daher genügt ein einziges Set.
    blank_pages: set[int] = set()
    templates = []
    story: list = []
    for i, subject in enumerate(subjects):
        frame = Frame(
            LEFT_MARGIN, BOTTOM_MARGIN, CONTENT_WIDTH, FRAME_TOP - BOTTOM_MARGIN,
            leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id=f"content-{i}",
        )
        footer_center = footer_context(
            subject, schoolyear_name, school_name=school_name, school_city=school_city,
        )
        template_id = f"fach-{i}"
        templates.append(
            PageTemplate(
                id=template_id, frames=[frame],
                onPage=make_footer(footer_center, page_offset_holder=[None],
                                   blank_pages=blank_pages, quelle=quelle),
            )
        )
        if i > 0:
            story.append(NextPageTemplate(template_id))
            story.append(PageBreak())
        story.extend(story_fuer(i, subject, blank_pages))
    doc.addPageTemplates(templates)
    doc.build(story, canvasmaker=FooterCanvas)


def write_combined_confirmation_pdf(
    path: str | Path | BinaryIO, subjects: list[str], by_subject: dict[str, dict[str, list[dict]]],
    schoolyear_name: str, *, fkl_map: dict[str, str], kollegium_map: dict[str, str], title: str,
    duplex: bool = False, page_counts: list[int] | None = None,
    return_by: str | None = None, return_to: str | None = None,
    school_name: str | None = None, school_city: str | None = None, quelle: str | None = None,
    art: Listenart = FACH_LISTE,
) -> None:
    """Wie write_pdf, aber ein eigenes PageTemplate je Fach: mit --confirmation
    soll die Seitenzahl je Fach wieder bei 1 beginnen und die Fußzeile das
    jeweilige Fach statt "Fächer" nennen (Bestätigungs-Vorlage ist pro Fach an
    eine reale Person adressiert, da wirkt eine durchlaufende Gesamt-
    Seitenzahl/"Fächer"-Fußzeile über das ganze Dokument fehl am Platz)."""
    def story_fuer(i: int, subject: str, blank_pages: set[int]) -> list:
        return subject_story(
            subject, by_subject[subject], schoolyear_name,
            confirmation=True, fkl_map=fkl_map, kollegium_map=kollegium_map, duplex=duplex,
            blank_pages=blank_pages,
            confirmation_page_count=page_counts[i] if page_counts else None,
            return_by=return_by, return_to=return_to, art=art,
        )

    write_je_fach_pdf(path, subjects, schoolyear_name, story_fuer, title=title,
                      school_name=school_name, school_city=school_city, quelle=quelle)


def sanitize_filename(name: str) -> str:
    return name.replace("/", "-")
