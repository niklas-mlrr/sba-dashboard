"""WebdavDatei gegen wsgidav: die Fälle aus dem Umbauplan (docs/roadmap.md).

Was die API-Abläufe auf beiden Ablagen gleich tun, prüfen die Tests mit der
Marke ``beide_ablagen``. Hier steht, was es nur bei WebDAV gibt: ``~$`` neben
der Mappe, eine WebDAV-Sperre von Excel, eine fremde Änderung zwischen Sperren
und Speichern, eine kurz verschwundene Mappe und der Schutz vor 0 Byte.
"""
from __future__ import annotations

import contextvars
import os
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import requests
from openpyxl import Workbook, load_workbook

from app.ablage import WebdavDatei
from app.excel import ExcelFehlt, Gesperrt, Konflikt
from app.webdav import (
    APPLE_BESITZER,
    SPERR_BESITZER,
    AnmeldungAbgelehnt,
    KeineSchreibrechte,
    NichtErreichbar,
    Verbindung,
    eine_liste_je_aufruf,
    lies_multistatus,
    ohne_listenspeicher,
)
from conftest import TEST_BENUTZER, TEST_PASSWORT
from tests.webdav_server import webdav_server

ORDNER = "Gruppe Ausleihe"
NAME = "Planungsbücherliste 2026-2027.xlsx"


def _mappe(text: str = "alt") -> Workbook:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws["A1"] = text
    ws["A2"] = "=1+1"
    return wb


@pytest.fixture()
def wurzel(tmp_path: Path) -> Path:
    ordner = tmp_path / "dav"
    (ordner / ORDNER).mkdir(parents=True)
    _mappe().save(ordner / ORDNER / NAME)
    return ordner


@pytest.fixture()
def basis(wurzel: Path) -> Iterator[str]:
    with webdav_server(wurzel, TEST_BENUTZER, TEST_PASSWORT) as adresse:
        yield adresse


@pytest.fixture()
def verbindung(basis: str) -> Verbindung:
    return Verbindung(basis, TEST_BENUTZER, TEST_PASSWORT)


@pytest.fixture()
def datei(verbindung: Verbindung) -> WebdavDatei:
    return WebdavDatei(verbindung, f"{ORDNER}/{NAME}", warte_fehlend=0.5, takt=0.05,
                       warte_dashboard=0.5)


@pytest.fixture()
def pfad(wurzel: Path) -> Path:
    return wurzel / ORDNER / NAME


def _a1(pfad: Path) -> object:
    ws = load_workbook(pfad).active
    assert ws is not None
    return ws["A1"].value


def _fremd_sperren(verbindung: Verbindung, besitzer: str) -> str:
    """Eine Sperre, wie Excel über ein WebDAV-Laufwerk sie setzt."""
    lockinfo = ('<?xml version="1.0" encoding="utf-8"?><d:lockinfo xmlns:d="DAV:">'
                "<d:lockscope><d:exclusive/></d:lockscope><d:locktype><d:write/></d:locktype>"
                f"<d:owner><d:href>{besitzer}</d:href></d:owner></d:lockinfo>")
    antwort = requests.request("LOCK", verbindung.url(f"{ORDNER}/{NAME}"),
                               data=lockinfo.encode(), auth=(TEST_BENUTZER, TEST_PASSWORT),
                               headers={"Timeout": "Second-60", "Depth": "0"}, timeout=5)
    assert antwort.status_code == 200, antwort.text
    return antwort.headers["Lock-Token"]


def _excel_sperrdatei(name: str) -> bytes:
    """``~$``-Datei, wie Excel unter Windows sie schreibt: Länge, 0, UTF-16LE."""
    return bytes([len(name), 0]) + name.encode("utf-16-le") + b"\0" * 20


# ── Lesen ────────────────────────────────────────────────────────────────────


def test_lesen_zustand_und_name(datei: WebdavDatei, pfad: Path):
    assert datei.name == NAME
    assert datei.gibt_es()
    assert datei.zustand().mtime == int(pfad.stat().st_mtime)
    wb = datei.lade()
    assert wb.active["A2"].value == "=1+1"
    assert datei.ort.endswith(f"{ORDNER}/{NAME}")
    assert not datei.geoeffnet()
    assert datei.geoeffnet_von() is None


def test_fehlende_mappe(verbindung: Verbindung):
    datei = WebdavDatei(verbindung, f"{ORDNER}/gibt-es-nicht.xlsx", warte_fehlend=0.1, takt=0.05)
    start = time.monotonic()
    assert not datei.gibt_es()
    # Ohne ~$ daneben wartet gibt_es nicht - eine Mappe, die es nicht gibt, soll
    # die Planung nicht jedes Mal um die Wartezeit verzögern.
    assert time.monotonic() - start < 0.1
    with pytest.raises(ExcelFehlt):
        datei.lade()
    with pytest.raises(ExcelFehlt):
        datei.zustand()


def test_ohne_ordner_gibt_es_die_datei_nicht(verbindung: Verbindung):
    """Ein Jahresordner entsteht erst mit seiner ersten Datei (2026-12-09).

    Bis dahin heißt sein Fehlen nur „keine Datei“ - wie auf der Platte. Lesen
    und der Stand bleiben ein Fehler mit dem fehlenden Ordner im Satz.
    """
    datei = WebdavDatei(verbindung, "gibt-es-nicht/Mappe.xlsx", warte_fehlend=0.1, takt=0.05)
    assert not datei.gibt_es()
    with pytest.raises(ExcelFehlt, match="Ordner nicht gefunden"):
        datei.zustand()


def test_kurz_verschwundene_mappe_wird_abgewartet(datei: WebdavDatei, pfad: Path):
    """Finder ersetzt die Mappe beim Speichern; sie fehlt ein paar Sekunden."""
    weg = pfad.with_name("beiseite.xlsx")
    pfad.rename(weg)
    zurueck = threading.Timer(0.2, weg.rename, args=(pfad,))
    zurueck.start()
    try:
        assert datei.lade().active["A1"].value == "alt"
    finally:
        zurueck.join()


def test_sperren_wartet_auf_verschwundene_mappe_und_sperrt_sie_nie_leer(
    datei: WebdavDatei, pfad: Path,
):
    """Fehlt die Mappe, gibt es keinen LOCK - der könnte eine leere Datei anlegen."""
    pfad.unlink()
    with pytest.raises(ExcelFehlt), datei.sperren():
        pass
    assert not pfad.exists()


@pytest.mark.parametrize("kommt_zurueck", [True, False])
def test_lock_legt_im_fenster_nach_dem_blick_keine_leere_mappe_zurueck(
    datei: WebdavDatei, pfad: Path, monkeypatch, kommt_zurueck: bool,
):
    """Die Mappe verschwindet zwischen Ordnerliste und LOCK (Finder ersetzt sie).

    IServ legt dann wie wsgidav eine leere Datei an (LOCK 201, gemessen
    2026-12-08). Die muss wieder weg - sonst stünde eine 0-Byte-Mappe da, wenn
    das Ersetzen scheitert.
    """
    beiseite = pfad.with_name("beiseite.xlsx")
    echt = datei.verbindung.sperre
    versuche: list[bool] = []

    def verschwindet_vorher(ziel: str, **kwargs: object):
        if not versuche:
            pfad.rename(beiseite)
            if kommt_zurueck:
                # replace, nicht rename: steht dort gerade die leere Datei, die
                # der LOCK angelegt hat, überschreibt rename sie nur unter
                # POSIX - unter Windows scheiterte es im Timer-Thread
                # (WinError 183), und die Mappe kam nie zurück (CI 2026-12-10).
                threading.Timer(0.15, beiseite.replace, args=(pfad,)).start()
        sperre = echt(ziel, **kwargs)  # type: ignore[arg-type]
        versuche.append(bool(sperre and sperre.angelegt))
        return sperre

    monkeypatch.setattr(datei.verbindung, "sperre", verschwindet_vorher)
    if kommt_zurueck:
        with datei.sperren():
            assert datei.lade().active["A1"].value == "alt"
        assert versuche[0] is True
    else:
        with pytest.raises(ExcelFehlt), datei.sperren():
            pass
        assert not pfad.exists()


def test_leere_mappe_ist_kein_erfolgreiches_laden(datei: WebdavDatei, pfad: Path):
    pfad.write_bytes(b"")
    with pytest.raises(ExcelFehlt, match="0 Byte"):
        datei.lade()
    with pytest.raises(ExcelFehlt, match="0 Byte"), datei.sperren():
        pass


# ── Speichern ────────────────────────────────────────────────────────────────


def test_speichern_ersetzt_sichert_und_raeumt_auf(datei: WebdavDatei, pfad: Path, wurzel: Path):
    vorher = datei.zustand().mtime
    with datei.sperren():
        wb = datei.lade()
        wb.active["A1"] = "neu"
        backup = datei.speichere(wb, backups_behalten=30)
    assert _a1(pfad) == "neu"
    assert backup is not None
    assert _a1(wurzel / ORDNER / "backups" / backup) == "alt"
    # Der Versionsstand hat sich bewegt, auch wenn alles in einer Sekunde lag.
    assert datei.zustand().mtime != vorher
    # Keine Nachbardatei, keine Sperre übrig.
    assert sorted(p.name for p in (wurzel / ORDNER).iterdir()) == sorted([NAME, "backups"])
    eintrag = datei.verbindung.eintrag(datei.pfad)
    assert eintrag is not None and eintrag.sperr_besitzer == ()


def test_speichern_ohne_sperren_sperrt_selbst(datei: WebdavDatei, pfad: Path):
    datei.speichere(_mappe("ohne Zug"), backups_behalten=0)
    assert _a1(pfad) == "ohne Zug"


def test_zweimal_speichern_in_einem_zug(datei: WebdavDatei, pfad: Path):
    """Der MOVE hebt die Sperre auf; das zweite Speichern sperrt neu."""
    with datei.sperren():
        datei.speichere(_mappe("eins"), backups_behalten=30)
        datei.speichere(_mappe("zwei"), backups_behalten=30)
    assert _a1(pfad) == "zwei"


def test_backups_werden_gekuerzt(datei: WebdavDatei, wurzel: Path):
    backups = wurzel / ORDNER / "backups"
    backups.mkdir()
    for nummer in range(4):
        alt = backups / f"alt-{nummer}.xlsx"
        _mappe().save(alt)
        os.utime(alt, (1_000_000 + nummer, 1_000_000 + nummer))
    neu = datei.speichere(_mappe("neu"), backups_behalten=2)
    # Die neue Sicherung und die jüngste alte bleiben.
    assert {p.name for p in backups.iterdir()} == {neu, "alt-3.xlsx"}


def test_excel_offen_ueber_smb_verhindert_das_speichern(datei: WebdavDatei, pfad: Path):
    """``~$`` mit Namen: Excel am Schulrechner, keine WebDAV-Sperre."""
    (pfad.parent / f"~${NAME}").write_bytes(_excel_sperrdatei("Frau Müller"))
    assert datei.geoeffnet()
    assert datei.geoeffnet_von() == "Frau Müller"
    with pytest.raises(Gesperrt) as fehler, datei.sperren():
        pass
    assert fehler.value.benutzer == "Frau Müller"
    assert "Frau Müller" in str(fehler.value)
    assert _a1(pfad) == "alt"


def test_sperrdatei_erscheint_zwischen_sperren_und_speichern(datei: WebdavDatei, pfad: Path,
                                                             wurzel: Path):
    with datei.sperren():
        wb = datei.lade()
        (pfad.parent / f"~${NAME}").write_bytes(_excel_sperrdatei("Herr Klein"))
        with pytest.raises(Gesperrt, match="Herr Klein"):
            datei.speichere(wb, backups_behalten=30)
    assert _a1(pfad) == "alt"
    assert not (wurzel / ORDNER / "backups").exists()


def test_leere_sperrdatei_mit_webdav_sperre_nennt_den_sperrbesitzer(
    datei: WebdavDatei, verbindung: Verbindung, pfad: Path,
):
    """Windows-WebDAV-Laufwerk: ``~$`` bleibt leer, die Sperre nennt den IServ-Benutzer."""
    (pfad.parent / f"~${NAME}").write_bytes(b"")
    _fremd_sperren(verbindung, "m.mueller")
    assert datei.geoeffnet_von() == "m.mueller"
    with pytest.raises(Gesperrt) as fehler, datei.sperren():
        pass
    assert fehler.value.benutzer == "m.mueller"


def test_webdav_sperre_von_finder_am_mac(datei: WebdavDatei, verbindung: Verbindung):
    _fremd_sperren(verbindung, APPLE_BESITZER)
    assert datei.geoeffnet()
    assert datei.geoeffnet_von() == "jemandem an einem Mac"
    with pytest.raises(Gesperrt, match="an einem Mac"), datei.sperren():
        pass


def test_libreoffice_sperrdatei(datei: WebdavDatei, pfad: Path):
    (pfad.parent / f".~lock.{NAME}#").write_text("Anna Schmidt,aschmidt,PC12,08.12.2026 10:00,;")
    assert datei.geoeffnet_von() == "Anna Schmidt"


def test_anderes_dashboard_wird_abgewartet(datei: WebdavDatei, verbindung: Verbindung,
                                           pfad: Path):
    """Die Sperre eines zweiten Dashboards ist nach einem Speichern wieder weg."""
    zweite = Verbindung(verbindung.basis, TEST_BENUTZER, TEST_PASSWORT)
    sperre = zweite.sperre(f"{ORDNER}/{NAME}")
    assert sperre is not None
    frei = threading.Timer(0.2, zweite.entsperre, args=(f"{ORDNER}/{NAME}", sperre))
    frei.start()
    try:
        datei.speichere(_mappe("nach dem anderen"), backups_behalten=30)
    finally:
        frei.join()
    assert _a1(pfad) == "nach dem anderen"
    # Ein zweites Dashboard gilt nicht als "in Excel geöffnet".
    zweite.sperre(f"{ORDNER}/{NAME}")
    assert not datei.geoeffnet()


def test_anderes_dashboard_zu_lange(datei: WebdavDatei, verbindung: Verbindung):
    zweite = Verbindung(verbindung.basis, TEST_BENUTZER, TEST_PASSWORT)
    assert zweite.sperre(f"{ORDNER}/{NAME}") is not None
    with pytest.raises(Gesperrt, match="anderes SBA Dashboard"), datei.sperren():
        pass


def test_fremde_aenderung_zwischen_sperren_und_speichern(datei: WebdavDatei, pfad: Path,
                                                         wurzel: Path):
    """Excel über SMB speichert trotz WebDAV-Sperre (gemessen) - das fällt beim
    Vergleich von ``getlastmodified`` auf, und nichts wird überschrieben."""
    with datei.sperren():
        wb = datei.lade()
        _mappe("von Excel").save(pfad)
        os.utime(pfad, (time.time() + 5, time.time() + 5))
        with pytest.raises(Konflikt):
            datei.speichere(wb, backups_behalten=30)
    assert _a1(pfad) == "von Excel"
    assert [p.name for p in (wurzel / ORDNER).iterdir() if p.suffix == ".tmp"] == []
    # Die eigene Sperre ist wieder frei.
    eintrag = datei.verbindung.eintrag(datei.pfad)
    assert eintrag is not None and eintrag.sperr_besitzer == ()


def test_null_byte_upload_ersetzt_die_mappe_nicht(datei: WebdavDatei, pfad: Path,
                                                  wurzel: Path, monkeypatch):
    """Kommt beim PUT weniger an als geschickt (Finder-Fall), bleibt alles beim Alten."""
    echt = datei.verbindung.lege_ab

    def verliert_inhalt(ziel: str, inhalt: bytes, **kwargs: object) -> int:
        return echt(ziel, b"", **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(datei.verbindung, "lege_ab", verliert_inhalt)
    with pytest.raises(Gesperrt, match="0 Byte statt"):
        datei.speichere(_mappe("neu"), backups_behalten=30)
    assert _a1(pfad) == "alt"
    assert [p.name for p in (wurzel / ORDNER).iterdir() if p.suffix == ".tmp"] == []
    eintrag = datei.verbindung.eintrag(datei.pfad)
    assert eintrag is not None and eintrag.sperr_besitzer == ()


def test_fehlgeschlagener_move_laesst_die_mappe_stehen(datei: WebdavDatei, pfad: Path,
                                                       wurzel: Path, monkeypatch):
    monkeypatch.setattr(datei.verbindung, "verschiebe", lambda *a, **k: 423)
    with pytest.raises(Gesperrt, match="ersetzen"):
        datei.speichere(_mappe("neu"), backups_behalten=30)
    assert _a1(pfad) == "alt"
    assert [p.name for p in (wurzel / ORDNER).iterdir() if p.suffix == ".tmp"] == []


# ── Anlegen ──────────────────────────────────────────────────────────────────


def test_anlegen_mit_unterordnern(verbindung: Verbindung, wurzel: Path):
    datei = WebdavDatei(verbindung, f"{ORDNER}/Planung/2027/Neu.xlsx")
    datei.lege_an(_mappe("frisch"))
    assert _a1(wurzel / ORDNER / "Planung" / "2027" / "Neu.xlsx") == "frisch"


def test_anlegen_ueberschreibt_nie(datei: WebdavDatei, pfad: Path):
    with pytest.raises(Konflikt):
        datei.lege_an(_mappe("drüber"))
    assert _a1(pfad) == "alt"


def test_cache_liegt_lokal(datei: WebdavDatei, tmp_path: Path):
    anker = datei.cache_anker
    assert anker.parent.is_dir()
    assert anker.is_relative_to(tmp_path / "sba-cache-dir")
    assert anker.name == NAME


# ── Verbindung ───────────────────────────────────────────────────────────────


def test_falsches_passwort(basis: str):
    datei = WebdavDatei(Verbindung(basis, TEST_BENUTZER, "falsch"), f"{ORDNER}/{NAME}")
    with pytest.raises(AnmeldungAbgelehnt, match="Passwort falsch"):
        datei.gibt_es()


class _Antwort:
    def __init__(self, status: int) -> None:
        self.status_code = status


class _Sitzung:
    def __init__(self, status: int, lesen: int | None = None) -> None:
        self.status = status
        self.lesen = status if lesen is None else lesen
        self.methoden: list[str] = []

    def request(self, methode: str, *args: object, **kwargs: object) -> _Antwort:
        self.methoden.append(methode)
        return _Antwort(self.lesen if methode == "PROPFIND" else self.status)


def test_iserv_meldet_falsches_passwort_mit_403():
    verbindung = Verbindung("https://schule.example/webdav/", "b", "p")
    verbindung._sitzung = _Sitzung(403)  # type: ignore[assignment]
    with pytest.raises(AnmeldungAbgelehnt):
        verbindung.eintrag("Files/Mappe.xlsx")


def test_403_beim_schreiben_mit_gueltiger_anmeldung_heisst_keine_schreibrechte():
    verbindung = Verbindung("https://schule.example/webdav/", "b", "p")
    sitzung = _Sitzung(403, lesen=207)
    verbindung._sitzung = sitzung  # type: ignore[assignment]
    with pytest.raises(KeineSchreibrechte, match="„Groups/Ausleihe“"):
        verbindung.lege_ab("Groups/Ausleihe/Mappe.xlsx", b"x")
    assert sitzung.methoden == ["PUT", "PROPFIND"]
    with pytest.raises(KeineSchreibrechte, match="„Groups/Ausleihe“"):
        verbindung.lege_ordner_an("Groups/Ausleihe/backups")


def test_403_beim_schreiben_mit_falschem_passwort_bleibt_anmeldung_falsch():
    verbindung = Verbindung("https://schule.example/webdav/", "b", "p")
    verbindung._sitzung = _Sitzung(403)  # type: ignore[assignment]
    with pytest.raises(AnmeldungAbgelehnt):
        verbindung.sperre("Files/Mappe.xlsx")


def test_unerwarteter_status_ist_nicht_erreichbar():
    verbindung = Verbindung("https://schule.example/webdav/", "b", "p")
    verbindung._sitzung = _Sitzung(500)  # type: ignore[assignment]
    with pytest.raises(NichtErreichbar, match="HTTP 500"):
        verbindung.eintrag("Files/Mappe.xlsx")


def test_server_weg_ist_nicht_erreichbar_und_nennt_kein_passwort():
    verbindung = Verbindung("http://127.0.0.1:9/webdav/", TEST_BENUTZER, TEST_PASSWORT,
                            zeitgrenze=2)
    with pytest.raises(NichtErreichbar) as fehler:
        verbindung.eintrag("Files/Mappe.xlsx")
    assert isinstance(fehler.value, ExcelFehlt)
    assert TEST_PASSWORT not in str(fehler.value)
    assert TEST_PASSWORT not in repr(verbindung)


def test_keine_webdav_adresse():
    with pytest.raises(ValueError):
        Verbindung("schule.example/webdav", "b", "p")


def test_eigene_sperre_traegt_den_dashboard_namen(datei: WebdavDatei):
    with datei.sperren():
        eintrag = datei.verbindung.eintrag(datei.pfad)
        assert eintrag is not None
        assert eintrag.sperr_besitzer == (SPERR_BESITZER,)


def test_multistatus_ohne_etag_und_mit_umlauten():
    """So antwortet IServ: kein getetag, Namen prozentkodiert, Zeit im HTTP-Format."""
    roh = (
        b'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">'
        b"<d:response><d:href>/webdav/Files/</d:href><d:propstat><d:prop>"
        b"<d:resourcetype><d:collection/></d:resourcetype></d:prop>"
        b"<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        b"<d:response><d:href>/webdav/Files/B%C3%BCcher.xlsx</d:href><d:propstat><d:prop>"
        b"<d:resourcetype/><d:getcontentlength>30720</d:getcontentlength>"
        b"<d:getlastmodified>Tue, 08 Dec 2026 14:39:07 GMT</d:getlastmodified>"
        b"</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>"
        b"<d:propstat><d:prop><d:getetag/></d:prop>"
        b"<d:status>HTTP/1.1 404 Not Found</d:status></d:propstat></d:response>"
        b"</d:multistatus>"
    )
    ordner, mappe = lies_multistatus(roh)
    assert ordner.ist_ordner and ordner.name == "Files"
    assert mappe.name == "Bücher.xlsx" and mappe.groesse == 30720
    assert mappe.mtime == 1796740747.0


# ── Über HTTP ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("passwort,status,text", [
    ("falsch", 401, "Passwort falsch"),
    (None, 503, "nicht erreichbar"),
])
def test_anmeldung_und_netz_fehler_ueber_http(client, monkeypatch, basis: str,
                                              passwort: str | None, status: int, text: str):
    from app import ablage

    adresse = basis if passwort else "http://127.0.0.1:9/"
    verbindung = Verbindung(adresse, TEST_BENUTZER, passwort or TEST_PASSWORT, zeitgrenze=2)
    monkeypatch.setattr(ablage, "_datei_fuer",
                        lambda pfad: WebdavDatei(verbindung, f"{ORDNER}/{NAME}"))
    antwort = client.get("/api/rows")
    assert antwort.status_code == status
    assert text in antwort.json()["fehler"]
    assert TEST_PASSWORT not in antwort.text


def test_abruf_bildet_webdav_fehler_ab():
    from app.refresh import fehlerabbildung

    assert fehlerabbildung(AnmeldungAbgelehnt("Passwort falsch"))[0] == 401
    assert fehlerabbildung(NichtErreichbar("weg"))[0] == 503
    assert fehlerabbildung(KeineSchreibrechte("keine Schreibrechte"))[0] == 403


# ── Eine Ordnerliste je Aufruf (Sparplan 2026-12-09, Schritt 5) ──────────────


def _zaehle_listen(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    gesehen: list[str] = []
    original = Verbindung.eigenschaften

    def eigenschaften(self: Verbindung, pfad: str, tiefe: str = "0"):
        if tiefe == "1":
            gesehen.append(pfad)
        return original(self, pfad, tiefe)

    monkeypatch.setattr(Verbindung, "eigenschaften", eigenschaften)
    return gesehen


def test_im_aufruf_wird_ein_ordner_einmal_gelistet(verbindung: Verbindung,
                                                   monkeypatch: pytest.MonkeyPatch):
    listen = _zaehle_listen(monkeypatch)
    with eine_liste_je_aufruf():
        erste = verbindung.liste(ORDNER)
        assert verbindung.liste(ORDNER) == erste
        assert len(listen) == 1
        verbindung.liste(ORDNER, frisch=True)
        assert len(listen) == 2
        # Jede schreibende Anfrage vergisst die gemerkten Listen.
        verbindung.lege_ordner_an(f"{ORDNER}/neu")
        assert "neu" in verbindung.liste(ORDNER)
        assert len(listen) == 3
    verbindung.liste(ORDNER)
    verbindung.liste(ORDNER)
    assert len(listen) == 5  # außerhalb des Aufrufs: immer frisch


def test_der_abruf_thread_listet_trotz_geerbtem_kontext_frisch(
        verbindung: Verbindung, monkeypatch: pytest.MonkeyPatch):
    """Der Abruf (``app/refresh.py``) erbt den Kontext der Anfrage, die ihn
    gestartet hat, und lebt länger als sie."""
    listen = _zaehle_listen(monkeypatch)
    with eine_liste_je_aufruf():
        verbindung.liste(ORDNER)
        geerbt = contextvars.copy_context()

    def lauf() -> None:
        ohne_listenspeicher()
        verbindung.liste(ORDNER)
        verbindung.liste(ORDNER)

    geerbt.run(lauf)
    assert len(listen) == 3


def test_gemerkte_fehlende_mappe_wird_trotzdem_abgewartet(datei: WebdavDatei, pfad: Path):
    """Die gemerkte Liste zeigt die Mappe als fehlend - das Warten fragt frisch."""
    weg = pfad.with_name("beiseite.xlsx")
    pfad.rename(weg)
    with eine_liste_je_aufruf():
        assert not datei.gibt_es()
        zurueck = threading.Timer(0.15, weg.rename, args=(pfad,))
        zurueck.start()
        try:
            assert datei.zustand().mtime == pytest.approx(pfad.stat().st_mtime, abs=1)
        finally:
            zurueck.join()


def test_im_zug_antworten_gibt_es_und_zustand_ohne_neue_liste(
        datei: WebdavDatei, monkeypatch: pytest.MonkeyPatch):
    listen = _zaehle_listen(monkeypatch)
    with datei.sperren():
        nach_dem_lock = len(listen)
        assert datei.gibt_es()
        vorher = datei.zustand()
        assert len(listen) == nach_dem_lock
        datei.speichere(_mappe("neu"), backups_behalten=5)
        nachher = datei.zustand()
    assert nachher.mtime >= vorher.mtime
    assert nachher.mtime == datei.zustand().mtime  # dieselbe Zeit wie frisch gelistet
