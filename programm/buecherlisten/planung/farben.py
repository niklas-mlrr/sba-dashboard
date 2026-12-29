"""Die Farben der Bücherlisten: die Planung in der Schrift, IServ als Markierung.

Entscheidung 2026-10-31 (ersetzt die vom 2026-10-30, am selben Tag
nachgeschärft): Jede Liste zeigt beides, die Planung und den Vergleich mit
IServ, und jedes Mittel hat eine Bedeutung. „Dieses Schuljahr“ ist das
ausgewählte, vorerst immer das laufende (``stand.schuljahr``).

* **Schrift = Planung**, je Wert (Jahrgang, in Verlag/Jahrgang später auch
  Fach): blau eine Einführung zu diesem Schuljahr oder später, rot eine
  Ausmusterung nach dem Vorjahr oder später. Es färbt das zeitlich nächste
  Ereignis, offen oder genehmigt, bis IServ es umgesetzt hat - dann das
  nächste. Ein Fach über mehrere Jahrgänge folgt :func:`_fachfarbe`: blau ab der
  ersten Einführung, rot nach der letzten Ausmusterung. In der Fach-Ansicht
  trägt die Zeile die Schrift des Fachs, in der Jahrgangs-Ansicht die des
  Jahrgangs (:attr:`Markierung.zeilenschrift`). Was erst nach dem Schuljahr wirkt,
  ist mit Grau gemischt; durchgestrichen ist nur Abgelehntes.
* **Markierung = IServ**, je Wert (helle Hinterlegung, farbiger Strich):
  blau, was in IServ noch fehlt, rot, was dort noch steht. Der Strich oben
  betrifft immer die Buchreihe, der unten die Bücherliste des Jahrgangs -
  einzige Ausnahme sind die Felder einer Buchreihe, die vorübergehend
  ausgemustert wird: nur unten, denn an der Buchreihe ist nichts zu tun.
  Die Felder einer Buchreihe, die anzulegen ist (blau), und abweichende
  Felder (gelb) tragen deshalb nur den Strich oben. Verglichen wird
  je Jahrgang, nicht je Fach: IServ kennt kein Fach je Jahrgang (Entscheidung
  2026-11-06, Modulkopf von :mod:`~buecherlisten.planung.vergleich`). Ein
  Jahrgang fehlt, wenn er in der Bücherliste fehlt (mit „leihbar“; Strich
  unten); fehlt er auch an der Buchreihe, kommt der Strich oben dazu - oben
  nur zusammen mit unten (Entscheidung 2026-11-06); zu viele Jahrgänge an der
  Buchreihe schaden nicht. Rot hat den Strich unten und oben dazu, wenn die
  Buchreihe ganz geht: kein Fach führt sie dieses Schuljahr, und keine
  genehmigte Einführung kommt (Entscheidung 2026-11-06; bis dahin hielt auch
  eine offene sie); kennt die Datei die ISBN nicht, nur oben. Verglichen
  wird nur, was in diesem Schuljahr gilt: eine
  Einführung „ab 2027/2028“ und eine Ausmusterung nach diesem Schuljahr oder
  später sind kein Grund für eine Markierung. Markiert wird gegen den
  entschiedenen Stand (:func:`entschiedener_stand`, Entscheidung 2026-11-05):
  solange die Ausmusterung nach dem Vorjahr nicht genehmigt ist, läuft das
  Buch noch; solange die Einführung zu diesem Schuljahr nicht genehmigt ist,
  ist es noch nicht eingeführt. Steht die ISBN nur in IServ, ist
  die ganze Zeile rot markiert (:attr:`Markierung.zeile`); nur in der Datei
  blau nur dann, wenn die Buchreihe im Inventar fehlt - sonst zeigen die
  Jahrgänge, was fehlt. Gelb (Titel, Verlag, Preise) setzt die Vorlage aus
  ``Buch.iserv``.
* **Tooltips** je Jahrgang, eine Zeile je Aussage: erst was die Schrift sagt
  (:func:`_schrift_hinweis`), dann was in IServ zu tun ist
  (:func:`_iserv_hinweise`). Die Texte stehen im README des Pakets.
* **Hintergrund** nur für die ganze Buchreihe, über alle Jahrgänge und Fächer:
  gab es sie im Vorjahr noch nicht, ist die Zeile blau; gab es sie, zählt der
  Endstand nach dem letzten geplanten Ereignis - ist sie dann weg, ist die
  Zeile rot. Eine Teilzeile ebenso für das Buch mit ihrem „leihbar“.
  Wirkt es erst nach dem ausgewählten Schuljahr, ist die Farbe mit Grau
  gemischt. Regeln: :func:`_ganz`.
* **„Leihbar“ hängt am Jahrgang.** Verglichen und gefärbt wird je Eintrag
  (Fach, Jahrgang, leihbar): ein Buch steht in einem Jahrgang als Leih- oder
  als Kaufbuch in der Liste, in zwei Teilzeilen. Ein Wechsel ist eine
  Ausmusterung in der einen und eine Einführung in der anderen Teilzeile; das
  Häkchen selbst wird nie gefärbt.
* **Der Strich vorn** zeigt die Planung: ein gleich hoher Abschnitt je
  vorkommender Farbe (blau, grau, rot), in der Reihenfolge, in der sie beim
  Lesen von Fach (nur in „Verlag“), Jahrgangszahl und Jahreszahlen auftauchen
  (:attr:`Markierung.strich_planung`). Grau ist eine abgelehnte Einführung. Weicht
  ein Feld ab (gelb), steht ein zweiter, gelber Strich daneben. Für eine
  Ansicht mit Schwerpunkt IServ gäbe es ``strich("iserv")``; keine nutzt es.
* **Abgelehnte Anträge** gelten nicht: eine abgelehnte Ausmusterung lässt das
  Buch bleiben, eine abgelehnte Einführung zählt für Farbe und Vergleich nicht.
  Ihre Jahreszahl bleibt im Zusatz (grau, mit Kasten); gibt es das Buch nur
  wegen abgelehnter Einführungen nicht, ist der Wert grau und
  durchgestrichen (in jeder Bücherliste) und die Zeile grau hinterlegt.

Die Fach-Ansicht und die Verlags-Ansicht nutzen dieses Modell. Die
Verlags-Ansicht rechnet je Fach wie die Fach-Ansicht und fügt die Teilzeilen
zusammen (:func:`verlag_markierung`). Die Jahrgangs-Ansicht hat ein eigenes
Modell (:func:`jahrgangszeile`): eine Zeile je Buchreihe mit allen Fächern,
Teilzeilen nur bei „leihbar“. Die Schrift der Zeile sagt, ob das Buch in die
Bücherliste des Jahrgangs kommt oder sie verlässt; jedes Fach hat seine eigene
Schrift und Markierung. Die Markierung der Zeile ist die des Jahrgangs in der
Fach-Ansicht, die Striche zusammengezählt; ist nur „leihbar“ umzustellen, ist
das Häkchen gelb markiert.

Ohne Netz, ohne Excel, ohne HTTP - wie der Rest von ``buecherlisten.planung``.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from ..core.daten import OHNE_FACH
from .modelle import (
    ANTRAG_ABGELEHNT,
    ANTRAG_GENEHMIGT,
    ANTRAG_OFFEN,
    ART_AUSMUSTERUNG,
    ART_EINFUEHRUNG,
    PLANUNG_AUSGEMUSTERT,
    Buch,
    Buchplanung,
    Planungszeile,
    UngueltigesSchuljahr,
    planungs_status,
    schuljahr_zahl,
    wirkt_im_schuljahr,
    zeitfolge,
)
from .vergleich import NUR_EXCEL, NUR_ISERV, Abweichung, Eintrag, aktive_eintraege
from .zusatz import GRAU, Zusatzzeile, zusatz_der_zeile, zusatz_je_zeile

# Anhang an eine Farbe, deren Ereignis erst nach dem ausgewählten Schuljahr wirkt.
SPAETER = "-spaeter"
AUSMUSTERUNG = "ausmusterung"
AENDERUNG = "aenderung"
EINFUEHRUNG = "einfuehrung"
# Ein abgelehnter Antrag (``zusatz.GRAU``): die Jahreszahl ist grau, der Strich
# vorn auch (nur bei einer Einführung), und hängt das Buch nur an abgelehnten
# Einführungen, ist die Zeile grau hinterlegt.
REIHENFOLGE: tuple[str, ...] = (AUSMUSTERUNG, AENDERUNG, EINFUEHRUNG)

# Was IServ zu einem Wert sagt.
FEHLT = "fehlt"            # laut Datei dieses Schuljahr da, in IServ nicht
STEHT_NOCH = "steht_noch"  # in IServ da, laut Datei dieses Schuljahr nicht
# Die Farbe der Markierung dazu.
MARKIERUNG = {FEHLT: EINFUEHRUNG, STEHT_NOCH: AUSMUSTERUNG}

# Der Schwerpunkt einer Ansicht - er bestimmt den Strich vorn.
PLANUNG = "planung"
ISERV = "iserv"

JAHRGANG = "jahrgang"
FACH = "fach"
BUCHREIHE = "buchreihe"


def geordnet(*mengen: Iterable[str]) -> tuple[str, ...]:
    """Die Farben aus allen ``mengen``, in der Reihenfolge rot, gelb, blau."""
    alle = {farbe for menge in mengen for farbe in menge}
    return tuple(farbe for farbe in REIHENFOLGE if farbe in alle)


@dataclass(frozen=True)
class Wert:
    """Ein Wert in einer Spalte (Jahrgang oder Fach) einer Teilzeile.

    ``plan`` ist die Farbe der Schrift, ``iserv`` was IServ dazu sagt (die
    Markierung). ``hinweis`` steht als Tooltip daran. ``jahrgang`` und
    ``jahr`` (Einführungs- bzw. Ausmusterungsjahr der Schriftfarbe) benennen
    den Wert.

    ``fach``: der Wert ist ein Fach (Verlags-Ansicht), kein Jahrgang. ``schrift``
    ist der Tooltip der Schrift mit ``{ort}`` statt „Jahrgang 5“ - aus ihm
    setzt das Fach seinen zusammen (:func:`_fach_wert`).

    ``zusaetze`` ist hinter dem Jahrgang das Ergebnis je Planungszeile
    (:mod:`~buecherlisten.planung.zusatz`); ``grau``: das Buch gibt es hier
    nur wegen abgelehnter Einführungen, also gar nicht - die Zahl ist grau.

    Fehlt der Wert in IServ (``iserv`` = ``fehlt``), steht die Buchreihe
    nicht in der Bücherliste des Jahrgangs (``liste_fehlt``, Strich unten);
    ``reihe_fehlt`` setzt den Strich oben dazu: der Buchreihe ist der Jahrgang
    auch nicht zugewiesen (Entscheidung 2026-11-06 - oben nur zusammen mit
    unten). Steht er dort noch (rot), ist der Strich unten da, ``reihe_weg``
    setzt den oben dazu: die Buchreihe geht ganz (Entscheidung 2026-11-05).
    ``unbekannt``: die Datei kennt die ISBN nicht („nur in IServ“) - dann
    hat ein roter Wert nur den Strich oben, wie jedes Feld der Zeile
    (Entscheidung 2026-11-06). ``hinweis`` hat je Aussage eine Zeile.

    ``anderswo``: das Fach führt die Buchreihe nur in anderen Jahrgängen
    (Jahrgangs-Ansicht) - grau, aber keine Planung.
    """

    text: str
    zusaetze: tuple[Zusatzzeile, ...] = ()
    plan: str = ""
    weg: bool = False
    iserv: str = ""
    hinweis: str = ""
    jahrgang: int = 0
    jahr: int = 0
    grau: bool = False
    reihe_fehlt: bool = False
    liste_fehlt: bool = False
    reihe_weg: bool = False
    unbekannt: bool = False
    fach: bool = False
    schrift: str = ""
    anderswo: bool = False
    spaeter: bool = False

    @property
    def farbe(self) -> str:
        """Die Schriftfarbe: ``plan``, mit :data:`SPAETER`, wenn das Ereignis
        erst nach dem ausgewählten Schuljahr wirkt; Grau, wo es das Buch nur
        wegen abgelehnter Einführungen gäbe."""
        if self.plan:
            return self.plan + (SPAETER if self.spaeter else "")
        return GRAU if self.grau else ""

    @property
    def striche(self) -> str:
        """Die Striche der Markierung für die Vorlage: ``oben-unten``, ``oben``
        oder leer (nur unten, wie jede andere Markierung). Blau nach
        ``reihe_fehlt``, rot nach ``reihe_weg``; rot und ``unbekannt`` nur oben.
        Ein Fach (``fach``) gehört der Buchreihe, nicht einer Bücherliste: sein
        strich ist immer nur oben."""
        if self.fach and self.markierung:
            return "oben"
        if self.markierung == AUSMUSTERUNG:
            if self.unbekannt:
                return "oben"
            return "oben-unten" if self.reihe_weg else ""
        if self.markierung == EINFUEHRUNG and self.reihe_fehlt and self.liste_fehlt:
            return "oben-unten"
        return ""

    @property
    def zusatz(self) -> str:
        """Die Ergebnisse der Planungszeilen als Text, mit „, “ getrennt."""
        return ", ".join(zeile.text for zeile in self.zusaetze)

    @property
    def durch(self) -> bool:
        """Durchgestrichen ist nur Abgelehntes: es gibt das Buch hier nur wegen
        abgelehnter Einführungen (grau) - in jeder Bücherliste."""
        return self.grau

    @property
    def markierung(self) -> str:
        """Die Farbe der Markierung: blau, was in IServ fehlt, rot, was dort noch steht."""
        return MARKIERUNG.get(self.iserv, "")

    @property
    def schrift_klassen(self) -> tuple[str, ...]:
        """Die CSS-Klassen der Schrift: ``schrift-<farbe>`` (grau, wenn es das
        Buch hier nur wegen abgelehnter Einführungen gäbe), ``durch``; ein Fach
        anderer Jahrgänge ``fach-anderswo``."""
        if self.anderswo:
            return ("fach-anderswo",)
        farbe = self.farbe
        return (("schrift-" + farbe,) if farbe else ()) + (("durch",) if self.durch else ())

    @property
    def lesefarben(self) -> tuple[str, ...]:
        """Die Schriftfarben des Werts in Lesefolge, jede einmal: erst die
        Jahrgangszahl (grau, wenn es das Buch hier nur wegen abgelehnter
        Einführungen gäbe), dann das Jahr jeder abgelehnten Einführung (grau)."""
        farben = [self.farbe] if self.farbe else []
        farben += [GRAU for zeile in self.zusaetze for teil in zeile.teile
                   if teil.farbe == GRAU and teil.art == ART_EINFUEHRUNG]
        return tuple(dict.fromkeys(farben))


@dataclass(frozen=True)
class Teilzeile:
    """Das Buch als Leih- oder als Kaufbuch: das Häkchen und seine Werte.

    ``ganz`` hinterlegt die Teilzeile: das Buch mit diesem „leihbar“ kommt in
    allen Jahrgängen neu bzw. geht ganz (:func:`_ganz`).

    In der Verlags-Ansicht gehört eine Teilzeile außerdem einem Fach
    (``fach``, der Wert der Fach-Zelle) und enthält nur dessen Jahrgänge.
    """

    leihbar: bool
    werte: tuple[Wert, ...]
    ganz: str = ""
    fach: Wert | None = None

    @property
    def jahrgaenge(self) -> tuple[int, ...]:
        """Die Jahrgänge dieser Teilzeile, aufsteigend, wie sie dastehen."""
        return tuple(wert.jahrgang for wert in self.werte)

    @property
    def hat_antrag(self) -> bool:
        """Hängt an einer ihrer Jahreszahlen ein Antragskasten?"""
        return any(teil.antrag for wert in self.werte
                   for zeile in wert.zusaetze for teil in zeile.teile)

    @property
    def farben(self) -> tuple[str, ...]:
        """Ihre Schriftfarben in Lesefolge, jede einmal (für den Strich vorn)."""
        farben: list[str] = []
        for wert in ((self.fach,) if self.fach else ()) + self.werte:
            for farbe in wert.lesefarben:
                if farbe not in farben:
                    farben.append(farbe)
        return tuple(farben)


def _prozent(zahl: float) -> str:
    return f"{round(zahl, 3):g}%"


@dataclass(frozen=True)
class Markierung:
    """Wie ein Buch in einer Zeile einer Bücherliste aussieht.

    ``ganz`` hinterlegt die Zeile (Planung). ``iserv`` sagt, ob das Buch als
    Ganzes in IServ fehlt oder nur dort steht - dann ist jedes Feld der Zeile
    markiert (:attr:`zeile`). ``felder_anders`` sagt, ob IServ Titel, Verlag
    oder Preise anders nennt (der gelbe Strich). ``eintraege`` sind alle
    gezeigten Einträge. ``einfuehrung_offen``: die Zeile ist rot, weil IServ
    die Buchreihe schon führt, die Datei sie aber nur mit offener Einführung
    zu diesem Schuljahr plant (der Tooltip sagt das). ``reihe_weg``: die
    Buchreihe geht ganz (wie :attr:`Wert.reihe_weg`) - eine rot markierte
    Zeile hat dann an jedem Feld zum Strich unten den oben
    (:attr:`zeile_striche`).
    ``unbekannt``: die Datei kennt die ISBN nicht („nur in IServ“).
    ``schrift`` ist die Schriftfarbe der Einträge dieser Zeile zusammen
    (:func:`_fachfarbe`) - in der Fach-Ansicht die des Fachs.
    """

    teilzeilen: tuple[Teilzeile, ...] = ()
    ganz: str = ""
    iserv: str = ""
    felder_anders: bool = False
    eintraege: tuple[Eintrag, ...] = ()
    einfuehrung_offen: bool = False
    reihe_weg: bool = False
    unbekannt: bool = False
    schrift: str = ""

    @property
    def werte(self) -> tuple[Wert, ...]:
        return tuple(wert for teil in self.teilzeilen for wert in teil.werte)

    @property
    def jahrgaenge(self) -> tuple[int, ...]:
        return tuple(sorted({jahrgang for _, jahrgang, _ in self.eintraege}))

    @property
    def leihbar(self) -> bool:
        return any(teil.leihbar for teil in self.teilzeilen)

    @property
    def leihbar_teilweise(self) -> bool:
        return len({teil.leihbar for teil in self.teilzeilen}) > 1

    @property
    def zeile(self) -> str:
        """Die Markierung jedes Felds der Zeile: blau, wenn die ISBN in IServ
        fehlt, rot, wenn es sie nur dort gibt - sonst leer."""
        return MARKIERUNG.get(self.iserv, "")

    @property
    def zeile_striche(self) -> str:
        """Die Striche an jedem Feld einer ganz markierten Zeile, wie
        :attr:`Wert.striche`. Die Felder gehören der Buchreihe, also oben:
        blau ``oben`` (sie ist anzulegen), rot ``oben`` bei „nur in IServ“
        und ``oben-unten``, wenn sie ganz geht (auch aus den Bücherlisten
        heraus). Geht sie nur vorübergehend, bleibt sie an sich, wie sie ist:
        leer (nur unten, aus den Bücherlisten)."""
        if self.zeile == EINFUEHRUNG:
            return "oben"
        if self.zeile != AUSMUSTERUNG:
            return ""
        if self.unbekannt:
            return "oben"
        return "oben-unten" if self.reihe_weg else ""

    @property
    def entfernen(self) -> str:
        """Die zweite Zeile im Tooltip eines rot markierten Felds: „Buchreihe ist
        aus Bücherliste(n) für <JG> zu entfernen“, mit jedem rot markierten
        Jahrgang der Zeile (Entscheidung 2026-11-06)."""
        return entfernen_hinweis(wert.jahrgang for wert in self.werte
                                 if wert.markierung == AUSMUSTERUNG)

    @property
    def strich_planung(self) -> tuple[str, ...]:
        """Die Abschnitte des Strichs vorn, von oben: je vorkommender Farbe
        einer, in der Reihenfolge, in der die Farben beim Lesen der Jahrgänge
        auftauchen - Teilzeile für Teilzeile, links nach rechts, oben nach
        unten (Jahrgangszahl, dann Jahreszahlen). Grau ist ein abgelehnter
        Antrag."""
        farben: list[str] = []
        for teil in self.teilzeilen:
            for farbe in teil.farben:
                if farbe not in farben:
                    farben.append(farbe)
        return tuple(farben)

    @property
    def aenderungsarten(self) -> tuple[str, ...]:
        """Wofür die Zeile im Filter der Übersicht zählt (Verlags-Ansicht, mit Fach).

        Die Planung von grob nach fein, jede Ebene ohne das, was die gröbere
        schon sagt: ``buchreihe``, wenn die ganze Zeile hinterlegt ist
        (:attr:`ganz`); sonst ``fach``, wenn ein Fach gefärbt ist (alle seine
        Jahrgänge neu, weg oder abgelehnt), und ``jahrgang``, wenn ein Jahrgang
        eines anderen Fachs eine Schriftfarbe hat. ``iserv`` unabhängig davon,
        sobald irgendetwas markiert ist: die ganze Zeile, ein Feld, ein Fach
        oder ein Jahrgang.
        """
        arten: list[str] = []
        if self.ganz:
            arten.append(BUCHREIHE)
        else:
            faecher = {teil.fach.text for teil in self.teilzeilen
                       if teil.fach and (teil.fach.plan or teil.fach.grau)}
            if faecher:
                arten.append(FACH)
            if any(wert.lesefarben for teil in self.teilzeilen
                   if not (teil.fach and teil.fach.text in faecher) for wert in teil.werte):
                arten.append(JAHRGANG)
        if (self.zeile or self.felder_anders or any(wert.markierung for wert in self.werte)
                or any(teil.fach.markierung for teil in self.teilzeilen if teil.fach)):
            arten.append(ISERV)
        return tuple(arten)

    def strich(self, schwerpunkt: str = PLANUNG) -> tuple[str, ...]:
        """Die Farben des Strichs vorn - die des Schwerpunkts der Ansicht."""
        if schwerpunkt == ISERV:
            return geordnet([MARKIERUNG.get(self.iserv, "")],
                            [wert.markierung for wert in self.werte],
                            [AENDERUNG] if self.felder_anders else [])
        return self.strich_planung

    @property
    def zeilenschrift(self) -> tuple[str, ...]:
        """Die CSS-Klassen der Schrift der ganzen Zeile (Fach-Ansicht, ohne
        Jahrgang und Rücklagen): die des Fachs."""
        return (("schrift-" + self.schrift,) if self.schrift else ()) \
            + (("durch",) if self.schrift == GRAU else ())

    @property
    def strich_klassen(self) -> tuple[str, ...]:
        """Die CSS-Klassen der Striche vorn: ``strich`` (Planung, Farben in
        :meth:`strich_stil`) und ``strich-gelb`` (ein Feld weicht ab)."""
        return (("strich",) if self.strich_planung else ()) \
            + (("strich-gelb",) if self.felder_anders else ())

    def strich_stil(self) -> str:
        """Der Hintergrund des Strichs vorn (Planung) als CSS-Wert - leer ohne Farbe."""
        farben = self.strich_planung
        if not farben:
            return ""
        if len(set(farben)) == 1:
            return f"var(--{farben[0]}-strich)"
        anzahl = len(farben)
        return "linear-gradient(" + ", ".join(
            f"var(--{farbe}-strich) {_prozent(100 * i / anzahl)} {_prozent(100 * (i + 1) / anzahl)}"
            for i, farbe in enumerate(farben)) + ")"


def _spaeter(farbe: str, jahr: int, jetzt: int | None) -> bool:
    """Wirkt das Ereignis erst später? Aktuell sind eine Einführung zu diesem
    Schuljahr und eine Ausmusterung nach dem Vorjahr; ``jahr`` ist das erste
    Schuljahr der Einführung bzw. das letzte vor der Ausmusterung."""
    if jetzt is None or not farbe:
        return False
    return jahr > jetzt if farbe == EINFUEHRUNG else jahr >= jetzt


def _jahr(angabe: str) -> int | None:
    try:
        return schuljahr_zahl(angabe)
    except UngueltigesSchuljahr:
        return None


@dataclass(frozen=True)
class _Plan:
    """Die Planung eines Eintrags: Farbe, ob er nach dem Vorjahr endete, das Jahr
    der Einführung bzw. Ausmusterung, ob er dieses Schuljahr gilt, der Zusatz je
    Planungszeile und ob es ihn nur wegen abgelehnter Einführungen gibt.

    ``faerbend`` ist die Planungszeile, deren Einführung bzw. Ausmusterung die
    Farbe gibt, ``abgelehnt`` bei Grau die zeitlich nächste abgelehnte
    Einführung - beide nennt der Tooltip. ``kommt``: eine Einführung, die
    zählt, liegt in diesem Schuljahr oder später (offen oder genehmigt);
    ``beginne`` sind deren Jahre, ``kommt_genehmigt``: eine davon ist
    genehmigt.

    ``farbe`` und ``jahr`` sind das zeitlich nächste offene oder genehmigte
    Ereignis, das IServ noch nicht umgesetzt hat. ``letztes_ende``: das
    letzte Schuljahr der letzten Ausmusterung - ``None``, wenn der Eintrag
    danach oder überhaupt ohne geplante Ausmusterung läuft."""

    farbe: str
    weg: bool
    jahr: int = 0
    wirkt: bool = False
    zusaetze: tuple[Zusatzzeile, ...] = ()
    grau: bool = False
    faerbend: Planungszeile | None = None
    abgelehnt: Planungszeile | None = None
    kommt: bool = False
    beginne: tuple[int, ...] = ()
    kommt_genehmigt: bool = False
    letztes_ende: int | None = None

    @property
    def hintergrund(self) -> str:
        """Die Farbe, in der der Eintrag zur Zeile beiträgt: die des nächsten
        Ereignisses, oder Grau."""
        return self.farbe or (GRAU if self.grau else "")


def _einfuehrung_abgelehnt(zeile: Planungszeile) -> bool:
    return bool(zeile.eingefuehrt_ab) and zeile.antrag_einfuehrung.status == ANTRAG_ABGELEHNT


@dataclass(frozen=True)
class _Zeilen:
    """Die Planungszeilen eines Eintrags: ``zaehlend`` sind die, die gelten
    (wirksamer Stand, ohne die mit abgelehnter Einführung), ``urspruenglich``
    alle, wie sie in der Datei stehen - aus ihnen kommt der Zusatz.
    ``nur_ausmusterung`` sind die mit abgelehnter Einführung und einer
    Ausmusterung: das Buch läuft dort nicht, aber die Ausmusterung färbt
    trotzdem (Entscheidung 2026-11-05, Unlogisches darf gefärbt werden)."""

    zaehlend: tuple[Planungszeile, ...]
    urspruenglich: tuple[Planungszeile, ...]
    einfuehrung_abgelehnt: bool
    nur_ausmusterung: tuple[Planungszeile, ...] = ()

    def wirkt(self, schuljahr: str) -> bool:
        return any(wirkt_im_schuljahr(z, schuljahr) for z in self.zaehlend)


def _zeilen_je_eintrag(stand: Buchplanung, original: Buchplanung,
                       buch: Buch) -> dict[Eintrag, _Zeilen]:
    """Die Zeilen des Buchs je Eintrag. ``stand`` ist der wirksame Stand (eine
    abgelehnte Ausmusterung ist weg), ``original`` der der Datei - beide haben
    dieselben Zeilen in derselben Reihenfolge."""
    paare = zip(stand.planung, original.planung, strict=True)
    gesammelt: dict[Eintrag, list[tuple[Planungszeile, Planungszeile]]] = {}
    for wirksam, ursprung in paare:
        if ursprung.isbn == buch.isbn:
            gesammelt.setdefault((ursprung.fach, ursprung.jahrgang, ursprung.leihbar),
                                 []).append((wirksam, ursprung))
    return {
        eintrag: _Zeilen(
            zaehlend=tuple(w for w, u in paare_ if not _einfuehrung_abgelehnt(u)),
            urspruenglich=tuple(sorted((u for _, u in paare_), key=zeitfolge)),
            einfuehrung_abgelehnt=any(_einfuehrung_abgelehnt(u) for _, u in paare_),
            nur_ausmusterung=tuple(w for w, u in paare_
                                   if _einfuehrung_abgelehnt(u) and w.ausgemustert_nach),
        )
        for eintrag, paare_ in gesammelt.items()
    }


def _plan_des_eintrags(stand: Buchplanung, jetzt: int, zeilen: _Zeilen, *,
                       offen: bool, in_iserv: bool) -> _Plan | None:
    """Die Planung eines Eintrags, der in diesem Schuljahr gilt, noch kommt, nach dem
    Vorjahr endete oder nur an abgelehnten Einführungen hängt - sonst ``None``.

    Es färbt das zeitlich nächste Ereignis, bis IServ es umgesetzt hat
    (Entscheidung 2026-11-05). Eine Einführung zu diesem Schuljahr mit
    Ausmusterung ist blau, solange IServ den Eintrag noch nicht führt
    (``offen``: Bücherliste oder Buchreihe weicht ab), erst danach rot; eine
    spätere Einführung nach einer Ausmusterung färbt erst, wenn die
    Ausmusterung durch ist. Ein Eintrag, der dieses Schuljahr nicht gilt und
    später kommt, ist blau. Nach dem Vorjahr ausgemustert ist er
    rot, solange IServ ihn noch führt - auch wenn er später
    wieder eingeführt wird; führt IServ ihn nicht mehr, ist er dann blau.
    Eine abgelehnte Einführung zählt nicht (der Eintrag läuft dort nicht),
    ihre Ausmusterung aber schon (``nur_ausmusterung``); eine abgelehnte
    Ausmusterung ist im wirksamen Stand schon weg. Was danach keinen Sinn
    mehr ergibt, färbt trotzdem - das richtet später das Mit-Ablehnen."""
    zaehlend = zeilen.zaehlend
    # Jede Zeile, deren Ausmusterung färben darf.
    mit_ende = zaehlend + zeilen.nur_ausmusterung
    laufend = any(planungs_status(z, stand.schuljahr) != PLANUNG_AUSGEMUSTERT for z in zaehlend)
    eben_weg = any(z.ende == jetzt - 1 for z in mit_ende)
    if not (laufend or eben_weg) and not zeilen.einfuehrung_abgelehnt:
        return None
    beginne = [z.beginn for z in zaehlend if z.beginn is not None and z.beginn >= jetzt]
    enden = [z.ende for z in mit_ende if z.ende is not None and z.ende >= jetzt - 1]
    wirkt = zeilen.wirkt(stand.schuljahr)
    weg = eben_weg and not wirkt and (in_iserv or not beginne)
    # Fehlt der Eintrag in IServ, hat Blau nur dann Vorrang vor einer
    # Ausmusterung, wenn die Einführung jetzt fällig ist.
    faellig = offen and bool(beginne) and min(beginne) == jetzt
    # Kommt eine Ausmusterung (ab diesem Schuljahr) noch vor der nächsten
    # Einführung, ist sie das Nächste - auch wenn der Eintrag gerade nicht läuft.
    vorher_weg = bool(beginne) and any(jetzt <= ende < min(beginne) for ende in enden)
    if weg:
        farbe, jahr = AUSMUSTERUNG, min(enden)
    elif beginne and (not enden or (not wirkt and not vorher_weg) or faellig):
        farbe, jahr = EINFUEHRUNG, min(beginne)
    elif enden:
        farbe, jahr = AUSMUSTERUNG, min(enden)
    else:
        farbe, jahr = "", 0
    if farbe == EINFUEHRUNG:
        faerbend = next(z for z in zaehlend if z.beginn == jahr)
    elif farbe == AUSMUSTERUNG:
        faerbend = next(z for z in mit_ende if z.ende == jahr)
    else:
        faerbend = None
    # Grau nur, wenn auch keine Ausmusterung färbt („läuft oder wird ausgemustert“).
    grau = zeilen.einfuehrung_abgelehnt and not (laufend or eben_weg) and not farbe
    return _Plan(
        farbe=farbe,
        weg=weg,
        jahr=jahr,
        wirkt=wirkt,
        zusaetze=zusatz_je_zeile(zeilen.urspruenglich, stand.schuljahr),
        grau=grau,
        faerbend=faerbend,
        abgelehnt=_naechste_abgelehnte(zeilen.urspruenglich, jetzt) if grau else None,
        kommt=bool(beginne),
        beginne=tuple(beginne),
        kommt_genehmigt=any(z.beginn is not None and z.beginn >= jetzt
                            and z.antrag_einfuehrung.status == ANTRAG_GENEHMIGT
                            for z in zaehlend),
        letztes_ende=None if any(z.ende is None for z in zaehlend) else max(enden, default=None),
    )


def _einfuehrung_offen(zeile: Planungszeile, jetzt: int) -> bool:
    """Ist die Einführung dieser Zeile zu diesem Schuljahr noch nicht entschieden?"""
    return zeile.beginn == jetzt and zeile.antrag_einfuehrung.status == ANTRAG_OFFEN


def _ausmusterung_offen(zeile: Planungszeile, jetzt: int) -> bool:
    """Ist die Ausmusterung dieser Zeile nach dem Vorjahr noch nicht entschieden?"""
    return zeile.ende == jetzt - 1 and zeile.antrag_ausmusterung.status == ANTRAG_OFFEN


def entschiedener_stand(stand: Buchplanung) -> Buchplanung:
    """Der Stand, gegen den die Fach-Ansicht mit IServ vergleicht: nur was
    entschieden ist (Entscheidung 2026-11-05, ersetzt die vom 2026-11-04).

    Solange die Ausmusterung nach dem Vorjahr nicht genehmigt ist, läuft das
    Buch noch - die Zeile verliert ihre Ausmusterung. Solange die Einführung
    zu diesem Schuljahr nicht genehmigt ist, ist es noch nicht eingeführt; eine
    abgelehnte Einführung gilt nie - beide Zeilen fallen weg. Anträge zu
    anderen Schuljahren ändern nichts: frühere Zeilen gelten als entschieden,
    spätere werden noch nicht verglichen. ``stand`` ist der wirksame
    (:func:`ohne_abgelehnte_ausmusterungen`); die Schrift rechnet weiter mit ihm.
    """
    jetzt = _jahr(stand.schuljahr)
    if jetzt is None:
        return stand
    zeilen = tuple(
        replace(zeile, ausgemustert_nach="") if _ausmusterung_offen(zeile, jetzt) else zeile
        for zeile in stand.planung
        if not _einfuehrung_abgelehnt(zeile) and not _einfuehrung_offen(zeile, jetzt))
    return stand if zeilen == stand.planung else replace(stand, planung=zeilen)


def _naechste_abgelehnte(zeilen: tuple[Planungszeile, ...], jetzt: int) -> Planungszeile | None:
    """Die zeitlich nächste abgelehnte Einführung: die früheste ab diesem
    Schuljahr, sonst die letzte davor."""
    abgelehnt = sorted((z for z in zeilen if _einfuehrung_abgelehnt(z) and z.beginn is not None),
                       key=lambda z: z.beginn or 0)
    kommend = [z for z in abgelehnt if (z.beginn or 0) >= jetzt]
    if kommend:
        return kommend[0]
    return abgelehnt[-1] if abgelehnt else None


BUCHREIHE_ANLEGEN = "Buchreihe muss in IServ angelegt werden"


def _beantragt(zeile: Planungszeile, art: str) -> str:
    return " beantragt" if zeile.antrag(art).status == ANTRAG_OFFEN else ""


def jahrgaenge_text(jahrgaenge: Iterable[int]) -> str:
    """„Jahrgang 5“ oder „Jahrgänge 5, 7-9“ - aufeinanderfolgende als Bereich
    (Entscheidung 2026-11-06)."""
    zahlen = sorted(set(jahrgaenge))
    bereiche: list[list[int]] = []
    for zahl in zahlen:
        if bereiche and zahl == bereiche[-1][-1] + 1:
            bereiche[-1].append(zahl)
        else:
            bereiche.append([zahl])
    text = ", ".join(str(b[0]) if len(b) == 1 else f"{b[0]}-{b[-1]}" for b in bereiche)
    return f"Jahrgang {text}" if len(zahlen) == 1 else f"Jahrgänge {text}"


ORT = "{ort}"


def _schrift_hinweis(plan: _Plan | None, jahrgang: int, jetzt: int) -> str:
    """Was die Schrift (Farbe, Durchstreichen) des Jahrgangs sagt - Entscheidung
    2026-11-04. Ein offener Antrag hängt „beantragt“ an; „für ESJ“ steht bei
    Blau nur, wenn die Einführung nach dem ausgewählten Schuljahr liegt, bei
    Grau immer, wenn sie nicht zum ausgewählten war (Entscheidung 2026-11-06)."""
    return _schrift_vorlage(plan, jetzt).replace(ORT, jahrgaenge_text([jahrgang]))


def _schrift_vorlage(plan: _Plan | None, jetzt: int) -> str:
    """Der Tooltip der Schrift, mit ``{ort}`` dort, wo „Jahrgang 5“ steht - so
    setzt das Fach der Verlags-Ansicht seinen aus denen seiner Jahrgänge zusammen."""
    if plan is None:
        return ""
    jg = ORT
    if plan.grau and plan.abgelehnt is not None:
        abgelehnt = plan.abgelehnt
        fuer = f" für {abgelehnt.eingefuehrt_ab}" if abgelehnt.beginn != jetzt else ""
        antrag = abgelehnt.antrag_einfuehrung
        return "\n".join([f"Einführung der Buchreihe in {jg}{fuer} abgelehnt"]
                         + ([f"am {antrag.datum.strftime('%d.%m.%Y')}"] if antrag.datum else [])
                         + ([f"durch {antrag.signatur}"] if antrag.signatur else []))
    zeile = plan.faerbend
    if zeile is None:
        return ""
    if plan.farbe == EINFUEHRUNG:
        fuer = f" für {zeile.eingefuehrt_ab}" if plan.jahr > jetzt else ""
        return f"Einführung der Buchreihe in {jg}{fuer}{_beantragt(zeile, ART_EINFUEHRUNG)}"
    if plan.weg:
        return f"Ausmusterung der Buchreihe in {jg}{_beantragt(zeile, ART_AUSMUSTERUNG)}"
    return (f"Ausmusterung der Buchreihe in {jg} nach {zeile.ausgemustert_nach}"
            f"{_beantragt(zeile, ART_AUSMUSTERUNG)}")


def entfernen_hinweis(jahrgaenge: Iterable[int]) -> str:
    """„Buchreihe ist aus Bücherliste(n) für <JG> zu entfernen“ - leer ohne Jahrgang."""
    zahlen = sorted(set(jahrgaenge))
    if not zahlen:
        return ""
    liste = "Bücherliste" if len(zahlen) == 1 else "Bücherlisten"
    return f"Buchreihe ist aus {liste} für {jahrgaenge_text(zahlen)} zu entfernen"


def _iserv_hinweise(jahrgang: int, *, anlegen: bool, steht_noch: bool, reihe: bool,
                    liste: bool, wechsel_auf: bool | None) -> list[str]:
    """Was die Markierung des Jahrgangs in IServ zu tun sagt - Entscheidung
    2026-11-04, seit 2026-11-06 ohne „in IServ“ und ohne eigene Zeile für den
    Strich oben, wenn die Buchreihe ganz geht (das sagt der Tooltip der
    Felder). ``wechsel_auf``: der Jahrgang steht in der anderen Teilzeile
    mit der anderen Markierung, IServ muss nur „leihbar“ umstellen - dann
    gilt nur das."""
    jg = jahrgaenge_text([jahrgang])
    zeilen = [BUCHREIHE_ANLEGEN] if anlegen else []
    if wechsel_auf is not None:
        auf = "leihbar" if wechsel_auf else "nicht leihbar"
        zeilen.append(f"Buchreihe ist in Bücherliste für {jg} auf {auf} zu setzen")
        return zeilen
    if reihe:
        zeilen.append(f"{jg} ist der Buchreihe hinzuzufügen")
    if steht_noch:
        zeilen.append(entfernen_hinweis([jahrgang]))
    elif liste:
        zeilen.append(f"Buchreihe ist Bücherliste für {jg} hinzuzufügen")
    return zeilen


def _zusammen(werte: list[Wert]) -> Wert:
    """Ein Wert aus mehreren Einträgen (Verlagsansicht: ein Jahrgang über alle Fächer)."""
    if len(werte) == 1:
        return werte[0]
    plan = geordnet([w.plan for w in werte])
    iserv = [w.iserv for w in werte if w.iserv]
    zusaetze = {w.zusaetze for w in werte}
    jahre = [w.jahr for w in werte if plan and w.plan == plan[0]]
    return Wert(
        text=werte[0].text,
        zusaetze=zusaetze.pop() if len(zusaetze) == 1 else (),
        plan=plan[0] if plan else "",
        weg=all(w.weg for w in werte),
        iserv=STEHT_NOCH if STEHT_NOCH in iserv else iserv[0] if iserv else "",
        hinweis="\n".join(dict.fromkeys(w.hinweis for w in werte if w.hinweis)),
        jahrgang=werte[0].jahrgang,
        jahr=min(jahre) if jahre else 0,
        spaeter=bool(plan) and all(w.spaeter for w in werte if w.plan == plan[0]),
        grau=all(w.grau for w in werte),
        reihe_fehlt=any(w.reihe_fehlt for w in werte),
        liste_fehlt=any(w.liste_fehlt for w in werte),
        reihe_weg=all(w.reihe_weg for w in werte),
        unbekannt=all(w.unbekannt for w in werte),
        schrift="\n".join(dict.fromkeys(w.schrift for w in werte if w.schrift)),
    )


def _fachfarbe(plaene: Iterable[_Plan], jetzt: int | None) -> str:
    """Die Schrift eines Fachs über alle seine Einträge ``plaene``, mit
    :data:`SPAETER`, wenn es erst nach dem Schuljahr ``jetzt`` wirkt; ``grau``,
    wenn es ihn nur wegen abgelehnter Einführungen gäbe; sonst leer.

    Blau, wenn jeder Eintrag blau ist - die erste Einführung bestimmt, ab wann.
    Sonst rot, wenn für jeden Eintrag eine Ausmusterung geplant ist, nach der
    er nicht weiterläuft - die letzte bestimmt, ab wann. Fehlt sie auch nur
    einem, bleibt es ungefärbt. Ein Eintrag, den es nur wegen abgelehnter
    Einführungen gäbe, zählt neben anderen nicht."""
    alle = list(plaene)
    zaehlend = [plan for plan in alle if plan.hintergrund != GRAU]
    if not zaehlend:
        return GRAU if alle else ""
    if jetzt is None:
        return ""
    if all(plan.farbe == EINFUEHRUNG for plan in zaehlend):
        return EINFUEHRUNG + (SPAETER if min(plan.jahr for plan in zaehlend) > jetzt else "")
    enden = [plan.letztes_ende for plan in zaehlend if plan.letztes_ende is not None]
    if len(enden) < len(zaehlend):
        return ""
    # Ausgemustert „nach dem Vorjahr“ wirkt jetzt, „nach“ diesem Schuljahr später.
    return AUSMUSTERUNG + (SPAETER if max(enden) >= jetzt else "")


def _ganz(planung: dict[Eintrag, _Plan], zeilen: dict[Eintrag, _Zeilen], jetzt: int | None,
          leihbar: bool | None = None) -> str:
    """Der Hintergrund der Buchreihe über alle Jahrgänge und Fächer (oder nur
    ihres Leih- bzw. Kaufbuchs, ``leihbar``), nach allem, was offen oder
    genehmigt geplant ist. Wie weit IServ ist, zählt nicht.

    Gab es sie im Vorjahr noch nicht, ist er blau (``einfuehrung``) ab ihrer
    ersten Einführung, auch wenn sie später wieder geht. Gab es sie, zählt der
    Endstand nach dem letzten Ereignis: ist sie dann weg, ist er rot
    (``ausmusterung``) nach der letzten Ausmusterung, sonst leer.
    :data:`SPAETER`, wenn das erst nach dem Schuljahr ``jetzt`` wirkt;
    ``grau``, wenn es sie nur wegen abgelehnter Einführungen gäbe."""
    alle = [e for e in planung if leihbar is None or e[2] == leihbar]
    if jetzt is None or not alle:
        return ""
    # Was schon vor dem Vorjahr endete, zählt nicht mehr.
    laufzeiten = [z for z in _vereinigt(z for e in alle for z in zeilen[e].zaehlend)
                  if z.ende is None or z.ende >= jetzt - 1]
    if not laufzeiten:
        return GRAU
    beginn, ende = laufzeiten[0].beginn, laufzeiten[-1].ende
    if beginn is not None and beginn >= jetzt:
        return EINFUEHRUNG + (SPAETER if beginn > jetzt else "")
    if ende is None:
        return ""
    # Ausgemustert „nach dem Vorjahr“ wirkt jetzt, „nach“ diesem Schuljahr später.
    return AUSMUSTERUNG + (SPAETER if ende >= jetzt else "")


@dataclass(frozen=True)
class _Vergleichsstand:
    """Was je Buch aus Planung und IServ folgt, bevor eine Ansicht es auf ihre
    Zeilen verteilt (:func:`markierung`, :func:`jahrgangszeile`).

    ``zeilen`` und ``planung`` je Eintrag (Fach, Jahrgang, leihbar); ``soll``
    die Einträge, die der entschiedene Stand dieses Schuljahr führt, ``fehlt``
    die davon, die IServ nicht führt, ``nur_iserv`` umgekehrt; ``ist`` die
    (Jahrgang, leihbar), die IServ führt; ``buchreihe`` die Jahrgänge, die der
    Buchreihe in IServ fehlen. Ohne Vergleich sind die vier leer."""

    jetzt: int | None
    zeilen: dict[Eintrag, _Zeilen]
    planung: dict[Eintrag, _Plan]
    soll: frozenset[Eintrag] = frozenset()
    fehlt: frozenset[Eintrag] = frozenset()
    nur_iserv: frozenset[Eintrag] = frozenset()
    ist: frozenset[tuple[int, bool]] = frozenset()
    fehlt_schrift: frozenset[Eintrag] = frozenset()
    buchreihe: frozenset[int] = frozenset()


def _vergleichsstand(stand: Buchplanung, buch: Buch, abweichung: Abweichung | None,
                     original: Buchplanung | None) -> _Vergleichsstand:
    jetzt = _jahr(stand.schuljahr)
    original = original or stand
    zeilen = _zeilen_je_eintrag(stand, original, buch) if jetzt is not None else {}
    soll: frozenset[Eintrag] = frozenset()
    fehlt: frozenset[Eintrag] = frozenset()
    nur_iserv: frozenset[Eintrag] = frozenset()
    ist: frozenset[tuple[int, bool]] = frozenset()
    fehlt_schrift: frozenset[Eintrag] = frozenset()
    if abweichung is not None:
        # Markiert wird, was der entschiedene Stand anders sagt als IServ
        # (Entscheidung 2026-11-05), je Jahrgang - IServ kennt kein Fach je
        # Jahrgang (Entscheidung 2026-11-06, ``vergleich``). Die Schrift
        # rechnet mit dem wirksamen Stand gegen das, was IServ führt (``ist``).
        soll = aktive_eintraege(entschiedener_stand(stand), buch)
        fehlt = soll & set(abweichung.eintraege_fehlen)
        nur_iserv = frozenset(abweichung.eintraege_nur_iserv) - soll
        ist = abweichung.iserv_jahrgaenge
        fehlt_schrift = frozenset(e for e, z in zeilen.items()
                                  if z.wirkt(stand.schuljahr) and (e[1], e[2]) not in ist)
    buchreihe = frozenset(abweichung.buchreihe_fehlt) if abweichung else frozenset()
    planung: dict[Eintrag, _Plan] = {}
    if jetzt is not None:
        for eintrag, z in zeilen.items():
            plan = _plan_des_eintrags(
                stand, jetzt, z,
                offen=eintrag in fehlt_schrift or eintrag[1] in buchreihe,
                in_iserv=(eintrag[1], eintrag[2]) in ist)
            if plan is not None:
                planung[eintrag] = plan
    return _Vergleichsstand(jetzt=jetzt, zeilen=zeilen, planung=planung, soll=soll,
                            fehlt=fehlt, nur_iserv=nur_iserv, ist=ist,
                            fehlt_schrift=fehlt_schrift, buchreihe=buchreihe)


def markierung(stand: Buchplanung, buch: Buch, abweichung: Abweichung | None = None, *,
               im: Callable[[Eintrag], bool], nach: str = JAHRGANG,
               original: Buchplanung | None = None) -> Markierung:
    """Die Farben eines Buchs in einer Zeile (Regeln: Modulkopf).

    ``im`` wählt die Einträge der Zeile (Fach-Ansicht: die des Fachs), ``nach``
    die Wertspalte: ``jahrgang`` oder ``fach``. ``abweichung`` ist der
    Vergleich mit IServ; ohne ihn bleibt jede Markierung weg.

    ``stand`` ist der wirksame Stand (eine abgelehnte Ausmusterung ist darin
    weg, ``ohne_abgelehnte_ausmusterungen``) - aus ihm kommt die Schrift.
    ``abweichung`` ist gegen den entschiedenen Stand gerechnet
    (:func:`entschiedener_stand`), und so wird markiert: eine nicht genehmigte
    Ausmusterung läuft noch, eine nicht genehmigte Einführung ist noch nicht
    eingeführt. ``original`` ist der Stand der Datei, aus dem Zusatz, Anträge
    und abgelehnte Einführungen kommen. Ohne ihn ist es derselbe.
    """
    vs = _vergleichsstand(stand, buch, abweichung, original)
    jetzt, zeilen, planung = vs.jetzt, vs.zeilen, vs.planung
    soll, fehlt, nur_iserv, buchreihe = vs.soll, vs.fehlt, vs.nur_iserv, vs.buchreihe
    eintraege = sorted((e for e in set(planung) | nur_iserv if im(e)),
                       key=lambda e: (e[0].casefold(), e[1], not e[2]))

    # Der Hintergrund schaut auf die ganze Buchreihe, nicht nur auf ``im``.
    ganz = _ganz(planung, zeilen, jetzt)
    # Die Buchreihe geht ganz (Entscheidung 2026-11-05): dieses Schuljahr führt
    # sie kein Fach, und keine genehmigte Einführung kommt (Entscheidung
    # 2026-11-06; bis dahin hielt auch eine offene sie). Dann hat jedes rot
    # markierte Feld auch den Strich oben.
    reihe_weg = abweichung is not None and not soll \
        and not any(plan.kommt_genehmigt for plan in planung.values())
    # Die Datei kennt die ISBN nicht („nur in IServ“): rot nur mit Strich oben.
    unbekannt = stand.buch(buch.isbn) is None
    beide = len({leihbar for _, _, leihbar in planung}) > 1
    art = abweichung.art if abweichung else ""
    # Ganz blau markiert ist die Zeile nur, wenn die Buchreihe in IServ erst
    # angelegt werden muss (Entscheidung 2026-11-04); gibt es sie im Inventar
    # schon, zeigen die Jahrgänge, was fehlt. Ist das Inventar unbekannt, gilt
    # die Zeile als neu.
    anlegen = art == NUR_EXCEL and abweichung is not None \
        and abweichung.buchreihe_angelegt is not True
    nur_dort = art == NUR_ISERV
    # Ganz rot, weil die Einführung noch nicht genehmigt ist, IServ die
    # Buchreihe aber schon führt - das sagt dann der Tooltip.
    einfuehrung_offen = nur_dort and jetzt is not None and any(
        _einfuehrung_offen(zeile, jetzt) for z in zeilen.values() for zeile in z.urspruenglich)

    teilzeilen = []
    for leihbar in (True, False):
        eigene = [e for e in eintraege if e[2] == leihbar]
        if not eigene:
            continue
        je_schluessel: dict[tuple[str, int], list[Wert]] = {}
        for eintrag in eigene:
            fach, jahrgang, _ = eintrag
            plan = planung.get(eintrag)
            liste = FEHLT if eintrag in fehlt else STEHT_NOCH if eintrag in nur_iserv else ""
            # Fehlt der Jahrgang auch an der Buchreihe: Strich oben - nur
            # zusammen mit dem unten (Entscheidung 2026-11-06).
            reihe = liste == FEHLT and jahrgang in buchreihe
            # Steht der Jahrgang in der anderen Teilzeile andersherum markiert,
            # ist in IServ nur „leihbar“ umzustellen - auf den Wert der blauen.
            gegenueber = (fach, jahrgang, not leihbar)
            wechsel_auf = (leihbar if liste == FEHLT else not leihbar) if (
                (liste == FEHLT and gegenueber in nur_iserv)
                or (liste == STEHT_NOCH and gegenueber in fehlt)) else None
            schluessel = (fach.casefold(), 0) if nach == FACH else ("", jahrgang)
            vorlage = _schrift_vorlage(plan, jetzt or 0)
            hinweise = [vorlage.replace(ORT, jahrgaenge_text([jahrgang]))] + _iserv_hinweise(
                jahrgang, anlegen=anlegen and eintrag in fehlt, steht_noch=liste == STEHT_NOCH,
                reihe=reihe, liste=liste == FEHLT, wechsel_auf=wechsel_auf)
            je_schluessel.setdefault(schluessel, []).append(Wert(
                text=fach if nach == FACH else str(jahrgang),
                zusaetze=plan.zusaetze if plan else (),
                plan=plan.farbe if plan else "",
                weg=plan.weg if plan else False,
                iserv=liste,
                hinweis="\n".join(hinweis for hinweis in hinweise if hinweis),
                jahrgang=jahrgang,
                jahr=plan.jahr if plan else 0,
                spaeter=plan is not None and _spaeter(plan.farbe, plan.jahr, jetzt),
                grau=plan.grau if plan else False,
                reihe_fehlt=reihe,
                liste_fehlt=liste == FEHLT,
                reihe_weg=reihe_weg and liste == STEHT_NOCH,
                unbekannt=unbekannt,
                schrift=vorlage,
            ))
        werte = tuple(_zusammen(je_schluessel[k]) for k in sorted(je_schluessel))
        teil_ganz = ""
        if beide and not ganz:
            teil_ganz = _ganz(planung, zeilen, jetzt, leihbar)
        teilzeilen.append(Teilzeile(leihbar=leihbar, werte=werte, ganz=teil_ganz))

    if nach == JAHRGANG:
        # Wie die Fach-Ansicht beim Laden sortiert ist (Jahrgang aufsteigend,
        # static/sortieren.js): die Teilzeile mit den kleineren Jahrgängen
        # zuerst - Jahrgang für Jahrgang, die kürzere Liste vor der längeren,
        # bei Gleichstand leihbar vor Kaufbuch.
        teilzeilen.sort(key=lambda teil: (teil.jahrgaenge, not teil.leihbar))
    return Markierung(
        teilzeilen=tuple(teilzeilen), ganz=ganz,
        iserv=FEHLT if anlegen else STEHT_NOCH if nur_dort else "",
        felder_anders=bool(abweichung and any(f != "leihbar" for f, _ in abweichung.felder)),
        eintraege=tuple(eintraege),
        einfuehrung_offen=einfuehrung_offen,
        reihe_weg=reihe_weg,
        unbekannt=unbekannt,
        schrift=_fachfarbe((p for e, p in planung.items() if im(e)), jetzt),
    )


# ── Die Bücherliste eines Jahrgangs ─────────────────────────────────────────


@dataclass(frozen=True)
class Jahreszahlen:
    """Das Ergebnis einer Planungszeile (:mod:`~buecherlisten.planung.zusatz`)
    in der Jahrgangs-Ansicht. ``gilt``: die Zeile wirkt im ausgewählten
    Schuljahr - sonst steht sie zur Übersicht grau da."""

    zeile: Zusatzzeile
    gilt: bool

    @property
    def schluessel(self) -> tuple[object, ...]:
        """Was man sieht: Text, Kästen und ob es grau ist - nicht die Tooltips."""
        return (self.gilt, tuple((teil.text, teil.art, teil.antrag) for teil in self.zeile.teile))


@dataclass(frozen=True)
class Zusatzgruppe:
    """Die Jahreszahlen an einer Stelle der Zeile: ``fach`` ist leer, wenn alle
    Fächer dort dieselben haben, sonst steht je Fach eine Gruppe mit seinem
    Namen davor."""

    fach: str
    zeilen: tuple[Jahreszahlen, ...]

    @property
    def hat_antrag(self) -> bool:
        return any(teil.antrag for zahlen in self.zeilen for teil in zahlen.zeile.teile)


@dataclass(frozen=True)
class Leihbarteil:
    """Das Häkchen der Jahrgangs-Ansicht, je „leihbar“ eins.

    Pro Schuljahr ist eine Buchreihe in einem Jahrgang entweder leihbar oder
    nicht; zwei Teile gibt es nur, wenn es über die Jahre wechselt. ``gilt``:
    der Teil gilt im ausgewählten Schuljahr (sonst grau), ``abgelehnt``: er
    hängt nur an abgelehnten Einführungen (grau und durchgestrichen).
    ``zusaetze`` stehen hinter dem Häkchen, wenn es zwei Teile gibt. ``ganz``
    hinterlegt den Teil wie eine Teilzeile der Fach-Ansicht, wenn die Zeile
    selbst es nicht ist. ``gelb``: an diesem Häkchen ist „leihbar“ in IServ
    umzustellen.
    """

    leihbar: bool
    gilt: bool = True
    abgelehnt: bool = False
    zusaetze: tuple[Zusatzgruppe, ...] = ()
    ganz: str = ""
    gelb: bool = False

    @property
    def hat_antrag(self) -> bool:
        return any(gruppe.hat_antrag for gruppe in self.zusaetze)


@dataclass(frozen=True)
class Jahrgangszeile(Markierung):
    """Wie eine Buchreihe in der Bücherliste eines Jahrgangs aussieht (Regeln:
    README des Pakets, „Die Tabelle der Jahrgangs-Ansicht“).

    Eine Zeile je Buchreihe; Teilzeilen hat nur „leihbar“ (``leihbarteile``).
    Schrift und Markierung sind die des Jahrgangs in der Fach-Ansicht, nur an
    der ganzen Zeile; der Hintergrund (``ganz``) gilt wie überall der ganzen
    Buchreihe. ``liste`` ist der Jahrgang als Wert über alle Fächer: seine
    Schrift sagt, ob das Buch in diese Bücherliste kommt oder sie verlässt.
    ``faecher`` sind alle Fächer der Buchreihe, die nur in anderen Jahrgängen
    (``anderswo``) grau.
    ``aufgabe`` ist, was an der Bücherliste in IServ im ausgewählten Schuljahr
    zu tun ist: ``einfuehrung`` hinzufügen, ``ausmusterung`` entfernen.
    ``markiert`` ist die Farbe, in der jedes Feld der Zeile markiert ist,
    ``markiert_striche`` seine Striche (wie :attr:`Wert.striche`: oben die
    Buchreihe, unten diese Bücherliste), ``markiert_hinweis`` der Tooltip.
    ``leihbar_auf``: nur „leihbar“ ist umzustellen, auf diesen Wert der Datei
    - dann ist das Häkchen gelb markiert (``leihbar_hinweis``). ``zusaetze``
    sind die Jahreszahlen hinter dem Titel; bei zwei Leihbar-Teilen stehen sie
    dort. ``stelle``: das Buch steht in der Liste, gehört nach den Wahlregeln
    aber (auch) hierher (``einfuehrung``) oder nicht hierher
    (``ausmusterung``) - jedes Feld gelb, der Strich unten blau oder rot
    (``stelle_hinweis``, gesetzt von ``app/wahlbereiche.py``).
    """

    aufgabe: str = ""
    markiert: str = ""
    markiert_striche: str = ""
    markiert_hinweis: str = ""
    jahrgang: int = 0
    liste: Wert = Wert(text="")
    faecher: tuple[Wert, ...] = ()
    anderswo: frozenset[str] = frozenset()
    leihbarteile: tuple[Leihbarteil, ...] = ()
    zusaetze: tuple[Zusatzgruppe, ...] = ()
    leihbar_auf: bool | None = None
    leihbar_hinweis: str = ""
    stelle: str = ""
    stelle_hinweis: str = ""

    @property
    def faecher_hier(self) -> tuple[Wert, ...]:
        """Die Fächer, die die Buchreihe in diesem Jahrgang führen."""
        return tuple(wert for wert in self.faecher if wert.text not in self.anderswo)

    @property
    def zeilenschrift(self) -> tuple[str, ...]:
        """Die Schrift der ganzen Zeile (ohne die Fach-Zelle): die des
        Jahrgangs in dieser Bücherliste, über alle Fächer."""
        return self.liste.schrift_klassen

    @property
    def hat_antrag(self) -> bool:
        """Hängt hinter dem Titel ein Antragskasten?"""
        return any(gruppe.hat_antrag for gruppe in self.zusaetze)

    @property
    def strich_planung(self) -> tuple[str, ...]:
        """Der Strich vorn: die Schriftfarben der Zeile und der Fächer dieses
        Jahrgangs, dann Grau für einen abgelehnten Antrag in den Jahreszahlen."""
        farben = [farbe for wert in (self.liste, *self.faecher_hier) for farbe in wert.lesefarben]
        gruppen = self.zusaetze + tuple(g for teil in self.leihbarteile for g in teil.zusaetze)
        if any(teil.abgelehnt for teil in self.leihbarteile) or any(
                teil.farbe == GRAU and teil.art == ART_EINFUEHRUNG
                for gruppe in gruppen for zahlen in gruppe.zeilen for teil in zahlen.zeile.teile):
            farben.append(GRAU)
        return tuple(dict.fromkeys(farben))

    @property
    def entfernen(self) -> str:
        return entfernen_hinweis([self.jahrgang]) if self.aufgabe == AUSMUSTERUNG else ""

    @property
    def strich_klassen(self) -> tuple[str, ...]:
        """Wie :attr:`Markierung.strich_klassen`; gelb ist auch ein Häkchen,
        das in IServ umzustellen ist, und ein Buch an falscher Stelle."""
        gelb = self.felder_anders or self.leihbar_auf is not None or bool(self.stelle)
        return (("strich",) if self.strich_planung else ()) + (("strich-gelb",) if gelb else ())

    @property
    def leihbar_sortwert(self) -> int:
        """Sortiert wird nach dem Häkchen, das dieses Schuljahr gilt: leihbar 0, Kaufbuch 1."""
        teile = self.leihbarteile
        teil = next((t for t in teile if t.gilt), teile[0] if teile else None)
        return 0 if teil is not None and teil.leihbar else 1


def _verkettet(zeilen: Iterable[Planungszeile]) -> tuple[Planungszeile, ...]:
    """Die Zeilen eines Paars, wobei zwei, zwischen denen nur „leihbar“
    wechselt (die neue beginnt im Jahr nach dem Ende der alten), eine werden:
    für die Schrift des Fachs ist das weder Einführung noch Ausmusterung."""
    folge: list[Planungszeile] = []
    for zeile in sorted(zeilen, key=zeitfolge):
        vorige = folge[-1] if folge else None
        if (vorige is not None and vorige.ende is not None and zeile.beginn == vorige.ende + 1
                and vorige.leihbar != zeile.leihbar):
            folge[-1] = replace(vorige, ausgemustert_nach=zeile.ausgemustert_nach,
                                antrag_ausmusterung=zeile.antrag_ausmusterung)
        else:
            folge.append(zeile)
    return tuple(folge)


def _plan_des_fachs(stand: Buchplanung, vs: _Vergleichsstand, fach: str,
                    jahrgang: int) -> _Plan | None:
    """Die Planung eines Fachs in einem Jahrgang, gleich ob leihbar oder nicht:
    die Zeilen beider Einträge zusammen, ein Wechsel von „leihbar“ verkettet."""
    lbs = [lb for lb in (True, False) if (fach, jahrgang, lb) in vs.zeilen]
    if vs.jetzt is None or not lbs:
        return None
    teile = [vs.zeilen[(fach, jahrgang, lb)] for lb in lbs]
    zeilen = teile[0] if len(teile) == 1 else _Zeilen(
        zaehlend=_verkettet(z for teil in teile for z in teil.zaehlend),
        urspruenglich=tuple(sorted((z for teil in teile for z in teil.urspruenglich),
                                   key=zeitfolge)),
        einfuehrung_abgelehnt=any(teil.einfuehrung_abgelehnt for teil in teile),
        nur_ausmusterung=tuple(z for teil in teile for z in teil.nur_ausmusterung))
    return _plan_des_eintrags(
        stand, vs.jetzt, zeilen,
        offen=any((fach, jahrgang, lb) in vs.fehlt_schrift for lb in lbs)
        or jahrgang in vs.buchreihe,
        in_iserv=any((jahrgang, lb) in vs.ist for lb in lbs))


def _vereinigt(zeilen: Iterable[Planungszeile]) -> tuple[Planungszeile, ...]:
    """Die Zeiträume, in denen mindestens eine Zeile gilt: überlappende und
    lückenlos anschließende werden eine."""
    folge: list[Planungszeile] = []
    for zeile in sorted(zeilen, key=zeitfolge):
        vorige = folge[-1] if folge else None
        if vorige is None or (vorige.ende is not None and zeile.beginn is not None
                              and zeile.beginn > vorige.ende + 1):
            folge.append(zeile)
        elif vorige.ende is not None and (zeile.ende is None or zeile.ende > vorige.ende):
            folge[-1] = replace(vorige, ausgemustert_nach=zeile.ausgemustert_nach,
                                antrag_ausmusterung=zeile.antrag_ausmusterung)
    return tuple(folge)


def _wert_der_liste(stand: Buchplanung, vs: _Vergleichsstand, jahrgang: int) -> Wert:
    """Die Planung des Buchs in der Bücherliste eines Jahrgangs, über alle
    Fächer und beide „leihbar“: rot nur, wenn es die Liste verlässt (kein Fach
    behält es), blau nur, wenn es neu hineinkommt."""
    eintraege = [e for e in vs.zeilen if e[1] == jahrgang]
    wert = Wert(text=str(jahrgang), jahrgang=jahrgang)
    if vs.jetzt is None or not eintraege:
        return wert
    teile = [vs.zeilen[e] for e in eintraege]
    zaehlend = tuple(z for teil in teile for z in teil.zaehlend)
    zeilen = _Zeilen(
        zaehlend=_vereinigt(zaehlend),
        urspruenglich=tuple(sorted((z for teil in teile for z in teil.urspruenglich),
                                   key=zeitfolge)),
        einfuehrung_abgelehnt=any(teil.einfuehrung_abgelehnt for teil in teile),
        # Läuft das Buch in einem Fach, verlässt es die Liste nicht wegen eines anderen.
        nur_ausmusterung=() if zaehlend else tuple(
            z for teil in teile for z in teil.nur_ausmusterung))
    plan = _plan_des_eintrags(
        stand, vs.jetzt, zeilen,
        offen=any(e in vs.fehlt_schrift for e in eintraege) or jahrgang in vs.buchreihe,
        in_iserv=any((jahrgang, lb) in vs.ist for lb in (True, False)))
    if plan is None:
        return wert
    return replace(wert, plan=plan.farbe, weg=plan.weg, grau=plan.grau,
                   spaeter=_spaeter(plan.farbe, plan.jahr, vs.jetzt))


def _fach_im_vergleich(abweichung: Abweichung | None,
                       soll: Iterable[Eintrag]) -> Callable[[str], str]:
    """Die Markierung eines Fachs: was IServ der Buchreihe an Fächern nennt
    gegen das, was die Datei nach dem entschiedenen Stand (``soll``) dieses
    Schuljahr führt - ``fehlt``, ``steht_noch`` oder leer. Aus der Buchreihe zu
    entfernen ist ein Fach nur, solange sie noch in einem anderen läuft."""
    gefuehrt = {_fach_name(fach) for fach, _, _ in soll}
    ist = {_fach_name(fach) for fach in abweichung.iserv_faecher
           if fach != OHNE_FACH} if abweichung else set()

    def vergleich(fach: str) -> str:
        if abweichung is None or fach == OHNE_FACH:
            return ""
        name = _fach_name(fach)
        if name in gefuehrt and name not in ist:
            return FEHLT
        return STEHT_NOCH if gefuehrt and name in ist and name not in gefuehrt else ""
    return vergleich


def _fach_hinweis(fach: str, iserv: str, *, anlegen: bool) -> str:
    """Was die Markierung eines Fachs in IServ zu tun sagt."""
    if iserv == FEHLT:
        return BUCHREIHE_ANLEGEN if anlegen else f"Fach {fach} ist der Buchreihe hinzuzufügen"
    if iserv == STEHT_NOCH:
        return f"Fach {fach} ist aus der Buchreihe zu entfernen"
    return ""


def _aufgabe_der_liste(vs: _Vergleichsstand, abweichung: Abweichung | None,
                       jahrgang: int) -> tuple[str, bool | None]:
    """Was an der Bücherliste des Jahrgangs in IServ im ausgewählten Schuljahr
    zu tun ist: ``einfuehrung`` (hinzufügen), ``ausmusterung`` (entfernen) oder
    nur „leihbar“ umstellen - dann der Wert der Datei als zweites. Verglichen
    wird je Jahrgang mit dem entschiedenen Stand, wie überall."""
    if abweichung is None:
        return "", None
    soll = {lb for _, jg, lb in vs.soll if jg == jahrgang}
    ist = {lb for jg, lb in vs.ist if jg == jahrgang}
    if soll and not ist:
        return EINFUEHRUNG, None
    if ist and not soll:
        return AUSMUSTERUNG, None
    if soll != ist:
        return "", True in soll
    return "", None


def _jahreszahlen(zeilen: _Zeilen, schuljahr: str) -> tuple[Jahreszahlen, ...]:
    """Die Jahreszahlen eines Eintrags je Planungszeile, mit ob sie dieses
    Schuljahr gilt. Eine abgelehnte Ausmusterung gilt nicht (die Zeile läuft
    weiter), eine abgelehnte Einführung auch nicht (die Zeile gilt nie)."""
    ergebnis = []
    for zeile in zeilen.urspruenglich:
        zusatz = zusatz_der_zeile(zeile, schuljahr)
        if zusatz is None:
            continue
        wirksam = replace(zeile, ausgemustert_nach="") if (
            zeile.ausgemustert_nach and zeile.antrag_ausmusterung.status == ANTRAG_ABGELEHNT
        ) else zeile
        ergebnis.append(Jahreszahlen(zeile=zusatz, gilt=not _einfuehrung_abgelehnt(zeile)
                                     and wirkt_im_schuljahr(wirksam, schuljahr)))
    return tuple(ergebnis)


def _zusatzgruppen(je_fach: dict[str, tuple[Jahreszahlen, ...]]) -> tuple[Zusatzgruppe, ...]:
    """Die Jahreszahlen der Fächer an einer Stelle: einmal, wenn alle Fächer
    dieselben haben, sonst je Fach mit Namen (nur die, die welche haben)."""
    gefuellt = {fach: zahlen for fach, zahlen in je_fach.items() if zahlen}
    if not gefuellt:
        return ()
    if len({tuple(z.schluessel for z in zahlen) for zahlen in je_fach.values()}) == 1:
        return (Zusatzgruppe(fach="", zeilen=next(iter(gefuellt.values()))),)
    return tuple(Zusatzgruppe(fach=fach, zeilen=gefuellt[fach])
                 for fach in sorted(gefuellt, key=str.casefold))


def _leihbarteile(stand: Buchplanung, vs: _Vergleichsstand,
                  jahrgang: int) -> tuple[Leihbarteil, ...]:
    """Die Häkchen der Zeile: je „leihbar“, das die Datei in diesem Jahrgang
    zeigt, eins, in der Zeitfolge; kennt die Datei den Jahrgang nicht, das
    aus IServ."""
    datei = [e for e in vs.planung if e[1] == jahrgang]
    if not datei:
        arten = sorted({lb for _, jg, lb in vs.nur_iserv if jg == jahrgang}, key=lambda lb: not lb)
        return tuple(Leihbarteil(leihbar=lb) for lb in arten)
    teile = []
    for leihbar in {lb for _, _, lb in datei}:
        eigene = [e for e in datei if e[2] == leihbar]
        beginn = min(zeitfolge(z) for e in eigene for z in vs.zeilen[e].urspruenglich)
        teile.append(((beginn, not leihbar), Leihbarteil(
            leihbar=leihbar,
            gilt=any(vs.zeilen[e].wirkt(stand.schuljahr) for e in eigene),
            abgelehnt=all(vs.planung[e].grau for e in eigene),
            zusaetze=_zusatzgruppen({e[0]: _jahreszahlen(vs.zeilen[e], stand.schuljahr)
                                     for e in eigene}),
        )))
    return tuple(teil for _, teil in sorted(teile, key=lambda paar: paar[0]))


@dataclass(frozen=True)
class _Zeilenmarkierung:
    """Wie jedes Feld einer Zeile der Jahrgangs-Ansicht markiert ist: ``farbe``
    (``einfuehrung``, ``ausmusterung`` oder leer), ``striche`` wie
    :attr:`Wert.striche` und ``hinweise``, eine Zeile je Aussage."""

    farbe: str = ""
    striche: str = ""
    hinweise: tuple[str, ...] = ()


# Die Farbe einer Markierung und was IServ dazu sagt.
_ISERV_JE_FARBE = {farbe: iserv for iserv, farbe in MARKIERUNG.items()}


def _striche(*, oben: bool, unten: bool) -> str:
    return "oben-unten" if oben and unten else "oben" if oben else ""


def _zeilenmarkierung(basis: Markierung, aufgabe: str, *, jahrgang: int,
                      reihe: bool, kommt_wieder: bool) -> _Zeilenmarkierung:
    """Die Markierung jedes Felds einer Zeile der Jahrgangs-Ansicht. Blau:
    unten in diese Bücherliste einzutragen (``aufgabe``), oben an der
    Buchreihe zu tun - sie ist anzulegen oder ihr fehlt der Jahrgang
    (``reihe``, nur zusammen mit unten). Rot: aus der Liste zu entfernen, oben
    und unten, wenn die Buchreihe nicht in diese Liste zurückkommt, nur unten,
    wenn eine genehmigte Einführung dafür geplant ist (``kommt_wieder``,
    vorübergehend). „Nur in IServ“ hat nur den oben, wie in der
    Fach-Ansicht."""
    anlegen = basis.iserv == FEHLT
    if anlegen or aufgabe == EINFUEHRUNG:
        farbe = EINFUEHRUNG
        striche = _striche(oben=anlegen or reihe, unten=aufgabe == EINFUEHRUNG)
    elif aufgabe == AUSMUSTERUNG:
        farbe = AUSMUSTERUNG
        striche = "oben" if basis.unbekannt else _striche(oben=not kommt_wieder, unten=True)
    else:
        return _Zeilenmarkierung()
    hinweise = [BUCHREIHE_ANLEGEN] if anlegen else []
    if farbe == AUSMUSTERUNG and basis.iserv == STEHT_NOCH:
        hinweise.append(
            "IServ führt Buchreihe bereits, obwohl die Einführung noch nicht genehmigt ist."
            if basis.einfuehrung_offen
            else "Buchreihe existiert nur in IServ" if basis.unbekannt
            else "Buchreihe wird ausgemustert" if basis.reihe_weg
            else "")
    aufgaben = _iserv_hinweise(jahrgang, anlegen=False, steht_noch=aufgabe == AUSMUSTERUNG,
                               reihe=reihe, liste=aufgabe == EINFUEHRUNG, wechsel_auf=None)
    if aufgabe == AUSMUSTERUNG and kommt_wieder and not basis.unbekannt:
        aufgaben = [f"{text} (vorübergehend)" for text in aufgaben]
    hinweise = [text for text in (*hinweise, *aufgaben) if text]
    return _Zeilenmarkierung(farbe=farbe, striche=striche, hinweise=tuple(hinweise))


def _fachwerte(stand: Buchplanung, vs: _Vergleichsstand, abweichung: Abweichung | None,
               jahrgang: int, *, anlegen: bool, unbekannt: bool,
               ) -> tuple[tuple[Wert, ...], frozenset[str]]:
    """Alle Fächer der Buchreihe als Werte, alphabetisch, und die, die sie nur
    in anderen Jahrgängen führen (grau). Markiert ist ein Fach wie in der
    Verlags-Ansicht, nur mit dem, was an ihm selbst zu tun ist."""
    hier = {f for f, jg, _ in set(vs.planung) | vs.nur_iserv if jg == jahrgang}
    alle = hier | {f for f, _, _ in set(vs.planung) | vs.nur_iserv}
    if abweichung is not None:
        alle |= {f for f, _, _ in abweichung.iserv_eintraege if f != OHNE_FACH}
    im_vergleich = _fach_im_vergleich(abweichung, vs.soll)
    werte = []
    for fach in sorted(alle, key=str.casefold):
        iserv = im_vergleich(fach)
        plan = _plan_des_fachs(stand, vs, fach, jahrgang) if fach in hier else None
        vorlage = _schrift_vorlage(plan, vs.jetzt or 0)
        if fach in hier:
            ort = vorlage.replace(ORT, jahrgaenge_text([jahrgang]))
        else:
            jahrgaenge = sorted({jg for f, jg, _ in vs.planung if f == fach})
            ort = f"Fach {fach} führt die Buchreihe in {jahrgaenge_text(jahrgaenge)}" \
                if jahrgaenge else ""
        zeilen = (ort, _fach_hinweis(fach, iserv, anlegen=anlegen))
        werte.append(Wert(
            text=fach, plan=plan.farbe if plan else "",
            weg=bool(plan and plan.weg), grau=bool(plan and plan.grau),
            hinweis="\n".join(z for z in zeilen if z),
            jahrgang=jahrgang, jahr=plan.jahr if plan else 0,
            spaeter=plan is not None and _spaeter(plan.farbe, plan.jahr, vs.jetzt),
            anderswo=fach not in hier, unbekannt=unbekannt, fach=True, schrift=vorlage,
            iserv=iserv,
        ))
    return tuple(werte), frozenset(alle - hier)


def jahrgangszeile(stand: Buchplanung, buch: Buch, abweichung: Abweichung | None = None, *,
                   jahrgang: int, original: Buchplanung | None = None) -> Jahrgangszeile:
    """Die Farben eines Buchs in der Bücherliste eines Jahrgangs (Regeln:
    README des Pakets, „Die Tabelle der Jahrgangs-Ansicht“).

    Was der ganzen Buchreihe gilt (Hintergrund, ganz anzulegen, gelbe Felder,
    „nur in IServ“), rechnet :func:`markierung`; die Schrift der Zeile, die
    Fächer, die Häkchen, die Jahreszahlen und die Markierung der Zeile kommen
    von hier. ``stand`` ist der wirksame
    Stand (ohne abgelehnte Ausmusterungen).
    """
    basis = markierung(stand, buch, abweichung, im=lambda eintrag: eintrag[1] == jahrgang,
                       nach=FACH, original=original)
    vs = _vergleichsstand(stand, buch, abweichung, original)
    aufgabe, leihbar_auf = _aufgabe_der_liste(vs, abweichung, jahrgang)
    zeile = _zeilenmarkierung(
        basis, aufgabe, jahrgang=jahrgang,
        reihe=aufgabe == EINFUEHRUNG and jahrgang in vs.buchreihe,
        kommt_wieder=any(plan.kommt_genehmigt for (_, jg, _), plan in vs.planung.items()
                         if jg == jahrgang))
    faecher, anderswo = _fachwerte(stand, vs, abweichung, jahrgang,
                                   anlegen=basis.iserv == FEHLT, unbekannt=basis.unbekannt)
    ganz = basis.ganz
    teile = _leihbarteile(stand, vs, jahrgang)
    if len(teile) > 1 and not ganz:
        teile = tuple(replace(teil, ganz=_ganz(vs.planung, vs.zeilen, vs.jetzt, teil.leihbar))
            for teil in teile)
    if leihbar_auf is not None:
        gelb = next((t for t in teile if t.leihbar == leihbar_auf and t.gilt), None)
        teile = tuple(replace(t, gelb=True) if t is gelb else t for t in teile)
    zusaetze: tuple[Zusatzgruppe, ...] = ()
    if len(teile) == 1:
        zusaetze, teile = teile[0].zusaetze, (replace(teile[0], zusaetze=()),)
    leihbar_hinweis = ""
    if leihbar_auf is not None:
        leihbar_hinweis = "\n".join(_iserv_hinweise(
            jahrgang, anlegen=False, steht_noch=False, reihe=False, liste=False,
            wechsel_auf=leihbar_auf) + ["In IServ: " + ("nicht leihbar" if leihbar_auf
                                                       else "leihbar")])
    return Jahrgangszeile(
        ganz=ganz, iserv=basis.iserv, felder_anders=basis.felder_anders,
        eintraege=basis.eintraege, einfuehrung_offen=basis.einfuehrung_offen,
        reihe_weg=basis.reihe_weg, unbekannt=basis.unbekannt, aufgabe=aufgabe,
        markiert=zeile.farbe, markiert_striche=zeile.striche,
        markiert_hinweis="\n".join(zeile.hinweise), jahrgang=jahrgang,
        liste=_wert_der_liste(stand, vs, jahrgang), faecher=faecher,
        anderswo=anderswo, leihbarteile=teile, zusaetze=zusaetze, leihbar_auf=leihbar_auf,
        leihbar_hinweis=leihbar_hinweis,
    )


def ohne_abgelehnte_ausmusterungen(stand: Buchplanung) -> Buchplanung:
    """Der Stand der Fach-Ansicht: eine abgelehnte Ausmusterung gilt nicht, das
    Buch bleibt. Gleiche Zeilen in gleicher Reihenfolge, nur ohne deren
    Ausmusterung - so rechnen der Vergleich mit IServ und die Liste damit."""
    zeilen = tuple(
        replace(zeile, ausgemustert_nach="")
        if zeile.ausgemustert_nach and zeile.antrag_ausmusterung.status == ANTRAG_ABGELEHNT
        else zeile
        for zeile in stand.planung)
    return stand if zeilen == stand.planung else replace(stand, planung=zeilen)


def im_fach(fach: str) -> Callable[[Eintrag], bool]:
    """Die Einträge eines Fachs - der Filter der Fach-Ansicht."""
    return lambda eintrag: eintrag[0] == fach


def _fach_name(fach: str) -> str:
    """Wie Datei und IServ ein Fach schreiben, verglichen: ohne Randleerzeichen,
    ohne Beachtung der Groß-/Kleinschreibung."""
    return fach.strip().casefold()


def _fach_wert(fach: str, werte: tuple[Wert, ...], *, farbe: str, iserv: str,
               anlegen: bool, unbekannt: bool) -> Wert:
    """Der Wert der Fach-Zelle einer Teilzeile (Verlags-Ansicht).

    Schrift (``farbe``): die aller Jahrgänge des Fachs zusammen, leihbar oder
    nicht (:func:`_fachfarbe`) - blau ab der ersten Einführung, rot nach der letzten
    Ausmusterung, grau nur, wenn es alle sind; sonst bleibt das Fach neutral
    und die Jahrgänge färben einzeln.

    Markierung (``iserv``, ``fehlt`` oder ``steht_noch``): was IServ der
    Buchreihe an Fächern nennt gegen das, was die Datei dieses Schuljahr führt
    (:func:`verlag_markierung`). Die Fächer gehören der Buchreihe, deshalb hat
    die Markierung nur den Strich oben (:attr:`Wert.striche`).
    """
    grau = farbe == GRAU
    plan = "" if grau else farbe.removesuffix(SPAETER)
    zeilen: list[str] = []
    if farbe:
        je_vorlage: dict[str, list[int]] = {}
        for wert in werte:
            if wert.schrift:
                je_vorlage.setdefault(wert.schrift, []).append(wert.jahrgang)
        zeilen += [vorlage.replace(ORT, f"{fach} ({jahrgaenge_text(jgs)})")
                   for vorlage, jgs in je_vorlage.items()]
    if iserv:
        zeilen.append(_fach_hinweis(fach, iserv, anlegen=anlegen))
    return Wert(
        text=fach, plan=plan,
        weg=bool(plan == AUSMUSTERUNG and all(wert.weg for wert in werte)),
        grau=grau, iserv=iserv, hinweis="\n".join(zeilen),
        jahr=min((wert.jahr for wert in werte if wert.jahr), default=0),
        spaeter=farbe.endswith(SPAETER),
        unbekannt=unbekannt, fach=True,
    )


def verlag_markierung(stand: Buchplanung, buch: Buch, abweichung: Abweichung | None = None, *,
                      original: Buchplanung | None = None) -> Markierung:
    """Die Farben eines Buchs in der Verlags-Ansicht (Regeln: README des Pakets,
    „Die Tabelle der Verlags-Ansicht“).

    Das Fach ist dort, was in der Fach-Ansicht der Jahrgang ist: die Buchreihe
    besteht aus einer **Teilzeile je (Fach, leihbar)** mit den Jahrgängen
    dieses Fachs; die Fach-Zelle steht je Fach einmal da und reicht über seine
    Teilzeilen (``Teilzeile.fach`` ist für beide derselbe Wert). Jede Teilzeile wird wie in der Fach-Ansicht
    gerechnet (:func:`markierung` mit :func:`im_fach`), so bleibt, welcher
    Jahrgang zu welchem Fach gehört und woran ein Antrag hängt. Was der ganzen
    Buchreihe gilt (Hintergrund der Zeile, ganz markierte Zeile, gelbe Felder,
    „nur in IServ“), rechnet ein Durchgang über alle Einträge.

    Die Markierung des Fachs vergleicht die Fächer, die IServ der Buchreihe
    nennt, mit denen, die die Datei nach dem entschiedenen Stand dieses
    Schuljahr führt: blau, wenn IServ ein Fach nicht nennt, rot, wenn es ein
    Fach nennt, das die Datei nicht mehr führt, die Buchreihe aber in einem
    anderen - dann steht es als Teilzeile da, mit den Jahrgängen, die IServ in
    dem Fach führt. Läuft die Buchreihe in keinem Fach mehr, ist kein Fach rot. Ohne
    ``abweichung`` ist nichts markiert; ein Buch ohne Fach in IServ
    (``OHNE_FACH``) nennt keines.
    """
    gesamt = markierung(stand, buch, abweichung, im=lambda eintrag: True,
                        original=original)
    gefuehrt = aktive_eintraege(entschiedener_stand(stand), buch)
    soll = {_fach_name(fach) for fach, _, _ in gefuehrt}
    anlegen = gesamt.iserv == FEHLT
    # Aus der Buchreihe zu entfernen ist ein Fach nur, solange sie dieses
    # Schuljahr noch läuft, in einem anderen Fach; geht sie ganz, bleiben ihre
    # Fächer in IServ, wie sie sind - das sagen dann die Jahrgänge.
    im_vergleich = _fach_im_vergleich(abweichung, gefuehrt)
    faecher = {fach for fach, _, _ in gesamt.eintraege}
    if abweichung is not None:
        faecher |= {fach for fach, _, _ in abweichung.iserv_eintraege
                    if fach != OHNE_FACH and _fach_name(fach) not in soll}
    teilzeilen: list[Teilzeile] = []
    for fach in sorted(faecher, key=str.casefold):
        liste = im_vergleich(fach)
        eigene = markierung(stand, buch, abweichung, im=im_fach(fach), original=original)
        je = eigene.teilzeilen
        if liste == STEHT_NOCH and abweichung is not None:
            je = _mit_iserv_jahrgaengen(je, fach, abweichung)
        # Das Fach steht je Buchreihe einmal da, auch wenn es leihbare und nicht
        # leihbare Jahrgänge hat: sein Wert gilt allen Jahrgängen des Fachs.
        wert = _fach_wert(fach, tuple(w for teil in je for w in teil.werte),
                          farbe=eigene.schrift, iserv=liste, anlegen=anlegen,
                          unbekannt=gesamt.unbekannt)
        teilzeilen += [replace(teil, fach=wert) for teil in je]
    return replace(gesamt, teilzeilen=_verlag_teilzeilen_folge(teilzeilen))


def _verlag_teilzeilen_folge(teilzeilen: list[Teilzeile]) -> tuple[Teilzeile, ...]:
    """Wie static/sortieren.js die Teilzeilen beim Laden ordnet (Ebenen Fach,
    Jahrgang, ISBN; ``sortierTeilzeilenFolge``): jedes Fach ein Block, die
    Blöcke nach dem Fach, dann nach allen ihren Jahrgängen, dann - ohne
    eigene Ebene - nach Leihbar (nur leihbar, beides, nur Kaufbuch); darin
    die Teilzeilen nach Jahrgang, dann leihbar zuerst."""
    bloecke: dict[str, list[Teilzeile]] = {}
    for teil in teilzeilen:
        bloecke.setdefault(teil.fach.text if teil.fach else "", []).append(teil)

    def block_schluessel(eintrag: tuple[str, list[Teilzeile]]) -> tuple[str, tuple[int, ...], float]:
        fach, teile = eintrag
        arten = {teil.leihbar for teil in teile}
        leihbar = 0.5 if len(arten) > 1 else (0 if True in arten else 1)
        return fach.casefold(), tuple(sorted(jg for teil in teile for jg in teil.jahrgaenge)), leihbar

    return tuple(teil for _, teile in sorted(bloecke.items(), key=block_schluessel)
                 for teil in sorted(teile, key=lambda teil: (teil.jahrgaenge, not teil.leihbar)))


def _mit_iserv_jahrgaengen(teilzeilen: tuple[Teilzeile, ...], fach: str,
                           abweichung: Abweichung) -> tuple[Teilzeile, ...]:
    """Ein Fach, das nur IServ der Buchreihe nennt, steht mit allen Jahrgängen
    da, die IServ in dem Fach führt - die nicht markierten ungefärbt dazu, denn
    rot ist das Fach."""
    je_leihbar = {teil.leihbar: teil for teil in teilzeilen}
    for leihbar in (True, False):
        jahrgaenge = {jg for f, jg, lb in abweichung.iserv_eintraege
                      if f == fach and lb == leihbar}
        if not jahrgaenge:
            continue
        teil = je_leihbar.get(leihbar, Teilzeile(leihbar=leihbar, werte=()))
        fehlend = jahrgaenge - {wert.jahrgang for wert in teil.werte}
        werte = sorted(teil.werte + tuple(Wert(text=str(jg), jahrgang=jg) for jg in fehlend),
                       key=lambda wert: wert.jahrgang)
        je_leihbar[leihbar] = replace(teil, werte=tuple(werte))
    return tuple(je_leihbar[leihbar] for leihbar in (True, False) if leihbar in je_leihbar)
