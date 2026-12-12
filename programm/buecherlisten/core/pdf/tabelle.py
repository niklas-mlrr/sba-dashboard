"""Die Tabellen: Zellen, Anmerkungen, Spaltenbreiten, render_table.

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    Paragraph,
    Table,
    TableStyle,
)

from .listen import (
    ISBN,
    KLASSE,
    LEIHGEBUEHR,
    NEUPREIS,
    TITEL,
    VERLAG,
    Spalte,
)
from .masse import (
    ANTRAG_GRAU_HEX,
    BODY_FONT,
    CELL_FONT_SIZE,
    CELL_STYLE,
    CELL_VPAD,
    CONTENT_WIDTH,
    EMPTY_STYLE,
    ERKLAER_STYLE,
    HEADER_FONT,
    ISBN_FONT_SIZE,
    ISBN_VSHIFT,
    MIN_GAP,
    MIN_WRAP_COL,
    ROW_RULE_COLOR,
    RULE_COLOR,
    STIL_DURCH,
    STIL_GRAU,
    TABELLE_LUFT_UNTEN,
    TEILZEILEN_DASH,
    TEILZEILEN_RULE_COLOR,
    TEILZEILEN_RULE_WIDTH,
    VPAD_SHIFT,
    WIDTH_EPSILON,
    luft_unten,
)
from .texte import (
    WEITER_TEXT,
    Weiter,
)
from .umbruch import (
    EINZUG,
    TRENNSTELLE,
    ZEILENUMBRUCH,
    _aufteilen,
    _lange_koepfe,
    _notfall_trennen,
    _raw_width,
    _wrap_lines,
    _zeilen_breite,
)


def _weiter_tabelle(weiter: list[tuple[str, Weiter]], breite: float) -> Table:
    """Die Erklärzeilen der Sterne als Raster: Stern, „weiterhin leihbar in“,
    „Fach:“, Jahrgänge. Jede Spalte ist so breit wie ihr breitester Text plus
    ein Leerzeichen; die Jahrgänge nehmen den Rest und brechen darin um.

    In den Jahrgängen beginnt jede Gruppe eine Zeile; ein Jahrgang mit Zusatz
    steht mit hängendem Einzug hinter „7 (“, so läuft dessen Umbruch bündig
    unter „ab“/„bis“/„von“ weiter (Vorgabe vom 2026-11-10)."""
    luecke = stringWidth(" ", BODY_FONT, ISBN_FONT_SIZE)
    # Je Zeile die drei Texte vor den Jahrgängen und die Gruppen der Jahrgänge.
    daten: list[tuple[tuple[str, str, str], tuple[tuple[str, str], ...]]] = [
        ((stern if i == 0 else "", WEITER_TEXT if i == 0 else "", f"{fach}:"), gruppen)
        for stern, faecher in weiter for i, (fach, gruppen) in enumerate(faecher)
    ]
    breiten = [
        max(stringWidth(texte[spalte], BODY_FONT, ISBN_FONT_SIZE) for texte, _ in daten)
        + luecke + WIDTH_EPSILON
        for spalte in range(3)
    ]
    breiten.append(max(breite - sum(breiten), MIN_WRAP_COL))
    zellen: list[list[Any]] = [
        [Paragraph(escape(text), ERKLAER_STYLE) for text in texte]
        + [[_jahrgangsgruppe(kopf, zusatz) for kopf, zusatz in gruppen]]
        for texte, gruppen in daten
    ]
    tabelle = Table(zellen, colWidths=breiten, hAlign="LEFT")
    tabelle.setStyle(_OHNE_POLSTER)
    return tabelle


_OHNE_POLSTER = TableStyle([
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ("TOPPADDING", (0, 0), (-1, -1), 0),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
])


def _jahrgangsgruppe(kopf: str, zusatz: str) -> Paragraph:
    """Eine Gruppe der Jahrgänge: ein Absatz, mit Zusatz hängend hinter dem
    Kopf („7 (“) wie in der Spalte „Jahrgang“ (_zeilen_mit_einzug)."""
    stil = _haengend(ERKLAER_STYLE, kopf) if zusatz else ERKLAER_STYLE
    return Paragraph(escape(kopf + zusatz), stil)


def _anmerkungen_tabelle(zeilen: tuple[tuple[str, ...], ...], breite: float) -> Table:
    """Die Anmerkungen zu den Anträgen einer Buchreihe (app/planungsdruck.py,
    Vorgabe vom 2026-11-12) als Raster: je Antrag eine Zeile, die Zellen bündig
    untereinander. Jede Spalte ist so breit wie ihr breitester Text plus ein
    Leerzeichen; eine, die in keiner Zeile etwas hat, fällt weg. Die letzte
    nimmt den Rest und bricht darin um; ein Text mit EINZUG („Begründung: “)
    hängt hinter seinem Kopf, sein Umbruch läuft bündig unter dem Anfang des
    Begründungstexts weiter. Eine Spalte nur aus Zahlen (der Jahrgang) steht
    rechtsbündig, Einer über Einern, Zehner über Zehnern; ihr Leerzeichen
    steht dann rechts von der Zahl."""
    luecke = stringWidth(" ", BODY_FONT, ISBN_FONT_SIZE)
    n = max(len(zeile) for zeile in zeilen)
    voll = [tuple(zeile) + ("",) * (n - len(zeile)) for zeile in zeilen]
    spalten = [s for s in range(n) if any(zeile[s] for zeile in voll)]
    daten = [[zeile[s] for s in spalten] for zeile in voll]
    breiten = [
        max(_zeilen_breite(zeile[s], BODY_FONT, ISBN_FONT_SIZE) for zeile in daten)
        + luecke + WIDTH_EPSILON
        for s in range(len(spalten) - 1)
    ]
    breiten.append(max(breite - sum(breiten), MIN_WRAP_COL))
    rechts = [all(zeile[s].isdigit() for zeile in daten if zeile[s])
              for s in range(len(spalten))]
    zellen: list[list[Any]] = [[_anmerkung(text, rechts=rechts[s]) for s, text in enumerate(zeile)]
                               for zeile in daten]
    tabelle = Table(zellen, colWidths=breiten, hAlign="LEFT")
    tabelle.setStyle(_OHNE_POLSTER)
    tabelle.setStyle(TableStyle([("RIGHTPADDING", (s, 0), (s, -1), luecke)
                                 for s, zahl in enumerate(rechts) if zahl]))
    return tabelle


_ERKLAER_RECHTS = ParagraphStyle("Erklaerung-rechts", parent=ERKLAER_STYLE, alignment=TA_RIGHT)


def _anmerkung(text: str, *, rechts: bool = False) -> Paragraph:
    if rechts:
        return Paragraph(_markup(text, ()), _ERKLAER_RECHTS)
    kopf, _, rest = text.rpartition(EINZUG)
    stil = _haengend(ERKLAER_STYLE, kopf) if kopf else ERKLAER_STYLE
    return Paragraph(_markup(kopf + rest, ()), stil)






def _markup(text: str, stile: tuple[str, ...] | frozenset[str]) -> str:
    """Text für einen Paragraph: grau und/oder durchgestrichen (STIL_*)."""
    inhalt = escape(text.replace(EINZUG, "")).replace(ZEILENUMBRUCH, "<br/>")
    if STIL_DURCH in stile:
        inhalt = f"<strike>{inhalt}</strike>"
    if STIL_GRAU in stile:
        inhalt = f'<font color="{ANTRAG_GRAU_HEX}">{inhalt}</font>'
    return inhalt


def _zellstil(spalte: Spalte) -> ParagraphStyle:
    """Der Paragraph-Stil einer Spalte - wie ihr Klartext gesetzt (Größe, Ausrichtung)."""
    if spalte.schrift == CELL_FONT_SIZE and not spalte.rechts:
        return CELL_STYLE
    return ParagraphStyle(
        f"Zelle-{spalte.key}", parent=CELL_STYLE, fontSize=spalte.schrift,
        alignment=TA_RIGHT if spalte.rechts else CELL_STYLE.alignment,
    )


def _haengend(stil: ParagraphStyle, kopf: str) -> ParagraphStyle:
    """``stil`` mit hängendem Einzug um die Breite von ``kopf``."""
    breite = stringWidth(kopf, stil.fontName, stil.fontSize)
    return ParagraphStyle(f"{stil.name}-haengend", parent=stil,
                          leftIndent=breite, firstLineIndent=-breite)


def _zeilen_mit_einzug(
    teile: tuple[tuple[str, tuple[str, ...]], ...], eigen: frozenset[str], stil: ParagraphStyle,
) -> list[Paragraph]:
    """Je erzwungene Zeile ein Absatz; einer mit EINZUG hängend hinter seinem
    Kopf („7 (“), so beginnt der umgebrochene Zusatz bündig unter „ab“/„bis“/„von“."""
    zeilen: list[list[tuple[str, tuple[str, ...]]]] = [[]]
    for stueck, stile in teile:
        if stueck == ZEILENUMBRUCH:
            zeilen.append([])
        else:
            zeilen[-1].append((stueck, stile))
    absaetze = []
    for zeile in zeilen:
        inhalt = "".join(_markup(stueck, eigen | set(stile)) for stueck, stile in zeile)
        kopf = "".join(stueck for stueck, _ in zeile).partition(EINZUG)
        absaetze.append(Paragraph(inhalt, _haengend(stil, kopf[0]) if kopf[1] else stil))
    return absaetze


def _zelle(zeile: dict, spalte: Spalte) -> Any:
    """Eine Zelle: Klartext, oder ein Paragraph, wenn die Spalte umbricht oder
    die Zeile einen Stil hat (``stil``, ``klasse_teile``, app/planungsdruck.py).

    Ein Klartext-Wert, der nur wegen des Stils zum Paragraph wird, bekommt
    geschützte Leerzeichen: gemessen wurde er einzeilig, so bleibt er es.
    """
    text = zeile.get(spalte.key, "")
    zeilenstil = zeile.get("stil") or ""
    teile = zeile.get("klasse_teile") if spalte.key == "klasse" else None
    if not zeilenstil and not teile:
        if spalte.umbruch and ZEILENUMBRUCH in text:
            return Paragraph(_markup(text, frozenset()), CELL_STYLE)
        return Paragraph(text, CELL_STYLE) if spalte.umbruch else text
    eigen = frozenset((zeilenstil,)) if zeilenstil else frozenset()
    if teile and any(stueck == EINZUG for stueck, _ in teile):
        return _zeilen_mit_einzug(teile, eigen, _zellstil(spalte))
    if teile:
        inhalt = "".join(_markup(stueck, eigen | set(stile)) for stueck, stile in teile)
    else:
        inhalt = _markup(text if spalte.umbruch else text.replace(" ", "\xa0"), eigen)
    return Paragraph(inhalt, _zellstil(spalte))


def _spaltenbreiten(spalten: tuple[Spalte, ...], rows: list[dict],
                    effective_width: float, spannen: tuple[tuple[int, int, int], ...] = (),
                    ) -> tuple[list[list[str]], list[float], list[str]]:
    """Schritte 1-3 von :func:`render_table`: Inhaltsbreite und Kopf je Spalte.

    Gibt die Zellwerte zurück (notfalls getrennt, siehe _notfall_trennen), die
    Inhaltsbreiten ohne Zwischenräume und die gewählten Köpfe (kurz oder lang).
    ``spannen`` sind die verbundenen Zellen (Spalte, erste, letzte Zeile; siehe
    _teilzeilen): sie zählen für die Höhe über alle ihre Zeilen.

    Gemerkt je Inhalt: Die Fach-PDF setzt dieselben Tabellen für jeden
    Probelauf der Anordnung neu (pdf/story.py), und das Messen der Texte war
    dort vier Fünftel der Zeit (gemessen 2026-12-10)."""
    werte = tuple(tuple(r.get(sp.key, "") for r in rows) for sp in spalten)
    teile = tuple(bool(r.get("klasse_teile")) for r in rows)
    try:
        ergebnis = _spaltenbreiten_gemerkt(spalten, werte, teile, effective_width, spannen)
    except TypeError:  # ein Wert ist nicht hashbar: ungemerkt rechnen
        ergebnis = _spaltenbreiten_rechnen(spalten, werte, teile, effective_width, spannen)
    getrennt, breiten, koepfe = ergebnis
    return [list(w) for w in getrennt], list(breiten), list(koepfe)


def _spaltenbreiten_rechnen(
    spalten: tuple[Spalte, ...], zellen: tuple[tuple[Any, ...], ...], teile: tuple[bool, ...],
    effective_width: float, spannen: tuple[tuple[int, int, int], ...] = (),
) -> tuple[tuple[tuple[str, ...], ...], tuple[float, ...], tuple[str, ...]]:
    """:func:`_spaltenbreiten` ohne Gedächtnis; ``zellen`` je Spalte die Werte,
    ``teile`` je Zeile, ob ihr Jahrgang Teile hat (``klasse_teile``)."""
    umbruch = [i for i, sp in enumerate(spalten) if sp.umbruch]
    werte = [list(spalte) for spalte in zellen]

    # 1) Jede Spalte zuerst mit ihrem kurzen Kopf ("Jg.", "Leihgeb.",
    #    "Rückl."); die einzeiligen sind so breit wie Kopf oder breitester Wert
    #    (Vorgabe vom 2026-11-11).
    koepfe = [sp.kurz or sp.kopf for sp in spalten]
    breiten = [0.0 if sp.umbruch else _raw_width(koepfe[i], werte[i], value_size=sp.schrift)
               for i, sp in enumerate(spalten)]

    # 2) Die umbrechenden Spalten teilen sich den Rest so, dass die Tabelle
    #    am wenigsten Zeilen hoch ist; jede ist danach nur so breit wie ihre
    #    breiteste Zeile (siehe _aufteilen).
    #    Passt nicht einmal jedes breiteste Wort, werden die zu breiten
    #    Wörter vorher getrennt (siehe _notfall_trennen).
    kopf_breiten = [_raw_width(koepfe[i], []) for i in umbruch]
    verfuegbar = effective_width - sum(breiten)
    teilbar = [[not (spalten[i].key == "klasse" and teil) for teil in teile]
               for i in umbruch]
    for i, getrennt in zip(umbruch, _notfall_trennen(
            [werte[i] for i in umbruch], kopf_breiten, verfuegbar, teilbar), strict=True):
        werte[i] = getrennt
    # Verbundene Zellen in den umbrechenden Spalten, gezählt unter diesen.
    gespannt = tuple((umbruch.index(c), a, b) for c, a, b in spannen if c in umbruch)
    for i, breite in zip(umbruch, _aufteilen(
            [werte[i] for i in umbruch], kopf_breiten, verfuegbar, gespannt), strict=True):
        breiten[i] = breite

    # 3) Bleibt Platz, werden möglichst viele Köpfe lang geschrieben (siehe
    #    _lange_koepfe). Erst danach wird verteilt, damit die dadurch breiter
    #    gewordenen Spalten in der Gleichverteilung berücksichtigt sind.
    lang = {i: max(breiten[i], _raw_width(sp.kopf, []))
            for i, sp in enumerate(spalten) if sp.kurz is not None}
    for i in _lange_koepfe(breiten, lang, effective_width):
        breiten[i] = lang[i]
        koepfe[i] = spalten[i].kopf
    return tuple(tuple(w) for w in werte), tuple(breiten), tuple(koepfe)


_spaltenbreiten_gemerkt = lru_cache(maxsize=512)(_spaltenbreiten_rechnen)


def _teilzeilen(rows: list[dict], spalten: tuple[Spalte, ...]) -> tuple[
        list[dict], list[tuple[int, int]], list[tuple[int, int, int]],
        list[tuple[int, int, bool]]]:
    """Buchreihen mit ``teile`` (die Verlagsliste, Vorgabe vom 2026-12-12) als
    Zeilen der Tabelle, eine je Teilzeile.

    Eine Teilzeile nennt ihre eigenen Spalten (Fach, Leihbar, Jahrgang); ``None``
    heißt dort: die Zelle darüber reicht herunter. Alle anderen Spalten (Titel,
    ISBN, Preise) stehen in der ersten Teilzeile und reichen über alle. Stile:
    ``stil`` der Buchreihe für deren Spalten, ``stil`` der Teilzeile für Leihbar
    und Jahrgang, ``fach_stil`` für das Fach.

    Zurück kommen die Zeilen (eine Buchreihe ohne ``teile`` unverändert; eine
    Teilzeile mit ``_stile`` je Spalte, gespannte Zellen leer), je Buchreihe ihre
    erste und letzte Zeile, die verbundenen Zellen (Spalte, erste, letzte
    Zeile) und die Teilungslinien (Spalte, Zeile darüber, ob ein neues Fach
    beginnt): wo in einer Spalte eine neue Zelle beginnt - alle Indizes in die
    zurückgegebenen Zeilen.
    """
    flach: list[dict] = []
    bereiche: list[tuple[int, int]] = []
    spannen: list[tuple[int, int, int]] = []
    linien: list[tuple[int, int, bool]] = []
    for r in rows:
        anfang = len(flach)
        teile = r.get("teile")
        if not teile:
            flach.append(r)
            bereiche.append((anfang, anfang))
            continue
        offen: dict[int, int] = {}
        for i, teil in enumerate(teile):
            zeile: dict = {"_stile": {}, "klasse_teile": teil.get("klasse_teile") or ()}
            neues_fach = teil.get("fach") is not None
            for c, sp in enumerate(spalten):
                if sp.key in teil:
                    wert = teil[sp.key]
                    stil = teil.get("fach_stil" if sp.key == "fach" else "stil") or ""
                else:
                    wert = r.get(sp.key, "") if i == 0 else None
                    stil = r.get("stil") or ""
                if wert is None:
                    zeile[sp.key] = ""
                    continue
                # Eine neue Zelle beendet die, die in dieser Spalte lief.
                hier = len(flach)
                if c in offen:
                    linien.append((c, hier - 1, neues_fach))
                    if hier - 1 > offen[c]:
                        spannen.append((c, offen[c], hier - 1))
                offen[c] = hier
                zeile[sp.key] = wert
                zeile["_stile"][sp.key] = stil
            flach.append(zeile)
        ende = len(flach) - 1
        spannen += [(c, beginn, ende) for c, beginn in offen.items() if ende > beginn]
        bereiche.append((anfang, ende))
    return flach, bereiche, spannen, linien


def _datenzeilen(data: list[list], buchreihen_zeilen: list[dict], rows: list[dict],
                 bereiche: list[tuple[int, int]], spalten: tuple[Spalte, ...],
                 spann_breite: float) -> list[tuple[int, int, int, int]]:
    """Hängt die Zeilen der Buchreihen an ``data`` an (siehe _teilzeilen).

    Gibt je Buchreihe ihre erste Zeile, die letzte ihrer Zellen und die letzte
    überhaupt in ``data`` zurück, dazu, um wie viel ihre Zeilen in ``data``
    gegenüber ``rows`` verschoben sind; mit Anmerkungen (erst nach der
    Breitenberechnung angehängt, sie machen keine Spalte breiter) ist die
    letzte eine mehr.
    """
    buchreihen: list[tuple[int, int, int, int]] = []
    for buchreihe, (erste, letzte) in zip(buchreihen_zeilen, bereiche, strict=True):
        anfang = len(data)
        for z in range(erste, letzte + 1):
            zelle = _teilzelle if "_stile" in rows[z] else _zelle
            data.append([zelle(rows[z], sp) for sp in spalten])
        zellen_ende = len(data) - 1
        if buchreihe.get("anmerkungen"):
            data.append([_anmerkungen_tabelle(buchreihe["anmerkungen"], spann_breite)]
                        + [""] * (len(spalten) - 1))
        buchreihen.append((anfang, zellen_ende, len(data) - 1, anfang - erste))
    return buchreihen


def _buchreihen_stil(buchreihen: list[tuple[int, int, int, int]],
                     spannen: list[tuple[int, int, int]],
                     linien: list[tuple[int, int, bool]]) -> list[tuple]:
    """Trennlinie, Anmerkungen, Zusammenhalt, verbundene Zellen und
    Teilungslinien je Buchreihe (``buchreihen`` aus _datenzeilen, ``spannen``
    und ``linien`` aus _teilzeilen)."""
    stil: list[tuple] = []
    versatz: dict[int, int] = {}
    for anfang, zellen_ende, ende, verschoben in buchreihen:
        stil.append(("LINEBELOW", (0, ende), (-1, ende), 1.0, ROW_RULE_COLOR))
        if ende > zellen_ende:
            # Die Anmerkungen gehören zur Buchreihe: keine Linie dazwischen.
            stil += [
                ("SPAN", (0, ende), (-1, ende)),
                ("TOPPADDING", (0, ende), (-1, ende), 0),
            ]
        if ende > anfang:
            # Nicht von ihren Teilzeilen und Anmerkungen getrennt auf die nächste Seite.
            stil.append(("NOSPLIT", (0, anfang), (-1, ende)))
        for z in range(anfang - verschoben, zellen_ende - verschoben + 1):
            versatz[z] = verschoben
    for spalte, erste, letzte in spannen:
        stil.append(("SPAN", (spalte, erste + versatz[erste]), (spalte, letzte + versatz[letzte])))
    # Zwischen Teilzeilen nur in den Spalten, die sich teilen: dünner, heller;
    # innerhalb eines Fachs (leihbar - nicht leihbar) gestrichelt.
    for spalte, zeile, neues_fach in linien:
        stelle = (spalte, zeile + versatz[zeile])
        stil.append(("LINEBELOW", stelle, stelle, TEILZEILEN_RULE_WIDTH, TEILZEILEN_RULE_COLOR,
                     None, None if neues_fach else TEILZEILEN_DASH))
    return stil


def _teilzelle(zeile: dict, spalte: Spalte) -> Any:
    """Eine Zelle einer Teilzeile (siehe _teilzeilen): mit dem Stil ihrer Spalte."""
    return _zelle({spalte.key: zeile.get(spalte.key, ""),
                   "stil": zeile["_stile"].get(spalte.key, ""),
                   "klasse_teile": zeile["klasse_teile"] if spalte.key == "klasse" else ()},
                  spalte)


def render_table(
    rows: list[dict], *, with_fee: bool, spalten: tuple[Spalte, ...] | None = None,
    erklaerungen: list[tuple[str, str]] | None = None,
    weiter: list[tuple[str, Weiter]] | None = None,
) -> Table:
    """Tabelle mit ``spalten`` (Default: die der Fachliste); ohne ``with_fee``
    entfällt die Leihgebühr.

    ``erklaerungen`` (Sterne, Text) stehen als weitere Zeilen unter der letzten,
    über die ganze Breite, kleiner und ohne Trennlinien (siehe _sternchen);
    ``weiter`` ebenso, als Raster (siehe _weiter_sterne, _weiter_tabelle).
    Die ``anmerkungen`` einer Zeile (app/planungsdruck.py) stehen als Raster
    in ihr unter ihren Zellen, über alle Spalten; die Trennlinie kommt erst
    darunter (siehe _anmerkungen_tabelle).

    Eine Buchreihe mit ``teile`` steht in mehreren Zeilen, Zellen über ihre
    Teilzeilen verbunden (siehe _teilzeilen); die Trennlinie steht erst unter
    ihrer letzten, und sie wird nicht über einen Seitenumbruch geteilt."""
    if spalten is None:
        spalten = (KLASSE, TITEL, VERLAG, ISBN, NEUPREIS, LEIHGEBUEHR)
    spalten = tuple(sp for sp in spalten if with_fee or sp.key != "leihgebuehr")
    n_cols = len(spalten)
    n_gaps = n_cols - 1
    umbruch = [i for i, sp in enumerate(spalten) if sp.umbruch]
    assert umbruch, "mindestens eine umbrechende Spalte"

    # Für jeden der n_gaps Zwischenräume wird vorab MIN_GAP reserviert, bevor
    # Spaltenbreiten überhaupt berechnet werden — sonst kann der nach Schritt 4
    # rechnerisch übrige Platz pro Lücke gegen 0 gehen, wenn der Inhalt die
    # Tabellenbreite fast ausfüllt (beobachtet 2026-08-18: "12Duden..." ohne
    # sichtbaren Abstand). effective_width ist das Budget, mit dem Schritt 1-3
    # rechnen — der danach ermittelte Gesamtinhalt passt dadurch garantiert
    # mit mindestens MIN_GAP Luft pro Lücke in CONTENT_WIDTH.
    effective_width = CONTENT_WIDTH - MIN_GAP * n_gaps

    buchreihen_zeilen = rows
    rows, bereiche, spannen, linien = _teilzeilen(rows, spalten)
    werte, breiten, koepfe = _spaltenbreiten(spalten, rows, effective_width, tuple(spannen))

    # 4) Restplatz gleichmäßig auf alle Spaltenzwischenräume verteilen —
    #    jede Spalte bleibt exakt so breit wie ihr tatsächlich benötigter
    #    Inhalt (keine Spalte länger als der längste Inhalt einer Zeile).
    #    Dank effective_width in Schritt 1-3 ist gap hier immer >= MIN_GAP.
    #    Passt die Tabelle selbst nach der Notfall-Trennung nicht, bleibt es
    #    bei MIN_GAP und sie läuft rechts über, statt dass Text aneinanderstößt.
    total_content = sum(breiten)
    gap = max((CONTENT_WIDTH - total_content) / n_gaps, MIN_GAP) if n_gaps else 0.0
    half_gap = gap / 2

    # colWidths braucht die VOLLE Spaltenbreite inkl. ihres Anteils an der
    # Lücke (reportlab zieht das TableStyle-Padding von colWidth ab, um die
    # Textfläche zu bestimmen — reine Inhaltsbreite hier würde bei jeder
    # Spalte außer der ersten/letzten ins Negative laufen).
    col_widths = [
        w + (0.0 if i == 0 else half_gap) + (0.0 if i == n_cols - 1 else half_gap)
        for i, w in enumerate(breiten)
    ]

    # Notfall-getrennte Zellen bekommen ihre Zeilen fest: reportlab kennt
    # die TRENNSTELLE nicht, gesetzt wird wie gemessen.
    rows = [{**r, **{sp.key: ZEILENUMBRUCH.join(_wrap_lines(werte[i][z], breiten[i]))
                     for i, sp in enumerate(spalten) if TRENNSTELLE in werte[i][z]}}
            for z, r in enumerate(rows)]
    # Eine über alle Spalten gespannte Zelle hat rechts das Polster ihrer
    # ersten Spalte.
    spann_breite = sum(col_widths) - (half_gap if n_cols > 1 else 0.0)
    data: list[list] = [list(koepfe)]
    buchreihen = _datenzeilen(data, buchreihen_zeilen, rows, bereiche, spalten, spann_breite)

    last_row = len(data) - 1
    # Tabellenbild wie im Original: keine Füllfarben, kein Gitternetz, 1.0pt
    # schwarze Linie unter der Kopfzeile, 1.0pt graue Trennlinie unter jeder
    # Datenzeile. Klasse/Titel/Verlag/ISBN linksbündig, Neupreis/Leihgebühr
    # rechtsbündig (nur Datenzeilen — die Kopfzeile bleibt linksbündig).
    style = [
        ("FONTNAME", (0, 0), (-1, 0), HEADER_FONT),
        ("FONTNAME", (0, 1), (-1, -1), BODY_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), CELL_FONT_SIZE),
        ("ALIGN", (0, 0), (-1, 0), "LEFT"),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, RULE_COLOR),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        # Reportlab nimmt für Klartext-Zellen (Klasse/ISBN/Neupreis/Leihgebühr)
        # standardmäßig eine andere Zeilenhöhe an (fontSize*1.2) als für die
        # Paragraph-Zellen Titel/Verlag (CELL_STYLE.leading=11.5) — das ergab
        # bei einzeiligen Zeilen eine andere Zeilenhöhe als bei umbrochenen und
        # dadurch einen row-abhängigen Rest-Versatz. LEADING gleicht das an.
        ("LEADING", (0, 0), (-1, -1), CELL_STYLE.leading),
        # TOPPADDING/BOTTOMPADDING sind bewusst NICHT symmetrisch: reportlab
        # reserviert bei TOP-VALIGN über der Textzeile die volle Oberlänge und
        # darunter die volle Unterlänge. Optisch maßgeblich ist aber die
        # Versalhöhe oben (Oberkante Großbuchstabe) und die Grundlinie unten
        # (Unterkante ohne g/p/q/Komma) — dazwischen sitzt der Text sonst zu
        # hoch. VPAD_SHIFT verschiebt ihn so weit nach unten, dass der Abstand
        # Versalhöhe→Linie darüber und Grundlinie→Linie darunter gleich groß
        # ist (kalibriert 2026-08-19: gemessen wurde die Grundlinie aus der
        # Text-Matrix des PDFs plus Helvetica-CapHeight 718/1000 — pdfplumbers
        # char-Bounding-Box taugt dafür nicht, sie ist für JEDES Zeichen exakt
        # 1 em hoch, egal ob "D" oder "g"). Summe TOP+BOTTOM bleibt 2*CELL_VPAD,
        # die Zeilenhöhe ändert sich also nicht. Reine Y-Position —
        # Schriftgröße/-farbe bleiben unverändert.
        ("TOPPADDING", (0, 0), (-1, -1), CELL_VPAD - VPAD_SHIFT),
        ("BOTTOMPADDING", (0, 0), (-1, -1), CELL_VPAD + VPAD_SHIFT),
        # ISBN ist mit 8pt kleiner als der restliche 10pt-Zeilentext (siehe
        # ISBN_FONT_SIZE) und hat damit eine kleinere Versalhöhe. Damit ihr
        # Versalhöhe/Grundlinie-Kasten auf derselben Mitte sitzt wie der der
        # 10pt-Spalten, muss ihre Grundlinie um die halbe Versalhöhen-Differenz
        # höher liegen — ISBN_VSHIFT stellt genau das ein. Reine Y-Position,
        # Schriftgröße bleibt 8pt.
        # ISBN_VSHIFT wird der ISBN-Spalte oben aufgeschlagen und unten wieder
        # abgezogen — die Zellenhöhe (und damit ggf. die Zeilenhöhe bei
        # einzeiligen Zeilen) bleibt dadurch identisch zu den anderen Spalten.
        # Gleicher Abstand zwischen allen Spalten: jede Innenkante bekommt die
        # halbe Lücke, außen (erste/letzte Spalte) bleibt 0 — Tabelle fluchtet
        # weiterhin links mit "Liste für"/Überschrift, rechts mit "gültig für".
        ("LEFTPADDING", (0, 0), (-1, -1), half_gap),
        ("RIGHTPADDING", (0, 0), (-1, -1), half_gap),
        ("LEFTPADDING", (0, 0), (0, -1), 0),
        ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
    ]
    for i, sp in enumerate(spalten):
        if sp.schrift != CELL_FONT_SIZE:
            style.append(("FONTSIZE", (i, 1), (i, -1), sp.schrift))
        if sp.rechts:
            style.append(("ALIGN", (i, 1), (i, -1), "RIGHT"))
        if sp.key == "isbn":
            # Siehe ISBN_VSHIFT oben.
            style += [
                ("TOPPADDING", (i, 1), (i, -1), CELL_VPAD - VPAD_SHIFT + ISBN_VSHIFT),
                ("BOTTOMPADDING", (i, 1), (i, -1), CELL_VPAD + VPAD_SHIFT - ISBN_VSHIFT),
            ]
    style += _buchreihen_stil(buchreihen, spannen, linien)
    if erklaerungen or weiter:
        # Erst nach der Breitenberechnung angehängt: die Erklärzeilen spannen
        # über alle Spalten und sollen keine Spalte breiter machen.
        for stern, text in erklaerungen or ():
            data.append([Paragraph(f"{escape(stern)} {escape(text)}", ERKLAER_STYLE)]
                        + [""] * (n_cols - 1))
        if weiter:
            data.append([_weiter_tabelle(weiter, spann_breite)] + [""] * (n_cols - 1))
        erste = last_row + 1
        style += [
            ("SPAN", (0, zeile), (-1, zeile)) for zeile in range(erste, len(data))
        ]
        style += [
            ("TOPPADDING", (0, erste), (-1, -1), 0),
            ("BOTTOMPADDING", (0, erste), (-1, -1), 0),
            ("TOPPADDING", (0, erste), (-1, erste), CELL_VPAD),
            # Nicht von der letzten Buchreihe getrennt auf die nächste Seite.
            ("NOSPLIT", (0, buchreihen[-1][0] if buchreihen else last_row), (-1, -1)),
        ]
    table = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle(style))
    # Von der Grundlinie der letzten Zeile bis zur Unterkante (siehe
    # masse.TABELLE_LUFT_UNTEN): Erklär- und Anmerkungszeilen stehen kleiner,
    # Erklärzeilen ohne Polster darunter.
    if erklaerungen or weiter:
        table.luft_unten = luft_unten(ERKLAER_STYLE)
    elif buchreihen_zeilen and buchreihen_zeilen[-1].get("anmerkungen"):
        table.luft_unten = CELL_VPAD + VPAD_SHIFT + luft_unten(ERKLAER_STYLE)
    else:
        table.luft_unten = TABELLE_LUFT_UNTEN
    return table


# Kopf einer leeren Tabelle mit Prüfauftrag, zum Eintragen von Hand (Vorgabe
# vom 2026-12-08): Jahrgang 1/6, ISBN 1/3, Titel 1/2 der Breite, die nach dem
# Mindestabstand zwischen den Spalten bleibt.
LEER_KOPF = (("Jahrgang", 1 / 6), ("ISBN", 1 / 3), ("Titel", 1 / 2))


def leere_tabelle(text: str) -> Table:
    """Der Kopf „Jahrgang | ISBN | Titel“ mit ``text`` als einziger Zeile, über
    alle Spalten, grau wie sonst der Satz ohne Tabelle. Kopf und Zeile stehen
    wie in :func:`render_table`, aber ohne graue Trennlinie unter der Zeile:
    die gehört nur unter Buchreihen."""
    n_cols = len(LEER_KOPF)
    half_gap = MIN_GAP / 2
    inhalt = CONTENT_WIDTH - MIN_GAP * (n_cols - 1)
    col_widths = [
        inhalt * anteil + (0.0 if i == 0 else half_gap) + (0.0 if i == n_cols - 1 else half_gap)
        for i, (_, anteil) in enumerate(LEER_KOPF)
    ]
    data = [[kopf for kopf, _ in LEER_KOPF],
            [Paragraph(escape(text), EMPTY_STYLE)] + [""] * (n_cols - 1)]
    style = [
        ("FONTNAME", (0, 0), (-1, -1), HEADER_FONT),
        ("FONTSIZE", (0, 0), (-1, -1), CELL_FONT_SIZE),
        ("LEADING", (0, 0), (-1, -1), CELL_STYLE.leading),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 1.0, RULE_COLOR),
        ("TOPPADDING", (0, 0), (-1, -1), CELL_VPAD - VPAD_SHIFT),
        ("BOTTOMPADDING", (0, 0), (-1, -1), CELL_VPAD + VPAD_SHIFT),
        ("LEFTPADDING", (0, 0), (-1, -1), half_gap),
        ("RIGHTPADDING", (0, 0), (-1, -1), half_gap),
        ("LEFTPADDING", (0, 0), (0, -1), 0),
        ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
        ("SPAN", (0, 1), (-1, 1)),
    ]
    table = Table(data, colWidths=col_widths, hAlign="LEFT")
    table.setStyle(TableStyle(style))
    table.luft_unten = CELL_VPAD + VPAD_SHIFT + luft_unten(EMPTY_STYLE)
    return table
