"""Die Fächer der Schule und wie sie gewählt werden - ohne Excel, ohne HTTP.

Ein Fach gibt es in der Buchplanung sonst nur über seine Bücher. Die Blätter
``Fächer`` und ``Wahlregeln`` führen jedes Fach, auch eines ohne Buch, und
sagen, wie es je Jahrgang belegt wird. Beide werden von Hand ausgefüllt; kein
Weg, eine Datei anzulegen, füllt sie vor.

* :class:`Fachangabe` - Kürzel, Aufgabenfeld, Fachkonferenzleitung und je
  Jahrgang 5 bis 13 ein Status: :data:`PFLICHT`, :data:`WAHLPFLICHT`,
  :data:`FREIWILLIG` oder leer (in diesem Schuljahr nicht unterrichtet).
* :class:`Wahlregel` - eine Auswahl über Optionen in einigen Jahrgängen, etwa
  „genau eins aus Re, WN“ oder „mindestens 3 aus Ch, Bi, Inf, Ph“. Eine
  Option kann mehrere Fächer bündeln („GE + DS“ oder „GE & DS“).

Wahlpflicht verlangt eine Regel, Freiwillig nicht. Ein Jahrgang mit einem
freiwilligen Fach lässt sich nicht als Paket ausleihen: die Wahl ist dort zu
frei, als dass Grundpaket und Wahlbereiche sie abbilden könnten.

Regeln, Jahrgänge und Optionen bleiben als Text gespeichert, wie sie
eingetragen sind, und werden erst beim Prüfen gelesen. Ein Tippfehler in
Excel geht so beim nächsten Speichern nicht verloren, sondern steht als
Fehler im Menü „Fächer bearbeiten“.

Das Modul kennt keine anderen Teile der Buchplanung; die Eintragungen stehen
in ``abgleich.py``, das Blatt in ``mappe.py``.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

JAHRGAENGE: tuple[int, ...] = tuple(range(5, 14))

PFLICHT = "Pflicht"
WAHLPFLICHT = "Wahlpflicht"
FREIWILLIG = "Freiwillig"
STATUSWERTE: tuple[str, ...] = (PFLICHT, WAHLPFLICHT, FREIWILLIG)

# Was beim Lesen als Status erkannt wird, klein geschrieben. „Wahl“ allein
# fehlt mit Absicht: es könnte beides meinen, Wahlpflicht oder Freiwillig.
_STATUS_TEXTE: dict[str, str] = {
    "pflicht": PFLICHT, "p": PFLICHT,
    "wahlpflicht": WAHLPFLICHT, "wp": WAHLPFLICHT,
    "freiwillig": FREIWILLIG, "f": FREIWILLIG, "frei": FREIWILLIG,
}

# Zwischen Optionen steht ein Komma (oder Semikolon), zwischen den Fächern
# einer Option ein Plus oder ein Und-Zeichen.
_OPTIONSTRENNER = re.compile(r"[,;]")
_BUENDELTRENNER = re.compile(r"[+&]")
_TRENNZEICHEN = re.compile(r"(\s*[,;+&]\s*)")


class FalscheAngabe(ValueError):
    """Eine Regel lässt sich nicht lesen; der Text sagt, woran es liegt."""


def status_aus_text(text: object) -> str:
    """Der Status in seiner Schreibweise - ein unbekannter Text bleibt, wie er ist.

    So geht ein Tippfehler nicht verloren; :func:`fehler` nennt ihn.
    """
    roh = "" if text is None else str(text).strip()
    return _STATUS_TEXTE.get(roh.casefold(), roh)


@dataclass(frozen=True)
class Fachangabe:
    """Eine Zeile auf ``Fächer``: ein Fach mit seinen Angaben.

    ``status`` hat einen Eintrag je Jahrgang aus :data:`JAHRGAENGE`, in deren
    Reihenfolge; leer heißt: in diesem Schuljahr nicht unterrichtet.
    """

    fach: str
    kuerzel: str = ""
    aufgabenfeld: str = ""
    fkl_name: str = ""
    fkl_kuerzel: str = ""
    status: tuple[str, ...] = field(default=())
    bemerkung: str = ""

    def __post_init__(self) -> None:
        werte = tuple(status_aus_text(s) for s in self.status[:len(JAHRGAENGE)])
        werte += ("",) * (len(JAHRGAENGE) - len(werte))
        if werte != self.status:
            object.__setattr__(self, "status", werte)

    def status_in(self, jahrgang: int) -> str:
        if jahrgang not in JAHRGAENGE:
            return ""
        return self.status[JAHRGAENGE.index(jahrgang)]

    @property
    def leer(self) -> bool:
        """Nichts eingetragen außer dem Namen."""
        return not any((self.kuerzel, self.aufgabenfeld, self.fkl_name, self.fkl_kuerzel,
                        self.bemerkung, *self.status))


@dataclass(frozen=True)
class Wahlregel:
    """Eine Zeile auf ``Wahlregeln``.

    ``jahrgaenge`` („5-10“, „11“, „5, 7“) und ``optionen`` („Fr, La, GE + DS“)
    sind der Text, wie er eingetragen ist; gelesen werden sie mit
    :func:`lies_jahrgaenge` und :func:`lies_optionen`. ``mindestens`` und
    ``hoechstens`` zählen Optionen, nicht Fächer; ``hoechstens`` leer heißt:
    ohne Obergrenze.
    """

    name: str
    jahrgaenge: str = ""
    optionen: str = ""
    mindestens: int | None = None
    hoechstens: int | None = None
    bemerkung: str = ""

    def nennt(self, kuerzel: str) -> bool:
        """Kommt das Kürzel in einer Option vor? Ein unlesbarer Text nennt keines."""
        if not kuerzel:
            return False
        return kuerzel.casefold() in {k.casefold() for k in _kuerzel_im_text(self.optionen)}


def _kuerzel_im_text(text: str) -> list[str]:
    return [teil for teil in (t.strip() for t in re.split(r"[,;+&]", text or "")) if teil]


def lies_jahrgaenge(text: str) -> tuple[int, ...]:
    """„5-10“, „5 bis 10“, „5, 7“, „11“ - aufsteigend, ohne doppelte.

    Wirft :class:`FalscheAngabe`, wenn ein Teil keine Zahl oder kein Bereich
    aus :data:`JAHRGAENGE` ist.
    """
    sauber = re.sub(r"(?i)jahrg(ä|ae)nge?|jg\.?", " ", text or "")
    sauber = re.sub(r"\s*(–|—|\bbis\b)\s*", "-", sauber)
    teile = [t.strip() for t in re.split(r"[,;]", sauber) if t.strip()]
    if not teile:
        raise FalscheAngabe("Es fehlen die Jahrgänge.")
    jahrgaenge: set[int] = set()
    for teil in teile:
        treffer = re.fullmatch(r"(\d+)\s*(?:-\s*(\d+))?", teil)
        if not treffer:
            raise FalscheAngabe(f"„{teil}“ ist kein Jahrgang und kein Bereich wie „5-10“.")
        von = int(treffer.group(1))
        bis = int(treffer.group(2) or von)
        if von > bis:
            raise FalscheAngabe(f"„{teil}“: der Bereich läuft rückwärts.")
        if von not in JAHRGAENGE or bis not in JAHRGAENGE:
            raise FalscheAngabe(
                f"„{teil}“: es gibt nur die Jahrgänge {JAHRGAENGE[0]} bis {JAHRGAENGE[-1]}.")
        jahrgaenge.update(range(von, bis + 1))
    return tuple(sorted(jahrgaenge))


def lies_optionen(text: str) -> tuple[tuple[str, ...], ...]:
    """„Fr, La, GE + DS“ → ((Fr,), (La,), (GE, DS)).

    Wirft :class:`FalscheAngabe` bei einer leeren Option („Fr, , La“, „GE +“).
    """
    if not (text or "").strip():
        raise FalscheAngabe("Es fehlen die Optionen.")
    optionen: list[tuple[str, ...]] = []
    for teil in _OPTIONSTRENNER.split(text):
        faecher = tuple(f.strip() for f in _BUENDELTRENNER.split(teil))
        if not any(faecher):
            raise FalscheAngabe("Zwischen zwei Kommas fehlt eine Option.")
        if not all(faecher):
            raise FalscheAngabe(f"„{teil.strip()}“: vor oder hinter + und & fehlt ein Fach.")
        optionen.append(faecher)
    return tuple(optionen)


def benenne_kuerzel_um(text: str, umbenannt: dict[str, str]) -> str:
    """Der Optionstext mit neuen Kürzeln; Trennzeichen und Abstände bleiben.

    ``umbenannt`` geht von alt (klein geschrieben) nach neu.
    """
    if not umbenannt:
        return text
    teile = _TRENNZEICHEN.split(text or "")
    return "".join(
        teil if nummer % 2 else umbenannt.get(teil.strip().casefold(), teil)
        for nummer, teil in enumerate(teile))


def jahrgangsbereich(jahrgaenge: Iterable[int]) -> str:
    """5, 6, 7, 9 → „5–7, 9“."""
    werte = sorted(set(jahrgaenge))
    stuecke: list[str] = []
    while werte:
        von = bis = werte.pop(0)
        while werte and werte[0] == bis + 1:
            bis = werte.pop(0)
        stuecke.append(str(von) if von == bis else f"{von}–{bis}")
    return ", ".join(stuecke)


# ── Prüfen ───────────────────────────────────────────────────────────────────
#
# Zwei Stufen. Ein **Fehler** macht eine Angabe unbrauchbar: ein Kürzel, das es
# zweimal gibt, eine Regel, die sich nicht lesen lässt. Das Menü speichert
# dann nicht. Ein **Hinweis** sagt, was noch nicht zusammenpasst - etwa ein
# Fach auf Wahlpflicht, für das noch keine Regel steht. Er hält nichts auf:
# wer die Blätter nach und nach ausfüllt, ist zwischendurch nie stimmig.

# Wem ein Fehler gehört: ("fach", Name) oder ("regel", Name). Das Menü eines
# einzelnen Fachs speichert trotz Fehlern an Dingen, die es nicht zeigt.
Bezug = tuple[str, str]


def fehler(angaben: Sequence[Fachangabe],
           regeln: Sequence[Wahlregel]) -> list[tuple[Bezug, str]]:
    """Was die Angaben unbrauchbar macht, je mit dem, wozu es gehört."""
    heraus = _fehler_der_faecher(angaben)
    kuerzel = {a.kuerzel.casefold() for a in angaben if a.kuerzel}
    namen: dict[str, str] = {}
    for regel in regeln:
        bezug = ("regel", regel.name)
        if not regel.name.strip():
            heraus.append((bezug, "Eine Wahlregel hat keinen Namen."))
            continue
        if regel.name.casefold() in namen:
            heraus.append((bezug, f"Die Wahlregel „{regel.name}“ steht zweimal da."))
            continue
        namen[regel.name.casefold()] = regel.name
        heraus.extend((bezug, f"Wahlregel „{regel.name}“: {text}")
                      for text in _fehler_der_regel(regel, kuerzel))
    return heraus


def _fehler_der_faecher(angaben: Sequence[Fachangabe]) -> list[tuple[Bezug, str]]:
    heraus: list[tuple[Bezug, str]] = []
    faecher: set[str] = set()
    kuerzel: dict[str, str] = {}
    for angabe in angaben:
        bezug = ("fach", angabe.fach)
        if not angabe.fach.strip():
            heraus.append((bezug, "Ein Fach hat keinen Namen."))
            continue
        if angabe.fach.casefold() in faecher:
            heraus.append((bezug, f"Das Fach {angabe.fach} steht zweimal da."))
        faecher.add(angabe.fach.casefold())
        if angabe.kuerzel:
            if _TRENNZEICHEN.search(angabe.kuerzel):
                heraus.append((bezug, f"{angabe.fach}: ein Kürzel enthält kein Komma, "
                                      "Semikolon, + oder &."))
            schon = kuerzel.get(angabe.kuerzel.casefold())
            if schon is not None:
                heraus.append((bezug, f"Das Kürzel {angabe.kuerzel} haben {schon} und "
                                      f"{angabe.fach}."))
            kuerzel.setdefault(angabe.kuerzel.casefold(), angabe.fach)
        for jahrgang, status in zip(JAHRGAENGE, angabe.status, strict=True):
            if status and status not in STATUSWERTE:
                heraus.append((bezug, f"{angabe.fach}, Jahrgang {jahrgang}: „{status}“ ist "
                                      "kein Status. Möglich sind Pflicht, Wahlpflicht, "
                                      "Freiwillig oder leer."))
    return heraus


def _fehler_der_regel(regel: Wahlregel, kuerzel: set[str]) -> list[str]:
    heraus: list[str] = []
    try:
        lies_jahrgaenge(regel.jahrgaenge)
    except FalscheAngabe as exc:
        heraus.append(str(exc))
    try:
        optionen = lies_optionen(regel.optionen)
    except FalscheAngabe as exc:
        heraus.append(str(exc))
        optionen = ()
    genannt = [k for option in optionen for k in option]
    unbekannt = [k for k in dict.fromkeys(genannt) if k.casefold() not in kuerzel]
    if unbekannt:
        heraus.append(("Das Kürzel " if len(unbekannt) == 1 else "Die Kürzel ")
                      + ", ".join(unbekannt)
                      + (" steht" if len(unbekannt) == 1 else " stehen") + " bei keinem Fach.")
    doppelt = [k for k in dict.fromkeys(genannt)
               if sum(1 for g in genannt if g.casefold() == k.casefold()) > 1]
    if doppelt:
        heraus.append(", ".join(doppelt) + " steht mehr als einmal in den Optionen.")
    if regel.mindestens is None or regel.mindestens < 1:
        heraus.append("„mindestens“ braucht eine Zahl ab 1.")
    elif optionen and regel.mindestens > len(optionen):
        heraus.append(f"mindestens {regel.mindestens}, aber es gibt nur "
                      f"{len(optionen)} Optionen.")
    if (regel.hoechstens is not None and regel.mindestens is not None
            and regel.hoechstens < regel.mindestens):
        heraus.append("„höchstens“ ist kleiner als „mindestens“.")
    return heraus


def hinweise(angaben: Sequence[Fachangabe], regeln: Sequence[Wahlregel],
             fach: str | None = None) -> list[str]:
    """Was noch nicht zusammenpasst - mit ``fach`` nur, was dieses Fach betrifft.

    Regeln, die sich nicht lesen lassen, zählen nicht mit: was an ihnen nicht
    stimmt, sagt :func:`fehler`.
    """
    gesucht = None if fach is None else fach.casefold()
    return [text for betroffen, text in _hinweise(angaben, regeln)
            if gesucht is None or gesucht in betroffen]


def _hinweise(angaben: Sequence[Fachangabe],
              regeln: Sequence[Wahlregel]) -> list[tuple[set[str], str]]:
    """Jeder Hinweis mit den Fächern (klein geschrieben), die er betrifft."""
    je_kuerzel = {a.kuerzel.casefold(): a for a in angaben if a.kuerzel}
    lesbar: list[tuple[Wahlregel, tuple[int, ...], list[str]]] = []
    for regel in regeln:
        try:
            jahrgaenge = lies_jahrgaenge(regel.jahrgaenge)
            optionen = lies_optionen(regel.optionen)
        except FalscheAngabe:
            continue
        lesbar.append((regel, jahrgaenge,
                       list(dict.fromkeys(k for option in optionen for k in option))))

    heraus: list[tuple[set[str], str]] = []
    for angabe in angaben:
        ohne = [j for j in JAHRGAENGE if angabe.status_in(j) == WAHLPFLICHT and not any(
            j in jahrgaenge and angabe.kuerzel and angabe.kuerzel.casefold()
            in {k.casefold() for k in genannt}
            for _, jahrgaenge, genannt in lesbar)]
        if ohne:
            heraus.append(({angabe.fach.casefold()},
                           f"{angabe.fach} ist in Jahrgang {jahrgangsbereich(ohne)} "
                           "Wahlpflicht, aber keine Wahlregel nennt es dort."))
    for regel, jahrgaenge, genannt in lesbar:
        for kuerzel in genannt:
            genanntes = je_kuerzel.get(kuerzel.casefold())
            if genanntes is None:
                continue
            nicht = [j for j in jahrgaenge if genanntes.status_in(j) != WAHLPFLICHT]
            if nicht:
                heraus.append(({genanntes.fach.casefold()},
                               f"Wahlregel „{regel.name}“: {genanntes.fach} ist in Jahrgang "
                               f"{jahrgangsbereich(nicht)} nicht Wahlpflicht."))
    heraus.extend(
        ({je_kuerzel[k].fach.casefold()} if k in je_kuerzel else set(), text)
        for k, text in _doppelt_geregelt(lesbar))
    return heraus


def _doppelt_geregelt(
    lesbar: list[tuple[Wahlregel, tuple[int, ...], list[str]]],
) -> list[tuple[str, str]]:
    """Ein Fach, das im selben Jahrgang in zwei Regeln steht: (Kürzel klein, Text)."""
    je_paar: dict[tuple[str, int], list[str]] = {}
    schreibweise: dict[str, str] = {}
    for regel, jahrgaenge, genannt in lesbar:
        for kuerzel in genannt:
            schreibweise.setdefault(kuerzel.casefold(), kuerzel)
            for jahrgang in jahrgaenge:
                je_paar.setdefault((kuerzel.casefold(), jahrgang), []).append(regel.name)
    je_fall: dict[tuple[str, tuple[str, ...]], list[int]] = {}
    for (kuerzel, jahrgang), namen in je_paar.items():
        if len(namen) > 1:
            je_fall.setdefault((kuerzel, tuple(namen)), []).append(jahrgang)
    return [
        (kuerzel, f"{schreibweise[kuerzel]} steht in Jahrgang {jahrgangsbereich(jahrgaenge)} "
                  "in mehreren Wahlregeln: " + ", ".join(f"„{n}“" for n in namen) + ".")
        for (kuerzel, namen), jahrgaenge in je_fall.items()
    ]
