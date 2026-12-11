"""Die Abfolge je Fach: Kopf, Einleitung, Tabellen, Lücken, Bestätigung.

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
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
    Spacer,
)

from buecherlisten.trg_web import find_kollegium_kuerzel, find_mapped_value

from .bausteine import (
    LUECKE_GENAUIGKEIT,
    BottomAnchor,
    ConfirmationBlock,
    SubjectHeading,
    _Abstand,
    _groesste_luecke,
    _Marke,
    _NeueSeite,
    _PadToEvenPages,
    _RecordEndPage,
    _RecordFree,
    _RecordPage,
    _strecken,
)
from .listen import (
    FACH_LISTE,
    RUECKLAGEN,
    Listenart,
    Spalte,
)
from .masse import (
    ABSCHNITT_ABSTAND,
    BOTTOM_MARGIN,
    CONFIRM_STYLE,
    CONTENT_WIDTH,
    EMPTY_STYLE,
    FRAME_TOP,
    INTRO_STYLE,
    LEFT_MARGIN,
    MIN_ABSCHNITT_ABSTAND,
    PAGE_H,
    RIGHT_MARGIN,
    SECTION_STYLE,
    TABELLE_LUFT_OBEN,
    UEBERSCHRIFT_ABSTAND,
    luft_oben,
    luft_unten,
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
    """Die Story eines Fachs (Vorgabe vom 2026-12-10). Die Reihenfolge steht:
    Text, leihbare, selbst anzuschaffende, ausgemusterte Buchreihen, mit
    Bestätigung der Unterschriftblock unten auf der letzten Seite (passt er dort
    nicht, allein auf einer weiteren). Jede Seitenzählung zählt ihn mit.
    Verschieben heißt: Die Tabelle beginnt samt Überschrift oben auf der
    nächsten Seite.

    Abstände bringen die Blöcke nicht mit, sie stehen eigens dazwischen und sind
    sichtbar gemessen (masse.ABSCHNITT_ABSTAND, UEBERSCHRIFT_ABSTAND). Braucht
    das Fach dadurch eine Seite weniger, werden zuerst alle Abschnittsabstände
    gleichmäßig enger, so wenig wie möglich und höchstens bis
    MIN_ABSCHNITT_ABSTAND.

    A1. Alles läuft hintereinander; die Seitenzahl ist die Obergrenze.
    A2. Der Reihe nach: Bricht eine Tabelle öfter um als nötig (oben auf der
        nächsten Seite bräche sie seltener um), wird sie verschoben, wenn die
        Seitenzahl nicht über die Obergrenze steigt und keine nachfolgende
        Tabelle dadurch öfter umbricht als vorher.

    Nur mit Bestätigung, wo Leerraum für handschriftliche Eintragungen steht
    (Vorgabe vom 2026-12-05):

    A3. Steht die Unterschrift allein auf ihrer Seite, beginnt die letzte
        Tabelle (die Ausmusterung, sonst die selbst anzuschaffenden; auch eine
        leere zum Eintragen) oben auf dieser Seite, wenn die Seitenzahl gleich
        bleibt, keine Tabelle öfter umbricht und nach dem Verteilen (B) keine
        der beiden Lücken kleiner und mindestens eine größer ist.
    B1. Die Ausmusterung rutscht auf ihrer Seite so weit nach unten, dass die
        Lücke über ihr am größten ist.
    B3. Stehen leihbare und selbst anzuschaffende auf einer Seite, stehen die
        selbst anzuschaffenden mittig: gleich viel Lücke unter beiden Tabellen
        (die zweite bis zur Ausmusterung, sonst zur Unterschrift, sonst zum
        Seitenende). Stehen sie oben auf einer Seite, füllt die Lücke darüber die
        vorige Seite und die darunter den Platz bis zur Ausmusterung bzw. zur
        Unterschrift.
    B4. Was sich nicht gleich teilen lässt, steht direkt über der Unterschrift.
        Gleich heißt sichtbar gleich: Der Leerraum kommt zum Abschnittsabstand
        dazu, der schon ausgleicht, ob eine Überschrift oder die Bestätigung
        folgt.
    B5. Eine Lücke endet spätestens mit ihrer Seite: Oben auf einer Seite ist nie
        Leerraum (außer über einer Unterschrift allein auf ihrer Seite).
    B6. Lücken verschieben nichts: Jede Tabelle beginnt und endet auf denselben
        Seiten wie ohne sie.

    ``luecken=False`` spart A3 und B, wo nur die Seitenzahl zählt: Sie ändern
    sie nie."""
    def bauen(neue_seite: frozenset[str], abstaende: tuple[float, float] | None = None, *,
              doppelseitig: bool = False, leer: set[int] | None = None,
              frei: list | None = None, orte: dict | None = None) -> list:
        return _fach_story(
            subject, tables, schoolyear_name, confirmation=confirmation, fkl_map=fkl_map,
            kollegium_map=kollegium_map, duplex=doppelseitig, blank_pages=leer,
            confirmation_page_count=confirmation_page_count, return_by=return_by,
            return_to=return_to, art=art, neue_seite=neue_seite, luecken=abstaende,
            enger=enger, frei=frei, orte=orte)

    def messen(neue_seite: frozenset[str],
               abstaende: tuple[float, float] | None = None) -> _Messung:
        orte: dict[str, int] = {}
        frei = [0.0]
        story = bauen(neue_seite, abstaende, frei=frei, orte=orte)
        luecken_ = [teil for teil in story if isinstance(teil, _Abstand) and teil.rolle]
        seiten = _seitenzahl(story)
        return _Messung(seiten, orte, frei[0], [teil.height for teil in luecken_],
                        [teil.gekappt for teil in luecken_])

    # Enge Seiten: Die Abschnittsabstände werden gleichmäßig kleiner, so wenig
    # wie möglich, wenn das Fach dadurch eine Seite weniger braucht.
    enger = 0.0
    voll = messen(frozenset())
    enger = ABSCHNITT_ABSTAND - MIN_ABSCHNITT_ABSTAND
    knapp = messen(frozenset())
    if knapp.seiten < voll.seiten:
        unten, oben = 0.0, enger
        while oben - unten > ENGER_GENAUIGKEIT:
            enger = (unten + oben) / 2
            if messen(frozenset()).seiten <= knapp.seiten:
                oben = enger
            else:
                unten = enger
        enger = oben
        voll = messen(frozenset())
    else:
        enger = 0.0

    # A1 und A2.
    neue_seite, messung = _platzieren(
        [name for name in TABELLEN if tables.get(name)], messen, voll)
    if not (confirmation and luecken):
        return bauen(neue_seite, doppelseitig=duplex, leer=blank_pages)

    def verteilen(auswahl: frozenset[str], basis: _Messung) -> tuple[float, float] | None:
        """B1 und B3 bis B6 für diese Anordnung (``basis``: ohne Lücken gemessen)."""
        def passt(a: float, b: float, *, mittig: bool = False) -> bool:
            """Mit diesen Lücken bleibt alles auf seinen Seiten (B6). ``mittig``:
            Die Lücke unter den selbst anzuschaffenden bleibt ganz, sonst säßen
            sie nicht mittig (B3)."""
            probe = messen(auswahl, (a, b))
            return probe.seiten <= basis.seiten and probe.orte == basis.orte \
                and not (mittig and probe.gekappt[1])

        # Ein Hundertstelpunkt Luft: Genau die Hälfte ließe durch Rundung 1e-13 pt
        # zu wenig für den Bestätigungsblock, der dann auf eine neue Seite rutscht.
        luecke = _groesste_luecke(lambda x: passt(x, x, mittig=True),
                                  basis.frei / 2 - 0.01,
                                  eine_seite=basis.seiten == 1)
        if luecke <= 0:
            return None
        a = b = luecke
        # Der Rest der Suche (bei mehreren Seiten) wird gleich geteilt (B3, B4).
        rest = messen(auswahl, (a, b)).frei - 0.01
        if rest > 0.02 and luecke < SEITE - LUECKE_GENAUIGKEIT \
                and passt(a + rest / 2, b + rest / 2, mittig=True):
            a, b = a + rest / 2, b + rest / 2
        # B5: Beginnt das Folgende ohnehin oben auf der nächsten Seite, füllt die
        # Lücke ihre Seite. B1, B3: Stehen die selbst anzuschaffenden oben auf
        # ihrer Seite, gibt es nichts zu zentrieren; die Lücke darunter wird so
        # groß wie möglich.
        a = _strecken(lambda x: passt(x, b), a)
        b = _strecken(lambda x: passt(a, x), b, suchen=a >= SEITE)
        return a, b

    def lueckenhoehen(auswahl: frozenset[str],
                      abstaende: tuple[float, float] | None) -> list[float]:
        return messen(auswahl, abstaende).luecken

    abstaende = verteilen(neue_seite, messung)

    # A3.
    letzte = "ausgemustert" if tables.get("ausgemustert") else "kauf"
    if letzte not in neue_seite and messung.orte["unterschrift"] > messung.orte[f"{letzte}_ende"]:
        versuch = neue_seite | {letzte}
        probe = messen(versuch)
        if probe.seiten == messung.seiten \
                and probe.orte[letzte] == probe.orte["unterschrift"] \
                and all(probe.umbrueche(name) <= messung.umbrueche(name) for name in TABELLEN
                        if name in messung.orte):
            neu = verteilen(versuch, probe)
            vorher, nachher = lueckenhoehen(neue_seite, abstaende), lueckenhoehen(versuch, neu)
            if all(n >= v - 0.01 for n, v in zip(nachher, vorher, strict=True)) \
                    and any(n > v + 0.01 for n, v in zip(nachher, vorher, strict=True)):
                neue_seite, abstaende = versuch, neu
    return bauen(neue_seite, abstaende, doppelseitig=duplex, leer=blank_pages)


# Die Tabellen in ihrer Reihenfolge.
TABELLEN = ("leih", "kauf", "ausgemustert")

# Genauigkeit, mit der gesucht wird, wie eng die Abschnittsabstände werden. Was
# die Suche übrig lässt, bekommen nur die Lücken unter den Tabellen: Bei 0,25 pt
# standen die Abstände sichtbar ungleich (bis 0,2 pt, gemessen 2026-12-11).
ENGER_GENAUIGKEIT = 0.02

# Die Höhe einer ganzen Seite: So groß verlangt, endet eine Lücke mit ihrer Seite.
SEITE = FRAME_TOP - BOTTOM_MARGIN


@dataclass
class _Messung:
    """Ein Probelauf: Seitenzahl, Seite je Marke (``"kauf"``: Anfang,
    ``"kauf_ende"``: Ende der Tabelle, ``"unterschrift"``), am Ende freier Platz
    und die gesetzten Lücken (Höhe, ob gekappt)."""

    seiten: int
    orte: dict[str, int]
    frei: float
    luecken: list[float]
    gekappt: list[bool]

    def umbrueche(self, name: str) -> int:
        return self.orte[f"{name}_ende"] - self.orte[name]


def _platzieren(namen: list[str], messen: Callable[[frozenset[str]], _Messung],
                messung: _Messung) -> tuple[frozenset[str], _Messung]:
    """A1 und A2 (siehe subject_story) für die Tabellen ``namen`` mit Buchreihen,
    ausgehend von ``messung`` (alles hintereinander): die verschobenen Tabellen
    und die Messung dazu."""
    grenze = messung.seiten
    neue_seite: frozenset[str] = frozenset()
    for i, name in enumerate(namen):
        if not messung.umbrueche(name):
            continue
        versuch = neue_seite | {name}
        probe = messen(versuch)
        if probe.seiten <= grenze and probe.umbrueche(name) < messung.umbrueche(name) \
                and all(probe.umbrueche(n) <= messung.umbrueche(n) for n in namen[i + 1:]):
            neue_seite, messung = versuch, probe
    return neue_seite, messung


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
) -> tuple[list, float]:
    """Die Texte vor den Tabellen und ihre Luft unter der letzten Grundlinie.

    Mit Prüfauftrag setzt der Blocksatz der Bestätigung den Ton, sonst der
    Einleitungsstil; zwischen den Absätzen eine halbe Leerzeile."""
    if confirmation:
        # Singular/Plural wie im ConfirmationBlock.
        absaetze = _pruefauftrag(
            escape(subject), escape(schoolyear_name),
            buchreihen_beschreibung(book_count, grade_count),
            _rueckgabe(escape(return_by) if return_by else None,
                       escape(return_to) if return_to else None))
        stil = CONFIRM_STYLE
    else:
        vorlage = art.einleitung_leer if book_count == 0 and art.einleitung_leer \
            else art.einleitung
        einleitung = vorlage.format(
            name=subject, schuljahr=schoolyear_name, **buchreihen_woerter(book_count))
        absaetze = [einleitung]
        if sternchen:
            # Der Hinweis nur, wenn es Sternchen gibt; als zweiter Absatz.
            absaetze.append(STERNCHEN_HINWEIS)
        stil = INTRO_STYLE
    if art.planung:
        absaetze += _hinweise(subject, tables, ruecklagen=mit_ruecklagen,
                              anmerkung_angaben=art.anmerkung_angaben, pruefen=confirmation)
    teile: list = []
    for text in absaetze:
        if teile:
            teile.append(_Abstand(stil.leading / 2))
        teile.append(Paragraph(text, stil))
    return teile, luft_unten(stil)


def _leih_spalten(zeilen: list[dict], art: Listenart, *, confirmation: bool) -> tuple[Spalte, ...]:
    """Rücklagen: die Spalte steht mit Prüfauftrag immer (in den leihbaren und den
    ausgemusterten Buchreihen, in denen eine Rücklage möglich ist), sonst nur
    in einer Tabelle, in der mindestens eine Buchreihe eine hat."""
    if (zeilen and art.planung and confirmation) or any(z.get("ruecklage") for z in zeilen):
        return (*art.spalten, RUECKLAGEN)
    return art.spalten


def _leerer_abschnitt(ueberschrift: str, text: str, *marken: Any,
                      zum_eintragen: bool) -> tuple[list, float]:
    """Ein Abschnitt ohne Buchreihe und seine Luft unter der letzten Grundlinie.
    Mit Prüfauftrag (``zum_eintragen``) steht der Satz unter dem Kopf
    „Jahrgang | ISBN | Titel“, zum Eintragen von Hand (Vorgabe vom 2026-12-08);
    Überschrift und Kopf bleiben zusammen."""
    kopf = Paragraph(ueberschrift, SECTION_STYLE)
    if zum_eintragen:
        tabelle = leere_tabelle(text)
        return [KeepTogether([kopf, _unter_ueberschrift(TABELLE_LUFT_OBEN), *marken,
                              tabelle])], tabelle.luft_unten
    return [kopf, _unter_ueberschrift(luft_oben(EMPTY_STYLE)), *marken,
            Paragraph(text, EMPTY_STYLE)], luft_unten(EMPTY_STYLE)


def _kopf(subject: str, schoolyear_name: str, *, confirmation: bool,
          fkl_map: dict[str, str] | None, kollegium_map: dict[str, str] | None,
          return_by: str | None, return_to: str | None) -> tuple[SubjectHeading, str | None]:
    """Der Seitenkopf eines Fachs und mit Bestätigung das Kürzel der Fachleitung."""
    if not confirmation:
        return SubjectHeading(schoolyear_name, subject), None
    confirm_value, teacher_kuerzel = _pruefende_lehrkraft(subject, fkl_map, kollegium_map)
    return SubjectHeading(schoolyear_name, subject, confirm_value=confirm_value,
                          return_by=return_by, return_to=return_to), teacher_kuerzel


def _neue_seite(name: str, neue_seite: frozenset[str]) -> list:
    """Vor einer Tabelle, die oben auf der nächsten Seite beginnt, der Umbruch."""
    return [_NeueSeite()] if name in neue_seite else []


def _unter_ueberschrift(oben: float) -> Spacer:
    """Der Abstand von einer Überschrift zu dem, was unter ihr steht (``oben``:
    dessen Luft über den Großbuchstaben). Ein fester Spacer: Er steht nie oben auf
    einer Seite und auch in einem KeepTogether (siehe _Abstand)."""
    return Spacer(0, UEBERSCHRIFT_ABSTAND - luft_unten(SECTION_STYLE) - oben)


def _fach_story(
    subject: str, tables: dict[str, list[dict]], schoolyear_name: str, *,
    confirmation: bool, fkl_map: dict[str, str] | None,
    kollegium_map: dict[str, str] | None, duplex: bool,
    blank_pages: set[int] | None, confirmation_page_count: int | None,
    return_by: str | None, return_to: str | None, art: Listenart,
    neue_seite: frozenset[str] = frozenset(),
    luecken: tuple[float, float] | None = None, enger: float = 0.0,
    frei: list | None = None, orte: dict | None = None,
) -> list:
    """``neue_seite``: die Tabellen ("leih", "kauf", "ausgemustert"), die samt
    Überschrift oben auf der nächsten Seite beginnen. ``luecken``: der Leerraum
    unter den leihbaren und unter den selbst anzuschaffenden Buchreihen, der zum
    Abschnittsabstand dazukommt; ``enger``: um so viel sind alle
    Abschnittsabstände kleiner (siehe subject_story).
    ``frei``: nimmt den am Ende noch freien Platz auf, ``orte`` die Seite, auf
    der jede Tabelle beginnt (``"kauf"``) und endet (``"kauf_ende"``) und die
    der Unterschrift (``"unterschrift"``; beides für subject_story)."""
    def abschnitt(name: str, ueberschrift: str, tabelle: Any) -> list:
        return [*_neue_seite(name, neue_seite), Paragraph(ueberschrift, SECTION_STYLE),
                _unter_ueberschrift(TABELLE_LUFT_OBEN), *marke(name), tabelle]

    def abstand(unten: float, oben: float, extra: float = 0.0,
                rolle: str | None = None) -> _Abstand:
        """Der Abschnittsabstand zwischen einem Block mit ``unten`` Luft unter
        seiner letzten Grundlinie und einem mit ``oben`` über den Großbuchstaben."""
        return _Abstand(ABSCHNITT_ABSTAND - enger - unten - oben, rolle, extra)

    extra = luecken or (0.0, 0.0)

    kopf, teacher_kuerzel = _kopf(subject, schoolyear_name, confirmation=confirmation,
                                  fkl_map=fkl_map, kollegium_map=kollegium_map,
                                  return_by=return_by, return_to=return_to)
    start_page_holder: list = [None]
    story: list = []
    if duplex:
        story.append(_RecordPage(start_page_holder))
    story.append(kopf)
    erklaerungen: dict[str, list[tuple[str, str]]] = {"leih": [], "kauf": []}
    if art.sternchen:
        tables, erklaerungen = _sternchen(subject, tables)
    book_count = len(tables["leih"]) + len(tables["kauf"])
    grade_count = _jahrgang_anzahl(tables) if book_count == 1 else None

    leih_spalten = partial(_leih_spalten, art=art, confirmation=confirmation)
    mit_ruecklagen = RUECKLAGEN in leih_spalten(tables["leih"]) \
        or RUECKLAGEN in leih_spalten(tables.get("ausgemustert", []))

    einleitung, unten = _einleitung(
        subject, schoolyear_name, tables, art=art, confirmation=confirmation,
        book_count=book_count, grade_count=grade_count, return_by=return_by,
        return_to=return_to, sternchen=any(erklaerungen.values()),
        mit_ruecklagen=mit_ruecklagen)
    story += einleitung
    ueberschrift_oben = luft_oben(SECTION_STYLE)
    story.append(abstand(unten, ueberschrift_oben))

    def marke(name: str) -> list:
        return [_Marke(orte, name)] if orte is not None else []

    def leer(name: str, ueberschrift: str, text: str) -> tuple[list, float]:
        teile, unten = _leerer_abschnitt(ueberschrift, text, *marke(name),
                                         zum_eintragen=confirmation and art.planung)
        return [*_neue_seite(name, neue_seite), *teile], unten

    bestaetigung = ConfirmationBlock(
        subject, schoolyear_name, book_count, grade_count,
        teacher_kuerzel=teacher_kuerzel, confirm_page=confirmation_page_count,
    ) if confirmation else None
    # Luft über den Großbuchstaben des Bestätigungstexts, mit dem der Block beginnt.
    bestaetigung_oben = luft_oben(CONFIRM_STYLE)

    def tabelle_oder_leer(name: str, ueberschrift: str, tabelle: Callable[[], Any],
                          leer_text: str) -> float:
        """Hängt den Abschnitt an; gibt die Luft unter seiner letzten Grundlinie."""
        if tables[name]:
            gesetzt = tabelle()
            story.extend(abschnitt(name, ueberschrift, gesetzt))
            unten = gesetzt.luft_unten
        else:
            teile, unten = leer(name, ueberschrift, leer_text)
            story.extend(teile)
        story.extend(marke(f"{name}_ende"))
        return unten

    # "Buchreihen" statt "Bücher" in den Überschriften (Vorgabe vom 2026-11-10).
    unten = tabelle_oder_leer(
        "leih", "Leihbare Buchreihen",
        lambda: render_table(tables["leih"], with_fee=True, spalten=leih_spalten(tables["leih"]),
                             erklaerungen=erklaerungen["leih"]),
        art.leer_leih)
    story.append(abstand(unten, ueberschrift_oben, extra[0], "leih"))
    unten = tabelle_oder_leer(
        "kauf", "Selbst anzuschaffende Buchreihen",
        lambda: render_table(tables["kauf"], with_fee=False, spalten=art.spalten,
                             erklaerungen=erklaerungen["kauf"]),
        art.leer_kauf)

    # Nur aus der Planungsdatei (app/planungsdruck.py) und nur, wenn es welche
    # gibt; Spalten wie die leihbaren (Vorgabe vom 2026-11-10).
    if tables.get("ausgemustert"):
        story.append(abstand(unten, ueberschrift_oben, extra[1], "kauf"))
        ausgemustert, weiter = _weiter_sterne(tables["ausgemustert"])
        tabelle = render_table(ausgemustert, with_fee=True,
                               spalten=leih_spalten(ausgemustert), weiter=weiter)
        story += abschnitt(
            "ausgemustert", "Leihbare nach vorigem Schuljahr ausgemusterte Buchreihen", tabelle)
        story += marke("ausgemustert_ende")
        if bestaetigung:
            story.append(abstand(tabelle.luft_unten, bestaetigung_oben))
    elif bestaetigung:
        story.append(abstand(unten, bestaetigung_oben, extra[1], "kauf"))
    if frei is not None:
        story.append(_RecordFree(frei, bestaetigung.height if bestaetigung else 0.0))
    if bestaetigung:
        # Die Marke dahinter steht auf der Seite, auf der die Unterschrift landet.
        story += [BottomAnchor(bestaetigung), *marke("unterschrift")]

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
