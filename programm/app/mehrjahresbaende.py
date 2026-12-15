"""Der Reiter „Mehrjahresbände" von der Seite der Anwendung aus.

Die Regeln und die Dateistruktur stehen in ``mehrjahresbaende/core/`` - das
Paket liegt neben ``bestand/`` und ``buecherlisten/`` und weiß nichts von
HTTP, von Einstellungen und von Sperren. Dieses Modul verbindet beides:

* **Wo die Datei liegt** - im Ordner der Bestandsmappe, denn dort sucht sie
  jeder, der das Dashboard nicht hat (``app/settings.py``).
* **Erzeugen** - beide Schuljahre aus IServ holen, die Aufgabenfelder aus dem
  Blatt „Fächer“ der Planungsdatei des neuen Schuljahrs, dann rechnen und
  schreiben.
* **Eine Marke ändern** - mit derselben Kette wie der Schreibpfad der
  Bestandsmappe: Schloss, ``mtime``-Vergleich, atomar speichern, Sicherung.
  Warum es diese Kette braucht, steht in ``docs/architektur.md``; hier steht
  nur, dass sie auch für diese Datei gilt. Eine zweite, laxere Fassung wäre
  genau die Drift, gegen die sie angetreten ist.

Geladen wird **aus der Datei**, nicht aus IServ: die Übersicht ist eine
Entscheidung, keine Abfrage. Sie ändert sich einmal im Jahr, wird von Hand
nachkorrigiert, und genau der korrigierte Stand soll auf der Seite stehen.
"""
from __future__ import annotations

from dataclasses import dataclass

from mehrjahresbaende.core import (
    MappeUnlesbar,
    Uebersicht,
    erlaubte_marken,
    lade_schuljahr,
    lies_blatt,
    schreibe_blatt,
    setze_marke,
    vergleiche,
    vorjahr_kennung,
)
from mehrjahresbaende.core import (
    blatt as _blatt,
)
from mehrjahresbaende.core.laden import AusleiheClient
from mehrjahresbaende.core.mappe import neue_mappe

from . import buchplanung
from .ablage import Datei, mehrjahresbaende_datei
from .excel import (
    Dateizustand,
    ExcelFehlt,
    UngueltigeAenderung,
    pruefe_dateiversion,
    validiere_mtime,
)
from .faecheransicht import aufgabenfelder
from .settings import Einstellungen

# Was im Warntext steht, wenn die Planungsdatei kein Aufgabenfeld nennt.
_RUECKFALL = "die Spaltenfolge der vorhandenen Datei bleibt, neue Fächer kommen ans Ende"


def aufgabenfelder_aus_planung(einstellungen: Einstellungen, schuljahr: str,
                               warnungen: list[str]) -> dict[str, str]:
    """Fach → Aufgabenfeld aus der Planungsdatei des Schuljahrs; scheitert nie, warnt nur."""
    try:
        stand = buchplanung.lies(einstellungen, schuljahr)
    except Exception as exc:  # noqa: BLE001 - ohne Aufgabenfelder geht es auch
        warnungen.append(f"Warnung: Die Planungsdatei ist nicht lesbar ({exc}) — {_RUECKFALL}.")
        return {}
    zuordnung = aufgabenfelder(stand.planung if stand else None)
    if not zuordnung:
        warnungen.append("Warnung: Die Planungsdatei nennt im Blatt „Fächer“ kein "
                         f"Aufgabenfeld — {_RUECKFALL}.")
    return zuordnung


@dataclass(frozen=True)
class Stand:
    """Die Übersicht samt dem Versionsstand, den der Browser zurückschicken muss."""

    uebersicht: Uebersicht
    datei: Datei
    zustand: Dateizustand


def lies(einstellungen: Einstellungen) -> Stand | None:
    """Die Übersicht aus der Datei - oder ``None``, solange es sie nicht gibt.

    ``None`` ist kein Fehler, sondern der Zustand vor dem ersten Erzeugen: die
    Seite zeigt dann den Knopf und sonst nichts.
    """
    datei = mehrjahresbaende_datei(einstellungen)
    if datei is None or not datei.gibt_es():
        return None
    return Stand(uebersicht=_lies(datei), datei=datei, zustand=datei.zustand())


def _lies(datei: Datei) -> Uebersicht:
    return lies_blatt(_blatt(datei.lade(nur_werte=True)))


def erzeuge(
    client: AusleiheClient,
    einstellungen: Einstellungen,
    *,
    schuljahr: str | None = None,
    vorjahr: str | None = None,
) -> Stand:
    """Holt beide Schuljahre, rechnet die Marken und schreibt die Datei neu.

    Überschreibt dabei **alles**, auch von Hand geänderte Zellen: zwei
    Wahrheiten in einer Datei - hier die gerechnete, dort die nachgebesserte -
    wären nach einem Jahr nicht mehr auseinanderzuhalten. Die Oberfläche fragt
    vorher nach.

    Was erhalten bleibt, ist die **Spaltenfolge** der vorhandenen Datei: wer
    sie kennt, soll seine Fächer wiederfinden.
    """
    datei = mehrjahresbaende_datei(einstellungen, schuljahr)
    if datei is None:
        raise ExcelFehlt(
            "Es ist kein Ordner für die Mehrjahresbände-Datei bekannt. Bitte zuerst im "
            "Programmfenster den Ordner der Bestandsmappe einstellen."
        )

    neu = lade_schuljahr(client, schuljahr)
    alt = lade_schuljahr(client, vorjahr or vorjahr_kennung(neu.kennung))

    warnungen: list[str] = []
    aufgabenfelder = aufgabenfelder_aus_planung(einstellungen, neu.kennung, warnungen)

    bestehende = _lies(datei).spalten if datei.gibt_es() else ()
    uebersicht = vergleiche(
        alt, neu,
        bestehende_spalten=bestehende,
        aufgabenfelder=aufgabenfelder,
        aliase=einstellungen.mehrjahresbaende_fach_aliase,
        warnungen=tuple(warnungen),
    )

    if not datei.gibt_es():
        wb = neue_mappe()
        schreibe_blatt(wb.worksheets[0], uebersicht)
        datei.lege_an(wb)
        return Stand(uebersicht=uebersicht, datei=datei, zustand=datei.zustand())

    with datei.sperren():
        wb = datei.lade()
        schreibe_blatt(_blatt(wb), uebersicht)
        datei.speichere(wb, backups_behalten=einstellungen.backups_behalten)
    return Stand(uebersicht=uebersicht, datei=datei, zustand=datei.zustand())


def schreibe_marke(
    einstellungen: Einstellungen,
    *,
    jahrgang: int,
    fach: str,
    marke: str,
    mtime: float,
) -> tuple[Stand, str]:
    """Setzt genau eine Zelle. Gibt den neuen Stand und den Zellbezug zurück.

    Erlaubt sind die vier festen Marken und die Buchstaben, die **in dieser
    Datei** eine Legendenzeile haben: ein Buchstabe ohne Erklärung wäre für
    jeden, der die Datei ohne das Dashboard öffnet, nicht auflösbar.
    """
    datei = mehrjahresbaende_datei(einstellungen)
    if datei is None or not datei.gibt_es():
        raise ExcelFehlt(
            "Es gibt noch keine Mehrjahresbände-Datei. Bitte zuerst „Aus IServ erzeugen“."
        )
    erwartet = validiere_mtime(mtime)

    with datei.sperren():
        zustand = datei.zustand()
        pruefe_dateiversion(zustand, erwartet)
        wb = datei.lade()
        ws = _blatt(wb)
        vorher = lies_blatt(ws)
        if marke not in erlaubte_marken(vorher):
            raise UngueltigeAenderung(
                f"„{marke}“ ist in dieser Übersicht keine gültige Marke. Erlaubt sind: "
                + ", ".join(eintrag or "(frei)" for eintrag in erlaubte_marken(vorher))
                + "."
            )
        try:
            ref = setze_marke(ws, jahrgang, fach, marke)
        except MappeUnlesbar as exc:
            raise UngueltigeAenderung(str(exc)) from exc
        datei.speichere(wb, backups_behalten=einstellungen.backups_behalten)
        nachher = lies_blatt(ws)

    return Stand(uebersicht=nachher, datei=datei, zustand=datei.zustand()), ref
