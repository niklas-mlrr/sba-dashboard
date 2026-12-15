"""Die Planungsdatei eines Schuljahrs anlegen - auf einem von drei Wegen.

Vorgabe vom 2026-12-04. Bis dahin legte der erste Abgleich die Datei an, immer
aus den Bücherlisten des laufenden IServ-Schuljahrs und seines Vorjahrs, und
jede Zeile kam ohne Einführung an. Jetzt gibt es drei Wege:

1. **Kopie der Vorjahresdatei** (:func:`kopiere_vorjahr`): alles, was im
   Vorjahr geplant, entschieden und bemerkt wurde, geht mit. Nicht mit gehen
   Bücher, die schon vor zwei Jahren ganz ausgemustert wurden, die
   Fachlistenbestätigungen (sie galten der Liste des Vorjahrs) und - nach
   Wahl - abgelehnte Anträge.
2. **IServ, dieses Schuljahr** und
3. **IServ, Vorjahr** (:func:`plane_aus_iserv`): die Bücherlisten eines
   Schuljahrs sind der Stand. Der dritte Weg ist für die Zeit, in der IServ
   das neue Schuljahr noch nicht angelegt hat, die Planung aber schon beginnt:
   die Listen des laufenden Jahrs stehen dann für das nächste.

Bei 2. und 3. schaut das Programm zurück, so weit IServ Bücherlisten liefert
(:func:`lade_verlauf`), und trägt für jede Zeile ein, seit wann das Buch dort
steht - je **(Buch, Jahrgang, leihbar)**, das Fach zählt dabei nicht, denn
IServ kennt kein Fach je Jahrgang. Das Jahr gilt für alle Fächer, die für den
Jahrgang ausgewählt sind. Reicht das bis ins älteste Schuljahr zurück, das
IServ noch liefert, heißt die Einführung „vor <ältestes + 1>“. Jede
Einführung - und jede Ausmusterung bis zum Vorjahr - ist genehmigt, mit der
Signatur „System“ und dem Tag des Anlegens: über sie hat IServ schon
entschieden.

**Fach je Jahrgang.** IServ ordnet Fächer der Buchreihe zu, nicht dem
Jahrgang. Hat eine Buchreihe mehrere Fächer und steht sie in den Listen
mehrerer Jahrgänge, ist nicht zu erkennen, welches Fach in welchem Jahrgang
gilt; dann wird gefragt (:class:`Kandidat`, ``braucht_auswahl``). Jeder
Jahrgang braucht dabei mindestens ein Fach und jedes Fach mindestens einen
Jahrgang (Vorgabe vom 2026-12-11). Sonst gilt jedes Fach in jedem Jahrgang.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date

from ausleihe.exceptions import AusleiheError

from ..core.daten import (
    OHNE_VERLAG,
    hole_jahrgangslisten,
    sammle_je_fach_und_isbn,
    sammle_je_isbn,
    vorjahr_kennung,
)
from .laden import AusleiheClient, _preis
from .modelle import (
    ANTRAG_ABGELEHNT,
    ANTRAG_GENEHMIGT,
    SIGNATUR_SYSTEM,
    Antragsentscheidung,
    Buch,
    Buchplanung,
    Planungszeile,
    kennung_von,
    schuljahr_zahl,
    vor_schuljahr,
)

WEG_KOPIE = "kopie"
WEG_ISERV = "iserv"
WEG_ISERV_VORJAHR = "iserv_vorjahr"
WEGE: tuple[str, ...] = (WEG_KOPIE, WEG_ISERV, WEG_ISERV_VORJAHR)

Paar = tuple[str, int]
# (ISBN, Jahrgang) - der Schlüssel des Rückblicks. Das Fach gehört nicht
# dazu: IServ führt eine Buchreihe in einer Jahrgangsliste, nicht in einem Fach.
Stelle = tuple[str, int]


class UngueltigeAuswahl(ValueError):
    """Die Zuordnung von Fach und Jahrgang passt nicht zum Buch."""


# ── 1. Kopie der Vorjahresdatei ──────────────────────────────────────────────


def kopiere_vorjahr(vorjahr: Buchplanung, *, schuljahr: str, abgelehnte_mitnehmen: bool,
                    heute: date) -> Buchplanung:
    """Die Datei des Vorjahrs als Anfang der Datei für ``schuljahr``.

    * **Ganz ausgemustert vor zwei Jahren**: ein Buch, dessen Zeilen alle nach
      dem Vorvorjahr oder früher enden, stand schon im Vorjahr auf keiner Liste
      mehr und fällt weg, samt Bemerkung und Rücklagen. Wer nach dem Vorjahr
      ausgemustert wurde, bleibt: um genau diese Bücher geht es bei den
      Rücklagen. Eine abgelehnte Ausmusterung zählt dabei nicht - das Buch
      läuft weiter.
    * **Fachlistenbestätigung und Warten auf Rücklauf** werden geleert: sie
      galten der Liste des Vorjahrs. Das gilt auch für Fächer ohne Buchreihe,
      die als solche mitgehen.
    * **Abgelehnte Anträge**, wenn ``abgelehnte_mitnehmen`` falsch ist: eine
      Zeile mit abgelehnter Einführung fällt weg (das Buch kam dort nie), eine
      abgelehnte Ausmusterung wird geleert samt Begründung (das Buch läuft
      weiter).

    Der Rest - Planung, genehmigte und offene Anträge, Bemerkungen, die
    Angaben der Buchreihen, Rücklagen - geht unverändert mit.
    """
    jetzt = schuljahr_zahl(schuljahr)
    planung: list[Planungszeile] = []
    for zeile in vorjahr.planung:
        zeile = replace(zeile, kuerzel="", datum=None)
        if not abgelehnte_mitnehmen:
            if zeile.eingefuehrt_ab and zeile.antrag_einfuehrung.status == ANTRAG_ABGELEHNT:
                continue
            if zeile.ausgemustert_nach and zeile.antrag_ausmusterung.status == ANTRAG_ABGELEHNT:
                zeile = replace(zeile, ausgemustert_nach="",
                                antrag_ausmusterung=Antragsentscheidung(),
                                begruendung_ausmusterung="")
        planung.append(zeile)

    def laeuft_im_vorjahr_oder_spaeter(zeile: Planungszeile) -> bool:
        if zeile.antrag_ausmusterung.status == ANTRAG_ABGELEHNT:
            return True
        ende = zeile.ende
        return ende is None or ende >= jetzt - 1

    bleiben = {zeile.isbn for zeile in planung if laeuft_im_vorjahr_oder_spaeter(zeile)}
    planung = [zeile for zeile in planung if zeile.isbn in bleiben]
    buecher = tuple(
        replace(buch, kombinationen=_eingefuehrte_paare(planung, buch.isbn))
        for buch in vorjahr.buecher if buch.isbn in bleiben
    )
    return Buchplanung(
        schuljahr=schuljahr,
        vorjahr=vorjahr_kennung(schuljahr),
        stand=heute,
        buecher=buecher,
        bemerkungen=tuple(b for b in vorjahr.bemerkungen if b.isbn in bleiben),
        planung=tuple(planung),
        ruecklagen=tuple(r for r in vorjahr.ruecklagen if r.isbn in bleiben),
        leere_faecher=tuple(replace(f, kuerzel="", datum=None) for f in vorjahr.leere_faecher),
        # Was der Verlag über Erscheinen und Auslaufen sagt, gilt weiter.
        verfuegbarkeiten=tuple(v for v in vorjahr.verfuegbarkeiten if v.isbn in bleiben),
        # Fächer und Wahlregeln gelten weiter, bis jemand sie ändert.
        fachangaben=vorjahr.fachangaben,
        wahlregeln=vorjahr.wahlregeln,
        jahrgangsspalten=vorjahr.jahrgangsspalten,
    )


def _eingefuehrte_paare(planung: Iterable[Planungszeile], isbn: str) -> tuple[Paar, ...]:
    """Die Paare eines Buchs mit einer Zeile ohne Einführung (``Buch.kombinationen``)."""
    return tuple(sorted({(z.fach, z.jahrgang) for z in planung
                         if z.isbn == isbn and not z.eingefuehrt_ab},
                        key=lambda paar: (paar[0].casefold(), paar[1])))


# ── 2. und 3.: aus den Bücherlisten in IServ ─────────────────────────────────


@dataclass(frozen=True)
class Jahresstand:
    """Was die Bücherlisten eines Schuljahrs für den Rückblick hergeben.

    ``leihbar`` je (ISBN, Jahrgang), in dessen Liste das Buch steht;
    ``faecher`` die Fächer der Buchreihe; ``reihen`` die Angaben der Buchreihe
    (``series_data``: Titel, Verlag, Preise).
    """

    kennung: str
    leihbar: Mapping[Stelle, bool]
    faecher: Mapping[str, frozenset[str]]
    reihen: Mapping[str, Mapping[str, object]]

    def __contains__(self, schluessel: object) -> bool:
        """``((isbn, jahrgang), leihbar) in jahr`` - stand das Buch so in der Liste?"""
        if not isinstance(schluessel, tuple) or len(schluessel) != 2:
            return False
        stelle, leihbar = schluessel
        return bool(self.leihbar.get(stelle) == leihbar)


def jahresstand(client: AusleiheClient, kennung: str) -> Jahresstand | None:
    """Die Bücherlisten eines Schuljahrs aus IServ - ``None``, wenn es keine gibt.

    Rein lesend. Ein Schuljahr, das IServ nicht liefert oder ohne
    Jahrgangslisten, ist das Ende des Rückblicks, kein Fehler.
    """
    try:
        listen = hole_jahrgangslisten(client, kennung)
    except AusleiheError:  # IServ liefert das Schuljahr nicht: weiter zurück geht es nicht
        return None
    leihbar: dict[Stelle, bool] = {}
    faecher: dict[str, set[str]] = {}
    for (fach, isbn), eintrag in sammle_je_fach_und_isbn(listen).items():
        faecher.setdefault(isbn, set()).add(fach)
        for jahrgang in eintrag["grades"]:
            leihbar[(isbn, jahrgang)] = (leihbar.get((isbn, jahrgang), False)
                                         or jahrgang in eintrag["borrowable_grades"])
    if not leihbar:
        return None
    return Jahresstand(kennung=kennung, leihbar=leihbar,
                       faecher={isbn: frozenset(f) for isbn, f in faecher.items()},
                       reihen=sammle_je_isbn(listen))


def lade_verlauf(hole: Callable[[str], Jahresstand | None],
                 kennungen: Sequence[str]) -> tuple[Jahresstand, ...]:
    """Die Schuljahre ``kennungen`` (das neueste zuerst), so weit es sie gibt.

    Das erste ist der Stand, aus dem die Datei entsteht. Geholt wird, bis ein
    Schuljahr fehlt oder leer ist - das davor ist das älteste abrufbare - oder
    bis kein Buch mehr ohne Unterbrechung zurückreicht: dann ändert ein
    älteres Jahr an keiner Einführung etwas, und jedes Jahr sind ein Dutzend
    Anfragen an IServ.

    Mitgezählt werden dabei die Bücher des ersten **und** des zweiten Jahrs:
    ein Buch, das im Vorjahr leihbar war und jetzt fehlt, bekommt seine
    Ausmusterung und braucht dafür seine Einführung.
    """
    jahre: list[Jahresstand] = []
    laufend: set[tuple[Stelle, bool]] = set()
    for nummer, kennung in enumerate(kennungen):
        stand = hole(kennung)
        if stand is None:
            break
        jahre.append(stand)
        if nummer <= 1:
            laufend = set(stand.leihbar.items())
            continue
        laufend = {eintrag for eintrag in laufend if eintrag in stand}
        if not laufend:
            break
    return tuple(jahre)


def frueheste_kennungen(basis: str, bekannte: Iterable[str] = ()) -> list[str]:
    """``basis`` und die Schuljahre davor, das neueste zuerst.

    ``bekannte`` sind die Kennungen, die IServ nennt (``GET /schoolyears``);
    ohne sie wird zurückgezählt, bis zum Jahr 2000 - :func:`lade_verlauf`
    hört beim ersten fehlenden Schuljahr ohnehin auf.
    """
    jahr = schuljahr_zahl(basis)
    aeltere = sorted({schuljahr_zahl(k) for k in bekannte if schuljahr_zahl(k) < jahr},
                     reverse=True)
    if not aeltere:
        aeltere = list(range(jahr - 1, 1999, -1))
    return [basis] + [kennung_von(j) for j in aeltere]


def einfuehrung(verlauf: Sequence[Jahresstand], stelle: Stelle, leihbar: bool,
                ab: int = 0) -> str:
    """Seit wann das Buch ohne Unterbrechung so in der Liste steht, ab Jahr ``ab``.

    Das älteste Jahr der Reihe, in dem es (mit diesem ``leihbar``) noch stand.
    Ist das das älteste, das IServ geliefert hat, ist der Anfang unbekannt:
    „vor <ältestes + 1>“.
    """
    letztes = ab
    while letztes + 1 < len(verlauf) and (stelle, leihbar) in verlauf[letztes + 1]:
        letztes += 1
    if letztes == len(verlauf) - 1:
        return vor_schuljahr(kennung_von(schuljahr_zahl(verlauf[letztes].kennung) + 1))
    return verlauf[letztes].kennung


@dataclass(frozen=True)
class Kandidat:
    """Ein Buch, das in die neue Datei kommt, mit den möglichen Paaren.

    ``vorauswahl`` sind die Paare, die beim Fragen angekreuzt sind: die, die
    die Datei des Vorjahrs für das Buch führt (je Jahrgang, der dort
    vorkommt), sonst alle. Ein Fach, das dabei ohne Jahrgang bliebe, steht
    in allen Jahrgängen: auch die Vorauswahl gibt jedem Fach einen Jahrgang.
    """

    isbn: str
    titel: str
    verlag: str
    faecher: tuple[str, ...]
    jahrgaenge: tuple[int, ...]
    vorauswahl: tuple[Paar, ...]

    @property
    def braucht_auswahl(self) -> bool:
        """Mehrere Fächer an der Buchreihe und mehrere Jahrgänge in den Listen
        (Vorgabe vom 2026-12-04) - erst dann ist nicht klar, was wo gilt."""
        return len(self.faecher) > 1 and len(self.jahrgaenge) > 1

    @property
    def alle_paare(self) -> tuple[Paar, ...]:
        return tuple((fach, jahrgang) for fach in self.faecher for jahrgang in self.jahrgaenge)


def _ausgemustert(verlauf: Sequence[Jahresstand]) -> dict[Stelle, bool]:
    """Die Stellen, an denen das Buch im Vorjahr leihbar stand und jetzt nicht mehr.

    Fehlt es jetzt ganz, oder ist es jetzt ein Kaufbuch (ein Wechsel): beides
    beendet die Zeile als Leihbuch nach dem Vorjahr. Ein Kaufbuch des Vorjahrs
    kommt nicht mit - es lag nie im Regal der Schule (Entscheidung 2026-09-20).
    """
    if len(verlauf) < 2:
        return {}
    jetzt, vorher = verlauf[0], verlauf[1]
    return {stelle: True for stelle, leihbar in vorher.leihbar.items()
            if leihbar and jetzt.leihbar.get(stelle) is not True}


def kandidaten(verlauf: Sequence[Jahresstand], *, mit_ausmusterungen: bool,
               vorjahresplanung: Buchplanung | None = None) -> tuple[Kandidat, ...]:
    """Die Bücher der neuen Datei, je mit Fächern, Jahrgängen und Vorauswahl.

    ``mit_ausmusterungen``: die im Vorjahr leihbaren Bücher, die jetzt fehlen,
    kommen dazu (Weg 2). Bei Weg 3 ist das Vorjahr der Stand selbst; was davor
    endete, wurde vor zwei Jahren ausgemustert und kommt nicht mit.
    """
    if not verlauf:
        return ()
    jetzt = verlauf[0]
    ausgemustert = _ausgemustert(verlauf) if mit_ausmusterungen else {}
    stellen: dict[str, set[int]] = {}
    for isbn, jahrgang in list(jetzt.leihbar) + list(ausgemustert):
        stellen.setdefault(isbn, set()).add(jahrgang)

    heraus = []
    for isbn in sorted(stellen):
        faecher = set(jetzt.faecher.get(isbn, ()))
        if any(stelle[0] == isbn for stelle in ausgemustert):
            faecher |= verlauf[1].faecher.get(isbn, frozenset())
        reihe = _reihe(verlauf, isbn)
        kandidat = Kandidat(
            isbn=isbn, titel=str(reihe.get("title") or "?"),
            verlag=str(reihe.get("publisher") or "") or OHNE_VERLAG,
            faecher=tuple(sorted(faecher, key=str.casefold)),
            jahrgaenge=tuple(sorted(stellen[isbn])), vorauswahl=())
        heraus.append(replace(kandidat, vorauswahl=_vorauswahl(kandidat, vorjahresplanung)))
    return tuple(heraus)


def _reihe(verlauf: Sequence[Jahresstand], isbn: str) -> Mapping[str, object]:
    """Die Angaben der Buchreihe: aus dem Stand, für ein ausgemustertes Buch aus dem Vorjahr."""
    for jahr in verlauf[:2]:
        if isbn in jahr.reihen:
            return jahr.reihen[isbn]
    return {}


def _vorauswahl(kandidat: Kandidat, vorjahresplanung: Buchplanung | None) -> tuple[Paar, ...]:
    bekannt = ({(z.fach, z.jahrgang) for z in vorjahresplanung.planung if z.isbn == kandidat.isbn}
               if vorjahresplanung else set())
    paare = []
    for jahrgang in kandidat.jahrgaenge:
        hier = [(fach, jahrgang) for fach in kandidat.faecher if (fach, jahrgang) in bekannt]
        paare += hier or [(fach, jahrgang) for fach in kandidat.faecher]
    for fach in kandidat.faecher:
        if not any(f == fach for f, _ in paare):
            paare += [(fach, jahrgang) for jahrgang in kandidat.jahrgaenge]
    return tuple(sorted(paare, key=lambda paar: (paar[0].casefold(), paar[1])))


def pruefe_auswahl(kandidat: Kandidat, paare: Iterable[Paar]) -> tuple[Paar, ...]:
    """Die ausgewählten Paare eines Buchs - nur mögliche, jeder Jahrgang mit
    Fach und jedes Fach mit Jahrgang (Vorgabe vom 2026-12-11)."""
    gewaehlt = {(str(fach), int(jahrgang)) for fach, jahrgang in paare}
    fremd = gewaehlt - set(kandidat.alle_paare)
    if fremd:
        raise UngueltigeAuswahl(
            f"„{kandidat.titel}“: {', '.join(f'{f} Jg. {j}' for f, j in sorted(fremd))} "
            "gibt es bei diesem Buch nicht."
        )
    ohne = [jahrgang for jahrgang in kandidat.jahrgaenge
            if not any(j == jahrgang for _, j in gewaehlt)]
    if ohne:
        raise UngueltigeAuswahl(
            f"„{kandidat.titel}“: Für Jahrgang {', '.join(str(j) for j in ohne)} ist kein "
            "Fach ausgewählt. Jeder Jahrgang braucht mindestens eines."
        )
    ohne_jahrgang = [fach for fach in kandidat.faecher
                     if not any(f == fach for f, _ in gewaehlt)]
    if ohne_jahrgang:
        raise UngueltigeAuswahl(
            f"„{kandidat.titel}“: Für {', '.join(ohne_jahrgang)} ist kein Jahrgang "
            "ausgewählt. Jedes Fach braucht mindestens einen."
        )
    return tuple(sorted(gewaehlt, key=lambda paar: (paar[0].casefold(), paar[1])))


def plane_aus_iserv(
    verlauf: Sequence[Jahresstand], *, schuljahr: str, mit_ausmusterungen: bool,
    auswahl: Mapping[str, Iterable[Paar]], heute: date,
    vorjahresplanung: Buchplanung | None = None,
) -> Buchplanung:
    """Die Datei für ``schuljahr`` aus den Bücherlisten von ``verlauf[0]``.

    ``auswahl`` ordnet je ISBN die Paare zu, für jedes Buch, das danach fragt
    (:attr:`Kandidat.braucht_auswahl`); jedes andere gilt in allen seinen
    Paaren. Je (Buch, Jahrgang, leihbar) eine Einführung (:func:`einfuehrung`),
    eingetragen in jedem gewählten Fach des Jahrgangs, genehmigt von
    „System“. Mit ``mit_ausmusterungen`` endet nach dem Vorjahr, was dort
    leihbar war und jetzt fehlt oder ein Kaufbuch ist - ebenfalls genehmigt.
    """
    genehmigt = Antragsentscheidung(ergebnis=ANTRAG_GENEHMIGT, signatur=SIGNATUR_SYSTEM,
                                    datum=heute)
    jetzt = verlauf[0]
    ausgemustert = _ausgemustert(verlauf) if mit_ausmusterungen else {}
    buecher: list[Buch] = []
    planung: list[Planungszeile] = []
    for kandidat in kandidaten(verlauf, mit_ausmusterungen=mit_ausmusterungen,
                               vorjahresplanung=vorjahresplanung):
        paare = (pruefe_auswahl(kandidat, auswahl[kandidat.isbn])
                 if kandidat.braucht_auswahl and kandidat.isbn in auswahl
                 else kandidat.vorauswahl if kandidat.braucht_auswahl
                 else kandidat.alle_paare)
        for jahrgang in kandidat.jahrgaenge:
            stelle = (kandidat.isbn, jahrgang)
            faecher = [fach for fach, j in paare if j == jahrgang]
            leihbar = jetzt.leihbar.get(stelle)
            if leihbar is not None:
                ab = einfuehrung(verlauf, stelle, leihbar)
                planung += [Planungszeile(isbn=kandidat.isbn, fach=fach, jahrgang=jahrgang,
                                          eingefuehrt_ab=ab, leihbar=leihbar,
                                          antrag_einfuehrung=genehmigt) for fach in faecher]
            if stelle in ausgemustert:
                ab = einfuehrung(verlauf, stelle, True, ab=1)
                planung += [Planungszeile(isbn=kandidat.isbn, fach=fach, jahrgang=jahrgang,
                                          eingefuehrt_ab=ab, leihbar=True,
                                          ausgemustert_nach=verlauf[1].kennung,
                                          antrag_einfuehrung=genehmigt,
                                          antrag_ausmusterung=genehmigt) for fach in faecher]

        reihe = _reihe(verlauf, kandidat.isbn)
        buecher.append(Buch(isbn=kandidat.isbn, titel=kandidat.titel, verlag=kandidat.verlag,
                            neupreis=_preis(reihe.get("price")),
                            leihgebuehr=_preis(reihe.get("fee"))))

    return Buchplanung(
        schuljahr=schuljahr, vorjahr=vorjahr_kennung(schuljahr), stand=heute,
        buecher=tuple(buecher), planung=tuple(planung),
    )
