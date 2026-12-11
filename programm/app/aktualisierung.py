"""Updates: prüfen, die neueste Fassung von GitHub holen, austauschen, neu starten.

Der Knopf „Auf Updates prüfen“ im Programmfenster und die stille Prüfung beim Start
führen hierher. Es gibt ihn nur im Produktivmodus, also wenn ``START.bat`` das
Programm gestartet und dabei ``SBA_PROGRAMMORDNER`` gesetzt hat. Auf einem
Entwicklungsrechner würde ein Update ungesicherte Arbeit verwerfen; dort
fehlt die Variable, und der Knopf erscheint nicht.

## Nur holen, nie pushen

Hier stehen ausschließlich ``fetch``, ``clone`` und ein ZIP-Download. Das Repo
ist öffentlich, es gibt keine Zugangsdaten (``credential.helper`` ist leer,
``GIT_TERMINAL_PROMPT=0``), und die Push-Adresse jedes Klons wird auf
:data:`KEIN_PUSH` gesetzt, eine Adresse, die es nicht gibt.

## Ablauf in zwei Schritten

1. **Vorbereiten** (:func:`vorbereiten`) läuft im laufenden Programm. Die neue
   Fassung wird geholt, auf drei Wegen, bis einer klappt:

   - ``git fetch`` in den vorhandenen Klon (klein, nur die neuen Commits),
   - ``git clone`` in den Arbeitsordner ``.sba-update/neu`` im Programmordner,
     wenn der Klon fehlt oder kaputt ist (auch: ZIP-Installation, Git da),
   - das ZIP von GitHub, wenn es kein Git gibt oder Git scheitert.

   Scheitert alles (kein Netz, Proxy), läuft das Programm unverändert weiter.

2. **Abschließen** (:func:`abschliessen`) läuft in einem eigenen Helferprozess,
   nachdem das Programm beendet ist. ``START.bat`` ist dann längst zu: es
   übergibt an ``pythonw.exe`` und schließt sich (siehe ``app/start.py``).
   Darauf kommt es an, denn ``cmd.exe`` liest eine Batchdatei während der
   Ausführung Zeile für Zeile nach, und ein ``START.bat``, das unter einem
   laufenden Fenster ersetzt wird, führt Bruchstücke der neuen Datei aus. Der Helfer setzt den Klon hart auf
   den geholten Stand (``checkout -f``, ``clean``), oder er tauscht die
   Einträge des Programmordners per Umbenennen gegen die neuen. Ein
   gescheiterter Tausch wird zurückgerollt. Danach startet er ``START.bat`` neu
   und hinterlegt das Ergebnis, das das neue Fenster anzeigt.

Lokale Änderungen am Programm werden dabei verworfen, auch die in einem Klon.
Eine Kopie des vorherigen Stands (ohne ``wheels`` und ``python``) bleibt im
Datenordner unter ``vorherige-version``, immer nur die letzte.

Diese Datei importiert nichts aus FastAPI und nichts aus dem Rest der
Anwendung außer :mod:`app.paths`: der Helfer startet als
``python -m app.aktualisierung`` und soll schnell und ohne Server laufen.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import benutzer_konfigurationsordner

REPO_URL = "https://github.com/niklas-mlrr/sba-dashboard.git"
#: ``{ref}`` ist ein Commit oder ``refs/heads/main``.
ZIP_URL = "https://codeload.github.com/niklas-mlrr/sba-dashboard/zip/{ref}"
ZWEIG = "main"
#: Mit diesem Code beendet sich ``app.start`` für den Neustart. Er gilt dort
#: nicht als Fehler: es öffnet sich kein Fenster mit dem Startprotokoll.
NEUSTART_CODE = 75
UMGEBUNG = "SBA_PROGRAMMORDNER"
#: Push-Adresse jedes Klons, den das Update anfasst: es gibt sie nicht.
KEIN_PUSH = "kein-push-erlaubt"
ARBEITSORDNER = ".sba-update"
#: Der Stand eines ZIP-Downloads. ``git archive`` (also GitHubs ZIP) setzt über
#: ``export-subst`` in ``.gitattributes`` den Commit ein; im Klon steht dort
#: der Platzhalter, und der Stand kommt aus ``.git``.
STAND_DATEI = ("programm", "STAND")
#: Was oben im Programmordner zur Fassung gehört und beim Tausch mitgeht.
#: Alles andere dort (etwa eine Datei der Lehrkraft) bleibt liegen.
VERWALTET = ("START.bat", "programm", ".git", ".github", ".gitattributes", ".gitignore")
#: Was in ``programm/`` nicht aus dem Repo kommt und den Tausch überlebt:
#: ein mitgebrachtes portables Python (siehe START.bat).
BEHALTEN = ("python",)
SICHERUNG = "vorherige-version"
ERGEBNISDATEI = "update-ergebnis.json"
AUFTRAGSDATEI = "update-auftrag.json"
PROTOKOLL = "update.log"

PRUEF_ZEITGRENZE = 15.0  # Sekunden für die Frage nach dem neuesten Stand
LADE_ZEITGRENZE = 60.0  # Sekunden ohne ein Byte, bis der ZIP-Download aufgibt
GIT_ZEITGRENZE = 900.0  # Sekunden für fetch/clone, auch über ein langsames Netz
WARTE_ZEITGRENZE = 60.0  # Sekunden, die der Helfer auf das Ende des Programms wartet
_SHA = re.compile(r"^[0-9a-f]{40}$")

Melder = Callable[[str], None]


class AktualisierungsFehler(RuntimeError):
    """Ein Schritt des Updates ist gescheitert - mit Klartext für das Fenster."""


@dataclass(frozen=True)
class Quelle:
    """Woher die neue Fassung kommt. Tests setzen hier lokale Pfade ein."""

    repo: str = REPO_URL
    zip: str = ZIP_URL


GITHUB = Quelle()


@dataclass(frozen=True)
class Pruefung:
    """Das Ergebnis von „Auf Updates prüfen“."""

    lokal: str | None
    entfernt: str

    @property
    def neu(self) -> bool:
        return self.lokal != self.entfernt

    @property
    def text(self) -> str:
        if not self.neu:
            return "Das Dashboard ist auf dem neuesten Stand."
        return "Eine neue Version des Dashboards ist verfügbar."


@dataclass
class Auftrag:
    """Was der Helfer nach dem Ende des Programms erledigt."""

    weg: str  # "git": Klon auf den Stand setzen; "tausch": Einträge austauschen
    wurzel: str
    sha: str | None
    datenordner: str
    warte_auf: list[int] = field(default_factory=list)

    def speichern(self, pfad: Path) -> None:
        pfad.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def laden(cls, pfad: Path) -> Auftrag:
        return cls(**json.loads(pfad.read_text(encoding="utf-8")))


# ── Orte ─────────────────────────────────────────────────────────────────────


def programmordner() -> Path | None:
    """Der Ordner mit ``START.bat`` - oder ``None`` außerhalb des Produktivmodus."""
    wert = os.environ.get(UMGEBUNG, "").strip().strip('"')
    if not wert:
        return None
    wurzel = Path(wert)
    if not (wurzel / "START.bat").is_file() or not (wurzel / "programm").is_dir():
        return None
    return wurzel


def datenordner() -> Path:
    """Sicherung, Protokoll und Ergebnis: ``%LOCALAPPDATA%\\sba-dashboard``."""
    return benutzer_konfigurationsordner()


def protokolliere(text: str, ordner: Path | None = None) -> None:
    """Hängt eine Zeile an ``update.log``; ohne Konsole ist das die einzige Spur."""
    ziel = (ordner or datenordner()) / PROTOKOLL
    try:
        ziel.parent.mkdir(parents=True, exist_ok=True)
        if ziel.exists() and ziel.stat().st_size > 1_000_000:
            ziel.replace(ziel.with_suffix(".log.1"))
        with ziel.open("a", encoding="utf-8") as datei:
            datei.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {text}\n")
    except OSError:
        pass


# ── Welcher Stand ist da, welcher ist neu ────────────────────────────────────


def _lies(pfad: Path) -> str | None:
    try:
        return pfad.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None


def _git_head(gitordner: Path) -> str | None:
    """Der Commit hinter ``HEAD``, ohne das Programm ``git`` (das fehlen darf)."""
    kopf = _lies(gitordner / "HEAD")
    if kopf is None:
        return None
    if _SHA.match(kopf):
        return kopf
    if not kopf.startswith("ref: "):
        return None
    ref = kopf[5:].strip()
    lose = _lies(gitordner / ref)
    if lose and _SHA.match(lose):
        return lose
    for zeile in (_lies(gitordner / "packed-refs") or "").splitlines():
        teile = zeile.split()
        if len(teile) == 2 and teile[1] == ref and _SHA.match(teile[0]):
            return teile[0]
    return None


def lokaler_stand(wurzel: Path) -> str | None:
    """Der installierte Commit: aus ``.git`` oder aus ``programm/STAND``."""
    if (wurzel / ".git").is_dir():
        stand = _git_head(wurzel / ".git")
        if stand:
            return stand
    stand = _lies(wurzel.joinpath(*STAND_DATEI))
    return stand if stand and _SHA.match(stand) else None


def stand_aus_info_refs(daten: bytes, zweig: str = ZWEIG) -> str | None:
    """Der Commit von ``zweig`` aus der Ref-Liste des Git-HTTP-Protokolls."""
    text = daten.decode("latin-1")
    treffer = re.search(rf"([0-9a-f]{{40}}) refs/heads/{re.escape(zweig)}(?=[\s\x00]|$)", text)
    return treffer.group(1) if treffer else None


def entfernter_stand(quelle: Quelle = GITHUB) -> str:
    """Der neueste Commit auf GitHub, ohne Git und ohne API-Kontingent.

    Gefragt wird dieselbe Ref-Liste, die ``git ls-remote`` liest
    (``info/refs?service=git-upload-pack``). Die GitHub-API ginge auch, zählt
    aber 60 Anfragen je Stunde und Adresse - im Schulnetz teilen sich alle
    Rechner eine.
    """
    url = quelle.repo.rstrip("/") + "/info/refs?service=git-upload-pack"
    try:
        with _oeffne(url, PRUEF_ZEITGRENZE) as antwort:
            daten = antwort.read()
    except OSError as exc:
        raise AktualisierungsFehler(_netzfehler(exc)) from exc
    stand = stand_aus_info_refs(daten)
    if stand is None:
        raise AktualisierungsFehler("GitHub hat keinen Stand der Version genannt.")
    return stand


def pruefe(wurzel: Path, quelle: Quelle = GITHUB) -> Pruefung:
    return Pruefung(lokal=lokaler_stand(wurzel), entfernt=entfernter_stand(quelle))


# ── Netz und Proxy ───────────────────────────────────────────────────────────

_proxy_gemerkt: dict[str, str | None] = {}
_proxy_schloss = threading.Lock()


def _windows_proxy(url: str) -> str | None:  # pragma: no cover - nur Windows
    """Der Proxy, den Windows für ``url`` nennt, auch aus PAC/WPAD.

    Python und Git lesen einen fest eingetragenen Proxy, eine automatische
    Konfiguration aber nicht; START.bat fragt für pip genauso.
    """
    befehl = (
        f"$u=[uri]'{url}'; $p=[Net.WebRequest]::GetSystemWebProxy().GetProxy($u); "
        "if ($p -and $p.Authority -ne $u.Authority) { $p.AbsoluteUri }"
    )
    try:
        lauf = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", befehl],
            capture_output=True, text=True, timeout=20, creationflags=_OHNE_FENSTER,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    zeile = lauf.stdout.strip()
    return zeile or None


def proxy_fuer(url: str) -> str | None:
    """Der Proxy für ``url``: Umgebung, fester Eintrag, dann PAC (nur Windows)."""
    with _proxy_schloss:
        if url in _proxy_gemerkt:
            return _proxy_gemerkt[url]
        schema = url.split(":", 1)[0]
        proxy = urllib.request.getproxies().get(schema)
        if not proxy and sys.platform == "win32" and schema in ("http", "https"):
            proxy = _windows_proxy(url)
        _proxy_gemerkt[url] = proxy or None
        return proxy or None


def _oeffne(url: str, zeitgrenze: float) -> Any:
    proxy = proxy_fuer(url) if url.startswith(("http:", "https:")) else None
    handler = urllib.request.ProxyHandler({"http": proxy, "https": proxy} if proxy else None)
    oeffner = urllib.request.build_opener(handler)
    anfrage = urllib.request.Request(url, headers={"User-Agent": "sba-dashboard-update"})
    return oeffner.open(anfrage, timeout=zeitgrenze)


def _netzfehler(exc: BaseException) -> str:
    grund = getattr(exc, "reason", None) or exc
    return (f"GitHub ist nicht erreichbar ({grund}). "
            "Besteht eine Internetverbindung?")


# ── Git ──────────────────────────────────────────────────────────────────────

_OHNE_FENSTER = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def git_programm() -> str | None:
    """``git`` aus dem PATH oder aus den üblichen Installationsordnern."""
    gefunden = shutil.which("git")
    if gefunden:
        return gefunden
    if sys.platform == "win32":  # pragma: no cover - nur Windows
        for basis in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"),
                      os.environ.get("LOCALAPPDATA", "") + "\\Programs"):
            if basis and Path(basis, "Git", "cmd", "git.exe").is_file():
                return str(Path(basis, "Git", "cmd", "git.exe"))
    return None


def _git(git: str, argumente: Sequence[str], *, cwd: Path, url: str | None = None) -> str:
    """Ein Git-Aufruf, der nie nach Zugangsdaten fragt. Wirft mit Klartext.

    ``safe.directory=*``: hat eine Verwaltungsperson den Ordner angelegt, gehört
    er einem anderen Benutzer, und Git verweigert sonst jeden Befehl darin.
    ``core.autocrlf=false``: der Baum soll Byte für Byte dem ZIP gleichen.
    """
    optionen = ["-c", "safe.directory=*", "-c", "core.autocrlf=false",
                "-c", "core.longpaths=true", "-c", "credential.helper="]
    proxy = proxy_fuer(url) if url and url.startswith(("http:", "https:")) else None
    if proxy:
        optionen += ["-c", f"http.proxy={proxy}"]
    # GIT_CEILING_DIRECTORIES: ist das .git hier kaputt, sucht Git sonst in den
    # Ordnern darüber weiter und fände womöglich ein ganz anderes Repo.
    umgebung = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never",
                    GIT_ASKPASS="", SSH_ASKPASS="",
                    GIT_CEILING_DIRECTORIES=str(Path(cwd).resolve().parent))
    try:
        lauf = subprocess.run(
            [git, *optionen, *argumente], cwd=cwd, env=umgebung, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=GIT_ZEITGRENZE,
            creationflags=_OHNE_FENSTER,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise AktualisierungsFehler(f"git {argumente[0]} ließ sich nicht ausführen: {exc}") from exc
    if lauf.returncode != 0:
        meldung = (lauf.stderr or lauf.stdout).strip().splitlines()
        raise AktualisierungsFehler(
            f"git {argumente[0]} ist gescheitert: {meldung[-1] if meldung else lauf.returncode}")
    return lauf.stdout


def _sperre_push(git: str, ordner: Path, quelle: Quelle) -> None:
    """Holen nur von GitHub, pushen nirgendwohin."""
    try:
        _git(git, ["remote", "set-url", "origin", quelle.repo], cwd=ordner)
    except AktualisierungsFehler:
        _git(git, ["remote", "add", "origin", quelle.repo], cwd=ordner)
    _git(git, ["remote", "set-url", "--push", "origin", KEIN_PUSH], cwd=ordner)
    _git(git, ["config", "core.autocrlf", "false"], cwd=ordner)


def _hole_mit_git(git: str, wurzel: Path, quelle: Quelle) -> str:
    """``git fetch`` in den vorhandenen Klon. Der Arbeitsbaum bleibt unberührt."""
    _git(git, ["rev-parse", "--git-dir"], cwd=wurzel)
    _sperre_push(git, wurzel, quelle)
    _git(git, ["fetch", "--no-tags", "origin",
               f"+refs/heads/{ZWEIG}:refs/remotes/origin/{ZWEIG}"], cwd=wurzel, url=quelle.repo)
    return _git(git, ["rev-parse", "--verify", f"refs/remotes/origin/{ZWEIG}^{{commit}}"],
                cwd=wurzel).strip()


def _klone(git: str, ziel: Path, quelle: Quelle) -> None:
    """Ein frischer, flacher Klon nach ``ziel``."""
    _git(git, ["clone", "--depth", "1", "--branch", ZWEIG, "--no-tags",
               "-c", "core.autocrlf=false", quelle.repo, str(ziel)],
         cwd=ziel.parent, url=quelle.repo)
    _sperre_push(git, ziel, quelle)


def _setze_git(git: str, wurzel: Path) -> None:
    """Klon hart auf den geholten Stand; lokale Änderungen gehen verloren.

    ``clean`` ohne ``-x``: ignorierte Dateien bleiben. Ein portables Python in
    ``programm/python`` ist nicht ignoriert und wird ausdrücklich verschont.
    """
    _git(git, ["checkout", "-f", "-B", ZWEIG, f"refs/remotes/origin/{ZWEIG}"], cwd=wurzel)
    ausnahmen: list[str] = []
    for name in BEHALTEN:
        ausnahmen += ["-e", f"/programm/{name}/"]
    _git(git, ["clean", "-f", "-d", *ausnahmen, "-e", f"/{ARBEITSORDNER}/"], cwd=wurzel)


def _klone_lokal(git: str, wurzel: Path, ziel: Path, quelle: Quelle) -> None:
    """Ein neuer Klon aus den schon geholten Objekten, ohne Netz.

    Für den Fall, dass ``checkout`` im vorhandenen Klon scheitert. Geholt wird
    ``refs/remotes/origin/main`` - ein gewöhnliches ``clone`` nähme nur die
    lokalen Zweige mit, und die stehen noch auf dem alten Stand.
    """
    ziel.mkdir(parents=True)
    _git(git, ["init", "-q"], cwd=ziel)
    _git(git, ["fetch", "--no-tags", str(wurzel),
               f"+refs/remotes/origin/{ZWEIG}:refs/remotes/origin/{ZWEIG}"], cwd=ziel)
    _git(git, ["checkout", "-f", "-B", ZWEIG, f"refs/remotes/origin/{ZWEIG}"], cwd=ziel)
    _sperre_push(git, ziel, quelle)


# ── ZIP ──────────────────────────────────────────────────────────────────────


def _lade_zip(arbeit: Path, sha: str | None, quelle: Quelle, melde: Melder) -> Path:
    """Lädt und entpackt das ZIP. Gibt den Ordner mit START.bat zurück."""
    url = quelle.zip.format(ref=sha or f"refs/heads/{ZWEIG}")
    datei = arbeit / "neu.zip"
    try:
        with _oeffne(url, LADE_ZEITGRENZE) as antwort, datei.open("wb") as ziel:
            geladen = 0
            gemeldet = 0
            while True:
                block = antwort.read(1 << 20)
                if not block:
                    break
                ziel.write(block)
                geladen += len(block)
                if geladen - gemeldet >= 5 << 20:
                    gemeldet = geladen
                    melde(f"Die neue Version wird geladen ({geladen >> 20} MB) …")
    except OSError as exc:
        raise AktualisierungsFehler(_netzfehler(exc)) from exc

    entpackt = arbeit / "entpackt"
    try:
        with zipfile.ZipFile(datei) as archiv:
            basis = entpackt.resolve()
            for name in archiv.namelist():
                if not (basis / name).resolve().is_relative_to(basis):
                    raise AktualisierungsFehler(f"Unzulässiger Pfad im ZIP: {name}")
            archiv.extractall(entpackt)
    except (OSError, zipfile.BadZipFile) as exc:
        raise AktualisierungsFehler(f"Das ZIP ließ sich nicht entpacken: {exc}") from exc
    finally:
        datei.unlink(missing_ok=True)
    oben = [eintrag for eintrag in entpackt.iterdir() if eintrag.is_dir()]
    neu = oben[0] if len(oben) == 1 and not (entpackt / "START.bat").exists() else entpackt
    stand = neu.joinpath(*STAND_DATEI)
    if sha and not _SHA.match(_lies(stand) or ""):
        stand.write_text(sha + "\n", encoding="utf-8")
    return neu


# ── Dateien ──────────────────────────────────────────────────────────────────


def _schreibbar_machen(funktion: Callable[..., Any], pfad: str, _info: Any) -> None:
    """Git legt seine Objekte schreibgeschützt ab; Windows löscht die sonst nicht."""
    os.chmod(pfad, stat.S_IWRITE)
    funktion(pfad)


def entferne(pfad: Path) -> None:
    """Löscht Datei oder Ordner, auch schreibgeschützte; Fehlendes ist kein Fehler."""
    if pfad.is_symlink() or pfad.is_file():
        pfad.chmod(stat.S_IWRITE)
        pfad.unlink()
    elif pfad.is_dir():
        if sys.version_info >= (3, 12):
            shutil.rmtree(pfad, onexc=_schreibbar_machen)
        else:  # pragma: no cover - je nach Python
            shutil.rmtree(pfad, onerror=_schreibbar_machen)


def _bewege(quelle: Path, ziel: Path, versuche: int = 10) -> None:
    """Umbenennen, mit Geduld: ein Virenscanner hält neue Dateien kurz fest."""
    for versuch in range(versuche):
        try:
            os.replace(quelle, ziel)
            return
        except PermissionError:
            if versuch == versuche - 1:
                raise
            time.sleep(0.5)


def pruefe_baum(ordner: Path) -> None:
    """Ist das eine vollständige Fassung? Sonst wird nichts ausgetauscht."""
    fehlt = [teil for teil in ("START.bat", "programm/app/__init__.py", "programm/wheels")
             if not (ordner / teil).exists()]
    if fehlt:
        raise AktualisierungsFehler(
            f"Die geladene Fassung ist unvollständig (es fehlt: {', '.join(fehlt)}).")


def tausche(wurzel: Path, neu: Path, alt: Path) -> None:
    """Ersetzt die Einträge aus :data:`VERWALTET` durch die aus ``neu``.

    Alles geht über Umbenennen im selben Ordner, also ohne Kopieren und ohne
    halbe Dateien. Scheitert ein Schritt, werden alle vorigen rückwärts
    zurückbenannt; der alte Stand ist dann wieder vollständig da.
    """
    pruefe_baum(neu)
    alt.mkdir(parents=True, exist_ok=True)
    namen = sorted(set(VERWALTET) | {eintrag.name for eintrag in neu.iterdir()})
    erledigt: list[tuple[Path, Path]] = []
    try:
        for name in namen:
            if (wurzel / name).exists() or (wurzel / name).is_symlink():
                _bewege(wurzel / name, alt / name)
                erledigt.append((wurzel / name, alt / name))
        for name in namen:
            if (neu / name).exists():
                _bewege(neu / name, wurzel / name)
                erledigt.append((neu / name, wurzel / name))
        for name in BEHALTEN:
            von, nach = alt / "programm" / name, wurzel / "programm" / name
            if von.exists() and not nach.exists():
                _bewege(von, nach)
                erledigt.append((von, nach))
    except OSError as exc:
        for von, nach in reversed(erledigt):
            try:
                _bewege(nach, von)
            except OSError as rueck:
                protokolliere(f"Zurückrollen von {nach} gescheitert: {rueck}")
        raise AktualisierungsFehler(
            f"Die Programmdateien ließen sich nicht austauschen ({exc}). "
            "Meist hält ein anderes Programm sie fest; der alte Stand ist erhalten."
        ) from exc


def sichere(wurzel: Path, ziel: Path) -> None:
    """Kopiert den jetzigen Stand nach ``ziel``; nur die letzte Sicherung bleibt.

    Ohne ``wheels`` (rund 90 MB, kommen mit jeder Fassung neu) und ohne ein
    portables Python. Eine gescheiterte Sicherung hält das Update nicht auf.
    """
    zwischen = ziel.with_name(ziel.name + ".neu")
    try:
        entferne(zwischen)
        zwischen.mkdir(parents=True)
        if (wurzel / "START.bat").is_file():
            shutil.copy2(wurzel / "START.bat", zwischen / "START.bat")
        shutil.copytree(wurzel / "programm", zwischen / "programm", ignore=shutil.ignore_patterns(
            "wheels", "python", "__pycache__", ".venv", ".pytest_cache", ".mypy_cache",
            ".ruff_cache", "node_modules"))
        (zwischen / "HERKUNFT.txt").write_text(
            f"Gesichert am {datetime.now():%Y-%m-%d %H:%M} aus {wurzel}\n"
            f"Stand: {lokaler_stand(wurzel) or 'unbekannt'}\n"
            "Ohne den Ordner programm/wheels.\n", encoding="utf-8")
        entferne(ziel)
        _bewege(zwischen, ziel)
    except OSError as exc:
        protokolliere(f"Sicherung nach {ziel} gescheitert: {exc}")
        entferne_still(zwischen)


def entferne_still(pfad: Path) -> None:
    try:
        entferne(pfad)
    except OSError as exc:
        protokolliere(f"{pfad} ließ sich nicht löschen: {exc}")


# ── Schritt 1: vorbereiten (im laufenden Programm) ───────────────────────────


def vorbereiten(wurzel: Path, sha: str | None, *, quelle: Quelle = GITHUB,
                melde: Melder = lambda _text: None,
                daten: Path | None = None) -> Auftrag:
    """Holt die neue Fassung, ohne an den laufenden Dateien etwas zu ändern."""
    daten = daten or datenordner()
    arbeit = wurzel / ARBEITSORDNER
    try:
        entferne(arbeit)
        arbeit.mkdir()
    except OSError as exc:
        raise AktualisierungsFehler(
            f"Im Programmordner {wurzel} lässt sich nichts anlegen ({exc}). "
            "Fehlen dort Schreibrechte?") from exc

    melde("Der jetzige Stand wird gesichert …")
    sichere(wurzel, daten / SICHERUNG)

    git = git_programm()
    fehler: list[str] = []
    melde("Die neue Version wird geladen …")
    if git and (wurzel / ".git").is_dir():
        try:
            neu_sha = _hole_mit_git(git, wurzel, quelle)
            protokolliere(f"git fetch: {neu_sha}", daten)
            return Auftrag("git", str(wurzel), neu_sha, str(daten))
        except AktualisierungsFehler as exc:
            fehler.append(str(exc))
            protokolliere(f"git fetch gescheitert: {exc}", daten)
    if git:
        try:
            _klone(git, arbeit / "neu", quelle)
            pruefe_baum(arbeit / "neu")
            protokolliere("git clone in den Arbeitsordner", daten)
            return Auftrag("tausch", str(wurzel), lokaler_stand(arbeit / "neu"), str(daten))
        except AktualisierungsFehler as exc:
            fehler.append(str(exc))
            protokolliere(f"git clone gescheitert: {exc}", daten)
            entferne_still(arbeit / "neu")
    try:
        ordner = _lade_zip(arbeit, sha, quelle, melde)
        pruefe_baum(ordner)
        if ordner != arbeit / "neu":
            _bewege(ordner, arbeit / "neu")
        entferne_still(arbeit / "entpackt")
        protokolliere(f"ZIP geladen: {sha or ZWEIG}", daten)
        return Auftrag("tausch", str(wurzel), sha, str(daten))
    except (AktualisierungsFehler, OSError) as exc:
        fehler.append(str(exc))
        protokolliere(f"ZIP gescheitert: {exc}", daten)
    entferne_still(arbeit)
    raise AktualisierungsFehler(fehler[-1])


# ── Schritt 2: abschließen (im Helfer, nach dem Ende des Programms) ──────────


def abschliessen(auftrag: Auftrag, *, quelle: Quelle = GITHUB) -> str:
    """Setzt die vorbereitete Fassung ein. Gibt den Text für das neue Fenster zurück."""
    wurzel = Path(auftrag.wurzel)
    daten = Path(auftrag.datenordner)
    arbeit = wurzel / ARBEITSORDNER
    if auftrag.weg == "git":
        git = git_programm()
        if git is None:
            raise AktualisierungsFehler("Git ist nicht mehr zu finden.")
        letzter: AktualisierungsFehler | None = None
        for _ in range(3):
            try:
                _setze_git(git, wurzel)
                return "Das Update wurde installiert."
            except AktualisierungsFehler as exc:
                letzter = exc
                protokolliere(f"checkout gescheitert: {exc}", daten)
                time.sleep(2)
        # Der Arbeitsbaum ist womöglich halb umgestellt. Ein Klon aus den schon
        # geholten Objekten ersetzt ihn ganz - ohne Netz.
        try:
            entferne(arbeit / "neu")
            _klone_lokal(git, wurzel, arbeit / "neu", quelle)
        except (AktualisierungsFehler, OSError) as exc:
            raise AktualisierungsFehler(f"{letzter} Auch ein neuer Klon scheiterte: {exc}") from exc
    tausche(wurzel, arbeit / "neu", arbeit / "alt")
    return "Das Update wurde installiert."


def letztes_ergebnis(daten: Path | None = None) -> tuple[bool, str] | None:
    """Was der Helfer hinterlassen hat - einmal, danach ist es gelöscht."""
    pfad = (daten or datenordner()) / ERGEBNISDATEI
    try:
        inhalt = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        pfad.unlink()
    except OSError:
        pass
    if not isinstance(inhalt, dict):
        return None
    return bool(inhalt.get("ok")), str(inhalt.get("text") or "")


# ── Prozesse ─────────────────────────────────────────────────────────────────

if sys.platform == "win32":  # pragma: no cover - nur Windows, geprüft in der Windows-CI
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _SYNCHRONIZE = 0x00100000
    _PROCESS_TERMINATE = 0x0001
    _WAIT_TIMEOUT = 0x102

    class _Prozesseintrag(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
        ]

    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Prozesseintrag)]
    _kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Prozesseintrag)]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.WaitForSingleObject.restype = wintypes.DWORD
    _kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def _prozesstabelle() -> dict[int, tuple[int, str]]:
        schnappschuss = _kernel32.CreateToolhelp32Snapshot(0x2, 0)
        if not schnappschuss or schnappschuss == wintypes.HANDLE(-1).value:
            return {}
        tabelle: dict[int, tuple[int, str]] = {}
        try:
            eintrag = _Prozesseintrag()
            eintrag.dwSize = ctypes.sizeof(_Prozesseintrag)
            weiter = _kernel32.Process32FirstW(schnappschuss, ctypes.byref(eintrag))
            while weiter:
                tabelle[eintrag.th32ProcessID] = (eintrag.th32ParentProcessID,
                                                  eintrag.szExeFile.lower())
                weiter = _kernel32.Process32NextW(schnappschuss, ctypes.byref(eintrag))
        finally:
            _kernel32.CloseHandle(schnappschuss)
        return tabelle

    def vorfahren() -> list[int]:
        """Dieser Prozess und das Python des venv davor.

        ``venv\\Scripts\\pythonw.exe`` ist nur ein Starter, der das eigentliche
        Python als Kind startet; gewartet werden muss auf beide. Bis 2026-12-11
        gehörte auch das ``cmd.exe`` von START.bat dazu, das auf das Programm
        wartete. Seither schließt START.bat sich gleich nach dem Start; seine
        Prozessnummer kann dann schon einem fremden Programm gehören, das der
        Helfer nach der Zeitgrenze beenden würde.
        """
        tabelle = _prozesstabelle()
        kette = [os.getpid()]
        aktuell = os.getpid()
        for _ in range(4):
            eltern = tabelle.get(aktuell, (0, ""))[0]
            if eltern not in tabelle:
                break
            if not tabelle[eltern][1].startswith("python"):
                break
            kette.append(eltern)
            aktuell = eltern
        return kette

    def _oeffne_prozesse(pids: Iterable[int]) -> list[Any]:
        griffe = []
        for pid in pids:
            griff = _kernel32.OpenProcess(_SYNCHRONIZE | _PROCESS_TERMINATE, False, pid)
            if griff:
                griffe.append(griff)
        return griffe

    def _warte_auf(griffe: list[Any], zeitgrenze: float) -> None:
        ende = time.monotonic() + zeitgrenze
        for griff in griffe:
            rest = max(0, int((ende - time.monotonic()) * 1000))
            if _kernel32.WaitForSingleObject(griff, rest) == _WAIT_TIMEOUT:
                # Ein Prozess, der nicht von selbst zugeht (etwa ein Programm,
                # das beim Beenden hängt): er hält Dateien des alten Stands
                # offen und darf den Tausch nicht erleben.
                protokolliere("Ein Prozess endete nicht von selbst und wird beendet.")
                _kernel32.TerminateProcess(griff, 1)
                _kernel32.WaitForSingleObject(griff, 10_000)
            _kernel32.CloseHandle(griff)

    def _starte_neu(wurzel: Path) -> None:
        """Wie ein Doppelklick: eigenes Fenster, START.bat wechselt selbst in seinen Ordner."""
        os.startfile(str(wurzel / "START.bat"))

    # Ohne jede Konsole, nicht nur ohne sichtbare: ein Kind erbt die Konsole
    # seines Elternprozesses, und ein START.bat in einer versteckten Konsole
    # liefe unsichtbar. Ohne Konsole bekommt es wie beim Doppelklick eine eigene.
    _HELFER_FLAGS = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

else:

    def vorfahren() -> list[int]:
        return [os.getpid()]

    def _oeffne_prozesse(pids: Iterable[int]) -> list[Any]:
        return list(pids)

    def _laeuft(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def _warte_auf(griffe: list[Any], zeitgrenze: float) -> None:
        ende = time.monotonic() + zeitgrenze
        for pid in griffe:
            while _laeuft(pid) and time.monotonic() < ende:
                time.sleep(0.1)

    def _starte_neu(wurzel: Path) -> None:
        protokolliere(f"Neustart nur unter Windows; bitte {wurzel} von Hand starten.")

    _HELFER_FLAGS = 0


def starte_abschluss(auftrag: Auftrag, *, warte: float = 15.0) -> None:
    """Startet den Helfer, der nach dem Ende dieses Programms austauscht.

    Gewartet wird, bis der Helfer die Prozesse, auf die er warten soll, sicher
    in der Hand hat (er legt dann ``<auftrag>.bereit`` ab) - sonst könnte eine
    frei gewordene Prozessnummer schon einem anderen Programm gehören.
    """
    daten = Path(auftrag.datenordner)
    daten.mkdir(parents=True, exist_ok=True)
    auftrag.warte_auf = vorfahren()
    pfad = daten / AUFTRAGSDATEI
    bereit = pfad.with_name(pfad.name + ".bereit")
    bereit.unlink(missing_ok=True)
    auftrag.speichern(pfad)
    programm = Path(__file__).resolve().parents[1]
    try:
        helfer = subprocess.Popen(
            [sys.executable, "-m", "app.aktualisierung", "abschliessen", str(pfad)],
            cwd=programm, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, close_fds=True, creationflags=_HELFER_FLAGS,
            start_new_session=sys.platform != "win32",
        )
    except OSError as exc:
        raise AktualisierungsFehler(f"Das Update ließ sich nicht starten: {exc}") from exc
    ende = time.monotonic() + warte
    while not bereit.exists() and time.monotonic() < ende:
        # Erst nach poll() noch einmal nach der Datei sehen: ein Helfer, der
        # nichts zu warten hatte, kann schon fertig sein.
        if helfer.poll() is not None and not bereit.exists():
            raise AktualisierungsFehler(
                f"Das Update brach sofort ab (Code {helfer.returncode}); "
                f"Einzelheiten in {daten / PROTOKOLL}.")
        time.sleep(0.05)


def _schreibe_ergebnis(daten: Path, ok: bool, text: str) -> None:
    try:
        daten.mkdir(parents=True, exist_ok=True)
        (daten / ERGEBNISDATEI).write_text(
            json.dumps({"ok": ok, "text": text}, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        protokolliere(f"Ergebnis nicht gespeichert: {exc}", daten)


def helfer(pfad: Path, *, quelle: Quelle = GITHUB,
           zeitgrenze: float = WARTE_ZEITGRENZE) -> int:
    """Der Helferprozess: warten, austauschen, Ergebnis ablegen, neu starten."""
    auftrag = Auftrag.laden(pfad)
    daten = Path(auftrag.datenordner)
    griffe = _oeffne_prozesse(auftrag.warte_auf)
    pfad.with_name(pfad.name + ".bereit").touch()
    protokolliere(f"Helfer wartet auf {auftrag.warte_auf}", daten)
    _warte_auf(griffe, zeitgrenze)
    try:
        text = abschliessen(auftrag, quelle=quelle)
        ok = True
    except AktualisierungsFehler as exc:
        text, ok = f"Das Update ist gescheitert: {exc}", False
    except Exception as exc:  # noqa: BLE001 - der Neustart muss trotzdem kommen
        text, ok = f"Das Update ist gescheitert ({type(exc).__name__}: {exc}).", False
    protokolliere(("OK: " if ok else "FEHLER: ") + text, daten)
    _schreibe_ergebnis(daten, ok, text)
    wurzel = Path(auftrag.wurzel)
    try:
        _starte_neu(wurzel)
    except OSError as exc:
        protokolliere(f"Neustart gescheitert: {exc}", daten)
    # Nach einem Fehler bleibt der Arbeitsordner liegen: misslang auch das
    # Zurückrollen, stecken in .sba-update/alt die einzigen alten Dateien.
    if ok:
        entferne_still(wurzel / ARBEITSORDNER)
    # Die .bereit-Datei bleibt liegen, bis starte_abschluss sie beim nächsten
    # Update löscht: sonst sähe ein Helfer, der schon fertig ist, wie einer aus,
    # der nie angefangen hat.
    pfad.unlink(missing_ok=True)
    return 0 if ok else 1


def main(argumente: list[str] | None = None) -> int:
    argumente = sys.argv[1:] if argumente is None else argumente
    if len(argumente) != 2 or argumente[0] != "abschliessen":
        print("Aufruf: python -m app.aktualisierung abschliessen <auftrag.json>")
        return 2
    return helfer(Path(argumente[1]))


if __name__ == "__main__":  # pragma: no cover - Einstiegspunkt des Helfers
    raise SystemExit(main())
