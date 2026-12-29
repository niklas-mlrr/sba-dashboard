"""Grundpaket und Wahlbereiche einer Jahrgangsliste, nach den Wahlregeln.

Die Blätter ``Fächer`` und ``Wahlregeln`` sagen, was ein Jahrgang belegt;
IServ sagt, was man in seiner Bücherliste wählen kann. Dieses Modul vergleicht
beides und ordnet die Bücher ein (:func:`ordne_ein`). Verglichen wird über die
**Bücher**: welche Zusammenstellungen erlauben die Regeln, welche lässt die
Liste zu? Sind es genau dieselben, bleibt die Liste, wie sie ist, gleich wie
sie aufgeteilt ist und heißt. Sonst steht der Vorschlag darin.

IServ kennt je Wahlbereich nur „genau eine Option“. „2 aus Bi, Ch, Ph“ wird
deshalb zu den Optionen „Bi + Ch“, „Bi + Ph“, „Ch + Ph“. Auswahlen mit
denselben Büchern sind eine Option; ein Fach ohne Buch, das dazukommen kann,
steht dort in Klammern („Bi + Ch + Ph + (If)“).

Regeln und Farben: README von buecherlisten/planung/, „Wahlbereiche aus den
Wahlregeln“.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import combinations, product
from math import comb, prod

from buecherlisten.planung import (
    Buchplanung,
    aktive_paare,
    buecher_der_regeln,
)
from buecherlisten.planung.faecher import (
    FREIWILLIG,
    PFLICHT,
    WAHLPFLICHT,
    Wahlregel,
    fehler,
    isbn_schluessel,
    lies_jahrgaenge,
    lies_optionen,
)
from buecherlisten.planung.farben import Jahrgangszeile, entschiedener_stand

from .buecherlisten import (
    AENDERUNG,
    AUSMUSTERUNG,
    EINFUEHRUNG,
    Bereich,
    Buch,
    Liste,
    Option,
    Vergleich,
)

# Mehr Optionen schlägt niemand für einen Wahlbereich vor (Vorgabe vom
# 2026-12-29): dann nennt die Seite die individuelle Ausleihe als Möglichkeit.
HOECHSTENS_OPTIONEN = 5
# Darüber wird nicht mehr ausgerechnet, was sich zusammenstellen lässt.
_RECHENGRENZE = 5000

# Bücher als ISBNs; eine Zusammenstellung ist, was ein Kind am Ende bekommt.
Isbns = frozenset[str]


@dataclass(frozen=True)
class Einordnung:
    """Die Liste mit eingeordneten Büchern. ``rest`` hat keine Stelle,
    ``hinweise`` stehen über der Liste, ``abweichend``: IServ lässt etwas
    anderes wählen als die Regeln."""

    liste: Liste
    rest: tuple[Buch, ...]
    hinweise: tuple[str, ...] = ()
    abweichend: bool = False


@dataclass(frozen=True)
class _Auswahl:
    """Eine erlaubte Auswahl: die Fächer (oder Buchtitel) und ihre Bücher."""

    namen: tuple[str, ...]
    buecher: Isbns


@dataclass(frozen=True)
class _Wahl:
    """Eine Option des Vorschlags. ``namen`` sind alle Fächer darin, auch die
    in Klammern."""

    titel: str
    buecher: Isbns
    namen: frozenset[str]


@dataclass(frozen=True)
class _Block:
    """Ein Wahlbereich des Vorschlags: eine Regel, oder mehrere, die sich ein
    Buch teilen. ``auswahlen`` ist leer, wenn es zu viele sind."""

    name: str
    auswahlen: tuple[_Auswahl, ...]
    anzahl: int
    namen: frozenset[str]
    buecher: Isbns

    @property
    def kern(self) -> Isbns:
        """Was in jeder Auswahl steckt, ist keine Wahl: es gehört ins Grundpaket."""
        if not self.auswahlen:
            return frozenset()
        return frozenset.intersection(*(a.buecher for a in self.auswahlen))

    @property
    def optionen(self) -> tuple[_Wahl, ...]:
        """Je Bücherkombination eine Option - keine, wenn es nichts zu wählen gibt."""
        je_buecher: dict[Isbns, list[tuple[str, ...]]] = {}
        for auswahl in self.auswahlen:
            je_buecher.setdefault(auswahl.buecher - self.kern, []).append(auswahl.namen)
        if len(je_buecher) < 2:
            return ()
        return tuple(_Wahl(_optionstitel(namen), buecher, frozenset().union(*namen))
                     for buecher, namen in je_buecher.items())

    @property
    def zu_viele(self) -> bool:
        return not self.auswahlen or len(self.optionen) > HOECHSTENS_OPTIONEN


def _optionstitel(auswahlen: Sequence[tuple[str, ...]]) -> str:
    """„Bi + Ch + Ph + (If)“: in Klammern, was dazukommen kann, ohne dass sich
    an den Büchern etwas ändert. Ist keine Auswahl in allen enthalten, stehen
    sie mit „oder“ da („Religion oder Werte und Normen“)."""
    kleinste = min(auswahlen, key=len)
    if not all(set(kleinste) <= set(namen) for namen in auswahlen):
        return " oder ".join(" + ".join(namen) or "ohne" for namen in auswahlen)
    dazu = dict.fromkeys(n for namen in auswahlen for n in namen if n not in kleinste)
    return " + ".join([*kleinste, *(f"({n})" for n in dazu)]) or "ohne"


# ── Aus den Regeln ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class _Soll:
    """Was der Jahrgang laut Datei führt: ``pflicht`` steht im Grundpaket, die
    ``bloecke`` sind zu wählen. ``pflichtfaecher`` klein geschrieben, ``faecher``:
    je Buch seine Fächer im Jahrgang."""

    pflicht: Isbns
    pflichtfaecher: frozenset[str]
    bloecke: tuple[_Block, ...]
    faecher: Mapping[str, frozenset[str]]
    kuerzel: Mapping[str, str]

    @property
    def grundpaket(self) -> Isbns:
        return self.pflicht.union(*(b.kern for b in self.bloecke))

    @property
    def geregelt(self) -> Isbns:
        """Die Bücher, deren Stelle feststeht; die übrigen haben ein Fach ohne Status."""
        return self.pflicht.union(*(b.buecher for b in self.bloecke))


def _anzahlen(regel: Wahlregel, optionen: int) -> range:
    hoechstens = optionen if regel.hoechstens is None else min(regel.hoechstens, optionen)
    return range(regel.mindestens or 0, hoechstens + 1)


def _block(regel: Wahlregel, stand: Buchplanung, je_fach: Mapping[str, Isbns],
           pflicht: Isbns, wahlbuecher: Isbns) -> _Block:
    """Eine Regel mit allen Auswahlen, die sie erlaubt. Bücher, die eine Regel
    selbst nennt (``wahlbuecher``), zählen nur dort, nicht zu ihrem Fach."""
    je_kuerzel = {a.kuerzel.casefold(): a.fach for a in stand.fachangaben if a.kuerzel}
    titel = {isbn_schluessel(b.isbn): (b.isbn, b.titel) for b in stand.buecher}

    def teil(text: str) -> tuple[str, Isbns]:
        if schluessel := isbn_schluessel(text):
            isbn, name = titel[schluessel]
            return name, frozenset({isbn} & wahlbuecher) - pflicht
        fach = je_kuerzel[text.casefold()]
        return fach, je_fach.get(fach.casefold(), frozenset()) - pflicht - wahlbuecher

    optionen = [[teil(text) for text in option] for option in lies_optionen(regel.optionen)]
    anzahlen = _anzahlen(regel, len(optionen))
    moeglich = sum(comb(len(optionen), k) for k in anzahlen)
    auswahlen = () if moeglich > _RECHENGRENZE else tuple(
        _Auswahl(tuple(dict.fromkeys(name for option in gewaehlt for name, _ in option)),
                 frozenset().union(*(isbns for option in gewaehlt for _, isbns in option)))
        for k in anzahlen for gewaehlt in combinations(optionen, k))
    return _Block(
        name=regel.name, auswahlen=auswahlen, anzahl=moeglich,
        namen=frozenset(name for option in optionen for name, _ in option),
        buecher=frozenset().union(*(isbns for option in optionen for _, isbns in option)))


def _verbunden(a: _Block, b: _Block) -> _Block:
    """Zwei Regeln, die sich ein Buch teilen, als ein Wahlbereich - in zweien
    stünde es doppelt."""
    anzahl = a.anzahl * b.anzahl
    zu_viele = not a.auswahlen or not b.auswahlen or anzahl > _RECHENGRENZE
    return _Block(
        name=f"{a.name} / {b.name}", anzahl=anzahl,
        auswahlen=() if zu_viele else tuple(
            _Auswahl(tuple(dict.fromkeys(x.namen + y.namen)), x.buecher | y.buecher)
            for x, y in product(a.auswahlen, b.auswahlen)),
        namen=a.namen | b.namen, buecher=a.buecher | b.buecher)


def _soll(stand: Buchplanung, jahrgang: int) -> _Soll:
    """Grundpaket und Wahlbereiche aus ``Fächer`` und ``Wahlregeln`` (ohne Fehler)."""
    status = {a.fach.casefold(): a.status_in(jahrgang) for a in stand.fachangaben}
    faecher = {
        buch.isbn: frozenset(fach for fach, j in aktive_paare(stand, buch) if j == jahrgang)
        for buch in stand.buecher}
    faecher = {isbn: namen for isbn, namen in faecher.items() if namen}
    je_fach: dict[str, set[str]] = {}
    for isbn, namen in faecher.items():
        for fach in namen:
            je_fach.setdefault(fach.casefold(), set()).add(isbn)
    regeln = [r for r in stand.wahlregeln
              if jahrgang in lies_jahrgaenge(r.jahrgaenge, stand.jahrgangsspalten)]
    genannt = frozenset(isbn for isbn in faecher if any(r.nennt_isbn(isbn) for r in regeln))
    kuerzel = {a.fach.casefold(): a.kuerzel for a in stand.fachangaben if a.kuerzel}
    # Die übrigen Bücher eines Fachs, das nur über Bücher gewählt wird, bekommen alle.
    ueber_kuerzel = {fach for fach, k in kuerzel.items() if any(r.nennt(k) for r in regeln)}
    pflicht = frozenset(
        isbn for isbn, namen in faecher.items() for fach in (n.casefold() for n in namen)
        if status.get(fach) == PFLICHT or (
            status.get(fach) == WAHLPFLICHT and fach not in ueber_kuerzel
            and isbn not in genannt))
    bloecke: list[_Block] = []
    for regel in regeln:
        neu = _block(regel, stand, {f: frozenset(i) for f, i in je_fach.items()},
                     pflicht, genannt)
        for block in [b for b in bloecke if b.buecher & neu.buecher]:
            bloecke.remove(block)
            neu = _verbunden(block, neu)
        bloecke.append(neu)
    return _Soll(pflicht, frozenset(f for f, s in status.items() if s == PFLICHT),
                 tuple(bloecke), faecher, kuerzel)


# ── Mit IServ vergleichen ────────────────────────────────────────────────────


@dataclass
class _Teil:
    """Regeln und Wahlbereiche aus IServ, die über Bücher oder Namen
    zusammenhängen. Nur sie müssen zusammenpassen."""

    bloecke: list[_Block] = field(default_factory=list)
    bereiche: list[int] = field(default_factory=list)


def _nennt(titel: str, namen: Iterable[str], kuerzel: Mapping[str, str]) -> frozenset[str]:
    """Die Fächer, die ein Titel aus IServ nennt: ganz oder in Teilen („Ge + DS“)."""
    texte = {" ".join(t.split()).casefold()
             for t in (titel, *re.split(r"\+|&|/|,|\bund\b", titel))}
    return frozenset(n for n in namen
                     if {n.casefold(), kuerzel.get(n.casefold(), n).casefold()} & texte)


def _isbns(option: Option) -> Isbns:
    return frozenset(buch.isbn for buch in option.buecher)


def _teile(soll: _Soll, bereiche: Sequence[Bereich]) -> list[_Teil]:
    teile = [_Teil(bloecke=[block]) for block in soll.bloecke]
    for nummer, bereich in enumerate(bereiche):
        isbns = frozenset().union(*map(_isbns, bereich.optionen))

        def passt(teil: _Teil, isbns: Isbns = isbns, bereich: Bereich = bereich) -> bool:
            return any(
                block.buecher & isbns
                or block.name.casefold() == bereich.titel.strip().casefold()
                or any(_nennt(o.titel, block.namen, soll.kuerzel) for o in bereich.optionen)
                for block in teil.bloecke)

        zusammen = [teil for teil in teile if passt(teil)]
        neu = _Teil([b for t in zusammen for b in t.bloecke],
                    [n for t in zusammen for n in t.bereiche] + [nummer])
        teile = [teil for teil in teile if teil not in zusammen] + [neu]
    return teile


def _gleichwertig(teil: _Teil, bereiche: Sequence[Sequence[Isbns]], grund: Isbns,
                  soll: _Soll) -> bool:
    """Lassen die Wahlbereiche genau die Zusammenstellungen der Regeln zu?
    Doppelt darf dabei kein Buch vorkommen."""
    bereiche = [optionen or [frozenset()] for optionen in bereiche]
    in_bereichen = frozenset().union(*(o for optionen in bereiche for o in optionen))
    eigene = frozenset().union(*(b.buecher for b in teil.bloecke)) | (
        in_bereichen & soll.geregelt)
    if any(not b.auswahlen for b in teil.bloecke) or max(
            prod(len(b.auswahlen) for b in teil.bloecke), prod(map(len, bereiche)),
    ) > _RECHENGRENZE:
        return False
    fest = grund & eigene
    moeglich = set()
    for gewaehlt in product(*bereiche):
        stapel = [fest, *(option & eigene for option in gewaehlt)]
        isbns = frozenset().union(*stapel)
        if len(isbns) != sum(map(len, stapel)):
            return False
        moeglich.add(isbns)
    erlaubt = {(soll.pflicht & eigene).union(*(a.buecher for a in gewaehlt))
               for gewaehlt in product(*(b.auswahlen for b in teil.bloecke))}
    return moeglich == erlaubt


def _ergaenzt(teil: _Teil, bereiche: Sequence[Bereich], fehlend: Isbns,
              soll: _Soll) -> list[list[Isbns]]:
    """Die Bücher der Wahlbereiche aus IServ, dazu, was in der Liste ganz
    fehlt: dort, wo ein Buch steht, das genau so gewählt wird, sonst in der
    Option, deren Titel das Fach nennt."""
    def wann(isbn: str) -> frozenset[tuple[int, int]]:
        return frozenset((i, j) for i, block in enumerate(teil.bloecke)
                         for j, a in enumerate(block.auswahlen) if isbn in a.buecher)

    offen = {isbn: wann(isbn) for block in teil.bloecke
             for isbn in (block.buecher & fehlend) - block.kern}
    heraus = []
    for bereich in bereiche:
        je_option = [_isbns(option) for option in bereich.optionen]
        for isbn, auswahlen in offen.items():
            stellen = {i for i, isbns in enumerate(je_option)
                       if any(wann(b) == auswahlen for b in isbns - fehlend)} or {
                i for i, option in enumerate(bereich.optionen)
                if _nennt(option.titel, soll.faecher[isbn], soll.kuerzel)}
            je_option = [isbns | {isbn} if i in stellen else isbns
                         for i, isbns in enumerate(je_option)]
        heraus.append(je_option)
    return heraus


# ── Einordnen ────────────────────────────────────────────────────────────────


def _an_stelle(buch: Buch, art: str, hinweis: str) -> Buch:
    """Die Zeile eines Buchs, das in der Liste steht, nur nicht (nur) hier:
    gelb, der Strich blau (hier eintragen) oder rot (hier entfernen)."""
    if not isinstance(buch.farben, Jahrgangszeile):
        return buch
    return replace(buch, farben=replace(buch.farben, stelle=art, stelle_hinweis=hinweis))


class _Einordner:
    """Baut die Bereiche der Seite aus denen in IServ und dem Soll."""

    def __init__(self, liste: Liste, fehlend: Sequence[Buch], soll: _Soll, *,
                 markieren: bool) -> None:
        self.soll = soll
        self.markieren = markieren
        self.in_liste = {b.isbn: b for b in liste.alle_buecher}
        self.fehlend = {b.isbn: b for b in fehlend}
        self.zeilen = {**self.fehlend, **self.in_liste}
        self.gesetzt: set[str] = set()
        self.abweichend = False

    def art(self, art: str) -> str:
        return art if self.markieren else ""

    def buecher(self, vorhanden: Sequence[Buch], ziel: Isbns, wo: str,
                ) -> tuple[tuple[Buch, ...], bool]:
        """Die Zeilen einer Tabelle, die ``ziel`` enthalten soll, und ob sich
        an der Einteilung etwas ändert (ein ganz fehlendes Buch zählt nicht)."""
        zeilen = []
        geaendert = False
        for buch in vorhanden:
            falsch = buch.isbn in self.soll.geregelt and buch.isbn not in ziel
            geaendert |= falsch
            zeilen.append(_an_stelle(buch, AUSMUSTERUNG, f"Buchreihe gehört nicht {wo}")
                          if falsch else buch)
        hier = {buch.isbn for buch in vorhanden}
        dazu = [self.zeilen[isbn] for isbn in ziel - hier if isbn in self.zeilen]
        for buch in sorted(dazu, key=lambda b: (b.titel.casefold(), b.isbn)):
            if buch.isbn in self.in_liste:
                geaendert = True
                buch = _an_stelle(buch, EINFUEHRUNG, f"Buchreihe gehört {wo}")
            self.gesetzt.add(buch.isbn)
            zeilen.append(buch)
        self.abweichend |= geaendert
        return tuple(zeilen), geaendert

    def spaetere(self, namen: Iterable[str], ziel: Isbns) -> Isbns:
        """Dazu die Bücher dieser Fächer, die in der Liste stehen, ohne dieses
        Schuljahr zu gelten (geplant, gerade ausgemustert): am selben Ort."""
        gesucht = {n.casefold() for n in namen}
        pflicht = self.soll.pflichtfaecher

        def passt(buch: Buch) -> bool:
            faecher = {f.casefold() for f in buch.faecher}
            # Ein Pflichtfach geht vor: das Buch steht dann nur im Grundpaket.
            return bool(gesucht & (faecher & pflicht or faecher))

        return ziel | {isbn for isbn, buch in self.fehlend.items()
                       if isbn not in self.soll.faecher and passt(buch)}

    def behalten(self, bereich: Bereich, ziele: Sequence[Isbns]) -> Bereich:
        """Ein Wahlbereich, der passt: nur was ganz fehlt, kommt dazu."""
        optionen = []
        for option, ziel in zip(bereich.optionen, ziele, strict=True):
            namen = _nennt(option.titel, {f for b in self.fehlend.values() for f in b.faecher},
                           self.soll.kuerzel)
            faecher = {f for isbn in ziel for f in self.soll.faecher.get(isbn, ())}
            zeilen, _ = self.buecher(option.buecher, self.spaetere(faecher | namen, ziel), "hierher")
            optionen.append(replace(option, buecher=zeilen))
        return replace(bereich, optionen=tuple(optionen))

    def neue_option(self, wahl: _Wahl) -> Option:
        zeilen, _ = self.buecher((), self.spaetere(wahl.namen, wahl.buecher),
                                 f"in die Option „{wahl.titel}“")
        return Option(wahl.titel, zeilen, art=self.art(EINFUEHRUNG),
                      hinweis="Option fehlt in IServ" if self.markieren else "")

    def neuer_bereich(self, block: _Block) -> Bereich:
        self.abweichend = True
        return Bereich(block.name, False, tuple(map(self.neue_option, block.optionen)),
                       art=self.art(EINFUEHRUNG),
                       hinweis="Wahlbereich fehlt in IServ" if self.markieren else "")

    def alte_option(self, option: Option) -> Option:
        zeilen, _ = self.buecher(option.buecher, frozenset(), "in diese Option")
        self.abweichend = True
        return replace(option, buecher=zeilen, art=AUSMUSTERUNG,
                       hinweis="Option passt zu keiner Auswahl der Wahlregeln")

    def alter_bereich(self, bereich: Bereich) -> Bereich:
        return replace(bereich, optionen=tuple(map(self.alte_option, bereich.optionen)),
                       art=AUSMUSTERUNG, hinweis="Wahlbereich gehört zu keiner Wahlregel")

    def angepasst(self, bereich: Bereich, block: _Block) -> Bereich:
        """Ein Wahlbereich aus IServ, umgebaut zu dem der Regel."""
        wahlen = dict(enumerate(block.optionen))
        paare = _zuordnung([[self._naehe(option, wahl) for wahl in wahlen.values()]
                            for option in bereich.optionen])
        optionen = []
        geaendert = len(paare) != len(bereich.optionen) or len(paare) != len(wahlen)
        for i, option in enumerate(bereich.optionen):
            if i not in paare:
                optionen.append(self.alte_option(option))
                continue
            wahl = wahlen.pop(paare[i])
            zeilen, anders = self.buecher(
                option.buecher, self.spaetere(wahl.namen, wahl.buecher), "in diese Option")
            geaendert |= anders
            optionen.append(replace(
                option, buecher=zeilen, art=AENDERUNG if anders else "",
                hinweis=f"Vorschlag: {wahl.titel}" if anders else ""))
        optionen += [self.neue_option(wahl) for wahl in wahlen.values()]
        self.abweichend |= geaendert
        return replace(bereich, optionen=tuple(optionen), art=AENDERUNG if geaendert else "",
                       hinweis=f"Weicht von der Wahlregel „{block.name}“ ab" if geaendert else "")

    def _naehe(self, option: Option, wahl: _Wahl) -> float:
        """Wie gut eine Option aus IServ zu einer des Vorschlags passt, 0 bis 1."""
        hier = _isbns(option) & self.soll.geregelt
        genannt = _nennt(option.titel, wahl.namen, self.soll.kuerzel)
        if not hier and not wahl.buecher:
            return 1.0 if genannt else 0.5
        anteil = len(hier & wahl.buecher) / len(hier | wahl.buecher)
        if anteil >= 0.5:
            return anteil
        return 0.5 if genannt == wahl.namen else 0.0


def _zuordnung(naehe: Sequence[Sequence[float]]) -> dict[int, int]:
    """Zeile → Spalte, die ähnlichsten zuerst, jede höchstens einmal; 0 passt nicht."""
    heraus: dict[int, int] = {}
    for _, i, j in sorted((-wert, i, j) for i, zeile in enumerate(naehe)
                          for j, wert in enumerate(zeile) if wert > 0):
        if i not in heraus and j not in heraus.values():
            heraus[i] = j
    return heraus


def _umgebaut(e: _Einordner, teil: _Teil, bereiche: Sequence[Bereich],
              ) -> tuple[dict[int, Bereich], list[Bereich]]:
    """Der Vorschlag für einen Teil: die Bereiche aus IServ, je Nummer, und die neuen."""
    bloecke = [block for block in teil.bloecke if block.optionen]
    paare = _zuordnung([[
        float(len(block.buecher & frozenset().union(*map(_isbns, bereiche[n].optionen))))
        + sum(bool(_nennt(o.titel, block.namen, e.soll.kuerzel)) for o in bereiche[n].optionen)
        + (block.name.casefold() == bereiche[n].titel.strip().casefold())
        for block in bloecke] for n in teil.bereiche])
    alt = {n: e.angepasst(bereiche[n], bloecke[paare[i]]) if i in paare
           else e.alter_bereich(bereiche[n]) for i, n in enumerate(teil.bereiche)}
    return alt, [e.neuer_bereich(b) for j, b in enumerate(bloecke) if j not in paare.values()]


def _zu_viele(block: _Block) -> str:
    anzahl = len(block.optionen) or block.anzahl
    return (f"Wahlregel „{block.name}“: {anzahl} Möglichkeiten sind zu viele für einen "
            "Wahlbereich, deshalb steht hier kein Vorschlag. Möglich wäre, den Jahrgang "
            "individuell auszuleihen.")


def _eingeordnet(liste: Liste, fehlend: Sequence[Buch], soll: _Soll, *,
                 markieren: bool) -> Einordnung:
    e = _Einordner(liste, fehlend, soll, markieren=markieren)
    grund_alt = liste.grundpaket
    grund_buecher = tuple(b for o in grund_alt.optionen for b in o.buecher) if grund_alt else ()
    ganz_fehlend = frozenset(soll.faecher) - frozenset(e.in_liste)
    grund = frozenset(b.isbn for b in grund_buecher) | (ganz_fehlend & soll.grundpaket)
    bereiche = dict(enumerate(liste.wahlbereiche))
    neue: list[Bereich] = []
    hinweise: list[str] = []
    # Was im Grundpaket stehen soll: Pflicht, und bei einem Teil, der bleibt
    # wie er ist, was dort schon steht.
    ziel = set(ganz_fehlend & soll.grundpaket)
    in_bereichen: set[str] = set()
    for teil in _teile(soll, liste.wahlbereiche):
        eigene = [bereiche[n] for n in teil.bereiche]
        isbns = frozenset().union(*(_isbns(o) for b in eigene for o in b.optionen))
        ergaenzt = _ergaenzt(teil, eigene, ganz_fehlend, soll)
        zu_viele = [block for block in teil.bloecke if block.zu_viele]
        if _gleichwertig(teil, ergaenzt, grund, soll):
            bereiche.update({n: e.behalten(b, isbns_je_option) for n, b, isbns_je_option
                             in zip(teil.bereiche, eigene, ergaenzt, strict=True)})
        elif zu_viele:
            hinweise += map(_zu_viele, zu_viele)
        else:
            alt, dazu = _umgebaut(e, teil, liste.wahlbereiche)
            bereiche.update(alt)
            neue += dazu
            ziel |= (isbns & soll.pflicht).union(*(b.kern for b in teil.bloecke))
            continue
        # Bleibt der Teil, wie er ist, bleibt auch sein Anteil am Grundpaket.
        in_bereichen |= isbns
        ziel |= grund & isbns.union(*(b.buecher for b in teil.bloecke))
    ziel |= soll.pflicht - in_bereichen
    buecher, _ = e.buecher(grund_buecher, e.spaetere(soll.pflichtfaecher, frozenset(ziel)),
                           "ins Grundpaket")
    grundpaket = (Bereich("Grundpaket", True, (Option("default", buecher),)),) \
        if buecher or grund_alt else ()
    rest = tuple(b for b in fehlend if b.isbn not in e.gesetzt)
    return Einordnung(
        replace(liste, paket=True, bereiche=grundpaket + tuple(bereiche.values()) + tuple(neue)),
        rest, tuple(hinweise), abweichend=markieren and (e.abweichend or bool(hinweise)))


def ordne_ein(v: Vergleich, liste: Liste, fehlend: Sequence[Buch]) -> Einordnung:
    """Die Jahrgangsliste mit jedem Buch an seiner Stelle.

    ``liste`` und ``fehlend`` kommen aus :func:`~app.buecherlisten.liste_aus_datei`.
    Unverändert bleibt eine Liste, zu der es nichts zu prüfen gibt: ohne Status
    auf ``Fächer``, individuell ausgeliehen, oder solange ``Fächer`` und
    ``Wahlregeln`` Fehler haben.
    """
    unveraendert = Einordnung(liste, tuple(fehlend))
    stand = v.planung
    jahrgang = liste.jahrgang
    if jahrgang is None or not any(a.status_in(jahrgang) for a in stand.fachangaben):
        return unveraendert
    if not liste.paket and not v.ohne_iserv:
        return unveraendert
    freiwillig = sorted((a.fach for a in stand.fachangaben
                         if a.status_in(jahrgang) == FREIWILLIG), key=str.casefold)
    if freiwillig:
        return unveraendert if v.ohne_iserv else replace(unveraendert, abweichend=True, hinweise=(
            f"Freiwillig in Jahrgang {jahrgang}: {', '.join(freiwillig)}. Das bildet eine "
            "Paketliste nicht ab, der Jahrgang wäre individuell auszuleihen.",))
    maengel = fehler(stand.fachangaben, stand.wahlregeln, buecher_der_regeln(stand),
                     stand.jahrgangsspalten)
    if maengel:
        return replace(unveraendert, hinweise=(
            "Die Wahlbereiche lassen sich erst prüfen, wenn Fächer und Wahlregeln keine "
            f"Fehler haben („Jahrgänge bearbeiten“). {maengel[0][1]}",))
    soll = _soll(stand if v.ohne_iserv else entschiedener_stand(stand), jahrgang)
    return _eingeordnet(liste, fehlend, soll, markieren=not v.ohne_iserv)
