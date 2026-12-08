"""Die Ablage: wo eine Mappe liegt und wie man sie liest, sperrt und speichert.

Heute liegt jede Mappe unter einem Dateipfad (Netzlaufwerk oder lokal). Für
später ist geplant, sie auch direkt über das WebDAV von IServ zu lesen und zu
schreiben (``docs/roadmap.md``, „WebDAV statt Netzlaufwerk“). Damit dafür
nicht jede Stelle, die eine Mappe anfasst, zwei Wege kennen muss, geht alles
über eine :class:`Datei`:

* ``gibt_es`` / ``zustand``: vorhanden? Änderungszeit für die Versionsprüfung.
* ``lade``: frisch laden, mit Formeln oder nur den Werten.
* ``sperren``: der Lese-Ändere-Speichere-Zug unter einem Schloss.
* ``speichere`` / ``lege_an``: atomar ersetzen (mit Backup) bzw. neu anlegen.
* ``geoeffnet`` / ``geoeffnet_von``: ist die Mappe gerade in Excel offen?
* ``cache_anker``: der Pfad, nach dem sich der Sidecar-Cache richtet.

:class:`PfadDatei` ist die einzige Umsetzung bisher und ruft genau die
Funktionen aus ``app/excel.py`` auf, die vorher direkt benutzt wurden - am
Verhalten ändert sich nichts.
"""
from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from openpyxl import Workbook, load_workbook

from .excel import (
    Dateizustand,
    ExcelFehlt,
    arbeitsmappe_sperren,
    lade_mappe,
    speichere_mappe,
    sperr_benutzer,
    sperrdatei,
)

if TYPE_CHECKING:
    from .settings import Einstellungen


@runtime_checkable
class Datei(Protocol):
    """Eine Mappe, egal wo sie liegt."""

    @property
    def name(self) -> str:
        """Der Dateiname ohne Ordner."""
        ...

    @property
    def ort(self) -> str:
        """Wo die Datei liegt, zum Anzeigen (voller Pfad oder Adresse)."""
        ...

    @property
    def cache_anker(self) -> Path:
        """Pfad, nach dem ``app/cache.py`` den Ort des Sidecar-Caches bestimmt."""
        ...

    def gibt_es(self) -> bool: ...

    def zustand(self) -> Dateizustand: ...

    def lade(self, *, nur_werte: bool = False) -> Workbook: ...

    def sperren(self) -> AbstractContextManager[None]: ...

    def speichere(self, wb: Workbook, *, backups_behalten: int) -> str | None:
        """Atomar ersetzen; gibt den Namen des Backups zurück (oder None)."""
        ...

    def lege_an(self, wb: Workbook) -> None: ...

    def geoeffnet(self) -> bool: ...

    def geoeffnet_von(self) -> str | None: ...


@dataclass(frozen=True)
class PfadDatei:
    """Eine Mappe unter einem Dateipfad - das heutige Verhalten."""

    pfad: Path

    def __str__(self) -> str:
        return str(self.pfad)

    @property
    def name(self) -> str:
        return self.pfad.name

    @property
    def ort(self) -> str:
        return str(self.pfad)

    @property
    def cache_anker(self) -> Path:
        return self.pfad

    def gibt_es(self) -> bool:
        return self.pfad.is_file()

    def zustand(self) -> Dateizustand:
        return Dateizustand.von(self.pfad)

    def lade(self, *, nur_werte: bool = False) -> Workbook:
        if not nur_werte:
            return lade_mappe(self.pfad)
        if not self.pfad.is_file():
            raise ExcelFehlt(f"Excel-Datei nicht gefunden: {self.pfad}")
        return load_workbook(str(self.pfad), data_only=True)

    def sperren(self) -> AbstractContextManager[None]:
        return arbeitsmappe_sperren(self.pfad)

    def speichere(self, wb: Workbook, *, backups_behalten: int) -> str | None:
        backup = speichere_mappe(wb, self.pfad, backups_behalten=backups_behalten)
        return backup.name if backup else None

    def lege_an(self, wb: Workbook) -> None:
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        wb.save(str(self.pfad))

    def geoeffnet(self) -> bool:
        return sperrdatei(self.pfad) is not None

    def geoeffnet_von(self) -> str | None:
        return sperr_benutzer(self.pfad)


def als_datei(ziel: Path | Datei) -> Datei:
    """Ein Pfad wird zur :class:`PfadDatei`; eine Datei bleibt, was sie ist."""
    return PfadDatei(ziel) if isinstance(ziel, Path) else ziel


# ── Die Dateien des eingestellten Ordners ────────────────────────────────────
# Hier und nicht in ``app/settings.py``: die Einstellungen bleiben frei von
# openpyxl und kennen nur Pfade; welche Ablage daraus wird, entscheidet diese
# Datei.


def bestandsmappe(einstellungen: Einstellungen) -> Datei | None:
    """Die Bestandsmappe - oder None, solange keine gefunden wird."""
    pfad = einstellungen.excel_pfad()
    return PfadDatei(pfad) if pfad else None


def mehrjahresbaende_datei(einstellungen: Einstellungen) -> Datei | None:
    """Die Mehrjahresbände-Übersicht, auch wenn es sie noch nicht gibt."""
    pfad = einstellungen.mehrjahresbaende_pfad()
    return PfadDatei(pfad) if pfad else None


def buchplanung_datei(einstellungen: Einstellungen, schuljahr: str) -> Datei | None:
    """Die Planungsdatei dieses Schuljahrs, auch wenn es sie noch nicht gibt."""
    pfad = einstellungen.buchplanung_pfad(schuljahr)
    return PfadDatei(pfad) if pfad else None
