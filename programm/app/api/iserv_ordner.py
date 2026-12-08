"""Der Ordnerbrowser für das WebDAV von IServ (``/api/webdav/ordner``).

Das Programmfenster zeigt damit einen Baum der Ordner, in denen die Mappen
liegen dürfen: ``Files`` (die eigenen Dateien) und ``Groups`` mit den Gruppen,
in denen das Konto Mitglied ist. Die übrigen Ordner der obersten Ebene
(``Homepage``, ``Print``, ``Temp``, ``Windows``) erscheinen nicht. ``Groups``
selbst ist nicht wählbar und nimmt keinen neuen Ordner an - dort legt nur
IServ die Gruppenordner an. Welche Ordner taugen, entscheidet
``app.settings.pruefe_webdav_ordner``.

Beide Routen brauchen die Anmeldung: ohne sie ``NichtAngemeldet`` → 401.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..ablage import mappe_im_webdav_ordner
from ..modelle import OrdnerAnlegenAnfrage
from ..settings import pruefe_webdav_ordner
from ..webdav import AnmeldungAbgelehnt, Verbindung

router = APIRouter()

# Was oben steht, mit den Namen, unter denen IServ die Ordner in der
# Weboberfläche zeigt.
_OBERSTE_EBENE = (("Files", "Eigene Dateien"), ("Groups", "Gruppen"))

# Zeichen, die Windows in Ordnernamen nicht zulässt - die Mappen werden auch
# über das Schullaufwerk geöffnet.
_VERBOTEN = re.compile(r'[\\/:*?"<>|]')


def _verbindung(request: Request) -> Verbindung:
    return request.app.state.anmeldung.verbindung()


def _bereinigt(pfad: str) -> str:
    return "/".join(teil for teil in pfad.strip().strip("/").split("/") if teil)


def _ungueltig(pfad: str) -> bool:
    teile = pfad.split("/")
    return (teile[0] not in ("Files", "Groups")
            or any(teil in (".", "..") for teil in teile))


@router.get("/api/webdav/ordner")
def api_webdav_ordner(request: Request, pfad: str = "") -> JSONResponse:
    """Die Unterordner von ``pfad``; ohne ``pfad`` die oberste Ebene.

    Liefert zu jedem Ordner, ob er wählbar ist, und zum Ordner selbst, welche
    Mappe das Programm darin nähme - so sieht die Lehrkraft vor dem Wählen,
    ob sie richtig ist.
    """
    pfad = _bereinigt(pfad)
    if not pfad:
        return JSONResponse({
            "pfad": "", "waehlbar": False, "anlegen": False, "mappe": None,
            "ordner": [{"name": name, "titel": titel, "pfad": name,
                        "waehlbar": pruefe_webdav_ordner(name) is None}
                       for name, titel in _OBERSTE_EBENE],
        })
    if _ungueltig(pfad):
        return JSONResponse({"fehler": f"Kein Ordner für die Mappen: {pfad}"}, status_code=400)

    verbindung = _verbindung(request)
    liste = verbindung.liste(pfad)
    if liste is None:
        return JSONResponse({"fehler": f"Der Ordner wurde nicht gefunden: {pfad}"},
                            status_code=404)
    unterordner = sorted(
        (e.name for e in liste.values() if e.ist_ordner and not e.name.startswith(".")),
        key=str.casefold,
    )
    return JSONResponse({
        "pfad": pfad,
        "waehlbar": pruefe_webdav_ordner(pfad) is None,
        "anlegen": pruefe_webdav_ordner(pfad) is None,
        "mappe": mappe_im_webdav_ordner(verbindung, pfad),
        "ordner": [{"name": name, "titel": name, "pfad": f"{pfad}/{name}",
                    "waehlbar": pruefe_webdav_ordner(f"{pfad}/{name}") is None}
                   for name in unterordner],
    })


@router.post("/api/webdav/ordner")
def api_webdav_ordner_anlegen(request: Request, anfrage: OrdnerAnlegenAnfrage) -> JSONResponse:
    """Legt einen Ordner an (MKCOL) - nie direkt unter ``Groups`` oder ganz oben."""
    eltern = _bereinigt(anfrage.pfad)
    name = anfrage.name.strip()
    if not eltern or _ungueltig(eltern) or pruefe_webdav_ordner(eltern) is not None:
        return JSONResponse(
            {"fehler": "Hier lässt sich kein Ordner anlegen. Bitte zuerst „Eigene Dateien“ "
                       "oder eine Gruppe auswählen."},
            status_code=400,
        )
    if (name in (".", "..") or name.startswith(".") or name.endswith((".", " "))
            or _VERBOTEN.search(name)):
        return JSONResponse(
            {"fehler": "Der Name darf keines dieser Zeichen enthalten: \\ / : * ? \" < > | "
                       "und nicht mit einem Punkt beginnen oder enden."},
            status_code=400,
        )

    verbindung = _verbindung(request)
    liste = verbindung.liste(eltern)
    if liste is None:
        return JSONResponse({"fehler": f"Der Ordner wurde nicht gefunden: {eltern}"},
                            status_code=404)
    if name in liste:
        return JSONResponse({"fehler": f"„{name}“ gibt es dort schon."}, status_code=409)
    neu = f"{eltern}/{name}"
    try:
        verbindung.lege_ordner_an(neu)
    except AnmeldungAbgelehnt:
        # Die Ordnerliste eben ging mit derselben Anmeldung durch: ein 403
        # hier heißt "keine Schreibrechte", nicht "Passwort falsch".
        return JSONResponse(
            {"fehler": "IServ lässt hier keinen neuen Ordner zu (keine Schreibrechte in "
                       "diesem Ordner)."},
            status_code=403,
        )
    return JSONResponse({"pfad": neu}, status_code=201)
