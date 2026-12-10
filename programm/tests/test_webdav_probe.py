"""tools/webdav_probe.py gegen den wsgidav-Testserver (tests/webdav_server.py).

Das Werkzeug läuft sonst nur von Hand gegen ein echtes IServ. Hier prüfen die
Tests, dass jede Phase gegen einen Server, der WebDAV vollständig kann, die
erwarteten Befunde liefert - und dass Phase 2 außerhalb ihres Testordners
nichts anfasst. Die Werte sind die von wsgidav, nicht die von IServ.
"""
from __future__ import annotations

import importlib.util
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from webdav_server import webdav_server

BENUTZER, PASSWORT = "probe", "geheim"
_PFAD = Path(__file__).resolve().parent.parent / "tools" / "webdav_probe.py"


@pytest.fixture(scope="module")
def probe() -> ModuleType:
    spec = importlib.util.spec_from_file_location("webdav_probe", _PFAD)
    assert spec and spec.loader
    modul = importlib.util.module_from_spec(spec)
    # Vor exec_module: die Dataclasses lösen ihre Annotationen über sys.modules auf.
    sys.modules["webdav_probe"] = modul
    spec.loader.exec_module(modul)
    return modul


@pytest.fixture()
def ohne_pausen(probe: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """Die Pausen von 1,1 s sind für Server mit sekundengenauem ETag; der
    Testserver stempelt jeden PUT ohnehin mit eigener Sekunde."""
    monkeypatch.setattr(probe, "time", SimpleNamespace(sleep=lambda _: None,
                                                       monotonic=time.monotonic))


@pytest.fixture()
def gruppe(tmp_path: Path, probe: ModuleType) -> Path:
    ordner = tmp_path / "Gruppe"
    ordner.mkdir()
    (ordner / "Bestand.xlsx").write_bytes(probe._test_mappe("Bestand"))
    (ordner / "WebDAV-Test.xlsx").write_bytes(probe._test_mappe("Testkopie"))
    # Excels Sperrdatei: ein Längenbyte, dann der Benutzername.
    (ordner / "~$WebDAV-Test.xlsx").write_bytes(b"\x06Lehrer" + b" " * 50)
    return ordner


@pytest.fixture()
def basis(tmp_path: Path, gruppe: Path) -> Iterator[str]:
    with webdav_server(tmp_path, BENUTZER, PASSWORT, fortlaufende_zeit=True) as adresse:
        yield adresse


def _befunde(bericht: object) -> dict[str, list[str]]:
    befunde: dict[str, list[str]] = {}
    for bereich, stand, _ in bericht.zeilen:  # type: ignore[attr-defined]
        befunde.setdefault(bereich, []).append(stand)
    return befunde


def test_phase_lesen(probe: ModuleType, basis: str) -> None:
    bericht = probe.Bericht()
    assert probe.phase_lesen(probe.Dav(basis, BENUTZER, PASSWORT), "Gruppe", bericht) is True

    befunde = _befunde(bericht)
    assert befunde["DAV-Klassen"] == ["ok"]
    assert befunde["Ordner"] == ["ok"]
    assert befunde["Mappe Bestand.xlsx"] == ["ok", "Info"]
    offen = [t for b, _, t in bericht.zeilen if b == "Mappe WebDAV-Test.xlsx"]
    assert "GEÖFFNET" in offen[1] and "Lehrer" in offen[1]
    assert not bericht.hat_fehler


@pytest.mark.usefixtures("ohne_pausen")
def test_phase_schreiben_findet_alle_schutzmechanismen(probe: ModuleType, basis: str,
                                                        gruppe: Path) -> None:
    vorher = sorted(p.name for p in gruppe.iterdir())
    bericht = probe.Bericht()
    probe.phase_schreiben(probe.Dav(basis, BENUTZER, PASSWORT),
                          f"Gruppe/{probe.TESTORDNER_PRAEFIX}1/", bericht)

    befunde = _befunde(bericht)
    for bereich in ("Testordner", "PUT", "GET", "openpyxl aus dem Speicher", "ETag",
                    "If-None-Match", "If-Match passend", "If-Match veraltet",
                    "If-Unmodified-Since", "MOVE überschreibt", "COPY (Backup)", "LOCK",
                    "Sperre sichtbar", "PUT ohne Token", "Zweiter LOCK", "PUT mit Token",
                    "UNLOCK", "Umlaute", "Aufräumen"):
        assert befunde[bereich] == ["ok"], (bereich, befunde.get(bereich))
    # wsgidav legt beim LOCK auf eine fehlende Datei eine leere an (RFC 4918 erlaubt es).
    assert befunde["LOCK auf fehlende Datei"] == ["Warnung"]
    assert not bericht.hat_fehler
    # Außerhalb des Testordners bleibt alles, wie es war; der Testordner ist weg.
    assert sorted(p.name for p in gruppe.iterdir()) == vorher


def test_phase_schreiben_ohne_testordner_schreibt_nichts(probe: ModuleType, basis: str,
                                                        gruppe: Path) -> None:
    bericht = probe.Bericht()
    # Gibt es den Testordner schon, scheitert MKCOL (405) und nichts weiter passiert.
    (gruppe / f"{probe.TESTORDNER_PRAEFIX}1").mkdir()
    probe.phase_schreiben(probe.Dav(basis, BENUTZER, PASSWORT),
                          f"Gruppe/{probe.TESTORDNER_PRAEFIX}1/", bericht)

    assert [(b, s) for b, s, _ in bericht.zeilen] == [("Testordner", "FEHLER")]


def test_phase_excel(probe: ModuleType, basis: str, gruppe: Path,
                     monkeypatch: pytest.MonkeyPatch) -> None:
    inhalt = (gruppe / "WebDAV-Test.xlsx").read_bytes()
    monkeypatch.setattr("builtins.input", lambda *_: "gespeichert ohne Meldung")
    bericht = probe.Bericht()
    probe.phase_excel(probe.Dav(basis, BENUTZER, PASSWORT), "Gruppe", "WebDAV-Test.xlsx", bericht)

    befunde = _befunde(bericht)
    assert befunde["Geöffnet?"] == ["ok"]
    assert befunde["GET bei offener Datei"] == ["ok"]
    # wsgidav weiß nichts von Excel: es sperrt und lässt überschreiben.
    assert befunde["LOCK bei offener Datei"] == ["Warnung"]
    assert befunde["PUT bei offener Datei"] == ["Warnung"]
    assert befunde["MOVE bei offener Datei"] == ["Warnung"]
    assert befunde["Excel bei Skript-Sperre"] == ["Info"]
    assert not bericht.hat_fehler
    # Geschrieben wurden dieselben Bytes; die Nachbardatei ist wieder weg.
    assert (gruppe / "WebDAV-Test.xlsx").read_bytes() == inhalt
    assert not list(gruppe.glob(".*webdav-probe.tmp"))


def test_phase_excel_ohne_testkopie(probe: ModuleType, basis: str) -> None:
    bericht = probe.Bericht()
    probe.phase_excel(probe.Dav(basis, BENUTZER, PASSWORT), "Gruppe", "Fehlt-test.xlsx", bericht)

    assert [(b, s) for b, s, _ in bericht.zeilen] == [("Excel-Test", "FEHLER")]


def _main(probe: ModuleType, monkeypatch: pytest.MonkeyPatch, argv: list[str],
          antwort: str = "n") -> int:
    monkeypatch.setattr(probe.getpass, "getpass", lambda *_: PASSWORT)
    monkeypatch.setattr("builtins.input", lambda *_: antwort)
    return int(probe.main(argv))


def test_main_ordneruebersicht(probe: ModuleType, basis: str, tmp_path: Path,
                               monkeypatch: pytest.MonkeyPatch,
                               capsys: pytest.CaptureFixture[str]) -> None:
    datei = tmp_path / "bericht.txt"
    code = _main(probe, monkeypatch, ["--basis-url", basis, "--benutzer", BENUTZER,
                                      "--datei", str(datei)])

    assert code == 0
    assert "Ordnerübersicht" in capsys.readouterr().out
    assert "Gruppe" in datei.read_text(encoding="utf-8")
    assert PASSWORT not in datei.read_text(encoding="utf-8")


@pytest.mark.parametrize(("argv", "antwort", "erwartet"), [
    (["--nur-lesen"], "n", "--nur-lesen"),
    ([], "n", "nicht bestätigt"),
    (["--excel-test", "WebDAV-Test.xlsx"], "n", "nicht bestätigt"),
])
def test_main_ueberspringt_ohne_bestaetigung(probe: ModuleType, basis: str,
                                             monkeypatch: pytest.MonkeyPatch,
                                             capsys: pytest.CaptureFixture[str],
                                             argv: list[str], antwort: str,
                                             erwartet: str) -> None:
    code = _main(probe, monkeypatch, ["--basis-url", basis, "--benutzer", BENUTZER,
                                      "--ordner", "Gruppe", *argv], antwort)

    ausgabe = capsys.readouterr().out
    assert code == 0, ausgabe
    assert any("übersprungen" in z and erwartet in z for z in ausgabe.splitlines()), ausgabe


@pytest.mark.usefixtures("ohne_pausen")
def test_main_phase_zwei_nach_bestaetigung(probe: ModuleType, basis: str, gruppe: Path,
                                           monkeypatch: pytest.MonkeyPatch,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    vorher = sorted(p.name for p in gruppe.iterdir())
    code = _main(probe, monkeypatch, ["--basis-url", basis, "--benutzer", BENUTZER,
                                      "--ordner", "Gruppe"], "j")

    ausgabe = capsys.readouterr().out
    assert code == 0, ausgabe
    assert "Phase 2 - schreiben im Testordner" in ausgabe
    assert "Kein harter Fehler gefunden." in ausgabe
    assert sorted(p.name for p in gruppe.iterdir()) == vorher


@pytest.mark.parametrize(("argv", "meldung"), [
    (["--basis-url", "http://beispiel.de/webdav/"], "Nur https"),
    ([], "--domain oder --basis-url"),
    (["--domain", "schule.de", "--excel-test", "Bestand.xlsx", "--ordner", "G"], "test"),
    (["--domain", "schule.de", "--beobachten", "0.5", "--ordner", "G"], "mindestens 1"),
    (["--domain", "schule.de", "--beobachten"], "brauchen --ordner"),
    (["--domain", "schule.de", "--beobachten", "--excel-test", "a-test.xlsx", "--ordner", "G"],
     "nicht zusammen"),
])
def test_main_weist_gefaehrliche_aufrufe_ab(probe: ModuleType, argv: list[str], meldung: str,
                                           capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as fehler:
        probe.main(argv)

    assert fehler.value.code == 2
    assert meldung in capsys.readouterr().err
