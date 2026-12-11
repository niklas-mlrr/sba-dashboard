"""Der Startvorgang: freien Port suchen, Server binden, Fenster öffnen.

Das steht hier und nicht in START.bat, weil Batch für "nimm den nächsten freien
Port" keine brauchbaren Mittel hat und ein fehlgeschlagenes ``netstat``-Parsing
auf dem Schul-Laptop niemand debuggt.

Gebunden wird ausschließlich an 127.0.0.1. Die Mappe enthält personenbezogene
Zahlen; im Schulnetz erreichbar wäre sie ein Datenschutzvorfall, kein Feature.

## Warum der Server im Nebenthread läuft

Tk **muss** auf dem Hauptthread laufen. Also läuft der Server in einem
Nebenthread und das Fenster im Hauptthread; geschlossen wird das Fenster, und
danach fährt der Server herunter.

uvicorn kommt damit von sich aus zurecht - es installiert seine Signalhandler
nur, wenn es auf dem Hauptthread läuft, und überspringt sie sonst. Strg+C in der
Konsole beendet den Prozess damit weiterhin, nur eben über die Ausnahme im
Hauptthread statt über den Handler.

## Warum das Fenster vor dem Server steht

Die Importe hinter dem Server (FastAPI, openpyxl, der IServ-Client) brauchen auf
einem Schul-Laptop mehrere Sekunden. In dieser Zeit wäre sonst nur das schwarze
Fenster zu sehen, und wer nichts sieht, klickt START.bat ein zweites Mal. Das
Fenster erscheint deshalb zuerst und sagt "Das Programm startet"; aufgebaut und
gestartet wird der Server derweil im Nebenthread (:func:`fenster.starte`).

Ohne Bildschirm (Entwicklungs-VPS, CI) oder mit ``--kein-fenster`` bleibt es beim
alten Ablauf: der Server läuft auf dem Hauptthread bis Strg+C.

## Ohne Konsole

``START.bat`` startet das Programm mit ``pythonw.exe``: es gibt kein schwarzes
Fenster mehr, nur das Programmfenster. ``pythonw`` hat aber weder stdout noch
stderr (beide sind ``None``), und daran hängen drei Dinge:

- Jedes ``print`` und jeder Traceback ginge spurlos verloren. Ohne Konsole
  schreibt der Start deshalb alles nach ``start.log`` im Datenordner
  (``%LOCALAPPDATA%\sba-dashboard``), bei jedem Start neu.
- uvicorn fragt beim Aufbau seiner Protokollierung ``sys.stdout.isatty()`` und
  bräche mit ``None`` ab. Die Umleitung steht darum vor allem anderen.
- Scheitert der Start (Rückgabecode außer 0 und dem Neustartcode, oder eine
  unerwartete Ausnahme), öffnet sich ein Terminal mit diesem Protokoll - das
  einzige schwarze Fenster, das die Lehrkraft noch zu sehen bekommt.

Ohne Konsole muss es das Programmfenster geben: ein Server ohne Fenster und
ohne Konsole wäre unsichtbar und ließe sich nicht beenden. Fehlt tkinter, ist
das deshalb ein Startfehler und kein Hinweis.

## Die Adresse im Tailnet

Auf dem Entwicklungs-VPS reicht Tailscale Serve den Port unter den Namen aus
``SBA_ZUSATZ_HOSTS`` ins Tailnet weiter (siehe :mod:`app.sicherheit`). Die
Konsole nennt dann auch diese Adressen, denn ``127.0.0.1`` hilft dem zweiten
Rechner nicht. Serve kennt nur den Wunschport; ist der belegt und der Start
weicht aus, sagt die Konsole stattdessen, dass diese Instanz im Tailnet nicht
erreichbar ist.
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path
from typing import Any, TextIO
from urllib.parse import urlsplit

from .fenster import tkinter_verfuegbar
from .zustand import zustand_von

HOST = "127.0.0.1"
VERSUCHE = 11  # config.port bis config.port + 10
SERVER_ZEITGRENZE = 30.0  # Sekunden, bis uvicorn lauschen muss
#: Hierhin geht ohne Konsole alles, was der Start ausgibt (im Datenordner).
STARTPROTOKOLL = "start.log"
#: Ohne Konsole und ohne Programmfenster gibt es nichts, womit man das Programm
#: bedienen oder beenden könnte.
KEIN_FENSTER_CODE = 3

#: Ob ein gescheiterter Start im Fehlerfenster endet; setzt :func:`main`.
#: Nach der Umleitung ist ``sys.stdout`` nicht mehr ``None``, daran lässt es
#: sich dann nicht mehr ablesen.
_mit_fehlerfenster = False


class Startfehler(RuntimeError):
    """Der Start scheiterte vor dem Server - mit Klartext für Konsole und Fenster."""


def freier_port(start: int, host: str = HOST, versuche: int = VERSUCHE) -> int:
    """Der erste freie Port ab ``start``.

    Ein belegter Port heißt meist: das Dashboard läuft schon in einem anderen
    Fenster. Deshalb wird ausgewichen statt abgebrochen - zwei Fenster sind
    harmlos, die Mappe schützt das optimistische Sperren.
    """
    for port in range(start, start + versuche):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as pruefer:
            pruefer.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                pruefer.bind((host, port))
            except OSError:
                continue
            return port
    raise SystemExit(
        f"Die Ports {start} bis {start + versuche - 1} sind alle belegt. "
        "Bitte alle anderen Fenster des Dashboards schließen und neu starten."
    )


def oeffne_browser(url: str, verzoegerung: float = 1.0) -> None:
    """Öffnet die Seite, sobald der Server voraussichtlich lauscht."""
    threading.Timer(verzoegerung, lambda: webbrowser.open(url)).start()


def baue_server(config_pfad: Path | None) -> tuple[Any, str, int]:
    """Konfiguration, Anwendung, Port und uvicorn-Server.

    Gibt Server, Adresse und den Wunschport aus der Konfiguration zurück; an
    Letzterem erkennt :func:`_drucke_hinweis`, ob ``freier_port`` ausgewichen ist.

    Hier liegen die langsamen Importe. Mit Fenster läuft das deshalb im
    Nebenthread, während das Fenster schon steht.
    """
    import uvicorn

    from .konfiguration import lade_einstellungen
    from .main import create_app

    # None (kein --config) bedeutet Produktivmodus: ausgelieferter Standard
    # plus Benutzerkonfiguration im plattformabhängigen Ordner, siehe
    # lade_einstellungen. Erst mit explizitem --config PATH ist es der
    # Arbeitskopie-Modus ohne Overlay.
    try:
        einstellungen = lade_einstellungen(config_pfad)
    except Exception as exc:  # noqa: BLE001 - Klartext statt Traceback
        raise Startfehler(f"Konfiguration ist unbrauchbar: {exc}") from exc

    # Jede gestartete Anwendung erhält ihre Konfiguration und ihren eigenen
    # Abrufzustand. So beeinflussen zwei gestartete Fenster einander nicht.
    app = create_app(einstellungen=einstellungen, config_pfad=config_pfad)

    try:
        port = freier_port(einstellungen.port)
    except SystemExit as exc:
        raise Startfehler(str(exc)) from exc
    url = f"http://{HOST}:{port}/"

    server = uvicorn.Server(uvicorn.Config(
        app, host=HOST, port=port, log_level="warning", access_log=False,
    ))
    # Über diese Referenz beendet sich der Server aus /api/beenden selbst - der
    # Knopf im Fenster und der Knopf auf der Seite nehmen denselben Weg.
    zustand_von(app).server = server
    return server, url, einstellungen.port


def warte_auf_server(server: Any, lauf: threading.Thread,
                     zeitgrenze: float = SERVER_ZEITGRENZE) -> None:
    """Kehrt zurück, sobald uvicorn lauscht; wirft, wenn der Thread vorher endet.

    Erst danach darf das Fenster Einstellungen und Anmeldestand abfragen - sonst
    liefe seine erste Anfrage ins Leere und zeigte "Server antwortet nicht".
    """
    ende = time.monotonic() + zeitgrenze
    while not getattr(server, "started", False):
        if not lauf.is_alive():
            raise Startfehler(
                "Der Server ließ sich nicht starten. " + _wo_die_ursache_steht()
                + " Bitte das Programm danach neu starten."
            )
        if time.monotonic() > ende:
            raise Startfehler(
                "Der Server startet nicht. Bitte das Programm beenden und neu starten."
            )
        time.sleep(0.05)


def ohne_konsole() -> bool:
    """Läuft das Programm ohne Konsole, also unter ``pythonw.exe`` aus START.bat?

    Gilt auch nach der Umleitung ins Startprotokoll, wenn ``sys.stdout`` schon
    nicht mehr ``None`` ist.
    """
    return _mit_fehlerfenster or sys.stdout is None or sys.stderr is None


def _wo_die_ursache_steht() -> str:
    if ohne_konsole():
        return "Nach dem Beenden öffnet sich ein Fenster mit der Ursache."
    return "Die Ursache steht im schwarzen Fenster."


def startprotokoll() -> Path:
    """``start.log`` im Datenordner, neben ``update.log`` und ``config.json``."""
    from .paths import benutzer_konfigurationsordner

    return benutzer_konfigurationsordner() / STARTPROTOKOLL


def leite_in_protokoll(pfad: Path) -> TextIO:
    """Setzt stdout und stderr auf ``pfad`` (zeilenweise geschrieben).

    Lässt sich die Datei nicht anlegen, geht die Ausgabe nach ``os.devnull`` -
    Hauptsache, ``sys.stdout`` ist nicht mehr ``None`` (siehe Modulkopf).
    """
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        ziel = open(pfad, "w", encoding="utf-8", errors="replace", buffering=1)  # noqa: SIM115
    except OSError:
        ziel = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    sys.stdout = sys.stderr = ziel
    return ziel


def zeige_fehlerfenster(pfad: Path) -> None:
    """Öffnet ein Terminal, das das Startprotokoll zeigt und auf eine Taste wartet.

    Nur unter Windows; anderswo gibt es START.bat und ``pythonw`` nicht. Als
    Zeichenkette und nicht als Liste: ``cmd /c`` versteht die Maskierung von
    ``subprocess.list2cmdline`` nicht. Die äußeren Anführungszeichen entfernt
    cmd, die um den Pfad bleiben stehen. ``chcp 65001``, weil das Protokoll
    UTF-8 ist und ``type`` sonst die Umlaute verdirbt.
    """
    if sys.platform != "win32":
        return
    befehl = (f'cmd.exe /c "title SBA-Dashboard - Fehler beim Start & chcp 65001 >nul'
              f' & type "{pfad}" & echo. & pause"')
    try:
        subprocess.Popen(befehl, creationflags=subprocess.CREATE_NEW_CONSOLE,
                         close_fds=True)
    except OSError:
        pass  # Mehr als das Protokoll auf der Platte gibt es dann nicht.


def _drucke_kopf(version: str) -> None:
    print("=" * 58)
    print("  SBA-Dashboard")
    print(f"  Version {version}")
    print("=" * 58)
    print()


def tailnet_adressen(port: int) -> list[str]:
    """Die Adressen unter den Namen aus ``SBA_ZUSATZ_HOSTS``; ohne die Variable leer."""
    # Erst hier importiert: sicherheit zieht Starlette nach, und das soll beim
    # Start nicht vor dem Fenster laden (Modulkopf).
    from .sicherheit import FESTE_HOSTS, erlaubte_hosts

    return [f"http://{name}:{port}/" for name in erlaubte_hosts() if name not in FESTE_HOSTS]


def _drucke_hinweis(url: str, *, wunschport: int, mit_fenster: bool, grund: str) -> None:
    print(f"  Die Seite laeuft unter:  {url}")
    port = urlsplit(url).port
    tailnet = tailnet_adressen(wunschport)
    if tailnet and port != wunschport:
        print(f"  Achtung: Port {wunschport} war belegt (laeuft das Dashboard schon?),")
        print(f"  diese Instanz laeuft auf {port}. Tailscale Serve leitet nur {wunschport}")
        print("  weiter - im Tailnet ist sie so nicht erreichbar.")
    else:
        for nummer, adresse in enumerate(tailnet):
            print(f"  {'Im Tailnet:' if nummer == 0 else '':<25}{adresse}")
    print()
    if mit_fenster:
        print("  Bedient wird das Programm ueber sein eigenes Fenster:")
        print("  dort meldet man sich bei IServ an und beendet das Dashboard.")
    else:
        if grund:
            print(f"  Kein Programmfenster: {grund}")
        print("  Ohne Fenster gibt es keine Anmeldemaske - ein Abruf braucht")
        print("  dann ein POST auf /api/anmeldung. Zum Beenden: Strg+C.")
    print()


def main(argv: list[str] | None = None) -> int:
    """Einstieg. Ohne Konsole mit Startprotokoll und Fehlerfenster (Modulkopf)."""
    if not ohne_konsole():
        return _starte(argv)

    global _mit_fehlerfenster
    from .aktualisierung import NEUSTART_CODE

    pfad = startprotokoll()
    ziel = leite_in_protokoll(pfad)
    _mit_fehlerfenster = True
    try:
        code = _starte(argv)
    except SystemExit as exc:  # argparse, freier_port ohne Fenster
        if exc.code is None or isinstance(exc.code, int):
            code = exc.code or 0
        else:
            print(exc.code)
            code = 1
    except BaseException:  # noqa: BLE001 - alles, was hier ankommt, ist ein Startfehler
        traceback.print_exc()
        code = 1
    if code not in (0, NEUSTART_CODE):
        print()
        print("  Das SBA-Dashboard konnte nicht normal starten oder laufen.")
        print("  Bitte diesen Text an Niklas weitergeben. Er steht auch in:")
        print(f"    {pfad}")
        print()
        ziel.flush()
        zeige_fehlerfenster(pfad)
    return code


def _starte(argv: list[str] | None) -> int:
    from . import __version__

    parser = argparse.ArgumentParser(
        description="Startet das SBA-Dashboard lokal."
    )
    parser.add_argument(
        "--config",
        type=Path,
        help="Pfad zu einer alternativen config.json, etwa für eine Arbeitskopie der Mappe.",
    )
    parser.add_argument(
        "--kein-browser",
        action="store_true",
        help="Öffnet keinen Browser automatisch (weder beim Start noch nach der Anmeldung).",
    )
    parser.add_argument(
        "--kein-fenster",
        action="store_true",
        help="Startet ohne Programmfenster; beendet wird dann mit Strg+C.",
    )
    argumente = parser.parse_args(argv)

    mit_fenster = not argumente.kein_fenster
    grund = ""
    if mit_fenster:
        mit_fenster, grund = tkinter_verfuegbar()

    _drucke_kopf(__version__)

    if not mit_fenster and ohne_konsole():
        print("  Das Programmfenster laesst sich nicht oeffnen, und ohne Konsole")
        print("  gaebe es nichts, womit man das Dashboard bedienen oder beenden kann.")
        print(f"  Grund: {grund or '--kein-fenster'}")
        return KEIN_FENSTER_CODE

    if not mit_fenster:
        try:
            server, url, wunschport = baue_server(argumente.config)
        except Startfehler as exc:
            print(exc)
            return 2
        _drucke_hinweis(url, wunschport=wunschport, mit_fenster=False, grund=grund)
        # Ohne Fenster ist die Seite die einzige Oberfläche, also gleich auf.
        # Mit Fenster kommt zuerst die Anmeldung; die Seite öffnet das Fenster
        # nach der ersten erfolgreichen Anmeldung selbst (app/fenster.py).
        if not argumente.kein_browser:
            oeffne_browser(url)
        server.run()
        print("\nBeendet. Dieses Fenster kann geschlossen werden.")
        return 0

    from . import aktualisierung, fenster

    # Was vom Start schon läuft, merkt sich ``gestartet``, damit das Aufräumen
    # unten es findet - auch wenn das Fenster mitten im Start zugeht.
    gestartet: dict[str, Any] = {}
    abgebrochen = threading.Event()

    def hochfahren() -> str:
        try:
            server, url, wunschport = baue_server(argumente.config)
            if abgebrochen.is_set():
                raise Startfehler("Der Start wurde abgebrochen.")
            _drucke_hinweis(url, wunschport=wunschport, mit_fenster=True, grund="")
            lauf = threading.Thread(target=server.run, name="sba-server", daemon=True)
            gestartet.update(server=server, lauf=lauf)
            lauf.start()
            warte_auf_server(server, lauf)
        except Startfehler as exc:
            # Das Fenster zeigt den Text; der Rückgabecode sorgt dafür, dass
            # ohne Konsole nach dem Beenden das Protokoll aufgeht.
            if not abgebrochen.is_set():
                gestartet["fehler"] = True
            print(exc)
            raise
        except BaseException:
            gestartet["fehler"] = True
            traceback.print_exc()
            raise
        return url

    auftrag = None
    try:
        auftrag = fenster.starte(hochfahren, version=__version__,
                                 seite_nach_anmeldung=not argumente.kein_browser,
                                 programmordner=aktualisierung.programmordner())
    finally:
        # Auch wenn das Fenster mit einer Ausnahme endet: der Server darf den
        # Prozess nicht am Leben halten. Das Zuklappen des Fensters hat den
        # Server über /api/beenden meist schon angestoßen; dieses Setzen ist die
        # Absicherung für jeden anderen Weg hinaus.
        abgebrochen.set()
        if "server" in gestartet:
            gestartet["server"].should_exit = True
            gestartet["lauf"].join(timeout=10.0)
    if auftrag is not None:
        # Das Fenster ging für ein Update zu. Der Helfer wartet, bis dieses
        # Programm beendet ist, tauscht aus und startet START.bat neu
        # (app/aktualisierung.py). NEUSTART_CODE sagt ``main``, dass das kein
        # Fehler ist.
        try:
            aktualisierung.starte_abschluss(auftrag)
        except aktualisierung.AktualisierungsFehler as exc:
            print(f"\n{exc}")
        else:
            print("\nDas Update wird installiert, das Programm startet gleich neu.")
            return aktualisierung.NEUSTART_CODE
    print("\nBeendet. Dieses Fenster kann geschlossen werden.")
    return 2 if gestartet.get("fehler") else 0


if __name__ == "__main__":  # pragma: no cover - Einstiegspunkt
    raise SystemExit(main())
