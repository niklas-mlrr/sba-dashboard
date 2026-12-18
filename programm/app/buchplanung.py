"""Die Buchplanung von der Seite der Anwendung aus.

Die Regeln und die Dateistruktur stehen in ``buecherlisten/planung/`` - das
Paket weiß nichts von HTTP, von Einstellungen und von Sperren, und es liegt
unter ``buecherlisten/``, weil die Buchplanung keinen eigenen Reiter hat:
eingetragen wird in den Bücherlisten-Seiten. Dieses Modul verbindet beides:

* **Wo die Datei liegt** - im Ordner der Bestandsmappe, je Schuljahr eine
  eigene (``app/settings.py``, ``buchplanung_pfad``).
* **Anlegen** - auf einem von drei Wegen (Vorgabe vom 2026-12-04): als Kopie
  der Vorjahresdatei, aus den Bücherlisten dieses Schuljahrs oder aus denen
  des Vorjahrs (``buecherlisten/planung/anlegen.py``).
* **Abgleichen** - beide Schuljahre aus IServ holen, mit dem Eingetragenen
  zusammenführen und schreiben.
* **Eintragen** - Fachbestätigung, Planung, Rücklage, Anträge; jedes Mal mit
  derselben Kette wie der Schreibpfad der Bestandsmappe: Schloss,
  ``mtime``-Vergleich, atomar speichern, Sicherung. Warum es diese Kette
  braucht, steht in ``docs/architektur.md``; hier steht nur, dass sie auch für
  diese Datei gilt. Eine zweite, laxere Fassung wäre genau die Drift, gegen
  die sie angetreten ist.

Gelesen wird **aus der Datei**, nicht aus IServ. Die Datei ist der
festgehaltene Arbeitsstand eines Schuljahres; IServ kommt nur beim Abgleich
dazu. Genau deshalb ist sie auch dann noch brauchbar, wenn das Dashboard
gerade nicht läuft.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from buecherlisten.core.daten import UnbekanntesSchuljahr, vorjahr_kennung
from buecherlisten.planung import (
    FACH_BESTAETIGT,
    WEG_ISERV,
    Buchplanung,
    Buchreiheneingabe,
    Fachangabe,
    Jahresstand,
    Jahrgangseingabe,
    Kandidat,
    MappeUnlesbar,
    Ruecklageneingabe,
    UnbekanntesBuch,
    UngueltigeAuswahl,
    UngueltigeEingabe,
    Wahlregel,
    aendert_verfuegbarkeit,
    bestaetige_fach,
    entscheide_antrag,
    ersetze_isbn,
    fach_status,
    frueheste_kennungen,
    fuege_buch_hinzu,
    halte_bestaetigung,
    jahresstand,
    kandidaten,
    kopiere_vorjahr,
    lade_schnappschuss,
    lade_verlauf,
    lies_mappe,
    neue_mappe,
    plane_aus_iserv,
    schreibe_mappe,
    sende_faecher,
    setze_buchplanung,
    setze_buchreihe,
    setze_fachangabe,
    setze_faecher,
    setze_planung,
    setze_ruecklage,
    setze_verfuegbarkeit,
    verbinde_fortlaufende,
    verfallsgruende,
    wende_verfuegbarkeit_an,
    zusammenfuehren,
)
from buecherlisten.planung.laden import AusleiheClient

from .ablage import Datei, buchplanung_datei
from .anlegevorschlag import anlegekontext, faecher_mit_buch, fehlende_angaben, kopiekontext
from .buecherlisten import Liste, lade_buecherlisten
from .excel import (
    Dateizustand,
    ExcelFehlt,
    UngueltigeAenderung,
    pruefe_dateiversion,
    validiere_mtime,
)
from .planungsstand import (
    EintragStand,
    FachStand,
    VerlagStand,
    eintrag_stand,
    fach_stand,
    verlag_stand,
)
from .settings import Einstellungen


@dataclass(frozen=True)
class Stand:
    """Der Stand samt der Version, die der Browser zurückschicken muss."""

    planung: Buchplanung
    datei: Datei
    zustand: Dateizustand


def _datei(einstellungen: Einstellungen, schuljahr: str) -> Datei:
    datei = buchplanung_datei(einstellungen, schuljahr)
    if datei is None:
        raise ExcelFehlt(
            "Es ist kein Ordner für die Buchplanungs-Datei bekannt. Bitte zuerst im "
            "Programmfenster den Ordner der Bestandsmappe einstellen."
        )
    return datei


def im_schuljahr(stand: Buchplanung, schuljahr: str) -> Buchplanung:
    """Der Stand, gerechnet für das Schuljahr, zu dem die Datei gehört.

    Das ist das Schuljahr im Dateinamen - das, für das sie geöffnet wurde
    und gegen dessen Bücherlisten in IServ verglichen wird (Vorgabe vom
    2026-12-04: der Vergleich geht immer gegen das zugehörige Schuljahr).
    Steht im Blatt „Info“ ein anderes, etwa weil jemand die Datei im
    Explorer kopiert und umbenannt hat, gilt das des Namens; das nächste
    Speichern schreibt es so in die Datei.
    """
    if stand.schuljahr != schuljahr:
        try:
            vorjahr = vorjahr_kennung(schuljahr)
        except UnbekanntesSchuljahr:
            vorjahr = stand.vorjahr
        stand = replace(stand, schuljahr=schuljahr, vorjahr=vorjahr)
    # Erscheinen und Auslaufen beim Verlag wirken schon beim Lesen: ein Eintrag
    # in Excel gilt so sofort, und jeder Vergleich vor dem Speichern sieht den
    # Stand, den auch die Seite gezeigt hat.
    return wende_verfuegbarkeit_an(stand)


def lies(einstellungen: Einstellungen, schuljahr: str) -> Stand | None:
    """Der Stand dieses Schuljahrs - oder ``None``, solange es die Datei nicht gibt.

    ``None`` ist kein Fehler, sondern der Zustand vor dem ersten Abgleich: die
    Seite zeigt dann den Knopf und sonst nichts.
    """
    datei = _datei(einstellungen, schuljahr)
    if not datei.gibt_es():
        return None
    # Ohne Schloss: Lesen soll auch dann gehen, wenn die Datei gerade in Excel
    # offen ist - dieselbe Entscheidung wie bei der Mehrjahresbände-Übersicht.
    planung = lies_mappe(datei.lade(nur_werte=True))
    return Stand(planung=im_schuljahr(planung, schuljahr), datei=datei,
                 zustand=datei.zustand())


def gleiche_ab(
    client: AusleiheClient,
    einstellungen: Einstellungen,
    *,
    schuljahr: str | None = None,
    vorjahr: str | None = None,
) -> Stand:
    """Holt beide Schuljahre aus IServ und schreibt die Datei neu.

    Überschrieben werden nur die Angaben **aus** IServ - Titel, Verlag, Fächer,
    Jahrgänge, Preise. Alles von Hand Eingetragene bleibt, solange sein
    Schlüssel noch existiert; was wegfällt, steht als Warnung im Blatt "Info".

    Bewusst ohne ``mtime``: der Abgleich ist kein Eintragen in eine bekannte
    Fassung, sondern das Nachziehen des Stands aus IServ. Das Schloss schützt
    trotzdem vor gleichzeitigem Schreiben.
    """
    try:
        schnappschuss = lade_schnappschuss(client, schuljahr=schuljahr, vorjahr=vorjahr)
    except UnbekanntesSchuljahr as exc:
        raise UngueltigeAenderung(str(exc)) from exc

    datei = _datei(einstellungen, schnappschuss.schuljahr)
    if not datei.gibt_es():
        stand = verbinde_fortlaufende(zusammenfuehren(None, schnappschuss))
        wb = neue_mappe()
        schreibe_mappe(wb, stand)
        datei.lege_an(wb)
        return Stand(planung=stand, datei=datei, zustand=datei.zustand())

    with datei.sperren():
        wb = datei.lade()
        try:
            vorher = lies_mappe(wb)
        except MappeUnlesbar:
            # Eine Datei, die nicht nach Buchplanung aussieht, wird nicht
            # heimlich überschrieben - aber ihre Blätter werden neu geschrieben,
            # und was darin stand, war ohnehin nicht lesbar. Deshalb: von vorn.
            vorher = None
        stand = wende_verfuegbarkeit_an(
            verbinde_fortlaufende(zusammenfuehren(vorher, schnappschuss)))
        schreibe_mappe(wb, stand)
        datei.speichere(wb, backups_behalten=einstellungen.backups_behalten)
    return Stand(planung=stand, datei=datei, zustand=datei.zustand())


# ── Anlegen ──────────────────────────────────────────────────────────────────


def pruefe_ohne_datei(einstellungen: Einstellungen, schuljahr: str) -> Datei:
    """Die neue Datei - oder ein Fehler, wenn es sie schon gibt.

    Vor dem Holen aus IServ gerufen: wer eine Datei hat, soll nicht erst ein
    Dutzend Anfragen und die Frage nach Fach und Jahrgang abwarten müssen.
    """
    datei = _datei(einstellungen, schuljahr)
    if datei.gibt_es():
        raise UngueltigeAenderung(
            f"Für {schuljahr} gibt es schon eine Planungsdatei ({datei.name}). "
            "Angelegt wird nur, wo noch keine ist."
        )
    return datei


def _neue_datei(einstellungen: Einstellungen, stand: Buchplanung) -> Stand:
    """Schreibt eine neue Planungsdatei - nie über eine, die es schon gibt."""
    datei = pruefe_ohne_datei(einstellungen, stand.schuljahr)
    stand = verbinde_fortlaufende(stand)
    wb = neue_mappe()
    schreibe_mappe(wb, stand)
    datei.lege_an(wb)
    return Stand(planung=stand, datei=datei, zustand=datei.zustand())


def _kopie(einstellungen: Einstellungen, schuljahr: str, *, abgelehnte_mitnehmen: bool,
           heute: date) -> Buchplanung:
    """Weg 1: die Datei des Vorjahrs, ohne was vor zwei Jahren ganz ausgemustert wurde."""
    try:
        vorjahr = vorjahr_kennung(schuljahr)
    except UnbekanntesSchuljahr as exc:
        raise UngueltigeAenderung(str(exc)) from exc
    alt = lies(einstellungen, vorjahr)
    if alt is None:
        raise UngueltigeAenderung(
            f"Für das Vorjahr {vorjahr} gibt es keine Planungsdatei, die sich kopieren ließe."
        )
    return kopiere_vorjahr(alt.planung, schuljahr=schuljahr,
                           abgelehnte_mitnehmen=abgelehnte_mitnehmen, heute=heute)


def faecher_zur_kopie(einstellungen: Einstellungen, schuljahr: str, *,
                      abgelehnte_mitnehmen: bool) -> dict[str, Any]:
    """Weg 1, erster Teil: Fächer und Wahlregeln des Vorjahrs zum Bestätigen.

    Geschrieben wird noch nichts. Die Kopie entsteht beim zweiten Teil neu aus
    der Datei des Vorjahrs - sie ist ein Lesen, kein Abruf aus IServ, und muss
    darum nicht zwischen den Anfragen gehalten werden.
    """
    return kopiekontext(_kopie(einstellungen, schuljahr,
                               abgelehnte_mitnehmen=abgelehnte_mitnehmen, heute=date.today()))


def lege_als_kopie_an(einstellungen: Einstellungen, schuljahr: str, *,
                      abgelehnte_mitnehmen: bool, angaben: Sequence[Fachangabe],
                      regeln: Sequence[Wahlregel], jahrgaenge: Sequence[int] | None = None,
                      heute: date | None = None) -> Stand:
    """Weg 1, zweiter Teil: die Kopie mit den bestätigten Fächern und Wahlregeln."""
    stand = _kopie(einstellungen, schuljahr, abgelehnte_mitnehmen=abgelehnte_mitnehmen,
                   heute=heute or date.today())
    return _neue_datei(einstellungen, _mit_faechern(stand, angaben, regeln, jahrgaenge))


def _mit_faechern(stand: Buchplanung, angaben: Sequence[Fachangabe],
                  regeln: Sequence[Wahlregel], jahrgaenge: Sequence[int] | None) -> Buchplanung:
    """Die neue Datei mit den Fächern und Regeln aus dem Menü - geprüft wie in
    „Fächer bearbeiten“, und jedes Fach mit Kürzel und Kürzel der Leitung."""
    fehlt = fehlende_angaben(faecher_mit_buch(stand), angaben)
    if fehlt:
        raise UngueltigeAenderung(" ".join(fehlt))
    try:
        return setze_faecher(stand, angaben=angaben, regeln=regeln, jahrgaenge=jahrgaenge)
    except UngueltigeEingabe as exc:
        raise UngueltigeAenderung(str(exc)) from exc


@dataclass(frozen=True)
class Vorschau:
    """Was für die Wege 2 und 3 aus IServ geholt wurde - bis die Auswahl kommt.

    ``kandidaten`` sind alle Bücher der neuen Datei; gefragt wird nach denen
    mit ``braucht_auswahl``. ``listen`` sind die Jahrgangslisten, aus denen
    die Datei entsteht, samt Grundpaket und Wahlbereichen: aus ihnen kommen
    die Vorschläge für ``Fächer`` und ``Wahlregeln`` (``app/anlegevorschlag.py``).
    """

    schuljahr: str
    weg: str
    verlauf: tuple[Jahresstand, ...]
    kandidaten: tuple[Kandidat, ...]
    vorjahresplanung: Buchplanung | None
    listen: tuple[Liste, ...] = ()

    @property
    def fragen(self) -> tuple[Kandidat, ...]:
        return tuple(k for k in self.kandidaten if k.braucht_auswahl)


def lade_vorschau(client: AusleiheClient, einstellungen: Einstellungen, schuljahr: str,
                  weg: str, bekannte: Sequence[str] = ()) -> Vorschau:
    """Weg 2 und 3, erster Teil: die Bücherlisten und der Rückblick aus IServ.

    Weg 2 (``iserv``) nimmt die Listen von ``schuljahr`` selbst, Weg 3 die
    des Vorjahrs. ``bekannte`` sind die Kennungen, die IServ kennt - bis zum
    ältesten wird zurückgeschaut (:func:`lade_verlauf`).
    """
    try:
        basis = schuljahr if weg == WEG_ISERV else vorjahr_kennung(schuljahr)
        vorjahr = vorjahr_kennung(schuljahr)
    except UnbekanntesSchuljahr as exc:
        raise UngueltigeAenderung(str(exc)) from exc
    gemerkt = _GemerkterClient(client)
    verlauf = lade_verlauf(lambda kennung: jahresstand(gemerkt, kennung),
                           frueheste_kennungen(basis, bekannte))
    if not verlauf:
        raise UngueltigeAenderung(
            f"In IServ gibt es für {basis} keine Bücherlisten, aus denen die Datei "
            "entstehen könnte."
        )
    try:
        vorher = lies(einstellungen, vorjahr)
    except MappeUnlesbar:
        vorher = None
    vorjahresplanung = vorher.planung if vorher else None
    return Vorschau(schuljahr=schuljahr, weg=weg, verlauf=verlauf,
                    kandidaten=kandidaten(verlauf, mit_ausmusterungen=weg == WEG_ISERV,
                                          vorjahresplanung=vorjahresplanung),
                    vorjahresplanung=vorjahresplanung,
                    listen=lade_buecherlisten(gemerkt, schuljahr_id=basis).listen)


class _GemerkteSchuljahre:
    """Die Schuljahre eines Clients; die Bücherlisten je nur einmal geholt."""

    def __init__(self, schuljahre: Any) -> None:
        self._schuljahre = schuljahre
        self._gemerkt: dict[tuple[Any, ...], Any] = {}

    def _einmal(self, name: str, *argumente: Any) -> Any:
        schluessel = (name, *argumente)
        if schluessel not in self._gemerkt:
            self._gemerkt[schluessel] = getattr(self._schuljahre, name)(*argumente)
        return self._gemerkt[schluessel]

    def get_current(self) -> dict:
        return self._schuljahre.get_current()

    def get_by_id(self, schoolyear_id: str) -> dict:
        return self._einmal("get_by_id", schoolyear_id)

    def get_booklists(self, schoolyear_id: str) -> list[dict]:
        return self._einmal("get_booklists", schoolyear_id)

    def get_booklist(self, schoolyear_id: str, booklist_id: int) -> dict:
        return self._einmal("get_booklist", schoolyear_id, booklist_id)


class _GemerkterClient:
    """Für das Anlegen: Rückblick und Wahlbereiche lesen dieselben Listen,
    IServ wird je Liste einmal gefragt."""

    def __init__(self, client: AusleiheClient) -> None:
        self.schoolyears = _GemerkteSchuljahre(client.schoolyears)


def _geplant(vorschau: Vorschau, auswahl: Mapping[str, Sequence[tuple[str, int]]],
             heute: date) -> Buchplanung:
    try:
        return plane_aus_iserv(
            vorschau.verlauf, schuljahr=vorschau.schuljahr,
            mit_ausmusterungen=vorschau.weg == WEG_ISERV, auswahl=auswahl,
            heute=heute, vorjahresplanung=vorschau.vorjahresplanung)
    except UngueltigeAuswahl as exc:
        raise UngueltigeAenderung(str(exc)) from exc


def faecher_zum_anlegen(vorschau: Vorschau,
                        auswahl: Mapping[str, Sequence[tuple[str, int]]]) -> dict[str, Any]:
    """Weg 2 und 3, zweiter Teil: mit der Auswahl von Fach und Jahrgang die
    Vorschläge für ``Fächer`` und ``Wahlregeln`` (``anlegekontext``)."""
    return anlegekontext(vorschau.listen, _geplant(vorschau, auswahl, date.today()),
                         vorschau.vorjahresplanung)


def lege_aus_iserv_an(einstellungen: Einstellungen, vorschau: Vorschau,
                      auswahl: Mapping[str, Sequence[tuple[str, int]]],
                      angaben: Sequence[Fachangabe], regeln: Sequence[Wahlregel],
                      jahrgaenge: Sequence[int] | None = None,
                      heute: date | None = None) -> Stand:
    """Weg 2 und 3, dritter Teil: mit Auswahl, Fächern und Wahlregeln schreiben.

    Jedes Fach braucht sein Kürzel und das der Fachkonferenzleitung; Fächer
    und Regeln müssen zusammen stimmen wie in „Fächer bearbeiten“
    (``setze_faecher``). ``jahrgaenge`` sind die Spalten, wie das Menü sie
    zeigt; ohne die Jahrgänge der Listen. Sonst wird nichts geschrieben.
    """
    stand = _geplant(vorschau, auswahl, heute or date.today())
    if jahrgaenge is None:
        jahrgaenge = anlegekontext(vorschau.listen, stand, vorschau.vorjahresplanung)["jahrgaenge"]
    return _neue_datei(einstellungen, _mit_faechern(stand, angaben, regeln, jahrgaenge))


@dataclass(frozen=True)
class Eintrag:
    """Der Eintrag, den ein Menü ändert - so, wie es ihn beim Öffnen gesehen hat.

    ``vorher`` ist der Schnappschuss aus der Seite, ``stand_von`` rechnet
    denselben aus der Datei (``app/planungsstand.py``). Mit einem ``Eintrag``
    zählt nicht mehr, ob sich die **Datei** geändert hat (``mtime``), sondern
    nur, ob sich **dieser Eintrag** geändert hat: was zwei Leute an zwei
    Büchern tun, stört sich nicht (Entscheidung 2026-10-30).
    """

    vorher: Any
    stand_von: Callable[[Buchplanung], EintragStand | FachStand | VerlagStand | None]


class EintragGeaendert(Exception):
    """Der Eintrag steht nicht mehr so in der Datei, wie das Menü ihn gesehen hat.

    ``aktuell`` ist der Schnappschuss von jetzt: der Browser legt ihn neben
    die Eingabe und lässt wählen, was bleibt.
    """

    def __init__(self, aktuell: EintragStand | FachStand | VerlagStand | None) -> None:
        super().__init__("Dieser Eintrag wurde inzwischen geändert.")
        self.aktuell = aktuell


class BestaetigungVerfaellt(Exception):
    """Die Eintragung würde die Bestätigung einer Fachliste kosten - und das ist
    noch nicht bestätigt (``verfall_ok``). ``gruende`` nennt, woran es liegt."""

    def __init__(self, gruende: Sequence[str]) -> None:
        super().__init__("Die Bestätigung der Liste würde verfallen.")
        self.gruende = tuple(gruende)


def _aendere(
    einstellungen: Einstellungen,
    schuljahr: str,
    mtime: float | None,
    aenderung: Callable[[Buchplanung], Buchplanung],
    *,
    eintrag: Eintrag | None = None,
    verfall_fach: str | None = None,
    verfall_ok: bool = True,
) -> Stand:
    """Die gemeinsame Kette jeder Eintragung: sperren, prüfen, ändern, sichern.

    Sie steht **einmal** hier und nicht fünfmal in den Routen: Preis,
    Sammelbestätigung, Fachbestätigung, Planung und Rücklage unterscheiden sich
    nur in der Funktion, die den Stand umbaut.

    Geprüft wird entweder die ganze Datei (``mtime``) oder, mit ``eintrag``,
    nur der Eintrag, den das Menü ändert. Mit ``verfall_fach`` und ohne
    ``verfall_ok`` wird nicht geschrieben, wenn die Eintragung die Bestätigung
    dieser Fachliste kosten würde - der Browser fragt erst nach.
    """
    datei = _datei(einstellungen, schuljahr)
    if not datei.gibt_es():
        raise ExcelFehlt(
            "Für dieses Schuljahr gibt es noch keine Buchplanungs-Datei. Bitte zuerst "
            "die Planungsdatei anlegen."
        )
    erwartet = validiere_mtime(mtime) if eintrag is None else None

    with datei.sperren():
        zustand = datei.zustand()
        if erwartet is not None:
            pruefe_dateiversion(zustand, erwartet)
        wb = datei.lade()
        try:
            vorher = im_schuljahr(lies_mappe(wb), schuljahr)
        except MappeUnlesbar as exc:
            raise UngueltigeAenderung(str(exc)) from exc
        if eintrag is not None:
            aktuell = eintrag.stand_von(vorher)
            if aktuell != eintrag.vorher:
                raise EintragGeaendert(aktuell)
        try:
            nachher = aenderung(vorher)
        except (UnbekanntesBuch, UngueltigeEingabe) as exc:
            raise UngueltigeAenderung(str(exc)) from exc
        # Lückenlos anschließende Zeilen mit gleichem „leihbar“ sind eine.
        nachher = verbinde_fortlaufende(nachher)
        # Was der Verlag über Erscheinen und Auslaufen sagt, gilt auch für das
        # eben Eingetragene - etwa eine Einführung vor dem Erscheinen.
        nachher = wende_verfuegbarkeit_an(nachher)
        if (verfall_fach is not None and not verfall_ok
                and fach_status(vorher, verfall_fach).status == FACH_BESTAETIGT):
            gruende = verfallsgruende(vorher, nachher, verfall_fach)
            if gruende:
                raise BestaetigungVerfaellt(gruende)
        # Jede Fachliste ist danach ganz oder gar nicht bestätigt.
        nachher = halte_bestaetigung(vorher, nachher)
        schreibe_mappe(wb, nachher)
        datei.speichere(wb, backups_behalten=einstellungen.backups_behalten)
    return Stand(planung=nachher, datei=datei, zustand=datei.zustand())


def schreibe_fachbestaetigung(
    einstellungen: Einstellungen, *, schuljahr: str, fach: str, kuerzel: str,
    datum: date | None, mtime: float | None, vorher: Any = None,
) -> tuple[Stand, int]:
    """Setzt Kürzel und Datum der Fachkonferenzleitung in alle Zeilen des Fachs.

    Mit ``vorher`` (dem Schnappschuss der Kopfmenüs) zählt nur, ob sich die
    Bestätigung dieses Fachs inzwischen geändert hat.
    """
    gezaehlt = 0

    def aenderung(stand: Buchplanung) -> Buchplanung:
        nonlocal gezaehlt
        neu, gezaehlt = bestaetige_fach(stand, fach=fach, kuerzel=kuerzel, datum=datum)
        return neu

    eintrag = None if vorher is None else Eintrag(
        vorher=vorher, stand_von=lambda stand: fach_stand(stand, fach))
    return _aendere(einstellungen, schuljahr, mtime, aenderung, eintrag=eintrag), gezaehlt


def schreibe_gesendet(
    einstellungen: Einstellungen, *, schuljahr: str, faecher: Sequence[str],
    abgabe: date | None, heute: date | None = None,
) -> tuple[Stand, list[str], dict[str, str]]:
    """Setzt gedruckte Fächer auf „Warten auf Rücklauf“ (Vorgabe vom 2026-12-02).

    Läuft nach dem Erzeugen des PDFs und ändert keinen Eintrag, den ein Menü
    gesehen hätte - deshalb ohne ``mtime`` (wie „Buchreihe hinzufügen“). Zurück
    kommen die gesetzten Fächer und, je übersprungenem, der Grund
    (:func:`~buecherlisten.planung.sende_faecher`).
    """
    ergebnis: list[tuple[list[str], dict[str, str]]] = []

    def aenderung(stand: Buchplanung) -> Buchplanung:
        neu, gesetzt, uebersprungen = sende_faecher(
            stand, faecher=faecher, abgabe=abgabe, heute=heute or date.today())
        ergebnis.append((gesetzt, uebersprungen))
        return neu

    stand = _aendere(einstellungen, schuljahr, None, aenderung,
                     eintrag=Eintrag(vorher=None, stand_von=lambda _stand: None))
    gesetzt, uebersprungen = ergebnis[-1]
    return stand, gesetzt, uebersprungen


def schreibe_planung(
    einstellungen: Einstellungen, *, schuljahr: str, isbn: str, fach: str, jahrgang: int,
    eingefuehrt_ab: str = "", ausgemustert_nach: str = "", kuerzel: str = "",
    datum: date | None = None, bemerkung_einfuehrung: str = "",
    bemerkung_ausmusterung: str = "", leihbar: bool | None = None,
    mtime: float | None,
) -> Stand:
    """Trägt die Zeile eines Buchs in **einem** Fach und Jahrgang ein."""
    return _aendere(einstellungen, schuljahr, mtime, lambda stand: setze_planung(
        stand, isbn=isbn, fach=fach, jahrgang=jahrgang, eingefuehrt_ab=eingefuehrt_ab,
        ausgemustert_nach=ausgemustert_nach, kuerzel=kuerzel, datum=datum,
        bemerkung_einfuehrung=bemerkung_einfuehrung,
        bemerkung_ausmusterung=bemerkung_ausmusterung, leihbar=leihbar,
    ))


def schreibe_buchplanung(
    einstellungen: Einstellungen, *, schuljahr: str, isbn: str, fach: str,
    zeilen: Sequence[Jahrgangseingabe], ruecklage: Ruecklageneingabe | None = None,
    buchreihe: Buchreiheneingabe | None = None,
    mtime: float | None, vorher: Any = None, verfall_ok: bool = True,
) -> Stand:
    """Alles, was das Planungsmenü eines Buchs einträgt - in **einem** Schreibvorgang.

    Das Menü kennt nur Speichern und Abbrechen; ein halb geschriebener Stand
    wäre genau das, was die Sperre und der ``mtime``-Vergleich sonst verhindern.
    Mit ``vorher`` zählt nur, ob sich dieser Eintrag geändert hat
    (:class:`Eintrag`); ohne ``verfall_ok`` fragt eine Eintragung, die die
    Bestätigung des Fachs kostet, erst nach (:class:`BestaetigungVerfaellt`).
    """
    def aenderung(stand: Buchplanung) -> Buchplanung:
        if buchreihe is not None:
            stand = setze_buchreihe(stand, isbn=isbn, eingabe=buchreihe)
        stand = setze_buchplanung(
            stand, isbn=isbn, fach=fach, zeilen=zeilen, ruecklage=ruecklage,
        )
        # Zuletzt die ISBN: nachgetragen („ISBN folgt“) oder korrigiert.
        if buchreihe is not None and (buchreihe.isbn or "").strip():
            stand = ersetze_isbn(stand, alt=isbn, neu=buchreihe.isbn or "")
        return stand

    eintrag = None if vorher is None else Eintrag(
        vorher=vorher, stand_von=lambda stand: eintrag_stand(stand, isbn, fach))
    return _aendere(einstellungen, schuljahr, mtime, aenderung, eintrag=eintrag,
                    verfall_fach=fach, verfall_ok=verfall_ok)


def schreibe_verlagsmenue(
    einstellungen: Einstellungen, *, schuljahr: str, isbn: str,
    buchreihe: Buchreiheneingabe, ab: str, nach: str, signatur: Callable[[], str],
    mtime: float | None, vorher: Any = None, heute: date | None = None,
) -> Stand:
    """Das Buchmenü der Verlags-Ansicht: die Buchreihe und ihre Verfügbarkeit.

    Erscheinen und Auslaufen gelten für jede Zeile des Buchs, über alle Fächer
    (``buecherlisten/planung/verfuegbarkeit.py``). ``signatur`` wird nur
    gefragt, wenn sich eines davon ändert - dann braucht es die IServ-Anmeldung,
    wie das Entscheiden eines Antrags. Gefragt wird nicht, ob eine Bestätigung
    verfällt: der Verlag hat keine Liste. Ändert sich dadurch die Liste eines
    Fachs in diesem Schuljahr, verfällt dort Bestätigung oder Warten auf
    Rücklauf ohne Rückfrage (``halte_bestaetigung``).
    """
    def aenderung(stand: Buchplanung) -> Buchplanung:
        stand = setze_buchreihe(stand, isbn=isbn, eingabe=buchreihe)
        if aendert_verfuegbarkeit(stand, isbn, ab, nach):
            stand = setze_verfuegbarkeit(stand, isbn=isbn, ab=ab, nach=nach,
                                         signatur=signatur(), heute=heute or date.today())
        if (buchreihe.isbn or "").strip():
            stand = ersetze_isbn(stand, alt=isbn, neu=buchreihe.isbn or "")
        return stand

    eintrag = None if vorher is None else Eintrag(
        vorher=vorher, stand_von=lambda stand: verlag_stand(stand, isbn))
    return _aendere(einstellungen, schuljahr, mtime, aenderung, eintrag=eintrag)


def schreibe_neues_buch(
    einstellungen: Einstellungen, *, schuljahr: str, isbn: str, fach: str,
    buchreihe: Buchreiheneingabe, zeilen: Sequence[Jahrgangseingabe], mtime: float | None,
    verfall_ok: bool = True, ohne_mtime: bool = False,
) -> Stand:
    """Nimmt ein Buch in die Liste eines Fachs auf - aus einem anderen Fach oder neu.

    ``ohne_mtime``: das Menü „Buchreihe hinzufügen“ ändert keinen bestehenden
    Eintrag, also gibt es auch keinen, der sich inzwischen geändert haben
    könnte. Steht das Buch schon im Fach, sagt :func:`fuege_buch_hinzu` das.
    """
    eintrag = Eintrag(vorher=None, stand_von=lambda stand: None) if ohne_mtime else None
    return _aendere(einstellungen, schuljahr, mtime, lambda stand: fuege_buch_hinzu(
        stand, isbn=isbn, fach=fach, buchreihe=buchreihe, zeilen=zeilen,
    ), eintrag=eintrag, verfall_fach=fach, verfall_ok=verfall_ok)


def schreibe_faecher(
    einstellungen: Einstellungen, *, schuljahr: str, angaben: Sequence[Fachangabe],
    regeln: Sequence[Wahlregel], vorhandene: Sequence[str] = (),
    jahrgaenge: Sequence[int] | None = None, umbenannt: Sequence[tuple[str, str]] = (),
    pflicht: Sequence[str] = (), mtime: float | None,
) -> Stand:
    """„Fächer bearbeiten“ in der Fach-Übersicht: beide Blätter als Ganzes.

    Geprüft wird die ganze Datei (``mtime``): das Menü zeigt jedes Fach und
    jede Regel, und was inzwischen jemand anderes eingetragen hat, wäre sonst
    überschrieben. ``umbenannt``: (alter Name, neuer Name) je umbenanntes Fach.
    ``pflicht``: Fächer, die Kürzel und Kürzel der Leitung brauchen (vor dem Druck).
    """
    return _aendere(einstellungen, schuljahr, mtime, lambda stand: setze_faecher(
        stand, angaben=angaben, regeln=regeln, vorhandene=vorhandene, jahrgaenge=jahrgaenge,
        umbenannt=umbenannt, pflicht=pflicht))


def schreibe_fachangabe(
    einstellungen: Einstellungen, *, schuljahr: str, fach: str, angabe: Fachangabe,
    regeln: Sequence[Wahlregel], vorhandene: Sequence[str] = (), mtime: float | None,
) -> Stand:
    """„Fach bearbeiten“ auf der Fach-Seite: die Zeile des Fachs und seine Regeln.

    ``vorhandene``: die Fächer aus IServ - eines davon darf in der Datei noch fehlen.
    """
    return _aendere(einstellungen, schuljahr, mtime, lambda stand: setze_fachangabe(
        stand, fach=fach, angabe=angabe, regeln=regeln, vorhandene=vorhandene))


def schreibe_antrag(
    einstellungen: Einstellungen, *, schuljahr: str, isbn: str, fach: str, jahrgang: int,
    art: str, ergebnis: str | None, signatur: str = "", datum: date | None = None,
    begruendung: str | None = None, eingefuehrt_ab: str | None = None, mtime: float | None,
) -> Stand:
    """Genehmigt oder lehnt eine Einführung oder Ausmusterung ab - die Änderungsliste."""
    return _aendere(einstellungen, schuljahr, mtime, lambda stand: entscheide_antrag(
        stand, isbn=isbn, fach=fach, jahrgang=jahrgang, art=art, ergebnis=ergebnis,
        signatur=signatur, datum=datum, begruendung=begruendung, eingefuehrt_ab=eingefuehrt_ab,
    ))


def schreibe_ruecklage(
    einstellungen: Einstellungen, *, schuljahr: str, isbn: str, fach: str,
    anzahl: int | None, status: str = "", kuerzel: str = "", datum: date | None = None,
    bemerkung: str = "", mtime: float | None,
) -> Stand:
    """Hält fest, wie viele Exemplare eine Fachschaft behalten möchte."""
    return _aendere(einstellungen, schuljahr, mtime, lambda stand: setze_ruecklage(
        stand, isbn=isbn, fach=fach, anzahl=anzahl, status=status, kuerzel=kuerzel,
        datum=datum, bemerkung=bemerkung,
    ))
