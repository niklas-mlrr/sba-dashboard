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
  Option kann mehrere Fächer bündeln („GE + DS“ oder „GE & DS“). Statt eines
  Kürzels kann eine Option eine ISBN sein: dann wird zwischen Büchern eines
  Fachs gewählt.

Wahlpflicht verlangt eine Regel, die das Fach im Jahrgang nennt - über sein
Kürzel oder eines seiner Bücher -, und ein Fach, das eine Regel nennt, ist
dort Wahlpflicht. Freiwillig braucht keine Regel. Ein Jahrgang mit einem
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
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

JAHRGAENGE: tuple[int, ...] = tuple(range(5, 14))

PFLICHT = "Pflicht"
WAHLPFLICHT = "Wahlpflicht"
FREIWILLIG = "Freiwillig"
STATUSWERTE: tuple[str, ...] = (PFLICHT, WAHLPFLICHT, FREIWILLIG)
# So zeigen die Menüs den Status: schmal, damit neun Jahrgänge nebeneinander passen.
STATUS_KURZ: dict[str, str] = {PFLICHT: "P", WAHLPFLICHT: "WP", FREIWILLIG: "F"}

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
        return kuerzel.casefold() in {k.casefold() for k in _teile_im_text(self.optionen)}

    def nennt_isbn(self, isbn: str) -> bool:
        gesucht = isbn_schluessel(isbn)
        return bool(gesucht) and gesucht in {isbn_schluessel(t)
                                             for t in _teile_im_text(self.optionen)}


def _teile_im_text(text: str) -> list[str]:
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


# ── ISBNs als Optionen ───────────────────────────────────────────────────────
#
# Hat ein Fach in einem Jahrgang mehrere Bücher, zwischen denen gewählt wird,
# nennt die Regel die Bücher statt der Fächer: „978-3-12-…, 978-3-06-…“. Was ein
# Buch ist, weiß dieses Modul nicht; der Aufrufer gibt je ISBN die (Fach,
# Jahrgang)-Paare mit, in denen es dieses Schuljahr steht (:data:`Buecher`).

# Normierte ISBN → die (Fach, Jahrgang)-Paare, in denen das Buch dieses
# Schuljahr steht.
Buecher = Mapping[str, frozenset[tuple[str, int]]]


def isbn_schluessel(text: str) -> str:
    """Eine ISBN ohne Bindestriche und Leerzeichen; für alles andere ``""``."""
    roh = re.sub(r"[\s-]", "", text or "").upper()
    return roh if re.fullmatch(r"\d{13}|\d{9}[\dX]", roh) else ""


def benenne_isbn_um(text: str, alt: str, neu: str) -> str:
    """Der Optionstext mit der neuen ISBN, wo die alte stand (eine korrigierte ISBN)."""
    gesucht = isbn_schluessel(alt)
    if not gesucht:
        return text
    teile = _TRENNZEICHEN.split(text or "")
    return "".join(
        teil if nummer % 2 or isbn_schluessel(teil) != gesucht
        else teil.replace(teil.strip(), neu)
        for nummer, teil in enumerate(teile))


# ── Prüfen ───────────────────────────────────────────────────────────────────
#
# Zwei Stufen. Ein **Fehler** macht eine Angabe unbrauchbar oder widersprüchlich:
# ein Kürzel, das es zweimal gibt, eine Regel, die sich nicht lesen lässt, ein
# Fach auf Wahlpflicht ohne Regel. Das Menü speichert dann nicht. Ein
# **Hinweis** sagt, was auffällt, aber gewollt sein kann - ein Fach in zwei
# Regeln desselben Jahrgangs. Er hält nichts auf.

# Wem ein Fehler gehört: ("fach", Name) oder ("regel", Name). Das Menü eines
# einzelnen Fachs speichert trotz Fehlern an Dingen, die es nicht zeigt.
Bezug = tuple[str, str]


@dataclass(frozen=True)
class _Lesbar:
    """Eine Regel, die sich lesen lässt: ihre Jahrgänge, Kürzel und ISBNs (normiert)."""

    regel: Wahlregel
    jahrgaenge: tuple[int, ...]
    kuerzel: tuple[str, ...]
    isbns: tuple[str, ...]


def _lesbare(regeln: Sequence[Wahlregel]) -> list[_Lesbar]:
    heraus: list[_Lesbar] = []
    for regel in regeln:
        try:
            jahrgaenge = lies_jahrgaenge(regel.jahrgaenge)
            optionen = lies_optionen(regel.optionen)
        except FalscheAngabe:
            continue
        genannt = list(dict.fromkeys(k for option in optionen for k in option))
        heraus.append(_Lesbar(
            regel, jahrgaenge,
            tuple(k for k in genannt if not isbn_schluessel(k)),
            tuple(dict.fromkeys(isbn_schluessel(k) for k in genannt if isbn_schluessel(k)))))
    return heraus


def fehler(angaben: Sequence[Fachangabe], regeln: Sequence[Wahlregel],
           buecher: Buecher | None = None) -> list[tuple[Bezug, str]]:
    """Was die Angaben unbrauchbar oder widersprüchlich macht, je mit dem, wozu es gehört.

    ``buecher`` braucht es für Regeln mit ISBNs; ohne gilt jede ISBN als unbekannt.
    """
    buecher = buecher or {}
    heraus = _fehler_der_faecher(angaben)
    kuerzel = {a.kuerzel.casefold() for a in angaben if a.kuerzel}
    namen: set[str] = set()
    for regel in regeln:
        bezug = ("regel", regel.name)
        if not regel.name.strip():
            heraus.append((bezug, "Eine Wahlregel hat keinen Namen."))
            continue
        if regel.name.casefold() in namen:
            heraus.append((bezug, f"Die Wahlregel „{regel.name}“ steht zweimal da."))
            continue
        namen.add(regel.name.casefold())
        heraus.extend((bezug, f"Wahlregel „{regel.name}“: {text}")
                      for text in _fehler_der_regel(regel, kuerzel, buecher))
    heraus.extend(_widersprueche(angaben, _lesbare(regeln), buecher))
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
            if _TRENNZEICHEN.search(angabe.kuerzel) or isbn_schluessel(angabe.kuerzel):
                heraus.append((bezug, f"{angabe.fach}: ein Kürzel enthält kein Komma, "
                                      "Semikolon, + oder & und ist keine ISBN."))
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


def _fehler_der_regel(regel: Wahlregel, kuerzel: set[str], buecher: Buecher) -> list[str]:
    heraus: list[str] = []
    try:
        jahrgaenge: tuple[int, ...] = lies_jahrgaenge(regel.jahrgaenge)
    except FalscheAngabe as exc:
        heraus.append(str(exc))
        jahrgaenge = ()
    try:
        optionen = lies_optionen(regel.optionen)
    except FalscheAngabe as exc:
        heraus.append(str(exc))
        optionen = ()
    genannt = [k for option in optionen for k in option]
    unbekannt = [k for k in dict.fromkeys(genannt)
                 if not isbn_schluessel(k) and k.casefold() not in kuerzel]
    if unbekannt:
        heraus.append(("Das Kürzel " if len(unbekannt) == 1 else "Die Kürzel ")
                      + ", ".join(unbekannt)
                      + (" steht" if len(unbekannt) == 1 else " stehen") + " bei keinem Fach.")
    heraus.extend(_fehler_der_isbns(genannt, jahrgaenge, buecher))
    schluessel = [isbn_schluessel(k) or k.casefold() for k in genannt]
    doppelt = list(dict.fromkeys(k for k, s in zip(genannt, schluessel, strict=True)
                                 if schluessel.count(s) > 1))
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


def _fehler_der_isbns(genannt: list[str], jahrgaenge: tuple[int, ...],
                      buecher: Buecher) -> list[str]:
    """Eine ISBN muss ein Buch der Datei sein, das in jedem Jahrgang der Regel steht.

    So fällt eine neue Auflage auf: die alte ISBN steht dann nicht mehr da.
    """
    heraus: list[str] = []
    for text in dict.fromkeys(k for k in genannt if isbn_schluessel(k)):
        paare = buecher.get(isbn_schluessel(text))
        if paare is None:
            heraus.append(f"Die ISBN {text} ist kein Buch dieser Datei.")
            continue
        fehlen = [j for j in jahrgaenge if j not in {jahrgang for _, jahrgang in paare}]
        if fehlen:
            heraus.append(f"Das Buch {text} steht in diesem Schuljahr nicht in Jahrgang "
                          f"{jahrgangsbereich(fehlen)}.")
    return heraus


def _faecher_der_regel(eintrag: _Lesbar, je_kuerzel: dict[str, Fachangabe],
                       buecher: Buecher, jahrgang: int) -> set[str]:
    """Die Fächer (klein), die eine Regel in einem Jahrgang nennt - über Kürzel oder Buch."""
    faecher = {je_kuerzel[k.casefold()].fach.casefold() for k in eintrag.kuerzel
               if k.casefold() in je_kuerzel}
    faecher |= {fach.casefold() for isbn in eintrag.isbns
                for fach, j in buecher.get(isbn, frozenset()) if j == jahrgang}
    return faecher


def _widersprueche(angaben: Sequence[Fachangabe], lesbar: list[_Lesbar],
                   buecher: Buecher) -> list[tuple[Bezug, str]]:
    """Status und Regeln widersprechen sich - der Fehler gehört dem Fach.

    Wahlpflicht braucht eine Regel, die das Fach in diesem Jahrgang nennt, über
    sein Kürzel oder eines seiner Bücher. Umgekehrt ist ein Fach, das eine
    Regel nennt, dort Wahlpflicht. Ein Fach ohne Zeile auf ``Fächer`` (nur
    über ein Buch genannt) zählt als nicht Wahlpflicht.
    """
    je_kuerzel = {a.kuerzel.casefold(): a for a in angaben if a.kuerzel}
    je_fach = {a.fach.casefold(): a for a in angaben}
    heraus: list[tuple[Bezug, str]] = []
    for angabe in angaben:
        ohne = [j for j in JAHRGAENGE if angabe.status_in(j) == WAHLPFLICHT and not any(
            j in eintrag.jahrgaenge
            and angabe.fach.casefold() in _faecher_der_regel(eintrag, je_kuerzel, buecher, j)
            for eintrag in lesbar)]
        if ohne:
            heraus.append((("fach", angabe.fach),
                           f"{angabe.fach} ist in Jahrgang {jahrgangsbereich(ohne)} "
                           "Wahlpflicht, aber keine Wahlregel nennt es dort."))
    namen = {fach.casefold(): fach for paare in buecher.values() for fach, _ in paare}
    for eintrag in lesbar:
        nicht: dict[str, list[int]] = {}
        for jahrgang in eintrag.jahrgaenge:
            for fach in sorted(_faecher_der_regel(eintrag, je_kuerzel, buecher, jahrgang)):
                genannt = je_fach.get(fach)
                if genannt is None or genannt.status_in(jahrgang) != WAHLPFLICHT:
                    name = genannt.fach if genannt else namen.get(fach, fach)
                    nicht.setdefault(name, []).append(jahrgang)
        heraus.extend(
            (("fach", fach), f"Wahlregel „{eintrag.regel.name}“: {fach} ist in Jahrgang "
                             f"{jahrgangsbereich(jahrgaenge)} nicht Wahlpflicht.")
            for fach, jahrgaenge in nicht.items())
    return heraus


def hinweise(angaben: Sequence[Fachangabe], regeln: Sequence[Wahlregel],
             fach: str | None = None) -> list[str]:
    """Was auffällt, aber gewollt sein kann - mit ``fach`` nur, was dieses Fach betrifft.

    Das ist ein Fach, das im selben Jahrgang in zwei Regeln steht. Regeln, die
    sich nicht lesen lassen, zählen nicht mit: was an ihnen nicht stimmt, sagt
    :func:`fehler`.
    """
    je_kuerzel = {a.kuerzel.casefold(): a for a in angaben if a.kuerzel}
    gesucht = None if fach is None else fach.casefold()
    return [text for kuerzel, text in _doppelt_geregelt(_lesbare(regeln))
            if gesucht is None
            or (kuerzel in je_kuerzel and je_kuerzel[kuerzel].fach.casefold() == gesucht)]


def _doppelt_geregelt(lesbar: list[_Lesbar]) -> list[tuple[str, str]]:
    """Ein Kürzel, das im selben Jahrgang in zwei Regeln steht: (Kürzel klein, Text)."""
    je_paar: dict[tuple[str, int], list[str]] = {}
    schreibweise: dict[str, str] = {}
    for eintrag in lesbar:
        for kuerzel in eintrag.kuerzel:
            schreibweise.setdefault(kuerzel.casefold(), kuerzel)
            for jahrgang in eintrag.jahrgaenge:
                je_paar.setdefault((kuerzel.casefold(), jahrgang), []).append(eintrag.regel.name)
    je_fall: dict[tuple[str, tuple[str, ...]], list[int]] = {}
    for (kuerzel, jahrgang), namen in je_paar.items():
        if len(namen) > 1:
            je_fall.setdefault((kuerzel, tuple(namen)), []).append(jahrgang)
    return [
        (kuerzel, f"{schreibweise[kuerzel]} steht in Jahrgang {jahrgangsbereich(jahrgaenge)} "
                  "in mehreren Wahlregeln: " + ", ".join(f"„{n}“" for n in namen) + ".")
        for (kuerzel, namen), jahrgaenge in je_fall.items()
    ]
