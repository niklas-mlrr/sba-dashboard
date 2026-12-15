"""Die Begriffe der Buchplanung - ohne Netz, ohne Excel, ohne HTTP.

Drei Dinge werden über ein Schuljahr hinweg festgehalten, und jedes hat seinen
eigenen Schlüssel - genau den seines Blatts in der Arbeitsmappe:

* **Bemerkung zum Buch** - ein Freitext je Buch. Schlüssel ist die ISBN; jedes
  Buch hat genau eine Zeile auf dem Blatt ``Buchreihen``. Preise werden hier
  nicht bestätigt: der Preis gilt, wie er in IServ steht.
* **Planung und Bestätigung** - ab bzw. bis wann ein Buch in **einem Fach und
  einem Jahrgang** geführt wird, und wer das bestätigt hat. Schlüssel ist
  (ISBN, Fach, Jahrgang). Eine gestaffelte Einführung eines Mehrjahresbands
  (Jg. 7 ab 2027/28, Jg. 8 ab 2028/29) sind damit zwei Zeilen statt einer
  Bemerkung im Freitext, und die Fachkonferenzleitung bestätigt ihre eigenen
  Zeilen, nicht die eines anderen Fachs. Jede Zeile sagt auch, ob das Buch
  dort **leihbar** ist; wechselt das, hat das Paar zwei Zeilen hintereinander
  (die alte ausgemustert, die neue eingeführt) - unterschieden an der
  Einführung.
* **Anträge** - jede Einführung und Ausmusterung einer Planungszeile wird
  genehmigt oder abgelehnt (:class:`Antragsentscheidung`), jede mit ihrer
  eigenen Begründung (seit 2026-11-06; bis dahin eine gemeinsame je Zeile).
  Die Änderungsliste rechnet
  :mod:`~buecherlisten.planung.aenderungen`.
* **Rücklage** - eine Fachschaft möchte von einem Buch Exemplare behalten,
  statt sie wegzuwerfen. Schlüssel ist (ISBN, Fach): ein Buch kann zu mehreren
  Fächern gehören, und der Wunsch gehört der Fachschaft.

Was hier **nicht** steht, ist ein Feld ``status``. Jeder Status wird aus den
eingetragenen Werten gerechnet (:func:`fach_status`,
:func:`planungs_status`). Ein gespeicherter Status könnte den Werten
widersprechen, aus denen er stammt - und niemand wüsste, welcher der beiden
recht hat.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from .faecher import STANDARD_JAHRGAENGE, Fachangabe, Wahlregel

# ── Status eines Fachs ───────────────────────────────────────────────────────
#
# Eine Fachliste ist ganz oder gar nicht bestätigt (Entscheidung 2026-10-30).
# Gespeichert wird die Bestätigung weiter je Zeile (Buch, Fach, Jahrgang),
# gesetzt und gelöscht aber immer für alle Zeilen des Fachs
# (``halte_bestaetigung`` in abgleich.py). Solange ein Antrag offen ist, der
# die Liste dieses Schuljahrs ändert, lässt sie sich nicht bestätigen - dann
# heißt sie "Antrag ausstehend" (:func:`blockierende_antraege`).

FACH_OFFEN = "offen"
FACH_AUSSTEHEND = "Antrag ausstehend"
FACH_BESTAETIGT = "bestätigt"
# Die Liste ist gedruckt und an die Fachkonferenzleitung gegangen
# (Vorgabe vom 2026-12-02). Gespeichert wie eine Bestätigung - in denselben
# zwei Spalten -, aber erkennbar: ``datum`` ist der Tag des Drucks, ``kuerzel``
# das Abgabedatum (``dd.mm.yyyy``) oder, ohne eines, :data:`WARTEN_TEXT`.
# Ein echtes Kürzel ist nie ein Datum (:func:`ist_wartemarke`), deshalb lässt
# sich das eine nicht mit dem anderen verwechseln.
FACH_WARTEN = "Warten auf Rücklauf"
WARTEN_TEXT = FACH_WARTEN
# Bis 2026-12-05 hieß der Stand „Warten auf Rückmeldung“; in älteren Dateien steht
# dieser Text noch im Kürzel und gilt weiter als Wartemarke.
_WARTEN_TEXT_ALT = "Warten auf Rückmeldung"

# ── Status einer Planungszeile ───────────────────────────────────────────────

PLANUNG_GEPLANT = "geplant"
PLANUNG_IM_EINSATZ = "im Einsatz"
PLANUNG_LAEUFT_AUS = "läuft aus"
PLANUNG_AUSGEMUSTERT = "ausgemustert"

# ── Status eines Rücklage-Wunsches ───────────────────────────────────────────

RUECKLAGE_GEWUENSCHT = "gewünscht"
RUECKLAGE_ZUGESAGT = "zugesagt"
RUECKLAGE_ZURUECKGELEGT = "zurückgelegt"

RUECKLAGE_STATUS: tuple[str, ...] = (
    RUECKLAGE_GEWUENSCHT,
    RUECKLAGE_ZUGESAGT,
    RUECKLAGE_ZURUECKGELEGT,
)

# ── Entscheidung über einen Antrag ───────────────────────────────────────────
#
# Jede Einführung und jede Ausmusterung ist ein Antrag, über den entschieden
# wird - je (Buch, Fach, Jahrgang) und für beide Arten getrennt. "offen" wird
# nie gespeichert: es ist die leere Zelle.

ANTRAG_OFFEN = "offen"
ANTRAG_GENEHMIGT = "genehmigt"
ANTRAG_ABGELEHNT = "abgelehnt"

ANTRAG_ERGEBNISSE: tuple[str, ...] = (ANTRAG_GENEHMIGT, ANTRAG_ABGELEHNT)

ART_EINFUEHRUNG = "einfuehrung"
ART_AUSMUSTERUNG = "ausmusterung"

OHNE_FACH = "(ohne Fach)"
OHNE_VERLAG = "(ohne Verlag)"

# Die Felder einer Buchreihe, die die Datei führt und die sich im Planungsmenü
# ändern lassen - Name hier -> Name in IServ (``series_data``). Die ISBN
# gehört nicht dazu: sie ist der Schlüssel des Buchs und steht im Menü nur zum
# Lesen.
#
# ``leihbar`` gehört nicht dazu: in IServ ist es ein Feld des Eintrags einer
# Bücherliste (``borrowable``), also je Jahrgang, und so steht es auch in der
# Datei - je Planungszeile.
ISERV_FELD: dict[str, str] = {
    "titel": "title", "verlag": "publisher", "neupreis": "price", "leihgebuehr": "fee",
}

# Die Legende, die im Blatt "Info" steht: Status → was er bedeutet. Sie steht
# in der Datei, weil die Datei ohne das Dashboard lesbar sein soll.
LEGENDE: tuple[tuple[str, str], ...] = (
    (FACH_AUSSTEHEND,
     "über eine Einführung zu diesem oder eine Ausmusterung nach dem vorigen Schuljahr "
     "ist noch nicht entschieden - so lange lässt sich die Liste nicht bestätigen"),
    (FACH_BESTAETIGT, "die Fachkonferenzleitung hat die Liste dieses Fachs bestätigt"),
    (FACH_WARTEN,
     "die Liste ist gedruckt und an die Fachkonferenzleitung gegangen; im Kürzel steht das "
     "Abgabedatum (oder der Text), im Datum der Tag des Drucks"),
    (PLANUNG_GEPLANT, "wird hier erst in einem späteren Schuljahr eingeführt"),
    (PLANUNG_IM_EINSATZ, "wird hier geführt"),
    (PLANUNG_LAEUFT_AUS, "wird nach dem angegebenen Schuljahr ausgemustert"),
    (PLANUNG_AUSGEMUSTERT, "ist hier bereits ausgemustert"),
    (ANTRAG_OFFEN, "über den Antrag auf Einführung oder Ausmusterung ist noch nicht entschieden"),
    (ANTRAG_GENEHMIGT, "der Antrag auf Einführung oder Ausmusterung ist genehmigt"),
    (ANTRAG_ABGELEHNT, "der Antrag auf Einführung oder Ausmusterung ist abgelehnt"),
    (RUECKLAGE_GEWUENSCHT, "die Fachschaft hat Exemplare zum Zurücklegen erbeten"),
    (RUECKLAGE_ZUGESAGT, "die Rücklage ist zugesagt, aber noch nicht erfolgt"),
    (RUECKLAGE_ZURUECKGELEGT, "die Exemplare liegen bei der Fachschaft"),
)

# IServ schreibt Schuljahre als "2026/2027". Nur der Jahresanfang wird
# verglichen; das reicht, um "früher als" zu entscheiden.
_JAHRESPAAR = re.compile(r"^\s*(\d{4})\s*/\s*(\d{2,4})\s*$")
# „vor 2022/2023“: eine Einführung, die vor dem ältesten Schuljahr liegt, das
# IServ noch liefert (Vorgabe vom 2026-12-04, ``anlegen.py``). Gerechnet wird
# sie als das Jahr davor - das Buch stand spätestens 2021/2022 auf der Liste.
_VOR_JAHRESPAAR = re.compile(r"^\s*vor\s+(\d{4})\s*/\s*(\d{2,4})\s*$", re.IGNORECASE)

# Wer eine Entscheidung trägt, die beim Anlegen der Datei aus IServ gerechnet
# wurde, statt von einem Menschen getroffen (Vorgabe vom 2026-12-04).
SIGNATUR_SYSTEM = "System"


class UngueltigesSchuljahr(ValueError):
    """Eine Schuljahresangabe hat nicht die Form ``2026/2027``."""


def schuljahr_zahl(kennung: str) -> int:
    """``"2026/2027"`` → ``2026``. Für den Vergleich zweier Schuljahre.

    ``"vor 2022/2023"`` → ``2021``: früher als 2022/2023, wie viel früher,
    weiß niemand mehr (:func:`vor_schuljahr`).

    Wirft :class:`UngueltigesSchuljahr`, statt stillschweigend 0 zu liefern:
    ein Tippfehler in der Spalte "Einführung" darf nicht dazu führen, dass ein
    Buch als längst eingeführt gilt.
    """
    treffer = _JAHRESPAAR.match(kennung or "")
    if treffer is not None:
        return int(treffer.group(1))
    vor = _VOR_JAHRESPAAR.match(kennung or "")
    if vor is not None:
        return int(vor.group(1)) - 1
    raise UngueltigesSchuljahr(
        f"„{kennung}“ ist keine Schuljahresangabe. Erwartet wird die "
        "IServ-Schreibweise „2026/2027“."
    )


def kennung_von(jahr: int) -> str:
    """``2026`` → ``"2026/2027"`` - die IServ-Kennung eines Schuljahrs."""
    return f"{jahr}/{jahr + 1}"


def vor_schuljahr(kennung: str) -> str:
    """``"2022/2023"`` → ``"vor 2022/2023"`` - die Einführung eines Buchs, das
    schon im Schuljahr davor auf der Liste stand, als es weiter zurück nicht
    mehr ging."""
    return f"vor {kennung_von(schuljahr_zahl(kennung))}"


def vom_system_entschieden(zeile: Planungszeile, art: str) -> bool:
    """Hat das Programm diesen Antrag (Einführung oder Ausmusterung) beim
    Anlegen aus IServ genehmigt?

    Über ihn hat niemand entschieden, IServ hatte es schon umgesetzt. In den
    Anmerkungen der PDFs steht dazu deshalb keine Zeile „genehmigt am … durch
    …“; im Buchmenü bleibt sie nur im Bereich der Änderungsliste (Vorgabe vom 2026-12-04).
    """
    antrag = zeile.antrag(art)
    return antrag.status == ANTRAG_GENEHMIGT and antrag.signatur.strip() == SIGNATUR_SYSTEM


def ist_eingefuehrt(zeile: Planungszeile, schuljahr: str) -> bool:
    """Ist die Einführung dieser Zeile vergangen - nichts mehr zu entscheiden?

    Ja ohne Einführung (so kommen die Paare aus einem Abgleich an) und bei
    einer Einführung ins Vorjahr oder früher, auch „vor …“ (Vorgabe vom
    2026-12-04). Das Planungsmenü lässt an einer solchen Zeile nur noch die
    Ausmusterung ändern und sie nicht entfernen. Eine Einführung zu diesem
    Schuljahr bleibt offen, auch wenn sie genehmigt ist.
    """
    if not zeile.eingefuehrt_ab:
        return True
    beginn = zeile.beginn
    jetzt = _jahr_oder_none(schuljahr)
    return beginn is not None and jetzt is not None and beginn < jetzt


def ausmusterung_vergangen(zeile: Planungszeile, schuljahr: str) -> bool:
    """Liegt die Ausmusterung dieser Zeile vor dem Vorjahr - nichts mehr zu entscheiden?

    Auf der Änderungsliste steht eine Ausmusterung nach dem Vorjahr oder
    später; eine frühere ist vollzogen wie eine vergangene Einführung
    (:func:`ist_eingefuehrt`). Das Planungsmenü zeigt sie nur noch zum Lesen.
    """
    ende = zeile.ende
    jetzt = _jahr_oder_none(schuljahr)
    return ende is not None and jetzt is not None and ende < jetzt - 1


# Eingetippt werden darf ein Schuljahr als „2026/2027“ oder „2026/27“ - das
# erste Jahr immer vierstellig; gespeichert wird es in der IServ-Schreibweise.
_EINGABE_JAHRESPAAR = re.compile(r"^\s*(\d{4})\s*/\s*(\d{2}|\d{4})\s*$")


def schuljahr_aus_eingabe(text: str) -> str:
    """``"2026/27"``, ``"2026/2027"`` → ``"2026/2027"``; ``"26/27"`` nicht.

    Strenger als :func:`schuljahr_zahl`, das auch Gelesenes aus Excel deuten
    muss: das zweite Jahr muss auf das erste folgen, das erste zwischen 2000
    und 2099 liegen und vierstellig sein, und „vor …“ trägt nur das
    Programm beim Anlegen ein, nicht wer im Menü tippt.
    """
    treffer = _EINGABE_JAHRESPAAR.match(text or "")
    if treffer is None:
        raise UngueltigesSchuljahr(
            f"„{text.strip()}“ ist keine Schuljahresangabe. Erwartet wird "
            "„2026/2027“ oder „2026/27“."
        )
    erstes, zweites = treffer.groups()
    jahr = int(erstes)
    if not 2000 <= jahr <= 2099:
        raise UngueltigesSchuljahr(
            f"„{text.strip()}“ liegt außerhalb der Jahre 2000 bis 2099."
        )
    folgt = int(zweites) == ((jahr + 1) % 100 if len(zweites) == 2 else jahr + 1)
    if not folgt:
        raise UngueltigesSchuljahr(
            f"„{text.strip()}“ ist kein Schuljahr: auf {jahr} folgt {jahr + 1}. "
            f"Gemeint ist wohl „{kennung_von(jahr)}“."
        )
    return kennung_von(jahr)


def _jahr_oder_none(angabe: str) -> int | None:
    try:
        return schuljahr_zahl(angabe)
    except UngueltigesSchuljahr:
        return None


def einfuehrung_schluessel(angabe: str) -> object:
    """Was zwei Einführungen gleich macht: das Jahr, sonst der Text; leer bleibt leer."""
    text = (angabe or "").strip()
    if not text:
        return ""
    jahr = _jahr_oder_none(text)
    return jahr if jahr is not None else text


def zeitfolge(zeile: Planungszeile) -> tuple[int, int, str]:
    """Sortierschlüssel der Zeilen eines Paars: die eingeführte zuerst, dann nach Einführung."""
    if not zeile.eingefuehrt_ab:
        return (0, 0, "")
    jahr = zeile.beginn
    return (1, jahr if jahr is not None else 10_000, zeile.eingefuehrt_ab)


# ── Was aus IServ kommt ──────────────────────────────────────────────────────


@dataclass(frozen=True)
class Buch:
    """Ein Titel, wie ihn die Bücherlisten zeigen - eine Zeile auf ``Buchreihen``.

    ``kombinationen`` sind die (Fach, Jahrgang)-Paare, in denen das Buch
    tatsächlich vorkommt, und **nicht** das Kreuzprodukt aus Fächern und
    Jahrgängen: ein Band, der in Jahrgang 7 zum Fach Mathematik und in
    Jahrgang 8 zum Fach Informatik gehört, hat zwei Paare, nicht vier. Genau
    diese Paare sind die Zeilen des Blatts ``Fächer & Jahrgang``, und zwar die
    **ohne** Einführung: dort ist das Buch schon eingeführt. Eine Zeile mit
    Einführung ist geplant.

    Ob das Buch leihbar ist, steht nicht hier, sondern je Planungszeile
    (:meth:`Buchplanung.leihbar`).
    """

    isbn: str
    titel: str
    verlag: str
    kombinationen: tuple[tuple[str, int], ...] = ()
    neupreis: float | None = None
    leihgebuehr: float | None = None
    # Paare, die nur im Vorjahr vorkamen. Kein Dateiinhalt: der Abgleich macht
    # daraus Planungszeilen mit "Ausmusterung nach" = Vorjahr.
    ausgemustert: tuple[tuple[str, int], ...] = ()
    # Paare, in denen IServ das Buch als leihbar führt. Ebenfalls kein
    # Dateiinhalt: der Abgleich setzt daraus ``leihbar`` der neuen Zeilen.
    leihbar_paare: tuple[tuple[str, int], ...] = ()

    @property
    def faecher(self) -> tuple[str, ...]:
        return tuple(sorted({fach for fach, _ in self.kombinationen}, key=str.casefold))

    @property
    def jahrgaenge(self) -> tuple[int, ...]:
        return tuple(sorted({jahrgang for _, jahrgang in self.kombinationen}))

    @property
    def fach_anzeige(self) -> str:
        return ", ".join(self.faecher) if self.faecher else OHNE_FACH

    @property
    def jahrgang_anzeige(self) -> str:
        return ", ".join(str(jahrgang) for jahrgang in self.jahrgaenge)

    def jahrgaenge_im_fach(self, fach: str) -> tuple[int, ...]:
        return tuple(sorted(jahrgang for eigenes, jahrgang in self.kombinationen
                            if eigenes == fach))


# ── Was von Hand eingetragen wird ────────────────────────────────────────────


@dataclass(frozen=True)
class Buchbemerkung:
    """Der Freitext zu einem Buch - die Spalte ``Bemerkung`` auf ``Buchreihen``."""

    isbn: str
    bemerkung: str = ""

    @property
    def leer(self) -> bool:
        return not self.bemerkung


@dataclass(frozen=True)
class Verfuegbarkeit:
    """Ab wann und bis wann es eine Buchreihe beim Verlag gibt - je ISBN.

    Die Spalten ``Einführung`` und ``Ausmusterung nach Schuljahr`` auf
    ``Buchreihen``, je mit Signatur (IServ-Name) und Datum dessen, der sie
    eingetragen hat. Sie sind keine Anträge, sondern eine Auskunft des
    Verlags; was daraus für die Planungszeilen folgt, rechnet
    ``verfuegbarkeit.py`` (:func:`~buecherlisten.planung.verfuegbarkeit.wende_verfuegbarkeit_an`).
    """

    isbn: str
    ab: str = ""
    ab_signatur: str = ""
    ab_datum: date | None = None
    nach: str = ""
    nach_signatur: str = ""
    nach_datum: date | None = None

    @property
    def leer(self) -> bool:
        return not self.ab and not self.nach


@dataclass(frozen=True)
class Antragsentscheidung:
    """Genehmigt oder abgelehnt, von wem und wann - für **einen** Antrag.

    Eine Planungszeile trägt zwei davon, eine für die Einführung und eine für
    die Ausmusterung. Sie gilt dem Schuljahr, das beim Entscheiden in der Zeile
    stand: ändert es sich, fällt sie weg (``_setze_zeile`` in ``abgleich.py``).
    ``ergebnis`` wird gespeichert, wie es in der Datei steht; was nicht
    ``genehmigt`` oder ``abgelehnt`` heißt, gilt als offen (:attr:`status`).

    ``signatur`` ist der IServ-Name dessen, der beim Entscheiden angemeldet
    war (Spalte ``Antrag … Signatur``, bis 2026-11-04 ``Antrag … Kürzel``).
    """

    ergebnis: str = ""
    signatur: str = ""
    datum: date | None = None

    @property
    def leer(self) -> bool:
        return not self.ergebnis and not self.signatur and self.datum is None

    @property
    def status(self) -> str:
        ergebnis = self.ergebnis.strip().casefold()
        return ergebnis if ergebnis in ANTRAG_ERGEBNISSE else ANTRAG_OFFEN


_DATUMSFORMEN = ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y")


def lies_datum(text: str) -> date | None:
    """Ein Datum als ``dd.mm.yyyy``, ``yyyy-mm-dd`` oder ``dd.mm.yy`` - sonst ``None``."""
    text = text.strip()
    for form in _DATUMSFORMEN:
        try:
            return datetime.strptime(text, form).date()
        except ValueError:
            continue
    return None


def ist_wartemarke(kuerzel: str) -> bool:
    """Ist das, was im Kürzel steht, die Marke „Warten auf Rücklauf“?

    Ja bei dem Text selbst und bei einem Datum (dem Abgabedatum). Kein Kürzel
    einer Fachkonferenzleitung ist je beides - darauf beruht, dass sich
    Warten und Bestätigung trennen lassen.
    """
    text = kuerzel.strip()
    if not text:
        return False
    if text.casefold() in (WARTEN_TEXT.casefold(), _WARTEN_TEXT_ALT.casefold()):
        return True
    return lies_datum(text) is not None


def wartemarke(abgabe: date | None) -> str:
    """Was bei „Warten auf Rücklauf“ im Kürzel steht."""
    return abgabe.strftime("%d.%m.%Y") if abgabe else WARTEN_TEXT


@dataclass(frozen=True)
class Planungszeile:
    """Ein Buch in **einem** Fach und **einem** Jahrgang.

    ``kuerzel`` und ``datum`` sind die Bestätigung der Fachkonferenzleitung für
    genau diese Zeile. Sie steht dort, wo das Bestätigte steht - eine neu
    dazugekommene Zeile ist damit von allein unbestätigt.

    Ein Paar (Fach, Jahrgang) kann mehrere Zeilen haben, deren Zeiträume sich
    nicht überschneiden - so wechselt ``leihbar``: die alte Zeile endet mit
    dem Vorjahr, die neue beginnt mit dem Schuljahr. Unterschieden werden sie
    an der Einführung (:attr:`schluessel`).
    """

    isbn: str
    fach: str
    jahrgang: int
    eingefuehrt_ab: str = ""
    leihbar: bool = False
    ausgemustert_nach: str = ""
    kuerzel: str = ""
    datum: date | None = None
    # Je Schuljahr eine Bemerkung: eine zur Einführung, eine zur Ausmusterung
    # (seit 2026-12-04; bis dahin eine gemeinsame Spalte „Bemerkung“).
    bemerkung_einfuehrung: str = ""
    bemerkung_ausmusterung: str = ""
    antrag_einfuehrung: Antragsentscheidung = field(default_factory=Antragsentscheidung)
    antrag_ausmusterung: Antragsentscheidung = field(default_factory=Antragsentscheidung)
    # Je Antrag eine Begründung (Entscheidung 2026-11-06; bis dahin eine
    # gemeinsame Spalte „Begründung“ für beide).
    begruendung_einfuehrung: str = ""
    begruendung_ausmusterung: str = ""

    @property
    def leer(self) -> bool:
        return not any((self.eingefuehrt_ab, self.ausgemustert_nach,
                        self.kuerzel, self.bemerkung_einfuehrung,
                        self.bemerkung_ausmusterung, self.begruendung_einfuehrung,
                        self.begruendung_ausmusterung)) \
            and self.datum is None \
            and self.antrag_einfuehrung.leer and self.antrag_ausmusterung.leer

    @property
    def schluessel(self) -> tuple[str, str, int, object]:
        """(ISBN, Fach, Jahrgang, Einführung) - „2027/28“ und „2027/2028“ sind gleich."""
        return (self.isbn, self.fach, self.jahrgang, einfuehrung_schluessel(self.eingefuehrt_ab))

    @property
    def beginn(self) -> int | None:
        """Jahresanfang der Einführung; ``None`` ohne (oder mit unlesbarer) Einführung."""
        return _jahr_oder_none(self.eingefuehrt_ab)

    @property
    def ende(self) -> int | None:
        """Jahresanfang der Ausmusterung; ``None`` ohne (oder mit unlesbarer) Ausmusterung."""
        return _jahr_oder_none(self.ausgemustert_nach)

    @property
    def verkehrt(self) -> bool:
        """Ausgemustert vor der Einführung (ASJ < ESJ) - ein Zeitraum, den es
        nicht gibt. Im Menü lässt er sich nicht eintragen; aus Excel gelesen,
        meldet ihn die Seite (Entscheidung 2026-11-04)."""
        return self.beginn is not None and self.ende is not None and self.ende < self.beginn

    def antrag(self, art: str) -> Antragsentscheidung:
        return self.antrag_einfuehrung if art == ART_EINFUEHRUNG else self.antrag_ausmusterung

    def schuljahr_des_antrags(self, art: str) -> str:
        return self.eingefuehrt_ab if art == ART_EINFUEHRUNG else self.ausgemustert_nach

    def begruendung(self, art: str) -> str:
        return self.begruendung_einfuehrung if art == ART_EINFUEHRUNG \
            else self.begruendung_ausmusterung

    @property
    def bestaetigt(self) -> bool:
        """Trägt ein echtes Kürzel - das Warten auf Rücklauf zählt nicht."""
        return bool(self.kuerzel) and not ist_wartemarke(self.kuerzel)

    @property
    def wartet(self) -> bool:
        """Trägt die Marke „Warten auf Rücklauf“ (:func:`ist_wartemarke`)."""
        return ist_wartemarke(self.kuerzel)


@dataclass(frozen=True)
class Ruecklage:
    """Der Wunsch einer Fachschaft, Exemplare zu behalten.

    ``signatur`` ist für den IServ-Namen dessen gedacht, der den Status
    ändert (etwa „gewünscht“ zu „zugesagt“). Gesetzt wird sie noch von nichts;
    was in der Datei steht, bleibt beim Schreiben stehen.
    """

    isbn: str
    fach: str
    anzahl: int | None = None
    status: str = ""
    kuerzel: str = ""
    datum: date | None = None
    bemerkung: str = ""
    signatur: str = ""

    @property
    def leer(self) -> bool:
        return self.anzahl is None and not self.status and not self.bemerkung


@dataclass(frozen=True)
class Fachzeile:
    """Ein Fach ohne Buchreihe und die Bestätigung seiner leeren Liste.

    Ein Fach gibt es sonst nur über seine Bücher. Damit ein Fach ohne eines
    angezeigt, gedruckt und bestätigt werden kann, trägt diese Zeile wie jede
    Zeile eines Fachs Kürzel und Datum der Fachlistenbestätigung - so lässt
    sich auch eine leere Liste bestätigen oder auf Rückmeldung warten. In der
    Datei steht das Fach auf ``Fächer`` (``mappe.py``).

    Bekommt das Fach seine erste Buchreihe, fällt die Zeile weg
    (:class:`Buchplanung`): dann steht das Fach über seine Bücher in der Datei.
    """

    fach: str
    kuerzel: str = ""
    datum: date | None = None

    @property
    def bestaetigt(self) -> bool:
        return bool(self.kuerzel) and not ist_wartemarke(self.kuerzel)

    @property
    def wartet(self) -> bool:
        return ist_wartemarke(self.kuerzel)


# ── Der ganze Stand ──────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Buchplanung:
    """Alles, was in der Arbeitsmappe steht."""

    schuljahr: str = ""
    vorjahr: str = ""
    stand: date | None = None
    buecher: tuple[Buch, ...] = ()
    bemerkungen: tuple[Buchbemerkung, ...] = ()
    planung: tuple[Planungszeile, ...] = ()
    ruecklagen: tuple[Ruecklage, ...] = ()
    warnungen: tuple[str, ...] = field(default_factory=tuple)
    # Fächer ohne Buchreihe (:class:`Fachzeile`), je Fach höchstens eines.
    leere_faecher: tuple[Fachzeile, ...] = ()
    # Erscheinen und Auslaufen beim Verlag, je Buchreihe (:class:`Verfuegbarkeit`).
    verfuegbarkeiten: tuple[Verfuegbarkeit, ...] = ()
    # Die Blätter ``Fächer`` und ``Wahlregeln`` (``faecher.py``), von Hand ausgefüllt.
    fachangaben: tuple[Fachangabe, ...] = ()
    wahlregeln: tuple[Wahlregel, ...] = ()
    # Die Jahrgänge auf ``Fächer`` - die Spalten ``Jg. N`` des Blatts.
    jahrgangsspalten: tuple[int, ...] = STANDARD_JAHRGAENGE

    def __post_init__(self) -> None:
        """Jedes eingeführte Paar eines Buchs hat eine Planungszeile.

        Seit ``leihbar`` je Zeile steht, ist auch eine Zeile ohne jede
        Eintragung ein Wert der Datei. Fehlt sie (ein Buch, das nur mit
        ``kombinationen`` angelegt wurde), kommt sie hier dazu - nicht leihbar.

        Ein Fach ohne Buchreihe (``leere_faecher``) bleibt nur, solange das
        Fach sonst nirgends vorkommt: mit der ersten Buchreihe steht es über
        deren Zeilen in der Datei. Ein Fach, das zweimal dasteht, steht einmal da.

        Jedes Fach auf ``Fächer`` ohne Buchreihe hat eine solche Zeile - an ihr
        hängt die Bestätigung seiner leeren Liste -, und jedes Fach mit einer
        solchen Zeile steht auf ``Fächer`` (:meth:`_ordne_faecher`).
        """
        if self.leere_faecher or self.fachangaben:
            self._ordne_faecher()
        vorhanden = {(z.isbn, z.fach, z.jahrgang) for z in self.planung if not z.eingefuehrt_ab}
        fehlend = tuple(
            Planungszeile(isbn=buch.isbn, fach=fach, jahrgang=jahrgang)
            for buch in self.buecher for fach, jahrgang in buch.kombinationen
            if (buch.isbn, fach, jahrgang) not in vorhanden
        )
        if fehlend:
            object.__setattr__(self, "planung", self.planung + fehlend)

    def _ordne_faecher(self) -> None:
        mit_buch = {fach.casefold() for fach in self._faecher_mit_buch()}
        gesehen: set[str] = set()
        leer: list[Fachzeile] = []
        for zeile in self.leere_faecher:
            schluessel = zeile.fach.casefold()
            if schluessel in mit_buch or schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            leer.append(zeile)
        angaben: list[Fachangabe] = []
        genannt: set[str] = set()
        for angabe in self.fachangaben:
            if angabe.fach.casefold() in genannt:
                continue
            genannt.add(angabe.fach.casefold())
            angaben.append(angabe)
        # Ein Fach ohne Buchreihe steht auf beiden Blättern: hier sein Name,
        # dort seine Bestätigung.
        angaben.extend(Fachangabe(fach=z.fach) for z in leer if z.fach.casefold() not in genannt)
        leer.extend(Fachzeile(fach=a.fach) for a in angaben
                    if a.fach.strip() and a.fach.casefold() not in mit_buch
                    and a.fach.casefold() not in gesehen)
        if tuple(leer) != self.leere_faecher:
            object.__setattr__(self, "leere_faecher", tuple(leer))
        if tuple(angaben) != self.fachangaben:
            object.__setattr__(self, "fachangaben", tuple(angaben))

    # ── Nachschlagen ────────────────────────────────────────────────────────

    def fachangabe(self, fach: str) -> Fachangabe | None:
        """Die Zeile des Fachs auf ``Fächer`` - Groß- und Kleinschreibung zählt nicht."""
        return next((a for a in self.fachangaben if a.fach.casefold() == fach.casefold()), None)

    def buch(self, isbn: str) -> Buch | None:
        return next((b for b in self.buecher if b.isbn == isbn), None)

    def leihbar(self, isbn: str) -> bool:
        """Ist das Buch in irgendeiner Zeile leihbar - heute, geplant oder im Vorjahr?

        Daran hängt die Rücklage: zurücklegen lässt sich nur, was die Schule
        verleiht oder verliehen hat.
        """
        return any(z.leihbar for z in self.planung if z.isbn == isbn)

    def korrekturen_fuer_iserv(self) -> dict[str, dict[str, object]]:
        """Die Angaben jedes Buchs, in den Feldnamen von IServ (``series_data``).

        Die Datei ist das Soll: ihre Werte gelten für jedes Buch, das sie
        kennt, nicht nur für eines, das im Menü korrigiert wurde. Bis
        2026-09-25 markierte ein Kommentar „in IServ: …“ die korrigierten
        Zellen, und nur diese wirkten.

        So nimmt sie ``buecherlisten.core.daten.wende_korrekturen_an`` entgegen:
        der Kern der Bücherlisten kennt diese Datei nicht und soll es auch nicht.
        """
        heraus: dict[str, dict[str, object]] = {}
        for buch in self.buecher:
            felder: dict[str, object] = {
                ISERV_FELD[feld]: "" if feld == "verlag" and buch.verlag == OHNE_VERLAG
                else getattr(buch, feld)
                for feld in ISERV_FELD
            }
            # Leihbar je Jahrgang - so steht es in IServ, am Eintrag der
            # Jahrgangsliste. Es zählen die Zeilen, die dieses Schuljahr
            # wirken; leihbar in einem Fach reicht.
            je_jahrgang: dict[int, bool] = {}
            for zeile in self.planung:
                if zeile.isbn == buch.isbn and wirkt_im_schuljahr(zeile, self.schuljahr):
                    je_jahrgang[zeile.jahrgang] = (je_jahrgang.get(zeile.jahrgang, False)
                                                   or zeile.leihbar)
            if je_jahrgang:
                felder["borrowable"] = je_jahrgang
            heraus[buch.isbn] = felder
        return heraus

    def bemerkung(self, isbn: str) -> Buchbemerkung | None:
        return next((b for b in self.bemerkungen if b.isbn == isbn), None)

    def verfuegbarkeit(self, isbn: str) -> Verfuegbarkeit | None:
        return next((v for v in self.verfuegbarkeiten if v.isbn == isbn), None)

    def zeilen_des_paars(self, isbn: str, fach: str, jahrgang: int) -> tuple[Planungszeile, ...]:
        """Alle Zeilen eines Buchs in einem Fach und Jahrgang, in ihrer Zeitfolge."""
        return tuple(sorted(
            (z for z in self.planung
             if z.isbn == isbn and z.fach == fach and z.jahrgang == jahrgang),
            key=zeitfolge))

    def planungszeile(self, isbn: str, fach: str, jahrgang: int,
                      eingefuehrt_ab: str | None = None) -> Planungszeile | None:
        """Eine Zeile des Paars - mit ``eingefuehrt_ab`` genau die mit dieser
        Einführung, sonst die maßgebliche (:meth:`massgebliche_zeile`)."""
        if eingefuehrt_ab is None:
            return self.massgebliche_zeile(isbn, fach, jahrgang)
        gesucht = einfuehrung_schluessel(eingefuehrt_ab)
        return next((z for z in self.zeilen_des_paars(isbn, fach, jahrgang)
                     if einfuehrung_schluessel(z.eingefuehrt_ab) == gesucht), None)

    def massgebliche_zeile(self, isbn: str, fach: str, jahrgang: int,
                           leihbar: bool | None = None) -> Planungszeile | None:
        """Die Zeile, die für dieses Schuljahr spricht.

        Die, die in diesem Schuljahr wirkt; sonst die nächste geplante; sonst
        die zuletzt ausgemusterte. Bei einem Paar mit nur einer Zeile ist es
        diese - also fast immer. Mit ``leihbar`` zählen nur die Zeilen mit
        diesem Häkchen: das Buch als Leih- bzw. als Kaufbuch.
        """
        zeilen = tuple(z for z in self.zeilen_des_paars(isbn, fach, jahrgang)
                       if leihbar is None or z.leihbar == leihbar)
        if len(zeilen) <= 1:
            return zeilen[0] if zeilen else None
        wirkend = [z for z in zeilen if wirkt_im_schuljahr(z, self.schuljahr)]
        if wirkend:
            return wirkend[-1]
        geplant = [z for z in zeilen if planungs_status(z, self.schuljahr) == PLANUNG_GEPLANT]
        return geplant[0] if geplant else zeilen[-1]

    def planung_des_fachs(self, fach: str) -> tuple[Planungszeile, ...]:
        return tuple(z for z in self.planung if z.fach == fach)

    def ruecklage(self, isbn: str, fach: str) -> Ruecklage | None:
        return next((r for r in self.ruecklagen if r.isbn == isbn and r.fach == fach), None)

    # ── Die Achsen ──────────────────────────────────────────────────────────

    @property
    def verlage(self) -> tuple[str, ...]:
        return tuple(sorted({b.verlag or OHNE_VERLAG for b in self.buecher}, key=str.casefold))

    @property
    def faecher(self) -> tuple[str, ...]:
        """Die Fächer der Bücher **und** die, für die eine Rücklage vorliegt.

        Der zweite Teil ist kein Sonderfall, sondern der Normalfall nach einer
        Umbenennung: verschwindet ein Fach aus IServ, soll der Wunsch der
        Fachschaft trotzdem in der Datei bleiben, statt still wegzufallen.
        Dazu die Fächer ohne Buchreihe (``leere_faecher``).
        """
        leer = {zeile.fach for zeile in self.leere_faecher}
        return tuple(sorted(self._faecher_mit_buch() | leer, key=str.casefold))

    def _faecher_mit_buch(self) -> set[str]:
        aus_buechern = {fach for b in self.buecher for fach in (b.faecher or (OHNE_FACH,))}
        aus_planung = {z.fach for z in self.planung}
        return aus_buechern | aus_planung | {r.fach for r in self.ruecklagen}

    def leeres_fach(self, fach: str) -> Fachzeile | None:
        """Die Zeile des Fachs, wenn es keine Buchreihe hat (:class:`Fachzeile`)."""
        return next((zeile for zeile in self.leere_faecher if zeile.fach == fach), None)

    @property
    def jahrgaenge(self) -> tuple[int, ...]:
        """Die Jahrgänge der Bücherlisten **und** die, für die etwas geplant ist.

        Eine Einführung in Jahrgang 9 ab 2028/29 steht in der Datei, bevor das
        Buch dort in einer Bücherliste auftaucht - sonst ließe sie sich nicht
        eintragen.
        """
        aus_buechern = {j for b in self.buecher for j in b.jahrgaenge}
        return tuple(sorted(aus_buechern | {z.jahrgang for z in self.planung}))

    def buecher_je_verlag(self, verlag: str) -> tuple[Buch, ...]:
        return tuple(b for b in self.buecher if (b.verlag or OHNE_VERLAG) == verlag)

    def buecher_je_fach(self, fach: str) -> tuple[Buch, ...]:
        return tuple(b for b in self.buecher
                     if fach in (b.faecher or (OHNE_FACH,))
                     or self.ruecklage(b.isbn, fach) is not None
                     or any(z.isbn == b.isbn and z.fach == fach for z in self.planung))

    def buecher_je_jahrgang(self, jahrgang: int) -> tuple[Buch, ...]:
        return tuple(b for b in self.buecher
                     if jahrgang in b.jahrgaenge
                     or any(z.isbn == b.isbn and z.jahrgang == jahrgang for z in self.planung))

    def zeilen_des_buchs(self, buch: Buch) -> tuple[tuple[str, int], ...]:
        """Die (Fach, Jahrgang)-Paare eines Buchs: aus IServ **und** aus der Planung.

        Die zweite Hälfte ist der Grund, aus dem es diese Funktion gibt: „wird
        ab 2028/29 auch in Jahrgang 9 eingeführt" ist eine Zeile, die noch in
        keiner Bücherliste steht.
        """
        aus_planung = {(z.fach, z.jahrgang) for z in self.planung if z.isbn == buch.isbn}
        paare = set(buch.kombinationen) | aus_planung
        if not paare:
            return ()
        return tuple(sorted(paare, key=lambda paar: (paar[0].casefold(), paar[1])))


# ── Die gerechneten Status ───────────────────────────────────────────────────


def zeilen_des_fachs(stand: Buchplanung, fach: str) -> tuple[Planungszeile, ...]:
    """Die Zeilen, über die die Bestätigung eines Fachs spricht: jede Zeile des
    Fachs zu einem Buch, das die Datei kennt."""
    bekannt = {buch.isbn for buch in stand.buecher}
    return tuple(z for z in stand.planung_des_fachs(fach) if z.isbn in bekannt)


def bestaetigungszeilen(stand: Buchplanung,
                        fach: str) -> tuple[Planungszeile, ...] | tuple[Fachzeile, ...]:
    """Die Zeilen, die Kürzel und Datum der Fachlistenbestätigung tragen: die
    des Fachs (:func:`zeilen_des_fachs`), bei einem Fach ohne Buchreihe seine
    eine :class:`Fachzeile`."""
    zeilen = zeilen_des_fachs(stand, fach)
    if zeilen:
        return zeilen
    leer = stand.leeres_fach(fach)
    return (leer,) if leer else ()


def blockierende_antraege(stand: Buchplanung, fach: str) -> tuple[tuple[Planungszeile, str], ...]:
    """Die offenen Anträge, die das Bestätigen der Fachliste aufhalten - als (Zeile, Art).

    Das sind die, die die Liste **dieses** Schuljahrs ändern: eine Einführung
    zum laufenden Schuljahr und eine Ausmusterung nach dem Vorjahr. Eine
    spätere Einführung hält nichts auf, sie ändert die bestätigte Liste nicht.
    Ein abgelehnter Antrag ist entschieden und hält ebenfalls nichts auf.
    """
    jetzt = _jahr_oder_none(stand.schuljahr)
    if jetzt is None:
        return ()
    heraus: list[tuple[Planungszeile, str]] = []
    for zeile in zeilen_des_fachs(stand, fach):
        for art, jahr in ((ART_EINFUEHRUNG, jetzt), (ART_AUSMUSTERUNG, jetzt - 1)):
            if (_jahr_oder_none(zeile.schuljahr_des_antrags(art)) == jahr
                    and zeile.antrag(art).status == ANTRAG_OFFEN):
                heraus.append((zeile, art))
    return tuple(heraus)


@dataclass(frozen=True)
class Fachstatus:
    """Der Stand einer Fachliste - einer von vier.

    ``ausstehend`` zählt die Anträge, die das Bestätigen aufhalten
    (:func:`blockierende_antraege`); ``text`` ist das, was im Label steht.
    Bei „Warten auf Rücklauf“ ist ``abgabe`` das Abgabedatum (``None``
    ohne), ``gesendet`` der Tag des Drucks und ``tage`` die Zahl der Tage bis
    zur Abgabe (am Abgabetag 0, danach negativ).
    """

    status: str
    ausstehend: int = 0
    abgabe: date | None = None
    gesendet: date | None = None
    tage: int | None = None

    @property
    def text(self) -> str:
        if self.status == FACH_WARTEN:
            return self.wartetext
        if self.status != FACH_AUSSTEHEND:
            return self.status
        return ("1 Antrag ausstehend" if self.ausstehend == 1
                else f"{self.ausstehend} Anträge ausstehend")

    @property
    def wartetext(self) -> str:
        """Der Text im Label bei „Warten auf Rücklauf“ (Vorgabe vom 2026-12-02).

        Ohne Abgabedatum „Warten auf Rücklauf“. Mit Abgabedatum zählt der
        Abgabetag noch mit: 0 Tage heißt „spätestens heute“, 1 Tag „spätestens morgen“, danach ist der
        Rücklauf seit heute (1 Tag drüber), seit 2 Tagen (2 Tage drüber) usw.
        überfällig - die Zahl ist die der Tage über dem Abgabetag.
        """
        if self.tage is None:
            return FACH_WARTEN
        if self.tage == 0:
            return "Rücklauf spätestens heute"
        if self.tage == 1:
            return "Rücklauf spätestens morgen"
        if self.tage > 0:
            return f"Rücklauf in spätestens {_tage(self.tage)}"
        if self.tage == -1:
            return "Rücklauf seit heute überfällig"
        return f"Rücklauf seit {_tage(-self.tage)} überfällig"


def _tage(anzahl: int) -> str:
    """„1 Tag“, sonst „N Tagen“ - hinter „in spätestens“ und „seit“ steht der Dativ."""
    return f"{anzahl} Tag" if anzahl == 1 else f"{anzahl} Tagen"


def fach_status(stand: Buchplanung, fach: str, heute: date | None = None) -> Fachstatus:
    """Wie weit die Fachliste ist, aus ihren Zeilen gerechnet.

    * Antrag ausstehend - ein Antrag, der die Liste dieses Schuljahrs ändert,
      ist noch offen. Das geht vor: bestätigen lässt sich die Liste so nicht.
    * bestätigt - jede Zeile des Fachs trägt ein Kürzel.
    * Warten auf Rücklauf - jede Zeile trägt die Wartemarke
      (:func:`ist_wartemarke`); ``heute`` rechnet die Tage bis zur Abgabe.
    * offen - sonst, auch wenn nur einige Zeilen eines tragen (etwa nach einem
      Abgleich, der ein Buch aus IServ mitgebracht hat).
    """
    ausstehend = len(blockierende_antraege(stand, fach))
    if ausstehend:
        return Fachstatus(FACH_AUSSTEHEND, ausstehend)
    zeilen = bestaetigungszeilen(stand, fach)
    if zeilen and all(zeile.bestaetigt for zeile in zeilen):
        return Fachstatus(FACH_BESTAETIGT)
    if zeilen and all(zeile.wartet for zeile in zeilen):
        abgaben = [d for zeile in zeilen if (d := lies_datum(zeile.kuerzel)) is not None]
        abgabe = min(abgaben) if abgaben else None
        gesendet = max((zeile.datum for zeile in zeilen if zeile.datum), default=None)
        tage = (abgabe - (heute or date.today())).days if abgabe else None
        return Fachstatus(FACH_WARTEN, abgabe=abgabe, gesendet=gesendet, tage=tage)
    return Fachstatus(FACH_OFFEN)


def verfallsgruende(vorher: Buchplanung, nachher: Buchplanung, fach: str) -> tuple[str, ...]:
    """Was an einer Änderung die Bestätigung der Fachliste verfallen lässt - als Sätze.

    Verfallen lässt sie alles, was die Liste dieses Schuljahrs ändert: eine
    Einführung zum laufenden Schuljahr oder eine Ausmusterung nach dem Vorjahr,
    die dazukommt, wegfällt oder sich verschiebt - auch, wenn sich nur
    „leihbar“ daran ändert. Eine Bemerkung, eine spätere Einführung oder eine
    spätere Ausmusterung lässt sie stehen. Leer heißt: nichts verfällt.
    """
    alt, neu = _listeneintraege(vorher, fach), _listeneintraege(nachher, fach)
    gruende = ([text for schluessel, text in neu.items() if schluessel not in alt]
               + [f"{text} (entfernt)" for schluessel, text in alt.items() if schluessel not in neu])
    # Was die Liste dieses Schuljahrs sonst ändert - etwa ein laufendes Buch,
    # das erst ab einem späteren Schuljahr gelten soll. Nur, wo die Einträge
    # oben nicht schon dasselbe Buch und denselben Jahrgang nennen.
    genannt = {schluessel[:2] for schluessel in alt.keys() ^ neu.keys()}
    liste_alt, liste_neu = _liste_im_schuljahr(vorher, fach), _liste_im_schuljahr(nachher, fach)
    for schluessel in sorted(liste_alt ^ liste_neu, key=lambda s: (s[1], s[0], s[2])):
        if schluessel[:2] in genannt:
            continue
        isbn, jahrgang, leihbar = schluessel
        art_text = "leihbar" if leihbar else "Kaufbuch"
        wie = "steht neu" if schluessel in liste_neu else "steht nicht mehr"
        gruende.append(f"Jg. {jahrgang}: {wie} in der Liste dieses Schuljahrs ({art_text})")
    return tuple(gruende)


def _listeneintraege(stand: Buchplanung, fach: str) -> dict[tuple, str]:
    """Die Einführungen zum laufenden und Ausmusterungen nach dem vorigen Schuljahr."""
    jetzt = _jahr_oder_none(stand.schuljahr)
    if jetzt is None:
        return {}
    eintraege: dict[tuple, str] = {}
    for zeile in zeilen_des_fachs(stand, fach):
        for art, jahr, wort in ((ART_EINFUEHRUNG, jetzt, "Einführung zum"),
                                (ART_AUSMUSTERUNG, jetzt - 1, "Ausmusterung nach")):
            angabe = zeile.schuljahr_des_antrags(art)
            if _jahr_oder_none(angabe) == jahr:
                art_text = "leihbar" if zeile.leihbar else "Kaufbuch"
                eintraege[(zeile.isbn, zeile.jahrgang, art, jahr, zeile.leihbar)] = (
                    f"Jg. {zeile.jahrgang}: {wort} {angabe} ({art_text})")
    return eintraege


def _liste_im_schuljahr(stand: Buchplanung, fach: str) -> set[tuple[str, int, bool]]:
    """Was die Liste dieses Fachs im laufenden Schuljahr führt: (ISBN, Jahrgang, leihbar)."""
    return {(z.isbn, z.jahrgang, z.leihbar) for z in zeilen_des_fachs(stand, fach)
            if wirkt_im_schuljahr(z, stand.schuljahr)}


def fach_bestaetigung(stand: Buchplanung, fach: str) -> tuple[str, date | None]:
    """Kürzel und Datum des Fachs, sofern seine bestätigten Zeilen darin einig sind.

    Bestätigt wird je Zeile, angezeigt wird das Feld einmal über der Liste.
    Tragen die Zeilen verschiedene Kürzel - zwei Fachkonferenzen, zwei Termine -,
    kommt nichts zurück: ein herausgegriffenes davon wäre eine Behauptung über
    die anderen.
    """
    zeilen = [zeile for zeile in bestaetigungszeilen(stand, fach) if zeile.bestaetigt]
    kuerzel = {zeile.kuerzel for zeile in zeilen}
    daten = {zeile.datum for zeile in zeilen}
    return (
        next(iter(kuerzel)) if len(kuerzel) == 1 else "",
        next(iter(daten)) if len(daten) == 1 else None,
    )


def fach_wartemarke(stand: Buchplanung, fach: str) -> tuple[str, date | None]:
    """Kürzel (Abgabedatum oder Text) und Druckdatum der Zeilen, die auf Rückmeldung warten.

    Das Gegenstück zu :func:`fach_bestaetigung`: Wer ein Buch nachträglich in
    ein wartendes Fach bekommt, übernimmt es.
    """
    zeilen = [zeile for zeile in bestaetigungszeilen(stand, fach) if zeile.wartet]
    if not zeilen:
        return "", None
    abgaben = [d for zeile in zeilen if (d := lies_datum(zeile.kuerzel)) is not None]
    gesendet = max((zeile.datum for zeile in zeilen if zeile.datum), default=None)
    return wartemarke(min(abgaben) if abgaben else None), gesendet


def bestaetigung_der_liste(stand: Buchplanung, fach: str) -> tuple[str, date | None]:
    """Was in der Datei für das Fach steht: Kürzel und Datum der Bestätigung,
    die Wartemarke - oder nichts, wenn die Liste weder ganz bestätigt ist noch
    ganz wartet.

    Gespeichert wird die Bestätigung einmal je Fach (Blatt ``Fächer``), gerechnet
    wird mit ihr je Zeile. Sind alle Zeilen bestätigt, aber mit verschiedenen
    Kürzeln (aus der Zeit, als sie je Zeile in der Datei stand), gilt die
    jüngste Bestätigung.
    """
    zeilen: list[Planungszeile | Fachzeile] = list(bestaetigungszeilen(stand, fach))
    if not zeilen:
        return "", None
    if all(zeile.bestaetigt for zeile in zeilen):
        kuerzel, datum = fach_bestaetigung(stand, fach)
        if kuerzel:
            return kuerzel, datum
        juengste = max(zeilen, key=lambda zeile: zeile.datum or date.min)
        return juengste.kuerzel, juengste.datum
    if all(zeile.wartet for zeile in zeilen):
        return fach_wartemarke(stand, fach)
    return "", None


def planungs_status(zeile: Planungszeile | None, schuljahr: str) -> str:
    """Der Status einer Planungszeile, gerechnet gegen das Schuljahr der Datei.

    Ohne Zeile und ohne verwertbares Schuljahr gilt das, was die Bücherliste
    sagt: das Buch ist im Einsatz. Eine unlesbare Schuljahresangabe wird nicht
    geraten - sie führt zurück auf ``im Einsatz``, und die Zelle fällt beim
    Lesen auf, weil dort etwas anderes als ein Schuljahr steht.
    """
    if zeile is None:
        return PLANUNG_IM_EINSATZ
    try:
        jetzt = schuljahr_zahl(schuljahr)
    except UngueltigesSchuljahr:
        return PLANUNG_IM_EINSATZ

    def jahr(angabe: str) -> int | None:
        try:
            return schuljahr_zahl(angabe)
        except UngueltigesSchuljahr:
            return None

    ende = jahr(zeile.ausgemustert_nach)
    if ende is not None and ende < jetzt:
        return PLANUNG_AUSGEMUSTERT
    # Vor "läuft aus": ein Buch, das erst später kommt, ist jetzt nicht im
    # Regal - auch wenn schon feststeht, wann es wieder geht.
    beginn = jahr(zeile.eingefuehrt_ab)
    if beginn is not None and beginn > jetzt:
        return PLANUNG_GEPLANT
    return PLANUNG_LAEUFT_AUS if ende is not None else PLANUNG_IM_EINSATZ


def planungs_zusatz(zeile: Planungszeile | None, schuljahr: str) -> str:
    """Was in der Bücherliste in Klammern hinter dem Jahrgang steht.

    „ab …“, solange das Buch dort erst später eingeführt wird, „bis …“, wenn
    es ausläuft oder schon ausgemustert ist. Wird es im selben Schuljahr
    eingeführt und ausgemustert, steht nur dieses Schuljahr da - „ab 2028/2029“
    oder „bis 2028/2029“ allein wäre dann jeweils nur die halbe Wahrheit. Ist
    dieses eine Jahr das laufende Schuljahr, bleibt es bei „bis …“: das Buch
    ist jetzt im Regal, und wichtig ist nur noch, dass es danach geht.
    """
    if zeile is None:
        return ""
    status = planungs_status(zeile, schuljahr)
    try:
        ende: int | None = schuljahr_zahl(zeile.ausgemustert_nach)
        einjaehrig = schuljahr_zahl(zeile.eingefuehrt_ab) == ende
    except UngueltigesSchuljahr:
        ende, einjaehrig = None, False
    if status == PLANUNG_GEPLANT:
        return zeile.ausgemustert_nach if einjaehrig else f"ab {zeile.eingefuehrt_ab}"
    if status not in (PLANUNG_LAEUFT_AUS, PLANUNG_AUSGEMUSTERT):
        return ""
    if einjaehrig and ende != schuljahr_zahl(schuljahr):
        return zeile.ausgemustert_nach
    return f"bis {zeile.ausgemustert_nach}"


# Die beiden Status, bei denen das Buch in **diesem** Schuljahr im Regal steht.
# "läuft aus" gehört dazu: ausgemustert wird nach dem angegebenen Schuljahr,
# also ist es dieses Jahr noch da.
_ANWESEND = frozenset({PLANUNG_IM_EINSATZ, PLANUNG_LAEUFT_AUS})


def wirkt_im_schuljahr(zeile: Planungszeile | None, schuljahr: str) -> bool:
    """Steht das Buch in diesem Schuljahr in diesem Fach und Jahrgang im Regal?

    Das ist die Frage, an der die Bestätigung der Fachkonferenzleitung hängt:
    eine Änderung, die nur ein künftiges Schuljahr betrifft ("wird nach
    2029/2030 ausgemustert"), ändert nichts an der Liste, die bestätigt wurde -
    eine, die das laufende Schuljahr betrifft, schon (:func:`verfallsgruende`).
    """
    return planungs_status(zeile, schuljahr) in _ANWESEND


def endet_mit_vorjahr(zeile: Planungszeile | None, schuljahr: str) -> bool:
    """Wurde diese Zeile genau nach dem Vorjahr ausgemustert, also zu diesem Schuljahr?"""
    if zeile is None:
        return False
    try:
        return schuljahr_zahl(zeile.ausgemustert_nach) == schuljahr_zahl(schuljahr) - 1
    except UngueltigesSchuljahr:
        return False
