"""Der Zustand einer Dashboard-Anwendung - ``app.state`` mit echten Typen.

Starlette gibt jeder Anwendung ein ``State``-Objekt, das jedes Attribut annimmt
und jedes als ``Any`` zurückgibt: ein Tippfehler beim Lesen fällt erst zur
Laufzeit auf, einer beim Schreiben (``app.state.client_fabrik = ...`` in einem
Test) gar nicht - er legt still ein neues Attribut an, und der Test prüft etwas
anderes, als er meint. ``create_app`` (app/main.py) setzt deshalb an seine
Stelle ein :class:`AppZustand`. Die Routen lesen ihn über :func:`zustand`, mypy
kennt damit jeden Feldtyp. ``slots=True`` macht das Schreiben eines Namens,
den es nicht gibt, zum ``AttributeError``.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from starlette.requests import Request

if TYPE_CHECKING:
    from .buchplanung import Vorschau
    from .refresh import ClientFabrik, RefreshManager
    from .schuljahr import Auswahl
    from .settings import Einstellungen
    from .sitzung import Anmeldung


class Beendbar(Protocol):
    """Was ``POST /api/beenden`` vom Server braucht (uvicorn.Server)."""

    should_exit: bool


@dataclass(slots=True, eq=False)
class AppZustand:
    """Alles, was eine Anwendung über ihre Anfragen hinweg hält.

    Jede Anwendung hat ihren eigenen: zwei gestartete Fenster teilen weder
    Anmeldung noch Abrufzustand.
    """

    # Gesetzt, wenn create_app sie bekommen hat; sonst lädt
    # app/api/gemeinsam.py:aktuelle_einstellungen sie bei Bedarf.
    einstellungen: Einstellungen | None
    # None bleibt None (statt auf config.json zu verfallen): das unterscheidet
    # den Arbeitskopie-Modus (--config PATH, kein Overlay) vom Produktivmodus,
    # der beim Nachladen über lade_einstellungen(None) den Overlay-Weg nimmt.
    config_pfad: Path | None
    client_factory: ClientFabrik | None
    refresh_manager: RefreshManager
    # Eine Anmeldung je Anwendung, wie der RefreshManager. Einsetzbar, damit
    # Tests das Zeitschloss mit einer eigenen Zeitquelle prüfen können.
    anmeldung: Anmeldung
    # Das Schuljahr der Bücherlisten (Reiter „Schuljahr“) - nur für diese
    # Programmsitzung; nach dem Start gilt das laufende in IServ.
    schuljahr: Auswahl
    # Was beim Anlegen einer Planungsdatei aus IServ geholt wurde, bis die
    # Auswahl der Fächer zurückkommt (app/buchplanung.py, ``Anlegen``).
    anlegen: dict[str, Vorschau]
    # Setzt app/start.py nach dem Bau der uvicorn-Instanz. Fehlt er, läuft das
    # Dashboard unter einem fremden Server (app/api/system.py:api_beenden).
    server: Beendbar | None = None


def zustand(request: Request) -> AppZustand:
    """Der Zustand der Anwendung, die ``request`` bedient."""
    return zustand_von(request.app)


def zustand_von(app: object) -> AppZustand:
    """Wie :func:`zustand`, für eine Stelle ohne Anfrage (Middleware, start.py)."""
    wert = getattr(app, "state", None)
    if not isinstance(wert, AppZustand):
        raise TypeError(f"{app!r} wurde nicht über app.main.create_app gebaut")
    return wert
