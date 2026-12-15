"""Die Flowables: Kopf, Bestätigungsblock, Seiten- und Lückenmarken.

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

import math
from collections.abc import Callable

from reportlab.lib import colors
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    Paragraph,
    Table,
    TableStyle,
)

from .masse import (
    BOTTOM_MARGIN,
    CHECKBOX_SIZE,
    CONFIRM_CAP_HEIGHT,
    CONFIRM_STYLE,
    CONTENT_WIDTH,
    FOOTER_CENTER_X,
    FRAME_TOP,
    HEADER_LABEL_BASELINE,
    HEADER_LABEL_FONT,
    HEADER_LABEL_SIZE,
    HEADER_VALUE_BASELINE,
    HEADER_VALUE_FONT,
    HEADER_VALUE_SIZE,
    HEADING_BLOCK_HEIGHT,
    LEFT_MARGIN,
    MIN_HEADER_BLOCK_GAP,
    RIGHT_EDGE,
    SIGNATUR_SPALT,
    SIGNATURE_LABEL_STYLE,
    SIGNATURE_LINE_HEIGHT,
    TITLE_BASELINE,
    TITLE_FONT,
    TITLE_SIZE,
)
from .texte import (
    buchreihen_beschreibung,
)


class SubjectHeading(Flowable):
    """Kopfbereich + Überschrift an den exakten Positionen des Originals.

    Die drei Textzeilen werden **absolut** auf der Seite gezeichnet (Baselines
    und x-Kanten aus der offiziellen IServ-Bücherliste ausgemessen), nicht im
    normalen Textfluss positioniert. Der Flowable reserviert im Fluss nur die
    Höhe des Blocks, damit der Einleitungstext darunter beginnt.
    """

    def __init__(
        self, schoolyear_name: str, subject: str, *, confirm_value: str | None = None,
        return_by: str | None = None, return_to: str | None = None,
    ) -> None:
        super().__init__()
        self.schoolyear_name = schoolyear_name
        self.subject = subject
        self.confirm_value = confirm_value
        self.return_by = return_by
        self.return_to = return_to
        self.width = CONTENT_WIDTH
        self.height = HEADING_BLOCK_HEIGHT

    def _return_columns(self) -> list[tuple[str, str]]:
        """Spalten des Rückgabe-Blocks als (Label, Wert)-Paare.

        "Rückgabe" gehört immer zum ersten vorhandenen Wert: mit Datum heißen
        die Labels "Rückgabe bis" / "an", fehlt das Datum, steht über dem
        Kürzel "Rückgabe an". Fehlt ein Wert, entfällt seine Spalte ganz."""
        columns: list[tuple[str, str]] = []
        if self.return_by:
            columns.append(("Rückgabe bis", self.return_by))
        if self.return_to:
            columns.append(("an" if self.return_by else "Rückgabe an", self.return_to))
        return columns

    def _draw_middle_blocks(self, c: Canvas, dx: float, dy: float) -> None:
        """"Auszufüllen durch" und Rückgabe-Angaben zwischen den Rand-Spalten.

        Beide stehen auf denselben beiden Grundlinien wie "Liste für"/
        <Schuljahr> links und "gültig für"/<Fach> rechts: Label in der kleinen,
        Wert in der großen Kopf-Schrift, Label jeweils mittig über seinem Wert.
        Die vier Teile (links, Bestätigung, Rückgabe, rechts) bekommen
        untereinander denselben Abstand — der nach allen Blockbreiten
        verbleibende Platz wird gleichmäßig auf die drei Lücken verteilt. Wird
        es eng (langer Fachname, langes Datum), schrumpft die große Schrift der
        beiden mittleren Blöcke, bis die Lücken wieder mindestens
        MIN_HEADER_BLOCK_GAP breit sind.

        Der Rückgabe-Block selbst besteht aus bis zu zwei Spalten (Datum,
        Kürzel), die untereinander nur zwei Leerzeichen der großen Schrift
        Abstand halten — sie gehören sichtbar zusammen.

        Ohne Rückgabe-Angaben bleibt die Bestätigung wie bisher mittig auf der
        Seite (unveränderte Ausgabe für Läufe ohne --return-by/--return-to)."""
        # Nur aufgerufen, wenn confirm_value gesetzt ist (siehe draw()).
        blocks: list[list[tuple[str, str]]] = [[("Auszufüllen durch", self.confirm_value or "")]]
        return_columns = self._return_columns()
        if not return_columns:
            self._draw_centered_confirm(c, dx, dy)
            return
        blocks.append(return_columns)

        # Die Rand-Blöcke sind so breit wie ihr breiterer Text (Label oder
        # Wert) — sie sind links- bzw. rechtsbündig gesetzt und rücken nicht.
        left_w = max(
            c.stringWidth("Liste für", HEADER_LABEL_FONT, HEADER_LABEL_SIZE),
            c.stringWidth(self.schoolyear_name, HEADER_VALUE_FONT, HEADER_VALUE_SIZE),
        )
        right_w = max(
            c.stringWidth("gültig für", HEADER_LABEL_FONT, HEADER_LABEL_SIZE),
            c.stringWidth(self.subject, HEADER_VALUE_FONT, HEADER_VALUE_SIZE),
        )

        value_fs = HEADER_VALUE_SIZE
        while True:
            inner_gap = c.stringWidth("  ", HEADER_VALUE_FONT, value_fs)
            col_widths = [
                [
                    max(
                        c.stringWidth(value, HEADER_VALUE_FONT, value_fs),
                        c.stringWidth(label, HEADER_LABEL_FONT, HEADER_LABEL_SIZE),
                    )
                    for label, value in block
                ]
                for block in blocks
            ]
            block_widths = [
                sum(widths) + inner_gap * (len(widths) - 1) for widths in col_widths
            ]
            gap = (
                CONTENT_WIDTH - left_w - right_w - sum(block_widths)
            ) / (len(blocks) + 1)
            if gap >= MIN_HEADER_BLOCK_GAP or value_fs <= 7.0:
                break
            value_fs -= 0.25

        x = dx + LEFT_MARGIN + left_w
        for block, widths in zip(blocks, col_widths, strict=True):
            x += gap
            for (label, value), col_w in zip(block, widths, strict=True):
                center = x + col_w / 2
                c.setFont(HEADER_LABEL_FONT, HEADER_LABEL_SIZE)
                c.drawCentredString(center, dy + HEADER_LABEL_BASELINE, label)
                c.setFont(HEADER_VALUE_FONT, value_fs)
                c.drawCentredString(center, dy + HEADER_VALUE_BASELINE, value)
                x += col_w + inner_gap
            x -= inner_gap

    def _draw_centered_confirm(self, c: Canvas, dx: float, dy: float) -> None:
        """Nur "Auszufüllen durch" + Kürzel, mittig auf der Seite.

        Wert-Zeile: bei langem Fachnamen + langem Ersatzwert (Fallback: Name
        statt Kürzel) notfalls verkleinern, damit nichts mit den beiden
        Rand-Werten kollidiert (analog Fußzeile)."""
        center_x = dx + FOOTER_CENTER_X

        # Label-Zeile ("Liste für"/"gültig für"-Höhe): kurzer, fester
        # Text — bei den üblichen Fach-/Jahr-Kürzeln links/rechts nie eng.
        c.setFont(HEADER_LABEL_FONT, HEADER_LABEL_SIZE)
        c.drawCentredString(center_x, dy + HEADER_LABEL_BASELINE, "Auszufüllen durch")

        left_val_w = c.stringWidth(
            self.schoolyear_name, HEADER_VALUE_FONT, HEADER_VALUE_SIZE,
        )
        right_val_w = c.stringWidth(self.subject, HEADER_VALUE_FONT, HEADER_VALUE_SIZE)
        left_end = dx + LEFT_MARGIN + left_val_w
        right_start = dx + RIGHT_EDGE - right_val_w
        max_half_width = max(min(center_x - left_end, right_start - center_x) - 6, 10)

        center_fs = HEADER_VALUE_SIZE
        while (
            center_fs > 7.0
            and c.stringWidth(self.confirm_value, HEADER_VALUE_FONT, center_fs) / 2 > max_half_width
        ):
            center_fs -= 0.25

        c.setFont(HEADER_VALUE_FONT, center_fs)
        c.drawCentredString(center_x, dy + HEADER_VALUE_BASELINE, self.confirm_value)

    def draw(self) -> None:
        c = self.canv
        # draw() zeichnet in lokalen Koordinaten — Ursprung auf die absoluten
        # Seitenkoordinaten zurückrechnen, damit der Block unabhängig von
        # seiner Position im Fluss immer exakt gleich sitzt.
        origin_x, origin_y = c.absolutePosition(0, 0)
        dx, dy = -origin_x, -origin_y

        c.saveState()
        c.setFillColor(colors.black)
        c.setFont(HEADER_LABEL_FONT, HEADER_LABEL_SIZE)
        c.drawString(dx + LEFT_MARGIN, dy + HEADER_LABEL_BASELINE, "Liste für")
        c.drawRightString(dx + RIGHT_EDGE, dy + HEADER_LABEL_BASELINE, "gültig für")

        c.setFont(HEADER_VALUE_FONT, HEADER_VALUE_SIZE)
        c.drawString(
            dx + LEFT_MARGIN, dy + HEADER_VALUE_BASELINE,
            self.schoolyear_name,
        )
        c.drawRightString(dx + RIGHT_EDGE, dy + HEADER_VALUE_BASELINE, self.subject)

        if self.confirm_value:
            self._draw_middle_blocks(c, dx, dy)

        c.setFont(TITLE_FONT, TITLE_SIZE)
        c.drawString(dx + LEFT_MARGIN, dy + TITLE_BASELINE, f"Bücherliste {self.subject}")
        c.restoreState()


class ConfirmationBlock(Flowable):
    """Einleitungssatz + drei Ankreuzfelder + Unterschrift-Zeile am Fach-Listenende.

    Einleitungssatz: "Hiermit erkläre ich im Namen der Fachschaft <Fach>, dass
    die ... aufgeführte Bücherliste <Fach>, das heißt ..., für das <Schuljahr>
    ..." (Vorgabe vom 2026-12-01). Oberes Kreuz:
    in der vorliegenden Form genehmigt; darunter eingerückt (das Kästchen bündig
    mit dem Text darüber) ein eigenes Kreuz für die handschriftlich eingetragenen
    weiteren Änderungen für spätere Schuljahre und Rücklagen. Unteres Kreuz:
    nicht genehmigt, die handschriftlichen Änderungen sind beantragt. Die beiden
    äußeren schließen sich aus und sind Kreise (eins von beiden), das innere ist
    ein Zusatz zum oberen und bleibt ein Quadrat, so groß wie ein Kreis an
    Fläche. Fett nur „Bücherliste
    <Fach>“, ISBN, Jahrgänge und Schuljahr im Einleitungssatz sowie
    „genehmigt“ bzw. „nicht … genehmigt“ in den Ankreuzzeilen (Vorgabe vom
    2026-12-11). Fließt normal im Textfluss
    mit — bei kurzen Listen landet der Block dadurch am Ende der Tabellen, bei
    sehr langen ggf. auf einer eigenen Folgeseite.
    """

    # Abstände zwischen einleitendem Satz, den Ankreuzzeilen und dem
    # Unterschriftsfeld: überall der Absatzabstand des Prüfauftrags (halbe
    # Leerzeile).
    INTRO_GAP = CHECKBOX_ROW_GAP = SIGNATURE_GAP = CONFIRM_STYLE.leading / 2
    # Wo der Text einer Ankreuzzeile hinter ihrem Kästchen beginnt.
    TEXT_EINZUG = CHECKBOX_SIZE + 6
    # Ein Kreis füllt sein Quadrat nur zu π/4: damit das Quadrat neben den
    # Kreisen nicht größer wirkt, hat es dieselbe Fläche wie sie.
    QUADRAT = CHECKBOX_SIZE * math.sqrt(math.pi) / 2

    def __init__(
        self, subject: str, schoolyear_name: str, book_count: int, grade_count: int | None = None, *,
        teacher_kuerzel: str | None = None, confirm_page: int | None = None,
    ) -> None:
        super().__init__()
        self.width = CONTENT_WIDTH
        signature_label = f"Unterschrift Fachkonferenzleitung {subject}"
        if teacher_kuerzel:
            signature_label += f" ({teacher_kuerzel})"
        # Verweis auf die Tabelle(n) weiter oben: "oben", solange das Fach nur
        # 1 Seite braucht; "umseitig", wenn die Bestätigung auf Seite 2 des
        # Fachs landet (die Tabelle also komplett auf der vorigen Seite
        # steht); ab Seite 3 "auf den vorliegenden Seiten" (Plural, da
        # mehrere Seiten vorausgehen können).
        if confirm_page is None or confirm_page <= 1:
            location = "oben"
        elif confirm_page == 2:
            location = "umseitig"
        else:
            location = "auf den vorliegenden Seiten"
        # Eine einzelne Buchreihe: Einzahl, sonst Mehrzahl. Der Jahrgang bzw. die Jahrgänge
        # richten sich nach den Jahrgängen dieser einen Buchreihe, nicht nach
        # der Zahl der Buchreihen.
        books_text = buchreihen_beschreibung(book_count, grade_count, fett=True)
        intro_text = (
            f"Hiermit erkläre ich im Namen der Fachschaft {subject}, dass die {location} "
            f"aufgeführte <b>Bücherliste {subject}</b>, das heißt {books_text}, "
            f"für das <b>{schoolyear_name}</b> ..."
        )
        self._intro_par = Paragraph(intro_text, CONFIRM_STYLE)
        _, self._intro_h = self._intro_par.wrap(self.width, 0xFFFFFF)

        # Je Ankreuzzeile der Einzug ihres Kästchens, ob es ein Kreis ist, und
        # ihr Absatz. Die Zeile für weitere Änderungen hängt am oberen Kreuz:
        # ihr Kästchen beginnt bündig mit dessen Text (``TEXT_EINZUG``).
        self._checkbox_rows = [
            (0.0, True, Paragraph(
                "... in der vorliegenden Form <b>genehmigt</b> wird und an die "
                "Schüler übermittelt werden kann. Mir ist bewusst, dass nachträgliche "
                "Änderungswünsche möglicherweise nicht mehr genehmigt werden.",
                CONFIRM_STYLE,
            )),
            (self.TEXT_EINZUG, False, Paragraph(
                "Des Weiteren beantrage ich weitere Änderungen (für spätere Schuljahre und "
                "Rücklagen), die in Form von handschriftlichen Anmerkungen eingetragen sind.",
                CONFIRM_STYLE,
            )),
            (0.0, True, Paragraph(
                "... <b>nicht</b> in der vorliegenden Form <b>genehmigt</b> wird und ich für das "
                f"{schoolyear_name} eine Änderung um die handschriftlichen "
                "Anmerkungen (Durchstreichungen, Eintragungen neuer Buchreihen und "
                "Jahrgänge, …) beantrage.",
                CONFIRM_STYLE,
            )),
        ]
        self._checkbox_heights = [
            par.wrap(self.width - einzug - self.TEXT_EINZUG, 0xFFFFFF)[1]
            for einzug, _, par in self._checkbox_rows
        ]
        checkbox_block_h = (
            sum(max(h, CHECKBOX_SIZE) for h in self._checkbox_heights)
            + self.CHECKBOX_ROW_GAP * (len(self._checkbox_rows) - 1)
        )

        # Linke Hälfte: "Ort, Datum" mit einer Linie. Rechte Hälfte:
        # "Unterschrift Fachkonferenzleitung <Fach>" mit einer eigenen Linie.
        # Eine leere Spalter dazwischen (ohne Linie) sorgt für einen
        # sichtbaren Spalt zwischen den beiden Linien.
        sig_col_w = (self.width - SIGNATUR_SPALT) / 2
        self._sig_table = Table(
            [
                ["", "", ""],
                [
                    Paragraph("Ort, Datum", SIGNATURE_LABEL_STYLE),
                    "",
                    Paragraph(signature_label, SIGNATURE_LABEL_STYLE),
                ],
            ],
            colWidths=[sig_col_w, SIGNATUR_SPALT, sig_col_w],
            rowHeights=[SIGNATURE_LINE_HEIGHT, None],
        )
        self._sig_table.setStyle(TableStyle([
            ("LINEABOVE", (0, 1), (0, 1), 0.75, colors.black),
            ("LINEABOVE", (2, 1), (2, 1), 0.75, colors.black),
            ("TOPPADDING", (0, 1), (-1, 1), 2.0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, 0), 0),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ]))
        _, self._sig_h = self._sig_table.wrap(self.width, 0xFFFFFF)
        self.height = self._intro_h + self.INTRO_GAP + checkbox_block_h + self.SIGNATURE_GAP + self._sig_h

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        c.setLineWidth(0.75)
        c.setStrokeColor(colors.black)
        self._intro_par.drawOn(c, 0, self.height - self._intro_h)
        y = self.height - self._intro_h - self.INTRO_GAP
        for (einzug, rund, par), par_h in zip(self._checkbox_rows, self._checkbox_heights,
                                              strict=True):
            row_h = max(par_h, CHECKBOX_SIZE)
            # Oben bündig mit der sichtbaren Oberkante des Absatzes, der
            # Versalhöhe seiner ersten Zeile; nach unten so groß wie
            # CHECKBOX_SIZE. reportlab setzt die erste Grundlinie fontSize
            # unter die Paragraph-Oberkante (rl_config
            # paraFontSizeHeightOffset=1, siehe Paragraph.drawPara).
            box_top = y - CONFIRM_STYLE.fontSize + CONFIRM_CAP_HEIGHT
            # Beide Formen haben ihre Mitte auf derselben Höhe; der Kreis füllt
            # CHECKBOX_SIZE aus, das kleinere Quadrat beginnt links am Einzug.
            mitte = box_top - CHECKBOX_SIZE / 2
            if rund:
                c.circle(einzug + CHECKBOX_SIZE / 2, mitte, CHECKBOX_SIZE / 2)
            else:
                c.rect(einzug, mitte - self.QUADRAT / 2, self.QUADRAT, self.QUADRAT)
            par.drawOn(c, einzug + self.TEXT_EINZUG, y - par_h)
            y -= row_h + self.CHECKBOX_ROW_GAP
        self._sig_table.drawOn(c, 0, 0)
        c.restoreState()


class BottomAnchor(Flowable):
    """Drückt `inner` an das untere Ende des verbleibenden Frame-Bereichs.

    Beansprucht immer die komplette auf der aktuellen Seite noch verfügbare
    Höhe (statt nur die eigene Inhaltshöhe), sodass `inner` beim Zeichnen
    unten in dieser Fläche landet — also direkt über der Fußzeile, egal wie
    viel Text/Tabellen vorher im Frame stehen. Passt `inner` nicht mehr auf
    die aktuelle Seite, wird der komplette Block (reportlab-Standardverhalten
    für nicht teilbare Flowables) auf die nächste Seite verschoben, wo er
    dann entsprechend am unteren Rand der neuen, leeren Fläche sitzt.
    """

    def __init__(self, inner: Flowable) -> None:
        super().__init__()
        self.inner = inner

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        _, inner_h = self.inner.wrap(availWidth, availHeight)
        self._inner_h = inner_h
        # Passt inner nicht in den Rest der aktuellen Seite: mehr Höhe
        # melden, als zur Verfügung steht, damit reportlab den gesamten Block
        # auf die nächste Seite verschiebt statt ihn hier abzuschneiden.
        self.height = availHeight if inner_h <= availHeight else availHeight + inner_h
        return availWidth, self.height

    def draw(self) -> None:
        self.inner.drawOn(self.canv, 0, 0)


class _RecordPage(Flowable):
    """Nullgroßes Flowable: merkt sich beim Layout die Seitenzahl an dieser
    Stelle im Textfluss (in `holder[0]`) — Grundlage für `_PadToEvenPages`.

    `_ZEROSIZE` weist reportlabs Frame an, `wrap()` auch dann noch
    aufzurufen, wenn im Frame kein Platz mehr übrig ist (z.B. weil ein
    vorangehendes `BottomAnchor` bereits die komplette Resthöhe der Seite für
    sich beansprucht hat) — ohne das würde Frame._add() bei Resthöhe 0 sofort
    (ohne wrap()-Aufruf) auf die nächste Seite ausweichen, und die hier
    gemessene Seitenzahl wäre dann schon die der falschen, nächsten Seite."""

    _ZEROSIZE = 1

    def __init__(self, holder: list) -> None:
        super().__init__()
        self.width = self.height = 0
        self.holder = holder

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.holder[0] = self.canv.getPageNumber()
        return 0, 0

    def draw(self) -> None:
        pass


class _PadToEvenPages(Flowable):
    """Erzwingt eine zusätzliche Leerseite, wenn das Fach seit dem
    zugehörigen `_RecordPage` eine ungerade Seitenzahl belegt (--duplex: jedes
    Fach soll mit gerader Seitenzahl enden, damit beim doppelseitigen Druck
    kein Fach auf der Rückseite eines anderen beginnt).

    Nutzt denselben Trick wie `BottomAnchor`: mehr Höhe melden, als auf der
    aktuellen Seite noch verfügbar ist, damit reportlab dieses (unsichtbare)
    Flowable auf eine neue, sonst leere Seite verschiebt.

    `blank_pages`, falls übergeben, wird um die Seitenzahl der so erzwungenen
    Leerseite ergänzt — `make_footer()` lässt deren Fußzeile dadurch weg,
    damit die Seite wirklich komplett leer bleibt (weißes Blatt, keine
    Kopf-/Fußzeile), wie es für doppelseitigen Druck erwartet wird.

    `_ZEROSIZE` (siehe `_RecordPage`) ist hier essenziell: ohne sie würde
    reportlab bei Resthöhe 0 (typischer Fall direkt nach `BottomAnchor`)
    automatisch und ungefragt eine neue Seite beginnen, bevor `wrap()`
    überhaupt zum Zuge kommt — die Entscheidung "muss gepolstert werden"
    fiele dann immer auf der bereits (fälschlich) neuen Seite, nie auf der
    tatsächlich letzten Inhaltsseite."""

    _ZEROSIZE = 1

    def __init__(self, start_page_holder: list, blank_pages: set[int] | None = None) -> None:
        super().__init__()
        self.width = self.height = 0
        self.start_page_holder = start_page_holder
        self.blank_pages = blank_pages

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        current_page = self.canv.getPageNumber()
        pages_used = current_page - self.start_page_holder[0] + 1
        if pages_used % 2 == 1:
            if self.blank_pages is not None:
                self.blank_pages.add(current_page + 1)
            return availWidth, availHeight + 1
        return 0, 0

    def draw(self) -> None:
        pass


class _RecordEndPage(Flowable):
    """Nullgroßes Flowable (siehe `_RecordPage`): merkt sich am Fach-Ende die
    aktuelle Seitenzahl in `results[index]`, ohne — anders als
    `_PadToEvenPages` — je eine Leerseite zu erzwingen. Grundlage für den
    Messlauf hinter `--duplex-if-needed` (`measure_subject_pages()`): dort
    soll nur die *natürliche* Seitenzahl je Fach ermittelt werden.

    Braucht `_ZEROSIZE` aus demselben Grund wie `_PadToEvenPages`: ohne sie
    würde reportlab bei Resthöhe 0 (typisch direkt nach `BottomAnchor`) schon
    selbst auf eine neue Seite wechseln, bevor `wrap()` aufgerufen wird — die
    hier gemessene Seitenzahl wäre dann um eins zu hoch."""

    _ZEROSIZE = 1

    def __init__(self, start_page_holder: list, results: list[int], index: int) -> None:
        super().__init__()
        self.width = self.height = 0
        self.start_page_holder = start_page_holder
        self.results = results
        self.index = index

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        current_page = self.canv.getPageNumber()
        self.results[self.index] = current_page - self.start_page_holder[0] + 1
        return 0, 0

    def draw(self) -> None:
        pass


class _Abstand(Flowable):
    """Ein Abstand zwischen zwei Blöcken (Vorgabe vom 2026-12-10). Oben auf einer
    Seite fällt er weg, wie der Abstand vor einer Überschrift; reicht die Seite
    nicht mehr, endet er mit ihr. ``gekappt`` sagt, dass er dabei kleiner
    geworden ist, als verlangt. ``rolle``: ``"leih"`` bzw. ``"kauf"`` für den
    Abstand unter diesen Tabellen, zu dem mit Bestätigung der Leerraum für
    handschriftliche Ergänzungen kommt (``extra``, Vorgabe vom 2026-12-05).

    Nicht in ein KeepTogether: Das misst mit unbegrenzter Höhe, der Abstand hielte
    sich dort immer für oben auf einer Seite."""

    # Auch bei Resthöhe 0 wrap() aufrufen (siehe _RecordPage); sonst schöbe
    # reportlab den Abstand auf die nächste Seite.
    _ZEROSIZE = 1

    def __init__(self, hoehe: float, rolle: str | None = None, extra: float = 0.0) -> None:
        super().__init__()
        self.width = 0
        self.hoehe = hoehe + extra
        self.rolle = rolle
        self.extra = extra
        self.gekappt = False

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        oben = availHeight >= FRAME_TOP - BOTTOM_MARGIN - 0.01
        self.gekappt = not oben and self.hoehe > availHeight
        self.height = 0.0 if oben else max(0.0, min(self.hoehe, availHeight))
        return 0, self.height

    def draw(self) -> None:
        pass


class _NeueSeite(Flowable):
    """Beginnt eine neue Seite, wenn der Textfluss nicht ohnehin oben auf einer
    steht: Die folgende Tabelle beginnt samt Überschrift oben auf der nächsten
    Seite, auch wenn sie noch auf diese passte (Bestätigung, Vorgabe vom
    2026-12-10). Wie `BottomAnchor`: Ist die Seite nicht leer, meldet es mehr
    Höhe, als da ist, und reportlab setzt es auf die nächste, wo es nichts wiegt."""

    _ZEROSIZE = 1

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        oben = availHeight >= FRAME_TOP - BOTTOM_MARGIN - 0.01
        self.height = 0 if oben else availHeight + 1
        return 0, self.height

    def draw(self) -> None:
        pass


class _Marke(Flowable):
    """Nullgroßes Flowable (siehe `_RecordPage`): merkt sich in `orte[name]`, auf
    welcher Seite der Textfluss an dieser Stelle steht. Hinter einer Überschrift
    verrät es, auf welcher Seite die Tabelle beginnt."""

    _ZEROSIZE = 1

    def __init__(self, orte: dict, name: str) -> None:
        super().__init__()
        self.width = self.height = 0
        self.orte = orte
        self.name = name

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.orte[self.name] = self.canv.getPageNumber()
        return 0, 0

    def draw(self) -> None:
        pass


class _RecordFree(Flowable):
    """Nullgroßes Flowable (siehe `_RecordPage`): merkt sich in `holder[0]`,
    wie viel Höhe auf der Seite an dieser Stelle noch frei ist, abzüglich
    ``abzug`` (der Bestätigungsblock, der unten auf dieser Seite noch Platz
    braucht)."""

    _ZEROSIZE = 1

    def __init__(self, holder: list, abzug: float = 0.0) -> None:
        super().__init__()
        self.width = self.height = 0
        self.holder = holder
        self.abzug = abzug

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.holder[0] = availHeight - self.abzug
        return 0, 0

    def draw(self) -> None:
        pass


# Genauigkeit, mit der die Lücke unter den Tabellen gesucht wird, wenn sie sich
# nicht direkt aus dem freien Platz ergibt (Fächer mit mehreren Seiten).
LUECKE_GENAUIGKEIT = 1.0


def _groesste_luecke(passt: Callable[[float], bool], schaetzung: float, *,
                     eine_seite: bool) -> float:
    """Die größte gleiche Lücke unter beiden Tabellen, mit der alles an seiner
    Stelle bleibt (`passt`).

    ``schaetzung`` ist der freie Platz am Ende, auf beide Lücken verteilt. Bei
    einer Seite stehen beide Lücken mit auf ihr, mehr als die Schätzung passt
    also nicht. Sonst kann eine Lücke eine Tabelle auf die nächste Seite
    schieben und dort Platz frei werden lassen; dann wird gesucht."""
    unten, oben = 0.0, FRAME_TOP - BOTTOM_MARGIN
    if schaetzung > 0 and passt(schaetzung):
        if eine_seite:
            return schaetzung
        unten = schaetzung
    while oben - unten > LUECKE_GENAUIGKEIT:
        mitte = (unten + oben) / 2
        if passt(mitte):
            unten = mitte
        else:
            oben = mitte
    return unten


def _strecken(passt: Callable[[float], bool], aktuell: float, *, suchen: bool = False) -> float:
    """Die Lücke bis ans Seitenende (sie endet mit der Seite), wenn dabei alles an
    seiner Stelle bleibt: Das Folgende beginnt dann ohnehin oben auf der nächsten
    Seite. Sonst bleibt sie, wie sie ist; mit ``suchen`` wird sie so groß, wie es
    dann noch geht."""
    oben = FRAME_TOP - BOTTOM_MARGIN
    if aktuell >= oben:
        return aktuell
    if passt(oben):
        return oben
    unten = aktuell + LUECKE_GENAUIGKEIT
    if not suchen or not passt(unten):
        return aktuell
    while oben - unten > LUECKE_GENAUIGKEIT:
        mitte = (unten + oben) / 2
        if passt(mitte):
            unten = mitte
        else:
            oben = mitte
    return unten
