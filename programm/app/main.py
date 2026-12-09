"""Die App-Factory - reine Verdrahtung, sonst nichts.

``create_app`` baut eine vollständig eigenständige Anwendung: eigene
Konfiguration, eigener Abrufzustand, eigene Anmeldung, eigener Client. Zwei
gestartete Fenster und jeder Test bekommen damit ihre eigene Instanz, die keine
andere beeinflusst. Der exportierte Modulwert ``app`` bleibt für
``uvicorn app.main:app`` erhalten.

Was bewusst **nicht** hier steht, damit nicht jedes neue Feature diese Datei
anfassen muss:

* Routen → ``app/api/`` (je Aufgabe ein Router, siehe dort)
* ``lies_tabelle`` → ``app/rows.py`` (kein FastAPI darin)
* ``validiere_excel_mappe`` → ``app/excel.py`` (kein FastAPI darin)
* Ausnahme → HTTP → ``app/fehler.py`` (einmal statt je Route)
* ``lade_einstellungen`` → ``app/konfiguration.py``

Was hier steht, ist die **Reihenfolge**, in der das zusammengesteckt wird - und
die ist bei den Middlewares nicht beliebig, siehe unten.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import fehler
from .ablage import schuljahr_quelle
from .ablage import zugang as ablage_zugang
from .api import ROUTER
from .frische import KeinZwischenspeicherMiddleware
from .refresh import ClientFabrik, RefreshManager
from .schuljahr import Auswahl
from .settings import Einstellungen
from .sicherheit import HerkunftMiddleware, erlaubte_hosts
from .sitzung import Anmeldung
from .webdav import eine_liste_je_aufruf

_HIER = Path(__file__).resolve().parent


def _laufendes_schuljahr(state: Any) -> str | None:
    """Das laufende Schuljahr aus IServ - nur mit Anmeldung, sonst ``None``.

    ``Auswahl.laufendes`` merkt sich die Liste ein paar Minuten; der Reiter
    „Schuljahr“ fragt sie ohnehin bei jedem Seitenaufruf.
    """
    anmeldung = state.anmeldung
    if not anmeldung.status()["angemeldet"]:
        return None
    return str(state.schuljahr.laufendes(anmeldung.client()))


class ZugangMiddleware:
    """Setzt für jede Anfrage ``app.ablage.zugang`` auf die Anmeldung dieser App.

    Dazu die Quelle des laufenden Schuljahrs (``app.ablage.schuljahr_quelle``):
    in seinem Jahresordner liegen Bestand und Mehrjahresbände.

    Eine reine ASGI-Middleware und kein ``BaseHTTPMiddleware``: der Wert einer
    ``ContextVar`` erreicht so sicher die Route, auch die synchrone im
    Threadpool (Starlette kopiert den Kontext dorthin).
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state = scope["app"].state
        marke = ablage_zugang.set(state.anmeldung)
        marke_jahr = schuljahr_quelle.set(lambda: _laufendes_schuljahr(state))
        try:
            # Jeder Ordner im IServ höchstens einmal je Anfrage gelistet
            # (``app/webdav.py``, ``eine_liste_je_aufruf``).
            with eine_liste_je_aufruf():
                await self.app(scope, receive, send)
        finally:
            schuljahr_quelle.reset(marke_jahr)
            ablage_zugang.reset(marke)


def create_app(
    *,
    einstellungen: Einstellungen | None = None,
    config_pfad: Path | None = None,
    client_factory: ClientFabrik | None = None,
    refresh_manager: RefreshManager | None = None,
    anmeldung: Anmeldung | None = None,
) -> FastAPI:
    """Erstellt eine unabhängige Dashboard-Anwendung mit Dependency Injection."""
    application = FastAPI(title="Schulbuchausleihe — Bestand")
    application.mount("/static", StaticFiles(directory=_HIER / "static"), name="static")

    application.state.einstellungen = einstellungen
    # None bleibt None (statt auf config.json zu verfallen): das unterscheidet
    # den Arbeitskopie-Modus (--config PATH, kein Overlay) vom Produktivmodus,
    # der beim Nachladen über lade_einstellungen(None) den Overlay-Weg nimmt.
    application.state.config_pfad = config_pfad
    application.state.client_factory = client_factory
    application.state.refresh_manager = refresh_manager or RefreshManager()
    # Eine Anmeldung je Anwendung, wie der RefreshManager: zwei gestartete
    # Fenster melden sich unabhängig voneinander an. Einsetzbar, damit Tests das
    # Zeitschloss mit einer eigenen Zeitquelle prüfen können.
    application.state.anmeldung = anmeldung or Anmeldung()
    # Das Schuljahr der Bücherlisten (Reiter „Schuljahr“) - nur für diese
    # Programmsitzung; nach dem Start gilt das laufende in IServ.
    application.state.schuljahr = Auswahl()
    # Was beim Anlegen einer Planungsdatei aus IServ geholt wurde, bis die
    # Auswahl der Fächer zurückkommt (app/buchplanung.py, ``Anlegen``).
    application.state.anlegen = {}

    # Reihenfolge: Starlette baut den Stapel so, dass die ZULETZT hinzugefügte
    # Middleware AUSSEN liegt. Die Host-Prüfung soll ganz außen stehen - sie ist
    # die billigste und die grundlegendste (gegen DNS-Rebinding hilft der
    # Origin-Vergleich nicht, siehe app/sicherheit.py). Also: Herkunft zuerst
    # eintragen, Host danach.
    # Die Namen werden je Anwendung gelesen, nicht beim Import: so sieht ein
    # Test, der SBA_ZUSATZ_HOSTS setzt, sie in der App, die er danach baut.
    hosts = erlaubte_hosts()
    # Ganz innen: welche Anmeldung die Ablage für WebDAV benutzt (app/ablage.py).
    application.add_middleware(ZugangMiddleware)
    # Innen: setzt nur einen Kopf auf HTML-Antworten (app/frische.py).
    application.add_middleware(KeinZwischenspeicherMiddleware)
    application.add_middleware(HerkunftMiddleware, hosts=hosts)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=list(hosts))

    fehler.registriere(application)
    for router in ROUTER:
        application.include_router(router)
    return application


# Kompatibel mit ``uvicorn app.main:app``; produktive Starts rufen ``create_app``
# mit der konkret geladenen Konfiguration auf.
app = create_app()
