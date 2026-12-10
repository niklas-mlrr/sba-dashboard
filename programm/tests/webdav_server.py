"""Ein WebDAV-Server für die Tests: wsgidav über einem Ordner, nur auf 127.0.0.1.

Er steht für das WebDAV von IServ. Was IServ anders macht, steht in
``docs/roadmap.md`` und wird in ``tests/test_webdav_ablage.py`` nachgestellt,
wo es zählt (kein ETag, Sperre der anderen Seite). wsgidav liefert dagegen
ein ETag; ``app/webdav.py`` fragt keines ab, also ändert das nichts.

wsgiref statt eines eigenen Servers (cheroot): die Standardbibliothek reicht,
wenn der Anfragekörper auf ``Content-Length`` begrenzt wird - wsgidav liest
ihn bis zum Ende des Datenstroms, und wsgiref liefert ohne diese Hülle nie
ein Ende (der PUT hing, gemessen 2026-12-08).
"""
from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from socketserver import ThreadingMixIn
from typing import Any
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from wsgidav.wsgidav_app import WsgiDAVApp

Umgebung = dict[str, Any]
Antwortstart = Callable[..., Any]


class _Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class _Leise(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


class _Begrenzt:
    """``wsgi.input``, das nach ``Content-Length`` Bytes endet."""

    def __init__(self, roh: Any, laenge: int) -> None:
        self.roh = roh
        self.rest = laenge

    def read(self, n: int | None = -1) -> bytes:
        if self.rest <= 0:
            return b""
        n = self.rest if n is None or n < 0 else min(n, self.rest)
        block: bytes = self.roh.read(n)
        self.rest -= len(block)
        return block

    def readline(self, *_: object) -> bytes:
        return self.read()


# Was IServ in einem Ordner ohne Schreibrechte ablehnt (alles außer Lesen).
_LESEND = {"GET", "HEAD", "OPTIONS", "PROPFIND"}


@contextmanager
def webdav_server(wurzel: Path, benutzer: str, passwort: str, *,
                  nur_lesen: tuple[str, ...] = (),
                  fortlaufende_zeit: bool = False) -> Iterator[str]:
    """Startet den Server und gibt die Basisadresse zurück (``http://127.0.0.1:…/``).

    ``nur_lesen`` sind Ordner (relativ zur Wurzel), in denen das Konto nur
    lesen darf, wie in einem fremden Gruppenordner: jede schreibende Anfrage
    darin, auch ein MKCOL darunter, bekommt 403.

    ``fortlaufende_zeit`` gibt jeder hochgeladenen Datei eine eigene ganze
    Sekunde als Änderungszeit, immer später als die Uhr und als der letzte
    PUT. ``getlastmodified`` ist sekundengenau; ohne das träfe fast jedes
    Speichern in einem Test die Sekunde der alten Fassung, und
    ``WebdavDatei._lade_hoch`` wartete jedes Mal eine Sekunde. Das Warten
    selbst prüft ``tests/test_webdav_ablage.py`` ohne diese Uhr.
    """
    gesperrt = tuple("/" + o.strip("/") for o in nur_lesen)  # ASCII: PATH_INFO ist Latin-1
    app = WsgiDAVApp({
        "provider_mapping": {"/": str(wurzel)},
        "simple_dc": {"user_mapping": {"*": {benutzer: {"password": passwort}}}},
        "http_authenticator": {"accept_basic": True, "accept_digest": False,
                               "default_to_digest": False},
        "lock_storage": True,
        "verbose": 0,
        "logging": {"enable": False},
    })

    uhr = threading.Lock()
    letzte = 0

    def stemple(roh: str) -> None:
        nonlocal letzte
        relativ = roh.encode("latin-1").decode("utf-8")
        with uhr:
            letzte = max(int(time.time()) + 1, letzte + 1)
            os.utime(wurzel / relativ.lstrip("/"), (letzte, letzte))

    def begrenzt(umgebung: Umgebung, start: Antwortstart) -> Iterable[bytes]:
        laenge = int(umgebung.get("CONTENT_LENGTH") or 0)
        umgebung["wsgi.input"] = _Begrenzt(umgebung["wsgi.input"], laenge)
        eltern = "/" + umgebung.get("PATH_INFO", "").strip("/").rpartition("/")[0]
        if umgebung["REQUEST_METHOD"] not in _LESEND and any(
                eltern == g or eltern.startswith(g + "/") for g in gesperrt):
            start("403 Forbidden", [("Content-Length", "0")])
            return [b""]
        if fortlaufende_zeit and umgebung["REQUEST_METHOD"] == "PUT":
            roh = umgebung.get("PATH_INFO", "")  # wsgidav schreibt es beim Aufruf um
            stati: list[str] = []

            def merke(status: str, *rest: Any) -> Any:
                stati.append(status)
                return start(status, *rest)

            fertig = list(app(umgebung, merke))  # die Datei ist erst danach geschrieben
            if stati and stati[0][:1] == "2":
                stemple(roh)
            return fertig
        antwort: Iterable[bytes] = app(umgebung, start)
        return antwort

    server = make_server("127.0.0.1", 0, begrenzt, server_class=_Server, handler_class=_Leise)
    faden = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
    faden.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        faden.join(timeout=5)
