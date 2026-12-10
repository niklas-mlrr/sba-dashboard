"""Was alle Router teilen: die Vorlagen, die Einstellungen, der Leerfall.

Bewusst drei kleine Dinge und kein "Utils"-Modul: alles andere gehört in die
Domänenmodule (``app/excel.py``, ``app/rows.py``, ``app/refresh.py``) oder in
genau einen Router.
"""
from __future__ import annotations

import time
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates

from ..ablage import ablageort, laufendes_schuljahr, mit_kennung
from ..konfiguration import lade_einstellungen
from ..settings import Einstellungen, jahresordner_name
from ..zustand import zustand

_APP = Path(__file__).resolve().parent.parent

# Eine Instanz für den ganzen Prozess: Jinja2Templates hält einen Cache der
# geparsten Vorlagen, und zwei App-Instanzen (zwei Fenster, jeder Test) sollen
# ihn sich teilen statt jede ihren eigenen aufzubauen.
vorlagen = Jinja2Templates(directory=str(_APP / "templates"))

# Ein Kennzeichen je Programmstart (Prozess): Was die Seite im Browser für
# „diesen Lauf“ speichert (das Häkchen „IServ-Vergleich“ der Fach-Ansicht,
# static/buchplanung.js), gilt nur, solange es dazu passt - nach dem nächsten
# Start ist es wieder aus, obwohl der Browser es behält.
vorlagen.env.globals["programmstart"] = str(time.time_ns())


def aktuelle_einstellungen(request: Request) -> Einstellungen:
    """Die Einstellungen, mit denen gearbeitet wird: die des Rechners, darüber
    die gemeinsamen Werte aus der Kennungsdatei des Hauptordners
    (``app.ablage.mit_kennung``).

    Zum Zurückschreiben in die Benutzerkonfiguration nie diese, sondern
    :func:`lokale_einstellungen`: sonst landen die Werte der Kennungsdatei als
    Werte des Rechners in seinem Speicher.
    """
    return mit_kennung(lokale_einstellungen(request))


def lokale_einstellungen(request: Request) -> Einstellungen:
    """Die Einstellungen dieses Rechners - injiziert oder frisch geladen.

    ``AppZustand.einstellungen`` ist gesetzt, wenn ``create_app`` sie bekommen
    hat (Produktivstart, Tests). Bleibt es ``None``, wird bei jeder Anfrage
    nachgeladen - so wirkt eine von Hand geänderte ``config.json`` ohne
    Neustart.

    ``AppZustand.config_pfad`` bleibt dabei ``None``, wenn kein ``--config``
    angegeben wurde. Das unterscheidet den Arbeitskopie-Modus (genau eine
    Datei, kein Overlay) vom Produktivmodus (Standard + Benutzerkonfiguration)
    - ein Rückfall auf ``config.json`` an dieser Stelle würde das Overlay
    stillschweigend übergehen.
    """
    vorhanden = zustand(request).einstellungen
    if vorhanden is not None:
        return vorhanden
    return lade_einstellungen(zustand(request).config_pfad)


def keine_datei(einstellungen: Einstellungen) -> JSONResponse:
    """HTTP 503 samt der Liste der geprüften Pfade.

    Kein Fehlerfall im Sinne von ``app/fehler.py``, sondern der reguläre
    Zustand vor der Ersteinrichtung - deshalb eine Antwort und keine Ausnahme.
    Die geprüften Pfade gehören mit hinein: "keine Datei gefunden" ohne die
    Angabe, *wo* gesucht wurde, ist auf einem Netzlaufwerk nicht zu klären.
    """
    if einstellungen.mit_hauptordner:
        ort = f"{ablageort(einstellungen)}/{jahresordner_name(laufendes_schuljahr())}"
        return JSONResponse(
            {"fehler": f"Im Ordner des laufenden Schuljahrs liegt keine Bestandsmappe: {ort}",
             "geprueft": [ort]},
            status_code=503,
        )
    return JSONResponse(
        {"fehler": "Keine der eingetragenen Excel-Dateien wurde gefunden.",
         "geprueft": [str(p) for p, _ in einstellungen.gepruefte_pfade()]},
        status_code=503,
    )
