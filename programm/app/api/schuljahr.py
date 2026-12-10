"""Der Reiter „Schuljahr“: die Schuljahre aus IServ und das ausgewählte.

Die Regeln stehen in ``app/schuljahr.py``. Gefragt wird mit Anmeldung: die
Schuljahre kommen aus IServ.
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from ..modelle import SchuljahrAnfrage
from ..schuljahr import Auswahl
from ..zustand import zustand

router = APIRouter()


def _antwort(request: Request, client: object) -> JSONResponse:
    auswahl: Auswahl = zustand(request).schuljahr
    liste = auswahl.schuljahre(client)  # type: ignore[arg-type]
    ausgewaehlt = auswahl.ausgewaehltes(client)  # type: ignore[arg-type]
    return JSONResponse({
        "ok": True,
        "ausgewaehlt": ausgewaehlt.als_dict(),
        # Wie in IServ ohne die archivierten Schuljahre.
        "schuljahre": [j.als_dict() for j in liste if not j.archiviert],
    })


@router.get("/api/schuljahre")
async def api_schuljahre(request: Request) -> JSONResponse:
    """Die Schuljahre des Menüs „Schuljahr wechseln“ und das ausgewählte."""
    client = zustand(request).anmeldung.client()
    return await run_in_threadpool(lambda: _antwort(request, client))


@router.post("/api/schuljahr")
async def api_schuljahr(request: Request, anfrage: SchuljahrAnfrage) -> JSONResponse:
    """Wählt das Schuljahr der Bücherlisten - für diese Programmsitzung."""
    client = zustand(request).anmeldung.client()
    auswahl: Auswahl = zustand(request).schuljahr

    def waehlen() -> JSONResponse:
        try:
            auswahl.waehle(client, anfrage.kennung)
        except ValueError as exc:
            return JSONResponse({"fehler": str(exc)}, status_code=400)
        return _antwort(request, client)

    return await run_in_threadpool(waehlen)
