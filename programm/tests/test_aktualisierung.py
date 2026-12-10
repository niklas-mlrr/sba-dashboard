"""Updates: prüfen, holen (Git, frischer Klon, ZIP), austauschen, zurückrollen.

„GitHub“ ist hier ein lokales Repo, das ZIP baut ``git archive`` wie bei GitHub,
und die Ref-Liste wird nicht über HTTP gefragt, sondern aus dem Repo gelesen.
Kein Test geht ins Netz.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from app import aktualisierung as akt
from app.aktualisierung import AktualisierungsFehler, Auftrag, Pruefung, Quelle

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="kein git")

_GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "core.autocrlf=false", "-c", "init.defaultBranch=main",
        "-c", "commit.gpgsign=false"]


def _git(ordner: Path, *argumente: str) -> str:
    return subprocess.run([*_GIT, *argumente], cwd=ordner, check=True,
                          capture_output=True, text=True).stdout.strip()


def _schreibe(ordner: Path, dateien: dict[str, str]) -> None:
    for name, inhalt in dateien.items():
        pfad = ordner / name
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")


def _fassung(version: str) -> dict[str, str]:
    return {
        "START.bat": f"@echo off\nrem {version}\n",
        "programm/app/__init__.py": f'__version__ = "{version}"\n',
        "programm/wheels/iserv_ausleihe_api-1-py3-none-any.whl": version,
        "programm/STAND": "$Format:%H$\n",
        ".gitattributes": "/programm/STAND export-subst\n",
    }


@pytest.fixture
def github(tmp_path: Path) -> Path:
    """Das „GitHub-Repo“ mit einer ersten Fassung."""
    repo = tmp_path / "github"
    repo.mkdir()
    _git(repo, "init", "-q")
    _schreibe(repo, _fassung("1"))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "eins")
    return repo


def _neue_fassung(repo: Path, version: str = "2") -> str:
    _schreibe(repo, _fassung(version))
    (repo / "programm/app/neu.py").write_text("NEU = True\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", f"fassung {version}")
    return _git(repo, "rev-parse", "HEAD")


def _quelle(repo: Path, tmp_path: Path) -> Quelle:
    """ZIP-Adresse wie bei GitHub: je Commit ein Archiv, gebaut von git archive."""
    archive = tmp_path / "archive"
    archive.mkdir(exist_ok=True)
    for sha in _git(repo, "rev-list", "--all").split():
        ziel = archive / f"{sha}.zip"
        if not ziel.exists():
            _git(repo, "archive", "--format=zip", f"--prefix=sba-dashboard-{sha}/",
                 "-o", str(ziel), sha)
    return Quelle(repo=str(repo), zip=archive.as_uri() + "/{ref}.zip")


def _klon(repo: Path, ziel: Path) -> Path:
    subprocess.run([*_GIT, "clone", "-q", str(repo), str(ziel)], check=True,
                   capture_output=True)
    return ziel


def _zip_installation(repo: Path, ziel: Path) -> Path:
    """Wie ein entpackter ZIP-Download: kein .git, STAND mit dem Commit."""
    archiv = ziel.with_suffix(".zip")
    _git(repo, "archive", "--format=zip", "-o", str(archiv), "HEAD")
    with zipfile.ZipFile(archiv) as datei:
        datei.extractall(ziel)
    return ziel


def _durchlauf(wurzel: Path, quelle: Quelle, daten: Path, sha: str | None) -> Auftrag:
    auftrag = akt.vorbereiten(wurzel, sha, quelle=quelle, daten=daten)
    assert akt.abschliessen(auftrag, quelle=quelle) == "Das Update wurde installiert."
    return auftrag


# ── Stand ────────────────────────────────────────────────────────────────────


def test_lokaler_stand_aus_klon_lose_und_gepackt(github: Path, tmp_path: Path):
    klon = _klon(github, tmp_path / "klon")
    sha = _git(github, "rev-parse", "HEAD")
    assert akt.lokaler_stand(klon) == sha
    _git(klon, "pack-refs", "--all")
    assert akt.lokaler_stand(klon) == sha
    _git(klon, "checkout", "-q", "--detach")
    assert akt.lokaler_stand(klon) == sha


def test_lokaler_stand_aus_dem_zip(github: Path, tmp_path: Path):
    """export-subst setzt den Commit in programm/STAND ein - wie GitHubs ZIP."""
    wurzel = _zip_installation(github, tmp_path / "zip")
    assert akt.lokaler_stand(wurzel) == _git(github, "rev-parse", "HEAD")


def test_ohne_stand_gilt_ein_update_als_verfuegbar(tmp_path: Path):
    _schreibe(tmp_path, {"programm/STAND": "$Format:%H$\n"})
    assert akt.lokaler_stand(tmp_path) is None
    assert Pruefung(lokal=None, entfernt="a" * 40).neu


def test_stand_aus_info_refs():
    """Die Antwort von github.com/...git/info/refs?service=git-upload-pack."""
    kopf = "a" * 40
    haupt = "b" * 40
    daten = (b"001e# service=git-upload-pack\n0000"
             + f"0155{kopf} HEAD\0multi_ack thin-pack symref=HEAD:refs/heads/main\n".encode()
             + f"003f{kopf} refs/heads/feature\n".encode()
             + f"003f{haupt} refs/heads/main\n".encode()
             + f"003f{kopf} refs/heads/main-alt\n0000".encode())
    assert akt.stand_aus_info_refs(daten) == haupt
    assert akt.stand_aus_info_refs(b"0000") is None


def test_pruefe_vergleicht_lokal_und_github(github: Path, tmp_path: Path, monkeypatch):
    klon = _klon(github, tmp_path / "klon")
    sha = _git(github, "rev-parse", "HEAD")
    monkeypatch.setattr(akt, "entfernter_stand", lambda _quelle=None: sha)
    assert not akt.pruefe(klon).neu
    assert "neuesten Stand" in akt.pruefe(klon).text
    neu = _neue_fassung(github)
    monkeypatch.setattr(akt, "entfernter_stand", lambda _quelle=None: neu)
    assert akt.pruefe(klon).neu
    assert "neue Version" in akt.pruefe(klon).text


def test_entfernter_stand_meldet_ein_fehlendes_netz_im_klartext(monkeypatch):
    def _kein_netz(_url, _zeit):
        raise OSError("Name or service not known")

    monkeypatch.setattr(akt, "_oeffne", _kein_netz)
    with pytest.raises(AktualisierungsFehler, match="Internetverbindung"):
        akt.entfernter_stand()


def test_den_knopf_gibt_es_nur_mit_programmordner(tmp_path: Path, monkeypatch):
    monkeypatch.delenv(akt.UMGEBUNG, raising=False)
    assert akt.programmordner() is None
    monkeypatch.setenv(akt.UMGEBUNG, str(tmp_path))
    assert akt.programmordner() is None          # ohne START.bat und programm/
    _schreibe(tmp_path, {"START.bat": "", "programm/x": ""})
    monkeypatch.setenv(akt.UMGEBUNG, str(tmp_path) + os.sep)  # wie %~dp0
    assert akt.programmordner() == tmp_path


# ── Die drei Wege ────────────────────────────────────────────────────────────


def test_klon_wird_hart_auf_den_neuen_stand_gesetzt(github: Path, tmp_path: Path):
    """Lokale Änderungen verhindern das Update nicht, sie gehen verloren."""
    wurzel = _klon(github, tmp_path / "installation")
    _schreibe(wurzel, {
        "programm/app/__init__.py": "kaputt von Hand\n",      # geändert
        "programm/app/liegengeblieben.py": "x\n",              # nicht im Repo
        "programm/python/python.exe": "portabel\n",            # bleibt
    })
    _git(wurzel, "commit", "-qam", "lokaler Commit, der nie gepusht wird")
    neu = _neue_fassung(github)
    quelle = _quelle(github, tmp_path)
    daten = tmp_path / "daten"

    auftrag = _durchlauf(wurzel, quelle, daten, neu)

    assert auftrag.weg == "git"
    assert akt.lokaler_stand(wurzel) == neu
    assert (wurzel / "programm/app/__init__.py").read_text() == '__version__ = "2"\n'
    assert (wurzel / "programm/app/neu.py").exists()
    assert not (wurzel / "programm/app/liegengeblieben.py").exists()
    assert (wurzel / "programm/python/python.exe").read_text() == "portabel\n"
    assert _git(wurzel, "status", "--porcelain", "--untracked-files=no") == ""
    assert _git(wurzel, "config", "remote.origin.pushurl") == akt.KEIN_PUSH
    # Die Sicherung hat den alten, von Hand geänderten Stand - ohne wheels.
    sicherung = daten / akt.SICHERUNG
    assert (sicherung / "programm/app/__init__.py").read_text() == "kaputt von Hand\n"
    assert not (sicherung / "programm/wheels").exists()
    assert not (sicherung / "programm/python").exists()


def test_zip_installation_wird_mit_git_zum_klon(github: Path, tmp_path: Path):
    wurzel = _zip_installation(github, tmp_path / "installation")
    _schreibe(wurzel, {"programm/python/python.exe": "portabel\n",
                       "Notizen der Lehrkraft.txt": "bleibt\n"})
    neu = _neue_fassung(github)
    quelle = _quelle(github, tmp_path)

    auftrag = _durchlauf(wurzel, quelle, tmp_path / "daten", neu)

    assert auftrag.weg == "tausch"
    assert (wurzel / ".git").is_dir()
    assert akt.lokaler_stand(wurzel) == neu
    assert (wurzel / "programm/app/neu.py").exists()
    assert (wurzel / "programm/python/python.exe").read_text() == "portabel\n"
    assert (wurzel / "Notizen der Lehrkraft.txt").read_text() == "bleibt\n"
    assert not (wurzel / akt.ARBEITSORDNER / "neu" / "programm").exists()
    assert _git(wurzel, "config", "remote.origin.pushurl") == akt.KEIN_PUSH


def test_ohne_git_kommt_das_zip(github: Path, tmp_path: Path, monkeypatch):
    wurzel = _klon(github, tmp_path / "installation")
    _schreibe(wurzel, {"programm/python/python.exe": "portabel\n"})
    neu = _neue_fassung(github)
    quelle = _quelle(github, tmp_path)
    monkeypatch.setattr(akt, "git_programm", lambda: None)

    auftrag = _durchlauf(wurzel, quelle, tmp_path / "daten", neu)

    assert auftrag.weg == "tausch"
    # Das ZIP ersetzt den ganzen Baum, auch das alte .git, das nicht mehr passt.
    assert not (wurzel / ".git").exists()
    assert akt.lokaler_stand(wurzel) == neu
    assert (wurzel / "programm/app/neu.py").exists()
    assert (wurzel / "programm/python/python.exe").read_text() == "portabel\n"


def test_kaputtes_git_faellt_auf_klon_und_zip_zurueck(github: Path, tmp_path: Path):
    """Ein .git, mit dem Git nichts anfangen kann, und eine Quelle, die Git nicht
    erreicht: dann trägt das ZIP."""
    wurzel = _zip_installation(github, tmp_path / "installation")
    (wurzel / ".git").mkdir()                        # leer, also kaputt
    neu = _neue_fassung(github)
    quelle = _quelle(github, tmp_path)
    quelle = Quelle(repo=str(tmp_path / "gibt-es-nicht"), zip=quelle.zip)

    auftrag = _durchlauf(wurzel, quelle, tmp_path / "daten", neu)

    assert auftrag.weg == "tausch"
    assert akt.lokaler_stand(wurzel) == neu


def test_scheitert_alles_bleibt_die_installation_unberuehrt(github: Path, tmp_path: Path):
    wurzel = _klon(github, tmp_path / "installation")
    vorher = akt.lokaler_stand(wurzel)
    quelle = Quelle(repo=str(tmp_path / "gibt-es-nicht"),
                    zip=(tmp_path / "auch-nicht").as_uri() + "/{ref}.zip")
    with pytest.raises(AktualisierungsFehler):
        akt.vorbereiten(wurzel, "c" * 40, quelle=quelle, daten=tmp_path / "daten")
    assert akt.lokaler_stand(wurzel) == vorher
    assert (wurzel / "programm/app/__init__.py").read_text() == '__version__ = "1"\n'
    assert not (wurzel / akt.ARBEITSORDNER).exists()


def test_unvollstaendige_fassung_wird_nicht_eingesetzt(tmp_path: Path):
    _schreibe(tmp_path / "neu", {"START.bat": "x"})
    with pytest.raises(AktualisierungsFehler, match="unvollständig"):
        akt.pruefe_baum(tmp_path / "neu")


def test_zip_mit_pfad_nach_draussen_wird_abgelehnt(tmp_path: Path):
    archiv = tmp_path / "boese.zip"
    with zipfile.ZipFile(archiv, "w") as datei:
        datei.writestr("../draussen.txt", "x")
    arbeit = tmp_path / "arbeit"
    arbeit.mkdir()
    quelle = Quelle(repo="", zip=tmp_path.as_uri() + "/boese.zip")
    with pytest.raises(AktualisierungsFehler, match="Unzulässiger Pfad"):
        akt._lade_zip(arbeit, None, quelle, lambda _t: None)
    assert not (tmp_path / "draussen.txt").exists()


# ── Tausch und Zurückrollen ──────────────────────────────────────────────────


def test_gescheiterter_tausch_rollt_zurueck(github: Path, tmp_path: Path, monkeypatch):
    wurzel = _zip_installation(github, tmp_path / "installation")
    neu = tmp_path / "neu"
    _schreibe(neu, _fassung("2"))
    echt = akt._bewege

    def _bewege(quelle: Path, ziel: Path, versuche: int = 10) -> None:
        if quelle == neu / "programm":
            raise PermissionError("gesperrt von einem Virenscanner")
        echt(quelle, ziel, versuche=1)

    monkeypatch.setattr(akt, "_bewege", _bewege)
    with pytest.raises(AktualisierungsFehler, match="alte Stand ist erhalten"):
        akt.tausche(wurzel, neu, tmp_path / "alt")
    assert (wurzel / "START.bat").read_text() == "@echo off\nrem 1\n"
    assert (wurzel / "programm/app/__init__.py").read_text() == '__version__ = "1"\n'


def test_gescheiterter_checkout_ersetzt_den_klon_aus_den_geholten_objekten(
        github: Path, tmp_path: Path, monkeypatch):
    """Ohne Netz: der Klon wird aus dem schon geholten Stand neu gebaut."""
    wurzel = _klon(github, tmp_path / "installation")
    neu = _neue_fassung(github)
    quelle = _quelle(github, tmp_path)
    auftrag = akt.vorbereiten(wurzel, neu, quelle=quelle, daten=tmp_path / "daten")
    assert auftrag.weg == "git"

    def _gesperrt(_git: str, _wurzel: Path) -> None:
        raise AktualisierungsFehler("git checkout ist gescheitert: Permission denied")

    monkeypatch.setattr(akt, "_setze_git", _gesperrt)
    monkeypatch.setattr(akt.time, "sleep", lambda _s: None)
    akt.entferne(github)                             # kein „Netz“ mehr (rmtree scheitert
                                                     # unter Windows an Git-Objekten)
    assert akt.abschliessen(auftrag, quelle=quelle) == "Das Update wurde installiert."
    assert akt.lokaler_stand(wurzel) == neu
    assert (wurzel / "programm/app/neu.py").exists()
    assert _git(wurzel, "config", "remote.origin.pushurl") == akt.KEIN_PUSH


# ── Helfer und Ergebnis ──────────────────────────────────────────────────────


def test_der_helfer_tauscht_meldet_und_startet_neu(github: Path, tmp_path: Path, monkeypatch):
    wurzel = _zip_installation(github, tmp_path / "installation")
    neu = _neue_fassung(github)
    quelle = _quelle(github, tmp_path)
    daten = tmp_path / "daten"
    auftrag = akt.vorbereiten(wurzel, neu, quelle=quelle, daten=daten)
    neu_gestartet: list[Path] = []
    monkeypatch.setattr(akt, "_starte_neu", neu_gestartet.append)
    pfad = daten / akt.AUFTRAGSDATEI
    auftrag.warte_auf = [999_999_999]                # gibt es nicht: nicht warten
    auftrag.speichern(pfad)

    assert akt.helfer(pfad, quelle=quelle, zeitgrenze=1) == 0

    assert neu_gestartet == [wurzel]
    assert akt.lokaler_stand(wurzel) == neu
    assert not (wurzel / akt.ARBEITSORDNER).exists()
    assert not pfad.exists()
    assert akt.letztes_ergebnis(daten) == (True, "Das Update wurde installiert.")
    assert akt.letztes_ergebnis(daten) is None       # nur einmal
    assert "OK" in (daten / akt.PROTOKOLL).read_text(encoding="utf-8")


def test_ein_gescheiterter_helfer_startet_trotzdem_neu(tmp_path: Path, monkeypatch):
    wurzel = tmp_path / "installation"
    _schreibe(wurzel, _fassung("1"))
    (wurzel / akt.ARBEITSORDNER).mkdir()             # ohne "neu"
    daten = tmp_path / "daten"
    daten.mkdir()
    neu_gestartet: list[Path] = []
    monkeypatch.setattr(akt, "_starte_neu", neu_gestartet.append)
    pfad = daten / akt.AUFTRAGSDATEI
    Auftrag("tausch", str(wurzel), None, str(daten)).speichern(pfad)

    assert akt.helfer(pfad, zeitgrenze=1) == 1

    assert neu_gestartet == [wurzel]
    ok, text = akt.letztes_ergebnis(daten) or (True, "")
    assert not ok and "gescheitert" in text
    assert (wurzel / "programm/app/__init__.py").exists()
    assert (wurzel / akt.ARBEITSORDNER).exists()     # bleibt für die Spurensuche


@pytest.mark.skipif(sys.platform == "win32",
                    reason="der Helfer würde unter Windows ein START.bat-Fenster öffnen")
def test_starte_abschluss_wartet_bis_der_helfer_bereit_ist(tmp_path: Path, monkeypatch):
    """Ein echter Helferprozess: er legt die .bereit-Datei ab, bevor er wartet."""
    daten = tmp_path / "daten"
    wurzel = tmp_path / "installation"
    _schreibe(wurzel, _fassung("1"))
    monkeypatch.setattr(akt, "vorfahren", lambda: [999_999_999])
    auftrag = Auftrag("tausch", str(wurzel), None, str(daten))
    akt.starte_abschluss(auftrag, warte=60)
    assert (daten / (akt.AUFTRAGSDATEI + ".bereit")).exists()


def test_der_helfer_ist_als_modul_aufrufbar(tmp_path: Path):
    lauf = subprocess.run([sys.executable, "-m", "app.aktualisierung"], capture_output=True,
                          text=True, cwd=Path(akt.__file__).resolve().parents[1])
    assert lauf.returncode == 2
    assert "abschliessen" in lauf.stdout


def test_auftrag_uebersteht_json(tmp_path: Path):
    auftrag = Auftrag("git", "C:\\Schule\\SBA", "d" * 40, "C:\\Daten", [1, 2])
    auftrag.speichern(tmp_path / "a.json")
    assert Auftrag.laden(tmp_path / "a.json") == auftrag
    assert json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))["weg"] == "git"


@pytest.mark.skipif(sys.platform != "win32", reason="Prozesskette nur unter Windows")
def test_vorfahren_beginnt_mit_diesem_prozess():  # pragma: no cover - Windows-CI
    kette = akt.vorfahren()
    assert kette[0] == os.getpid()
    assert len(set(kette)) == len(kette)


def test_warten_auf_einen_beendeten_prozess_kehrt_sofort_zurueck():
    kind = subprocess.Popen([sys.executable, "-c", "pass"])
    kind.wait()
    griffe = akt._oeffne_prozesse([kind.pid])
    akt._warte_auf(griffe, 5)
