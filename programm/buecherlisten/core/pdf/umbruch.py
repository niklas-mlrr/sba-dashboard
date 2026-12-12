"""Text vermessen und umbrechen: Wörter, Trennstellen, Spaltenbreiten.

Teil von :mod:`buecherlisten.core.layout` (seit 2026-12-10 ein Paket);
importiert wird weiter über ``buecherlisten.core.layout``.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from itertools import combinations, product

from reportlab.pdfbase.pdfmetrics import stringWidth

from .masse import (
    BODY_FONT,
    CELL_FONT_SIZE,
    HEADER_FONT,
    WIDTH_EPSILON,
)

# Leerzeichen, an denen umbrochen wird - wie reportlabs Paragraph: das
# geschützte Leerzeichen (\xa0) gehört zum Wort. ``str.split()`` ohne Argument
# trennt auch dort und würde Breiten messen, die der Satz nie erzeugt.
_UMBRUCH = re.compile(r"[^\S\xa0]+")


def _woerter(text: str) -> list[str]:
    return [wort for wort in _UMBRUCH.split(text) if wort]


# Notfall-Trennstelle (Vorgabe vom 2026-11-11): in einem Wort, das die Tabelle
# sonst über den rechten Rand drückt, eine Stelle, an der ohne Leerzeichen
# umbrochen werden darf - hinter einem Bindestrich oder zwischen zwei Zeichen
# (siehe _notfall_trennen). Ein Zeichen aus dem privaten Bereich, nie gedruckt.
TRENNSTELLE = "\ue001"


def _stuecke(text: str) -> list[tuple[str, str]]:
    """Die unteilbaren Stücke eines Texts, je mit dem, was sie vom vorigen
    trennt: " " zwischen Wörtern, "" an einer TRENNSTELLE."""
    stuecke: list[tuple[str, str]] = []
    for wort in _woerter(text):
        for i, stueck in enumerate(wort.split(TRENNSTELLE)):
            if stueck:
                stuecke.append((" " if i == 0 else "", stueck))
    return stuecke


# Ein erzwungener Zeilenumbruch in einem Zellwert: im Paragraph ``<br/>``
# (siehe _zelle), beim Messen das Ende einer Zeile. app/planungsdruck.py setzt
# ihn vor und hinter einen Jahrgang mit Jahreszusatz.
ZEILENUMBRUCH = "\n"
# Hängender Einzug (Vorgabe vom 2026-11-10): steht in einer Zeile des Werts
# hinter „7 (“; bricht der Zusatz danach um, beginnt jede weitere Zeile
# bündig unter seinem Anfang („ab“, „bis“, „von“). Ein Zeichen aus dem
# privaten Bereich: kein Leerzeichen, nie gedruckt, beim Messen entfernt.
EINZUG = "\ue000"


def _einzug(teil: str, font: str = BODY_FONT, size: float = CELL_FONT_SIZE) -> tuple[str, str, float]:
    """(Kopf, Rest, Breite des Kopfs) einer Zeile; ohne Einzug ist der Kopf leer."""
    kopf, _, rest = teil.rpartition(EINZUG)
    return kopf, rest, stringWidth(kopf, font, size) if kopf else 0.0


def _zeilen_breite(text: str, font: str = BODY_FONT, size: float = CELL_FONT_SIZE) -> float:
    """Die Breite der breitesten erzwungenen Zeile eines Werts."""
    return max(stringWidth(teil.replace(EINZUG, ""), font, size)
               for teil in text.split(ZEILENUMBRUCH))


def _raw_width(header: str, values: list[str], *, value_size: float = CELL_FONT_SIZE) -> float:
    """Reine Inhaltsbreite (kein Zellenpolster) = längster Kopf- oder Zellentext.

    "Länge" heißt hier immer gemessene Textbreite (`stringWidth`), nie
    Zeichenanzahl — ein kurzes "M" ist breiter als ein langes "iii". Ein Wert
    mit erzwungenem Umbruch ist so breit wie seine breiteste Zeile.
    """
    widths = [stringWidth(header, HEADER_FONT, CELL_FONT_SIZE)]
    widths += [_zeilen_breite(v, BODY_FONT, value_size) for v in values]
    return (max(widths) + WIDTH_EPSILON) if widths else 0.0


def _wrap_lines(text: str, width: float, *, font: str = BODY_FONT, size: float = CELL_FONT_SIZE) -> list[str]:
    """Greedy Wortumbruch wie reportlabs Paragraph (Standard, ohne Silbentrennung).

    Bricht ausschließlich an Leerzeichen — ein einzelnes Wort, das breiter als
    `width` ist, bleibt trotzdem als Ganzes auf einer Zeile (siehe Gotcha zu
    splitLongWords bei CELL_STYLE) - und an jedem erzwungenen Umbruch. Hinter
    einem Einzug (EINZUG) steht der Rest um die Breite des Kopfs eingerückt:
    er bricht auf ``width`` minus diese Breite um, der Kopf hängt vor seiner
    ersten Zeile."""
    return [zeile for zeile, _ in _umbrochen(text, width, font=font, size=size)]


def _umbrochen(
    text: str, width: float, *, font: str = BODY_FONT, size: float = CELL_FONT_SIZE,
) -> list[tuple[str, float]]:
    """Die Zeilen von :func:`_wrap_lines` mit ihrer Breite samt Einzug."""
    zeilen: list[tuple[str, float]] = []
    for teil in text.split(ZEILENUMBRUCH):
        kopf, rest, kopf_w = _einzug(teil, font, size)
        for i, zeile in enumerate(_wrap_einfach(rest, width - kopf_w, font=font, size=size)):
            zeilen.append((kopf + zeile if i == 0 else zeile,
                           kopf_w + stringWidth(zeile, font, size)))
    return zeilen


def _wrap_einfach(text: str, width: float, *, font: str, size: float) -> list[str]:
    stuecke = _stuecke(text)
    if not stuecke:
        return [""]
    lines: list[str] = []
    current = stuecke[0][1]
    for trenner, stueck in stuecke[1:]:
        candidate = current + trenner + stueck
        if stringWidth(candidate, font, size) <= width:
            current = candidate
        else:
            lines.append(current)
            current = stueck
    lines.append(current)
    return lines


def _wrap_info(
    text: str, width: float, *, font: str = BODY_FONT, size: float = CELL_FONT_SIZE,
) -> tuple[int, float]:
    """(Zeilenzahl, breiteste tatsächlich benötigte Zeile) beim Umbruch auf `width`."""
    lines = _umbrochen(text, width, font=font, size=size)
    max_line_w = max((breite for _, breite in lines), default=0.0)
    return len(lines), max_line_w + WIDTH_EPSILON


def _max_word_width(values: list[str], *, font: str = BODY_FONT, size: float = CELL_FONT_SIZE) -> float:
    """Breitestes einzelnes Wort über alle Werte — `_wrap_lines` bricht nie
    innerhalb eines Worts um, also kann eine Spalte nie schmaler werden als
    das breiteste unteilbare Wort, das in ihr vorkommt - hinter einem Einzug
    samt dessen Breite (das erste Wort hängt ohnehin am Kopf)."""
    widest = 0.0
    for v in values:
        for teil in v.split(ZEILENUMBRUCH):
            _, rest, kopf_w = _einzug(teil, font, size)
            for _, stueck in _stuecke(rest):
                widest = max(widest, kopf_w + stringWidth(stueck, font, size))
    return widest + WIDTH_EPSILON if widest else 0.0


def _breiten_kandidaten(values: list[str]) -> list[float]:
    """Alle Breiten, bei denen sich der Umbruch einer Spalte ändern kann: die
    Breiten jeder zusammenhängenden Wortfolge eines Werts."""
    kandidaten = set()
    for v in (teil for wert in values for teil in wert.split(ZEILENUMBRUCH)):
        _, rest, kopf_w = _einzug(v)
        stuecke = _stuecke(rest)
        for a in range(len(stuecke)):
            folge = stuecke[a][1]
            kandidaten.add(kopf_w + stringWidth(folge, BODY_FONT, CELL_FONT_SIZE) + WIDTH_EPSILON)
            for trenner, stueck in stuecke[a + 1:]:
                folge += trenner + stueck
                kandidaten.add(kopf_w + stringWidth(folge, BODY_FONT, CELL_FONT_SIZE) + WIDTH_EPSILON)
    return sorted(kandidaten)


def _notfall_trennen(
    werte: list[list[str]], koepfe: list[float], verfuegbar: float, teilbar: list[list[bool]],
) -> list[list[str]]:
    """Die Werte der umbrechenden Spalten, so getrennt, dass die Tabelle in die
    Breite passt (Vorgabe vom 2026-11-11).

    Solange nicht einmal jede Spalte auf ihr breitestes Stück passt, wird das
    breiteste Stück aufgebrochen, das eine Spalte breiter als ihren Kopf hält:
    zuerst hinter seinen Bindestrichen, hat es keine (mehr), zwischen allen
    Zeichen - überall, wo es in dieser Spalte steht. Nur Zellen mit
    ``teilbar`` werden getrennt (nicht die Jahrgänge mit Zusatz). Passt es
    auch dann nicht, bleibt der Überstand.
    """
    werte = [list(spalte) for spalte in werte]
    while sum(max(_max_word_width(w), k) for w, k in zip(werte, koepfe, strict=True)) > verfuegbar:
        breitestes: tuple[float, int, str] | None = None
        for s, (spalte, kopf_w) in enumerate(zip(werte, koepfe, strict=True)):
            stuecke = [stueck for wert, ja in zip(spalte, teilbar[s], strict=True) if ja
                       for teil in wert.split(ZEILENUMBRUCH)
                       for _, stueck in _stuecke(_einzug(teil)[1]) if len(stueck) > 1]
            if not stuecke:
                continue
            stueck = max(stuecke, key=lambda x: stringWidth(x, BODY_FONT, CELL_FONT_SIZE))
            breite = stringWidth(stueck, BODY_FONT, CELL_FONT_SIZE) + WIDTH_EPSILON
            # Nur ein Stück, das seine Spalte breit hält, macht sie schmaler.
            if breite > kopf_w and breite >= _max_word_width(spalte) - 1e-6 and (
                    breitestes is None or breite > breitestes[0]):
                breitestes = (breite, s, stueck)
        if breitestes is None:
            break
        _, s, stueck = breitestes
        if re.search(r"-(?=.)", stueck):
            getrennt = re.sub(r"-(?=.)", "-" + TRENNSTELLE, stueck)
        else:
            getrennt = TRENNSTELLE.join(stueck)
        werte[s] = [wert.replace(stueck, getrennt) if ja else wert
                    for wert, ja in zip(werte[s], teilbar[s], strict=True)]
    return werte


@dataclass(frozen=True)
class _Umbruch:
    """Ein Umbruch einer Spalte: die kleinste Breite, bei der er entsteht, die
    Zeilen je Tabellenzeile und die Breite, die er tatsächlich braucht."""

    breite: float
    zeilen: tuple[int, ...]
    genutzt: float


def _umbrueche(werte: list[str], kopf_w: float) -> list[_Umbruch]:
    """Alle verschiedenen Umbrüche einer Spalte, aufsteigend nach Breite.

    Die schmalste Breite ist das breiteste unteilbare Wort, nie schmaler als
    der Kopf (der bricht nicht um). Mit der Breite werden die Zeilen jedes
    Werts nur weniger; ein Umbruch kommt also nie wieder, und zwischen zwei
    Einträgen gilt der schmalere."""
    minimum = max(_max_word_width(werte), kopf_w)
    umbrueche: list[_Umbruch] = []
    for breite in [minimum, *(k for k in _breiten_kandidaten(werte) if k > minimum)]:
        infos = [_wrap_info(v, breite) for v in werte]
        zeilen = tuple(n for n, _ in infos)
        if umbrueche and umbrueche[-1].zeilen == zeilen:
            continue
        umbrueche.append(_Umbruch(breite, zeilen, max([kopf_w, *(w for _, w in infos)])))
    return umbrueche


def _hoehe(je_spalte: tuple[tuple[int, ...], ...],
           spannen: tuple[tuple[int, int, int], ...]) -> float:
    """Die Höhe der Tabelle in Zeilen aus den Zeilen jeder umbrechenden Spalte
    je Tabellenzeile.

    Ohne ``spannen`` ist jede Tabellenzeile so hoch wie ihre höchste Zelle.
    ``spannen`` sind verbundene Zellen (Spalte unter den umbrechenden, erste
    und letzte Tabellenzeile; die Verlagsliste, Vorgabe vom 2026-12-12): sie
    zählen in keiner ihrer Zeilen mit, sondern brauchen nur, dass ihre Zeilen
    zusammen hoch genug sind - reichen sie nicht, wird jede gleich viel höher,
    wie reportlab sie setzt (gemessen 2026-12-12). Ein Titel über zwei
    Teilzeilen darf so zweizeilig sein, ohne dass die Buchreihe höher wird.
    """
    if not spannen:
        return sum(max(z) for z in zip(*je_spalte, strict=True))
    bedeckt = {(k, r) for k, a, b in spannen for r in range(a, b + 1)}
    zeilen = len(je_spalte[0])
    hoehen = [float(max([1, *(z[r] for k, z in enumerate(je_spalte) if (k, r) not in bedeckt)]))
              for r in range(zeilen)]
    for k, a, b in sorted(spannen, key=lambda s: (s[2], s[1])):
        fehlt = je_spalte[k][a] - sum(hoehen[a:b + 1])
        if fehlt > 0:
            for r in range(a, b + 1):
                hoehen[r] += fehlt / (b - a + 1)
    return sum(hoehen)


def _aufteilen(werte: list[list[str]], koepfe: list[float], verfuegbar: float,
               spannen: tuple[tuple[int, int, int], ...] = ()) -> list[float]:
    """Die Breiten der umbrechenden Spalten (Vorgabe vom 2026-11-11).

    Probiert jeden Umbruch jeder Spalte außer der letzten (:func:`_umbrueche`);
    die letzte bekommt den Rest. Gewählt wird die Aufteilung, mit der die
    Tabelle am wenigsten Zeilen hoch ist (:func:`_hoehe`, mit verbundenen
    Zellen ``spannen``); bei Gleichstand die mit den wenigsten Zellzeilen (keine
    Spalte bricht um, ohne dass es Höhe spart), dann die schmalste. Jede Spalte
    ist nur so breit wie ihre breiteste Zeile.

    ``koepfe`` sind die Breiten der Köpfe. Passen nicht einmal die schmalsten
    Umbrüche, bekommt jede Spalte ihren schmalsten: die Tabelle wird dann
    geringfügig breiter (unvermeidbar bei einem einzelnen sehr breiten Wort).
    """
    umbrueche = [_umbrueche(w, k) for w, k in zip(werte, koepfe, strict=True)]
    *vorne, letzte = umbrueche
    letzte_breiten = [u.breite for u in letzte]
    best: tuple[tuple[float, int, float], tuple[_Umbruch, ...]] | None = None
    for kombi in product(*vorne):
        rest = verfuegbar - sum(u.breite for u in kombi)
        i = bisect_right(letzte_breiten, rest) - 1
        if i < 0:
            continue
        wahl = (*kombi, letzte[i])
        je_spalte = tuple(u.zeilen for u in wahl)
        # Gerundet: gleich hohe Aufteilungen sollen nicht an Kommastellen scheitern.
        key = (round(_hoehe(je_spalte, spannen), 6), sum(sum(z) for z in je_spalte),
               sum(u.genutzt for u in wahl))
        if best is None or key < best[0]:
            best = (key, wahl)
    wahl = best[1] if best else tuple(u[0] for u in umbrueche)
    return [u.genutzt for u in wahl]


def _lange_koepfe(breiten: list[float], lang: dict[int, float], verfuegbar: float) -> tuple[int, ...]:
    """Die Spalten, deren Kopf lang geschrieben wird (Vorgabe vom 2026-11-11).

    ``lang`` ist je Spalte mit kurzem Kopf ihre Breite mit langem. Es gewinnt
    die Auswahl mit den meisten langen Köpfen, die neben ``breiten`` noch in
    ``verfuegbar`` passt; bei Gleichstand die, deren Spalten am weitesten
    vorn stehen ("Jahrgang" vor "Leihgebühr" vor "Rücklagen").
    """
    frei = verfuegbar - sum(breiten)
    for anzahl in range(len(lang), 0, -1):
        # combinations liefert in lexikographischer Folge: vordere Spalten zuerst.
        for wahl in combinations(sorted(lang), anzahl):
            if sum(lang[i] - breiten[i] for i in wahl) <= frei:
                return wahl
    return ()
