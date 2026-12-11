"""Welches Schuljahr die Bücherlisten zeigen - das ausgewählte.

Vorgabe vom 2026-12-04: Rechts neben „Bestand“ steht ein Reiter wie der
Schuljahr-Reiter in IServ. Ein Klick öffnet sofort das Menü „Schuljahr
wechseln“ - aufgebaut wie das in IServ, gesehen am 2026-12-04: je Schuljahr
eine Zeile mit dem Namen aus IServ und darunter „Beginn - Ende“, das neueste
oben, das gewählte blau. Wie in IServ fehlen die archivierten Schuljahre
(``archived_at``). Ganz oben steht zusätzlich das Schuljahr nach dem neuesten
aus IServ, statt mit Datum mit „noch nicht in IServ“: dafür wird die Planung
oft schon begonnen, bevor IServ es anlegt.

Gemerkt wird die Wahl nur, solange das Programm läuft (Vorgabe vom
2026-12-04): nach einem Neustart gilt wieder das laufende Schuljahr in IServ.
Vorerst wirkt sie nur auf die Bücherlisten-Seiten und die Planungsdatei;
Bestand und Mehrjahresbände bleiben beim laufenden.

Kein FastAPI hier - wie bei den übrigen Domänenmodulen.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol

from ausleihe.exceptions import AusleiheError, ForbiddenError

from buecherlisten.planung import kennung_von, schuljahr_zahl

# Wie lange die Liste aus IServ gilt. Sie ändert sich ein-, zweimal im Jahr,
# gefragt wird sie bei jedem Seitenaufruf (der Reiter trägt den Namen).
_LISTE_GUELTIG_S = 300.0


class _Schuljahre(Protocol):
    def get_current(self) -> dict: ...
    def get_by_id(self, schoolyear_id: str) -> dict: ...


class _Verwaltung(Protocol):
    def get_schoolyears(self) -> list[dict]: ...


class SchuljahrClient(Protocol):
    @property
    def schoolyears(self) -> _Schuljahre: ...
    @property
    def admin(self) -> _Verwaltung: ...


@dataclass(frozen=True)
class Schuljahr:
    """Ein Schuljahr, wie es das Menü zeigt.

    ``in_iserv`` ist falsch nur für das Schuljahr nach dem neuesten in IServ.
    ``archiviert`` steht nicht im Menü, zählt aber für den Rückblick beim
    Anlegen einer Planungsdatei.
    """

    kennung: str
    name: str
    beginn: date | None = None
    ende: date | None = None
    in_iserv: bool = True
    archiviert: bool = False

    @property
    def zeitraum(self) -> str:
        """„13.08.2026 - 07.07.2027“ wie in IServ, sonst „noch nicht in IServ“."""
        if not self.in_iserv:
            return "noch nicht in IServ"
        if self.beginn is None or self.ende is None:
            return ""
        return f"{self.beginn:%d.%m.%Y} - {self.ende:%d.%m.%Y}"

    def als_dict(self) -> dict[str, Any]:
        return {"kennung": self.kennung, "name": self.name, "zeitraum": self.zeitraum,
                "in_iserv": self.in_iserv}


def kurzname(kennung: str) -> str:
    """``"2027/2028"`` → ``"Schuljahr 27/28"`` - so benennt IServ seine Schuljahre.

    Nur für das Schuljahr, das IServ noch nicht kennt; sonst gilt der Name
    aus IServ (das Feld ``name`` ist dort bereits fertig formatiert).
    """
    jahr = schuljahr_zahl(kennung)
    return f"Schuljahr {jahr % 100:02d}/{(jahr + 1) % 100:02d}"


def _datum(roh: Any) -> date | None:
    if not roh:
        return None
    try:
        return datetime.fromisoformat(str(roh).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _aus_iserv(roh: dict) -> Schuljahr:
    kennung = str(roh["id"])
    return Schuljahr(kennung=kennung, name=str(roh.get("name") or kennung),
                     beginn=_datum(roh.get("begin")), ende=_datum(roh.get("end")),
                     archiviert=bool(roh.get("archived_at")))


def lade_schuljahre(client: SchuljahrClient) -> tuple[Schuljahr, ...]:
    """Alle Schuljahre aus IServ und das danach, das neueste zuerst.

    ``GET /schoolyears`` braucht Verwalter-Rechte (sonst 403,
    ``ForbiddenError``). Ohne sie geht es vom laufenden Schuljahr einzeln
    rückwärts, bis IServ eines nicht liefert. Welchen Status IServ für ein
    unbekanntes Schuljahr schickt (404 oder anderes), ist nicht belegt; jeder
    Fehler des Clients (``AusleiheError``) beendet deshalb den Rückweg. Ein
    Programmfehler (``KeyError``, ``TypeError`` …) dagegen wird nicht mehr
    still zum Ende der Liste.
    """
    try:
        roh = client.admin.get_schoolyears()
        jahre = [_aus_iserv(eintrag) for eintrag in roh if eintrag.get("id")]
    except ForbiddenError:
        jahre = [_aus_iserv(client.schoolyears.get_current())]
        for _ in range(30):
            vorher = kennung_von(schuljahr_zahl(jahre[-1].kennung) - 1)
            try:
                jahre.append(_aus_iserv(client.schoolyears.get_by_id(vorher)))
            except AusleiheError:
                break
    jahre = [j for j in jahre if _gueltig(j.kennung)]
    jahre.sort(key=lambda j: schuljahr_zahl(j.kennung), reverse=True)
    if not jahre:
        return ()
    naechstes = kennung_von(schuljahr_zahl(jahre[0].kennung) + 1)
    return (Schuljahr(kennung=naechstes, name=kurzname(naechstes), in_iserv=False),
            *jahre)


def _gueltig(kennung: str) -> bool:
    try:
        schuljahr_zahl(kennung)
    except ValueError:
        return False
    return not kennung.strip().lower().startswith("vor")


class Auswahl:
    """Das ausgewählte Schuljahr dieser Programmsitzung, und die Liste dazu.

    ``kennung`` ``None`` heißt: das laufende Schuljahr in IServ. Die Liste
    wird für ein paar Minuten behalten (:data:`_LISTE_GUELTIG_S`).
    """

    def __init__(self, uhr: Callable[[], float] = time.monotonic) -> None:
        self._sperre = threading.Lock()
        self._uhr = uhr
        self.kennung: str | None = None
        self._liste: tuple[Schuljahr, ...] = ()
        self._geholt = 0.0
        self._laufendes = ""

    def schuljahre(self, client: SchuljahrClient) -> tuple[Schuljahr, ...]:
        with self._sperre:
            if self._liste and self._uhr() - self._geholt < _LISTE_GUELTIG_S:
                return self._liste
        liste = lade_schuljahre(client)
        laufendes = str(client.schoolyears.get_current()["id"])
        with self._sperre:
            self._liste, self._geholt, self._laufendes = liste, self._uhr(), laufendes
        return liste

    def laufendes(self, client: SchuljahrClient) -> str:
        self.schuljahre(client)
        return self._laufendes

    def waehle(self, client: SchuljahrClient, kennung: str) -> Schuljahr:
        """Wählt ein Schuljahr aus dem Menü; ein anderes gibt es nicht."""
        gefunden = next((j for j in self.schuljahre(client) if j.kennung == kennung), None)
        if gefunden is None:
            raise ValueError(f"Das Schuljahr „{kennung}“ steht nicht zur Wahl.")
        with self._sperre:
            self.kennung = None if kennung == self._laufendes else kennung
        return gefunden

    def ausgewaehltes(self, client: SchuljahrClient) -> Schuljahr:
        """Das Schuljahr, das die Bücherlisten zeigen."""
        liste = self.schuljahre(client)
        kennung = self.kennung or self._laufendes
        gefunden = next((j for j in liste if j.kennung == kennung), None)
        if gefunden is not None:
            return gefunden
        # Die Liste ist inzwischen eine andere (IServ hat das Jahr angelegt
        # oder gelöscht): zurück zum laufenden.
        with self._sperre:
            self.kennung = None
        return next((j for j in liste if j.kennung == self._laufendes),
                    Schuljahr(kennung=self._laufendes, name=self._laufendes))
