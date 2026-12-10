"""Die Abfolge je Fach: Kopf, Einleitung, Tabellen, Lücken, Bestätigung.

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
)

from buecherlisten.trg_web import find_kollegium_kuerzel, find_mapped_value

from .bausteine import (
    LUECKE_GENAUIGKEIT,
    BottomAnchor,
    ConfirmationBlock,
    SubjectHeading,
    _ausdehnen,
    _bis_seitenende,
    _groesste_luecke,
    _Luecke,
    _luecke_zusatz,
    _Marke,
    _PadToEvenPages,
    _RecordEndPage,
    _RecordFree,
    _RecordPage,
)
from .listen import (
    FACH_LISTE,
    RUECKLAGEN,
    Listenart,
    Spalte,
)
from .masse import (
    BOTTOM_MARGIN,
    CONTENT_WIDTH,
    EMPTY_STYLE,
    FRAME_TOP,
    INTRO_ABSATZ_STYLE,
    INTRO_CONFIRM_STYLE,
    INTRO_PART_STYLE,
    INTRO_STYLE,
    LEFT_MARGIN,
    PAGE_H,
    RIGHT_MARGIN,
    SECTION_STYLE,
)
from .tabelle import (
    leere_tabelle,
    render_table,
)
from .texte import (
    STERNCHEN_HINWEIS,
    _hinweise,
    _pruefauftrag,
    _rueckgabe,
    _sternchen,
    _weiter_sterne,
    buchreihen_beschreibung,
    buchreihen_woerter,
)


def subject_story(
    subject: str, tables: dict[str, list[dict]], schoolyear_name: str, *,
    confirmation: bool = False, fkl_map: dict[str, str] | None = None,
    kollegium_map: dict[str, str] | None = None, duplex: bool = False,
    blank_pages: set[int] | None = None, confirmation_page_count: int | None = None,
    return_by: str | None = None, return_to: str | None = None, art: Listenart = FACH_LISTE,
    luecken: bool = True,
) -> list:
    """Die Story eines Fachs. Eine Tabelle, die sonst über eine Seitengrenze liefe,
    beginnt mit ihrer Überschrift auf der nächsten Seite - aber nur, wenn das Fach
    dadurch nicht mehr Blätter braucht (Vorgabe vom 2026-12-01).

    Mit Bestätigung steht unter den leihbaren und den selbst anzuschaffenden
    Buchreihen Leerraum für handschriftliche Eintragungen (Vorgabe vom 2026-12-05),
    so viel, wie es ohne weitere Seite geht. Die Schritte laufen einmal nacheinander:

    1. Die Ausmusterung hängt unten über dem Unterschriftblock. Die selbst
       anzuschaffenden Buchreihen stehen mittig zwischen den leihbaren und der
       Ausmusterung (ohne diese: dem Unterschriftblock). Was sich nicht gleich
       teilen lässt, bleibt über dem Unterschriftblock, ohne Ausmusterung kommt es
       der Lücke unter den selbst anzuschaffenden Buchreihen zu.
    2. Beginnen die selbst anzuschaffenden Buchreihen nicht oben und liefen sie über
       eine Seitengrenze, wandern sie samt Überschrift auf die nächste Seite, wenn
       das Fach dadurch nicht mehr Seiten braucht.
    3. Dasselbe für die Ausmusterung.
    4. Eine Lücke am Ende einer Seite, auf deren nächster das Folgende ohnehin oben
       beginnt, füllt die Seite. Steht die Tabelle der selbst anzuschaffenden
       Buchreihen oben auf ihrer Seite, füllt die Lücke darunter den Platz bis zur
       Ausmusterung bzw. zur Unterschrift. Keine Lücke schiebt etwas auf eine andere
       Seite.

    Die Abstände werden nach den Schritten 2 und 3 nicht neu verteilt; am Ende kann
    also etwas weniger genau mittig stehen. ``luecken=False`` spart die Suche, wo
    nur die Seitenzahl zählt: Die Lücken ändern sie nie."""
    def bauen(zusammen: frozenset[str], abstaende: tuple[float, float] | None = None, *,
              doppelseitig: bool, leer: set[int] | None, frei: list | None = None,
              orte: dict | None = None) -> list:
        return _fach_story(
            subject, tables, schoolyear_name, confirmation=confirmation, fkl_map=fkl_map,
            kollegium_map=kollegium_map, duplex=doppelseitig, blank_pages=leer,
            confirmation_page_count=confirmation_page_count, return_by=return_by,
            return_to=return_to, art=art, zusammen=zusammen, luecken=abstaende,
            frei=frei, orte=orte)

    def seiten(zusammen: frozenset[str], abstaende: tuple[float, float] | None = None,
               frei: list | None = None, orte: dict | None = None) -> int:
        return _seitenzahl(bauen(zusammen, abstaende, doppelseitig=False, leer=None,
                                 frei=frei, orte=orte))

    mit_luecken = confirmation and luecken
    zusammen: frozenset[str] = frozenset()
    kandidaten = [name for name in ("leih", "kauf", "ausgemustert") if tables.get(name)]
    if mit_luecken:
        # Kauf und Ausmusterung kommen erst nach den Abständen an die Reihe.
        kandidaten = [name for name in kandidaten if name == "leih"]
    if kandidaten:
        beste = seiten(zusammen)
        # Mit nur einer Seite gibt es nichts zu verschieben.
        for name in kandidaten if beste > 1 else ():
            versuch = zusammen | {name}
            if seiten(versuch) <= beste:
                zusammen = versuch
    if not mit_luecken:
        return bauen(zusammen, doppelseitig=duplex, leer=blank_pages)

    frei = [0.0]
    ort0: dict = {}
    grenze = seiten(zusammen, frei=frei, orte=ort0)

    def passt(a: float, b: float, zus: frozenset[str], ort: dict, *,
              mittig: bool = False) -> bool:
        """Mit diesen Lücken bleibt die Seitenzahl und beginnt jede Tabelle auf
        derselben Seite wie in ``ort``. ``mittig``: Die Lücke unter den selbst
        anzuschaffenden Buchreihen bleibt ganz, sonst säße die Tabelle nicht mittig
        zwischen den leihbaren und dem, was danach auf der Seite folgt."""
        neu: dict = {}
        story = bauen(zus, (a, b), doppelseitig=False, leer=None, orte=neu)
        if _seitenzahl(story) > grenze or neu != ort:
            return False
        unter_kauf = [teil for teil in story if isinstance(teil, _Luecke)][1]
        return not (mittig and unter_kauf.gekappt)

    # Schritt 1. Ein Hundertstelpunkt Luft: Genau die Hälfte ließe durch Rundung 1e-13 pt
    # zu wenig für den Bestätigungsblock, der dann auf eine neue Seite rutscht.
    luecke = _groesste_luecke(lambda x: passt(x, x, zusammen, ort0, mittig=True),
                              (frei[0] - _luecke_zusatz(tables)) / 2 - 0.01,
                              eine_seite=grenze == 1)
    abstaende: tuple[float, float] | None = None
    if luecke > 0:
        a = b = luecke
        # Der Rest der Suche (bei mehreren Seiten) wird gleich geteilt.
        seiten(zusammen, (a, b), frei=frei)
        rest = frei[0] - 0.01
        if rest > 0.02 and luecke < FRAME_TOP - BOTTOM_MARGIN - LUECKE_GENAUIGKEIT \
                and passt(a + rest / 2, b + rest / 2, zusammen, ort0, mittig=True):
            a, b = a + rest / 2, b + rest / 2
        abstaende = (a, b)

    # Schritt 2 und 3: erst die selbst anzuschaffenden Buchreihen, dann die Ausmusterung.
    for name in ("kauf", "ausgemustert"):
        if tables.get(name) and seiten(zusammen | {name}, abstaende) <= grenze:
            zusammen = zusammen | {name}

    # Schritt 4.
    if abstaende:
        ort: dict = {}
        seiten(zusammen, abstaende, orte=ort)
        a, b = abstaende
        a = _bis_seitenende(lambda x: passt(x, b, zusammen, ort), a)
        # Steht die Tabelle oben auf ihrer Seite, gibt es nichts zu zentrieren: Die
        # Lücke darunter füllt den Platz bis zur Ausmusterung bzw. zur Unterschrift.
        weiter = _ausdehnen if a >= FRAME_TOP - BOTTOM_MARGIN else _bis_seitenende
        b = weiter(lambda x: passt(a, x, zusammen, ort), b)
        abstaende = (a, b)
    return bauen(zusammen, abstaende, doppelseitig=duplex, leer=blank_pages)


def _seitenzahl(story: list) -> int:
    """Die Seitenzahl einer Fach-Story, probeweise in einen verworfenen Puffer gesetzt."""
    doc = BaseDocTemplate(
        io.BytesIO(), pagesize=A4, leftMargin=LEFT_MARGIN, rightMargin=RIGHT_MARGIN,
        topMargin=PAGE_H - FRAME_TOP, bottomMargin=BOTTOM_MARGIN,
    )
    doc.addPageTemplates([PageTemplate(id="probe", frames=[Frame(
        LEFT_MARGIN, BOTTOM_MARGIN, CONTENT_WIDTH, FRAME_TOP - BOTTOM_MARGIN,
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="probe")])])
    ergebnis = [0]
    halter: list = [None]
    doc.build([_RecordPage(halter), *story, _RecordEndPage(halter, ergebnis, 0)])
    return ergebnis[0]


def _pruefende_lehrkraft(subject: str, fkl_map: dict[str, str] | None,
                         kollegium_map: dict[str, str] | None) -> tuple[str, str | None]:
    """Kopfzeilenwert und Kürzel der Fachleitung für den Prüfauftrag.

    Die Kopfzeile zeigt bevorzugt das Kürzel; ist das nicht auflösbar,
    ersatzweise den Namen, sonst einen Platzhalter (nie komplett leer)."""
    fkl_name = find_mapped_value(fkl_map or {}, subject)
    teacher_kuerzel = find_kollegium_kuerzel(kollegium_map or {}, fkl_name)
    return teacher_kuerzel or fkl_name or "–", teacher_kuerzel


def _jahrgang_anzahl(tables: dict[str, list[dict]]) -> int:
    """Bei genau einem Buch entscheidet die Anzahl seiner Jahrgänge
    (Spalte "klasse", z.B. "5" oder "5, 6") über Singular/Plural."""
    only_row = (tables["leih"] or tables["kauf"])[0]
    # Mit Antragsinformationen stehen auch Kommas im Zusatz („von … bis …“).
    return int(only_row.get("jahrgang_anzahl") or only_row["klasse"].count(",") + 1)


def _einleitung(
    subject: str, schoolyear_name: str, tables: dict[str, list[dict]], *, art: Listenart,
    confirmation: bool, book_count: int, grade_count: int | None,
    return_by: str | None, return_to: str | None, sternchen: bool, mit_ruecklagen: bool,
) -> list:
    """Die Texte vor den Tabellen.

    Mit Prüfauftrag setzt der Blocksatz der Bestätigung den Ton, sonst der
    Einleitungsstil; nach dem letzten Absatz steht der volle Abstand zur
    Tabelle, dazwischen eine halbe Leerzeile."""
    if confirmation:
        # Singular/Plural wie im ConfirmationBlock.
        absaetze = _pruefauftrag(
            escape(subject), escape(schoolyear_name),
            buchreihen_beschreibung(book_count, grade_count),
            _rueckgabe(escape(return_by) if return_by else None,
                       escape(return_to) if return_to else None))
        teil_stil, letzter_stil = INTRO_PART_STYLE, INTRO_CONFIRM_STYLE
    else:
        vorlage = art.einleitung_leer if book_count == 0 and art.einleitung_leer \
            else art.einleitung
        einleitung = vorlage.format(
            name=subject, schuljahr=schoolyear_name, **buchreihen_woerter(book_count))
        absaetze = [einleitung]
        if sternchen:
            # Der Hinweis nur, wenn es Sternchen gibt; als zweiter Absatz.
            absaetze.append(STERNCHEN_HINWEIS)
        teil_stil, letzter_stil = INTRO_ABSATZ_STYLE, INTRO_STYLE
    if art.planung:
        absaetze += _hinweise(subject, tables, ruecklagen=mit_ruecklagen,
                              anmerkung_angaben=art.anmerkung_angaben, pruefen=confirmation)
    return [Paragraph(text, teil_stil) for text in absaetze[:-1]] + [
        Paragraph(absaetze[-1], letzter_stil)]


def _leih_spalten(zeilen: list[dict], art: Listenart, *, confirmation: bool) -> tuple[Spalte, ...]:
    """Rücklagen: die Spalte steht mit Prüfauftrag immer (in den leihbaren und den
    ausgemusterten Buchreihen, in denen eine Rücklage möglich ist), sonst nur
    in einer Tabelle, in der mindestens eine Buchreihe eine hat."""
    if (zeilen and art.planung and confirmation) or any(z.get("ruecklage") for z in zeilen):
        return (*art.spalten, RUECKLAGEN)
    return art.spalten


def _leerer_abschnitt(ueberschrift: str, text: str, *marken: Any, zum_eintragen: bool) -> list:
    """Ein Abschnitt ohne Buchreihe. Mit Prüfauftrag (``zum_eintragen``) steht
    der Satz unter dem Kopf „Jahrgang | ISBN | Titel“, zum Eintragen von Hand
    (Vorgabe vom 2026-12-08); Überschrift und Kopf bleiben zusammen."""
    kopf = Paragraph(ueberschrift, SECTION_STYLE)
    if zum_eintragen:
        return [KeepTogether([kopf, *marken, leere_tabelle(text)])]
    return [kopf, *marken, Paragraph(text, EMPTY_STYLE)]


def _fach_story(
    subject: str, tables: dict[str, list[dict]], schoolyear_name: str, *,
    confirmation: bool, fkl_map: dict[str, str] | None,
    kollegium_map: dict[str, str] | None, duplex: bool,
    blank_pages: set[int] | None, confirmation_page_count: int | None,
    return_by: str | None, return_to: str | None, art: Listenart,
    zusammen: frozenset[str], luecken: tuple[float, float] | None = None,
    frei: list | None = None, orte: dict | None = None,
) -> list:
    """``zusammen``: die Tabellen ("leih", "kauf", "ausgemustert"), die mit ihrer
    Überschrift zusammenbleiben, solange sie auf eine Seite passen. ``luecken``:
    der Leerraum unter den leihbaren und unter den selbst anzuschaffenden
    Buchreihen. ``frei``: nimmt den am Ende noch freien Platz auf, ``orte`` die
    Seite, auf der die Tabellen beginnen (beides für subject_story)."""
    def abschnitt(name: str, *teile: Any) -> list:
        return [KeepTogether(list(teile))] if name in zusammen else list(teile)

    confirm_value, teacher_kuerzel = (
        _pruefende_lehrkraft(subject, fkl_map, kollegium_map) if confirmation else (None, None))

    start_page_holder: list = [None]
    story: list = []
    if duplex:
        story.append(_RecordPage(start_page_holder))
    story.append(SubjectHeading(
        schoolyear_name, subject, confirm_value=confirm_value,
        return_by=return_by if confirmation else None,
        return_to=return_to if confirmation else None,
    ))
    erklaerungen: dict[str, list[tuple[str, str]]] = {"leih": [], "kauf": []}
    if art.sternchen:
        tables, erklaerungen = _sternchen(subject, tables)
    book_count = len(tables["leih"]) + len(tables["kauf"])
    grade_count = _jahrgang_anzahl(tables) if book_count == 1 else None

    def leih_spalten(zeilen: list[dict]) -> tuple[Spalte, ...]:
        return _leih_spalten(zeilen, art, confirmation=confirmation)

    mit_ruecklagen = any(
        RUECKLAGEN in leih_spalten(tables.get(name, [])) for name in ("leih", "ausgemustert"))

    story += _einleitung(
        subject, schoolyear_name, tables, art=art, confirmation=confirmation,
        book_count=book_count, grade_count=grade_count, return_by=return_by,
        return_to=return_to, sternchen=any(erklaerungen.values()),
        mit_ruecklagen=mit_ruecklagen)

    def leer(ueberschrift: str, text: str, *marken: Any) -> list:
        return _leerer_abschnitt(ueberschrift, text, *marken,
                                 zum_eintragen=confirmation and art.planung)

    # "Buchreihen" statt "Bücher" in den Überschriften (Vorgabe vom 2026-11-10).
    if tables["leih"]:
        story += abschnitt("leih", Paragraph("Leihbare Buchreihen", SECTION_STYLE),
                           render_table(tables["leih"], with_fee=True,
                                        spalten=leih_spalten(tables["leih"]),
                                        erklaerungen=erklaerungen["leih"]))
    else:
        story += leer("Leihbare Buchreihen", art.leer_leih)
    if luecken:
        story.append(_Luecke(luecken[0]))

    def marke(name: str) -> list:
        return [_Marke(orte, name)] if orte is not None else []

    if tables["kauf"]:
        story += abschnitt("kauf", Paragraph("Selbst anzuschaffende Buchreihen", SECTION_STYLE),
                           *marke("kauf"),
                           render_table(tables["kauf"], with_fee=False, spalten=art.spalten,
                                        erklaerungen=erklaerungen["kauf"]))
    else:
        story += leer("Selbst anzuschaffende Buchreihen", art.leer_kauf, *marke("kauf"))
    if luecken:
        story.append(_Luecke(luecken[1] + _luecke_zusatz(tables)))

    # Nur aus der Planungsdatei (app/planungsdruck.py) und nur, wenn es welche
    # gibt; Spalten wie die leihbaren (Vorgabe vom 2026-11-10).
    if tables.get("ausgemustert"):
        ausgemustert, weiter = _weiter_sterne(tables["ausgemustert"])
        story += abschnitt(
            "ausgemustert",
            Paragraph("Leihbare nach vorigem Schuljahr ausgemusterte Buchreihen", SECTION_STYLE),
            *marke("ausgemustert"),
            render_table(ausgemustert, with_fee=True,
                         spalten=leih_spalten(ausgemustert), weiter=weiter))

    bestaetigung = ConfirmationBlock(
        subject, schoolyear_name, book_count, grade_count,
        teacher_kuerzel=teacher_kuerzel, confirm_page=confirmation_page_count,
    ) if confirmation else None
    if frei is not None:
        story.append(_RecordFree(frei, bestaetigung.height if bestaetigung else 0.0))
    if bestaetigung:
        story.append(BottomAnchor(bestaetigung))

    if duplex:
        story.append(_PadToEvenPages(start_page_holder, blank_pages))

    return story


def measure_subject_pages(
    subjects: list[str], by_subject: dict[str, dict[str, list[dict]]], schoolyear_name: str, *,
    confirmation: bool, fkl_map: dict[str, str], kollegium_map: dict[str, str],
    return_by: str | None = None, return_to: str | None = None, art: Listenart = FACH_LISTE,
) -> list[int]:
    """Baut alle Fächer einmal probeweise in einen verworfenen Speicherpuffer
    (kein Datei-Output), jedes mit eigenem, frisch beginnendem PageTemplate —
    damit ist die ermittelte Seitenzahl je Fach unabhängig vom später
    tatsächlich gewählten `--mode` (split/alphabet/aufgabenfeld) und entspricht exakt der
    natürlichen (ungepolsterten) Seitenzahl, die dieses Fach auch im
    Enddokument bräuchte.

    Grundlage für `--duplex-if-needed`: nur wenn dabei mindestens ein Fach
    bereits mehr als eine Seite braucht, lohnt sich das Anhängen von
    Leerseiten für den doppelseitigen Druck (siehe `main()`)."""
    doc = BaseDocTemplate(
        io.BytesIO(), pagesize=A4, leftMargin=LEFT_MARGIN, rightMargin=RIGHT_MARGIN,
        topMargin=PAGE_H - FRAME_TOP, bottomMargin=BOTTOM_MARGIN,
    )
    page_counts: list[int] = [0] * len(subjects)
    templates = []
    story: list = []
    for i, subject in enumerate(subjects):
        frame = Frame(
            LEFT_MARGIN, BOTTOM_MARGIN, CONTENT_WIDTH, FRAME_TOP - BOTTOM_MARGIN,
            leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id=f"measure-{i}",
        )
        template_id = f"measure-{i}"
        templates.append(PageTemplate(id=template_id, frames=[frame]))
        if i > 0:
            story.append(NextPageTemplate(template_id))
            story.append(PageBreak())
        start_page_holder: list = [None]
        story.append(_RecordPage(start_page_holder))
        story.extend(
            subject_story(
                subject, by_subject[subject], schoolyear_name,
                confirmation=confirmation, fkl_map=fkl_map, kollegium_map=kollegium_map, duplex=False,
                return_by=return_by, return_to=return_to, art=art, luecken=False,
            )
        )
        story.append(_RecordEndPage(start_page_holder, page_counts, i))
    doc.addPageTemplates(templates)
    doc.build(story)
    return page_counts
