#!/usr/bin/env python3
"""Prüft, ob der WebDAV-Zugang eines IServ das kann, was das Dashboard bräuchte.

Hintergrund: Statt eines Netzlaufwerks könnte das Dashboard die Mappen auch
direkt über WebDAV lesen und schreiben (vor allem auf Rechnern zu Hause).
Dafür reicht nicht, dass WebDAV *an* ist - die Schutzmechanismen, die heute am
Dateipfad hängen (atomar speichern, fremde Änderungen erkennen, Sperren),
brauchen bestimmte Fähigkeiten des Servers. Dieses Werkzeug misst sie, statt
sie zu raten.

Zwei Phasen:

1. **Nur lesen** - im angegebenen Ordner wird nichts verändert. Gemessen werden
   Anmeldung, Fähigkeiten des Servers (``OPTIONS``), die Ordnerliste
   (``PROPFIND``) mit ETags, Änderungszeiten und WebDAV-Sperren sowie
   Office-Sperrdateien (``~$…``, ``.~lock.…#``), deren Benutzername ausgelesen
   wird. Die Mappen selbst werden **nicht** heruntergeladen.
2. **Schreiben, nur in einem eigenen Testordner** - erst nach ausdrücklicher
   Bestätigung. Das Werkzeug legt ``<ordner>/sba-webdav-test-<Zeitstempel>/``
   neu an (bricht ab, falls es den schon gibt), prüft darin PUT, GET, ETag,
   If-Match, MOVE, COPY, LOCK/UNLOCK und Umlaute an eigenen Testdateien und
   löscht genau diesen Ordner am Ende wieder. Dateien außerhalb des
   Testordners werden nie geschrieben, verschoben oder gelöscht.
3. **Statt Phase 2: Excel-Test** (``--excel-test NAME``) - an einer Testkopie,
   die gerade über das Netzlaufwerk in Excel offen ist. Misst, ob WebDAV die
   ``~$``-Datei sieht und ob Sperren und Überschreiben blockiert werden.
   Beschrieben wird nur diese eine Datei, und zwar mit ihrem eigenen,
   unveränderten Inhalt; der Name muss "test" enthalten.
4. **Statt Phase 2: Beobachten** (``--beobachten [SEKUNDEN]``) - rein lesend.
   Meldet, sobald eine Mappe im Ordner geöffnet oder geschlossen wird und von
   wem (WebDAV-Sperre, ``~$``-Datei, ``.~lock``-Datei).

Phase 1 zeigt bei jeder Mappe, ob und von wem sie gerade geöffnet ist.
``--notiz`` hält im Bericht fest, wie die Datei geöffnet wurde.

Das Passwort wird abgefragt, nie gespeichert und nie ausgegeben.

    uv run python tools/webdav_probe.py --domain schule.de --ordner "Groups/schulbuchausleihe"
    uv run python tools/webdav_probe.py --domain schule.de --ordner "..." --nur-lesen
    uv run python tools/webdav_probe.py --domain schule.de --ordner Files --excel-test WebDAV-Test.xlsx
    uv run python tools/webdav_probe.py --domain schule.de --ordner Files --beobachten
    uv run python tools/webdav_probe.py --domain schule.de          # nur Ordnerübersicht
"""
from __future__ import annotations

import argparse
import getpass
import io
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import requests

_WURZEL = Path(__file__).resolve().parent.parent
if str(_WURZEL) not in sys.path:
    sys.path.insert(0, str(_WURZEL))

OK = "ok"
WARNUNG = "Warnung"
FEHLER = "FEHLER"
INFO = "Info"
UEBERSPRUNGEN = "übersprungen"

TESTORDNER_PRAEFIX = "sba-webdav-test-"
ZEITGRENZE = 30.0
D = "{DAV:}"

_PROPFIND = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:propfind xmlns:d="DAV:"><d:prop>'
    "<d:resourcetype/><d:getetag/><d:getlastmodified/><d:getcontentlength/>"
    "<d:lockdiscovery/><d:supportedlock/>"
    "</d:prop></d:propfind>"
)

_LOCKINFO = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:lockinfo xmlns:d="DAV:">'
    "<d:lockscope><d:exclusive/></d:lockscope>"
    "<d:locktype><d:write/></d:locktype>"
    "<d:owner>sba-dashboard webdav_probe</d:owner>"
    "</d:lockinfo>"
)


class Bericht:
    def __init__(self, notiz: str | None = None) -> None:
        self.zeilen: list[tuple[str, str, str]] = []
        self.notiz = notiz

    def notiere(self, bereich: str, stand: str, text: str) -> None:
        self.zeilen.append((bereich, stand, text))
        print(f"  [{stand:^12}] {bereich}: {text}")

    @property
    def hat_fehler(self) -> bool:
        return any(stand == FEHLER for _, stand, _ in self.zeilen)

    def als_text(self) -> str:
        breite = max((len(b) for b, _, _ in self.zeilen), default=10)
        kopf = ["SBA Dashboard - WebDAV-Prüfung",
                f"erstellt: {datetime.now().isoformat(timespec='seconds')}"]
        if self.notiz:
            kopf.append(f"Aufbau:   {self.notiz}")
        kopf.append("")
        koerper = [f"[{s:^12}] {b:<{breite}}  {t}" for b, s, t in self.zeilen]
        schluss = ["", "FEHLER gefunden." if self.hat_fehler else "Kein harter Fehler gefunden."]
        return "\n".join(kopf + koerper + schluss) + "\n"


@dataclass
class Eintrag:
    name: str
    ist_ordner: bool
    etag: str | None
    geaendert: str | None
    groesse: int | None
    sperr_besitzer: list[str] = field(default_factory=list)


class Dav:
    """Dünner WebDAV-Client: eine Basis-URL, Basic-Auth, keine Weiterleitungen.

    Weiterleitungen werden bewusst nicht verfolgt: ``requests`` würde die
    Zugangsdaten sonst womöglich an ein anderes Ziel schicken, und eine
    Weiterleitung ist selbst ein Befund (falsche Basis-URL).
    """

    def __init__(self, basis: str, benutzer: str, passwort: str) -> None:
        self.basis = basis.rstrip("/") + "/"
        self.sitzung = requests.Session()
        self.sitzung.auth = (benutzer, passwort)
        self.sitzung.headers["User-Agent"] = "sba-dashboard-webdav-probe"

    def url(self, pfad: str) -> str:
        teil = quote(pfad.strip("/"), safe="/")
        if teil and pfad.endswith("/"):
            teil += "/"
        return self.basis + teil

    def anfrage(self, methode: str, pfad: str, **kwargs: object) -> requests.Response:
        return self.sitzung.request(methode, self.url(pfad), timeout=ZEITGRENZE,
                                    allow_redirects=False, **kwargs)  # type: ignore[arg-type]

    def propfind(self, pfad: str, tiefe: str) -> tuple[requests.Response, list[Eintrag]]:
        antwort = self.anfrage("PROPFIND", pfad, data=_PROPFIND.encode(),
                               headers={"Depth": tiefe,
                                        "Content-Type": "application/xml; charset=utf-8"})
        if antwort.status_code != 207:
            return antwort, []
        return antwort, _lies_multistatus(antwort.content)


def _lies_multistatus(roh: bytes) -> list[Eintrag]:
    eintraege: list[Eintrag] = []
    for resp in ET.fromstring(roh).iter(f"{D}response"):
        href = unquote(resp.findtext(f"{D}href") or "")
        name = href.rstrip("/").rsplit("/", 1)[-1]
        props: dict[str, ET.Element] = {}
        for propstat in resp.iter(f"{D}propstat"):
            if " 200 " not in (propstat.findtext(f"{D}status") or ""):
                continue
            prop = propstat.find(f"{D}prop")
            if prop is not None:
                for kind in prop:
                    props[kind.tag] = kind
        typ = props.get(f"{D}resourcetype")
        ist_ordner = typ is not None and typ.find(f"{D}collection") is not None
        laenge_el = props.get(f"{D}getcontentlength")
        laenge = (laenge_el.text or "").strip() if laenge_el is not None else ""
        besitzer: list[str] = []
        sperren = props.get(f"{D}lockdiscovery")
        if sperren is not None:
            for aktiv in sperren.iter(f"{D}activelock"):
                owner = aktiv.find(f"{D}owner")
                text = " ".join(owner.itertext()).strip() if owner is not None else ""
                # Die Restzeit (<d:timeout>) bleibt bewusst draußen: sie zählt
                # herunter, und --beobachten meldete sonst jede Sekunde eine
                # "Änderung".
                besitzer.append(text or "(ohne Angabe)")
        etag_el = props.get(f"{D}getetag")
        mod_el = props.get(f"{D}getlastmodified")
        eintraege.append(Eintrag(
            name=name,
            ist_ordner=ist_ordner,
            etag=(etag_el.text or None) if etag_el is not None else None,
            geaendert=(mod_el.text or None) if mod_el is not None else None,
            groesse=int(laenge) if laenge.isdigit() else None,
            sperr_besitzer=besitzer,
        ))
    return eintraege


def _benutzer_aus_lockdatei(name: str, roh: bytes) -> str | None:
    """Excel (``~$…``) wie im Dashboard, LibreOffice (``.~lock.…#``) als CSV."""
    if name.startswith("~$"):
        from app.excel import _benutzer_aus_sperrdatei
        return _benutzer_aus_sperrdatei(roh)
    # LibreOffice: "Name,Benutzer,Rechner,Zeit,Profilpfad;"
    felder = roh.decode("utf-8", "replace").split(",")
    if len(felder) >= 4:
        return f"{felder[0] or felder[1]} auf {felder[2]} seit {felder[3]}"
    return None


def _lockdatei_text(dav: Dav, ordner: str, name: str) -> str:
    """Wer laut Office-Sperrdatei ``name`` offen hat - oder warum das nicht lesbar ist.

    Ist der Name nicht lesbar, steht der Anfang der Datei als Hex im Bericht:
    daran lässt sich das Format später nachrüsten, statt es zu raten.
    """
    try:
        roh = dav.anfrage("GET", f"{ordner}/{name}").content[:4096]
    except requests.RequestException as exc:
        return f"nicht lesbar: {exc}"
    wer = _benutzer_aus_lockdatei(name, roh)
    if wer:
        return wer
    if not roh:
        return "Name nicht lesbar (Datei leer)"
    if not any(roh):
        return f"Name nicht lesbar ({len(roh)} Byte, nur Nullbytes)"
    return f"Name nicht lesbar ({len(roh)} Byte, Anfang: {roh[:80].hex(' ')})"


def wer_hat_offen(dav: Dav, ordner: str, mappe: Eintrag,
                  namen: dict[str, Eintrag]) -> list[str]:
    """Alle Hinweise darauf, dass ``mappe`` gerade geöffnet ist - leer, wenn keiner.

    Drei Quellen, weil jede nur einen Teil der Fälle sieht: die WebDAV-Sperre
    (Excel über ein WebDAV-Laufwerk, evtl. auch über SMB, wenn IServ das
    übersetzt), die ``~$``-Datei von Excel und die ``.~lock.…#``-Datei von
    LibreOffice.
    """
    hinweise = [f"WebDAV-Sperre von {b}" for b in mappe.sperr_besitzer]
    for lockname, art in ((f"~${mappe.name}", "Excel-Sperrdatei"),
                          (f".~lock.{mappe.name}#", "LibreOffice-Sperrdatei")):
        if lockname in namen:
            hinweise.append(f"{art}: {_lockdatei_text(dav, ordner, lockname)}")
    return hinweise


def _mappen(eintraege: list[Eintrag]) -> list[Eintrag]:
    return [e for e in eintraege if not e.ist_ordner and e.name.lower().endswith(".xlsx")
            and not e.name.startswith(("~$", ".~lock.", "._"))]


def _test_mappe(text: str) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws["A1"] = text
    ws["A2"] = "=1+1"
    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def _versionsmerkmale(dav: Dav, pfad: str) -> tuple[str | None, str, str | None]:
    """(ETag, woher es kommt, Änderungszeit) - erst PROPFIND, dann HEAD-Kopf.

    HEAD lädt nichts herunter; es liefert nur die Kopfzeilen, die ein GET
    hätte.
    """
    _, e = dav.propfind(pfad, "0")
    etag = e[0].etag if e else None
    zeit = e[0].geaendert if e else None
    if etag:
        return etag, "per PROPFIND", zeit
    kopf = dav.anfrage("HEAD", pfad).headers
    return kopf.get("ETag"), "nur im HEAD-Kopf", zeit or kopf.get("Last-Modified")


def _ms(start: float) -> str:
    return f"{(time.monotonic() - start) * 1000:.0f} ms"


# --- Phase 1: nur lesen ----------------------------------------------------

def phase_lesen(dav: Dav, ordner: str, bericht: Bericht) -> bool:
    """Gibt False zurück, wenn ein Weitermachen keinen Sinn hat."""
    start = time.monotonic()
    try:
        antwort = dav.anfrage("OPTIONS", "")
    except requests.RequestException as exc:
        bericht.notiere("Verbindung", FEHLER, f"{dav.basis} nicht erreichbar: {exc}")
        return False
    bericht.notiere("Verbindung", OK, f"{dav.basis} antwortet ({_ms(start)})")
    klassen = antwort.headers.get("DAV", "")
    erlaubt = antwort.headers.get("Allow", "")
    if klassen:
        stand = OK if "2" in [k.strip() for k in klassen.split(",")] else WARNUNG
        bericht.notiere("DAV-Klassen", stand,
                        f"{klassen!r} (Klasse 2 = LOCK/UNLOCK angekündigt)")
    else:
        bericht.notiere("DAV-Klassen", INFO,
                        f"kein DAV-Kopf bei OPTIONS (HTTP {antwort.status_code}); "
                        "manche Server nennen ihn erst nach Anmeldung")
    if erlaubt:
        bericht.notiere("Methoden", INFO, erlaubt)

    start = time.monotonic()
    antwort, _ = dav.propfind("", "0")
    if antwort.status_code in (401, 403):
        # IServ meldet ein falsches Passwort mit 403, nicht 401 (2026-12-08).
        bericht.notiere("Anmeldung", FEHLER,
                        f"abgelehnt (HTTP {antwort.status_code}). Benutzername/Passwort prüfen; bei "
                        "Zwei-Faktor-Anmeldung braucht WebDAV evtl. ein eigenes Passwort.")
        return False
    if 300 <= antwort.status_code < 400:
        bericht.notiere("Anmeldung", FEHLER,
                        f"Weiterleitung (HTTP {antwort.status_code}) nach "
                        f"{antwort.headers.get('Location')!r} - Basis-URL stimmt nicht.")
        return False
    if antwort.status_code != 207:
        bericht.notiere("Anmeldung", FEHLER,
                        f"PROPFIND auf die Basis gab HTTP {antwort.status_code} statt 207. "
                        "Ist WebDAV auf diesem IServ eingeschaltet?")
        return False
    bericht.notiere("Anmeldung", OK, f"PROPFIND auf die Basis klappt ({_ms(start)})")

    start = time.monotonic()
    antwort, eintraege = dav.propfind(ordner.rstrip("/") + "/", "1")
    if antwort.status_code != 207:
        bericht.notiere("Ordner", FEHLER,
                        f"{ordner!r}: HTTP {antwort.status_code}. Pfad relativ zur Basis "
                        "angeben, z. B. 'Groups/<gruppe>'.")
        return False
    inhalt = eintraege[1:]  # der erste Eintrag ist der Ordner selbst
    dateien = [e for e in inhalt if not e.ist_ordner]
    unterordner = [e.name for e in inhalt if e.ist_ordner]
    bericht.notiere("Ordner", OK,
                    f"{ordner!r}: {len(dateien)} Dateien, {len(unterordner)} Unterordner "
                    f"({_ms(start)})")
    if unterordner:
        bericht.notiere("Unterordner", INFO, ", ".join(sorted(unterordner)))

    namen = {e.name: e for e in inhalt}
    mappen = _mappen(inhalt)
    for e in mappen:
        groesse = f"{e.groesse / 1024:.0f} KB" if e.groesse is not None else "Größe ?"
        if e.etag:
            etag_text = "ETag per PROPFIND"
        else:
            etag, quelle, _ = _versionsmerkmale(dav, ordner.rstrip("/") + "/" + e.name)
            etag_text = f"ETag {quelle}" if etag else "ETag FEHLT (auch im HEAD-Kopf)"
        bericht.notiere(f"Mappe {e.name}", OK if "FEHLT" not in etag_text else WARNUNG,
                        f"{groesse}, geändert {e.geaendert or '?'}, {etag_text}")
        hinweise = wer_hat_offen(dav, ordner.rstrip("/"), e, namen)
        bericht.notiere(f"Mappe {e.name}", INFO,
                        "GEÖFFNET - " + "; ".join(hinweise) if hinweise else "nicht geöffnet")
    if not mappen:
        bericht.notiere("Mappen", INFO, "keine .xlsx direkt in diesem Ordner")

    # Sperrdateien ohne zugehörige Mappe (z. B. nach einem Absturz liegen geblieben)
    zugeordnet = {p + m.name + s for m in mappen for p, s in (("~$", ""), (".~lock.", "#"))}
    for e in inhalt:
        if e.name.startswith(("~$", ".~lock.")) and e.name not in zugeordnet:
            bericht.notiere("Verwaiste Sperrdatei", INFO,
                            f"{e.name} (geändert {e.geaendert or '?'}): "
                            f"{_lockdatei_text(dav, ordner.rstrip('/'), e.name)}")
    return True


# --- Ordnerübersicht: was sieht man nach der Anmeldung? --------------------

def uebersicht(dav: Dav, bericht: Bericht) -> None:
    """Oberste Ebene (bei IServ: Files, Groups) und je eine Ebene darunter.

    So würde später der Ordnerbrowser im Dashboard beginnen. Rein lesend;
    zwei Ebenen reichen, um die eigenen Gruppenordner zu sehen.
    """
    start = time.monotonic()
    antwort, eintraege = dav.propfind("/", "1")
    if antwort.status_code in (401, 403):
        bericht.notiere("Anmeldung", FEHLER,
                        f"abgelehnt (HTTP {antwort.status_code}) - Passwort prüfen")
        return
    if antwort.status_code != 207:
        bericht.notiere("Übersicht", FEHLER, f"PROPFIND auf die Basis gab HTTP {antwort.status_code}")
        return
    bericht.notiere("Anmeldung", OK, f"klappt ({_ms(start)})")
    oben = [e for e in eintraege[1:] if e.ist_ordner]
    dateien = [e.name for e in eintraege[1:] if not e.ist_ordner]
    bericht.notiere("Oberste Ebene", INFO, ", ".join(e.name for e in oben) or "(keine Ordner)")
    if dateien:
        bericht.notiere("Oberste Ebene", INFO, "Dateien: " + ", ".join(dateien))
    for e in oben:
        start = time.monotonic()
        antwort, darunter = dav.propfind(e.name + "/", "1")
        if antwort.status_code != 207:
            bericht.notiere(e.name, WARNUNG, f"nicht lesbar (HTTP {antwort.status_code})")
            continue
        unter = sorted(x.name for x in darunter[1:] if x.ist_ordner)
        bericht.notiere(e.name, INFO, f"{len(unter)} Ordner ({_ms(start)}): "
                        + (", ".join(unter) or "-"))


# --- Beobachten: wer öffnet und schließt wann? -----------------------------

def beobachten(dav: Dav, ordner: str, abstand: float, bericht: Bericht) -> None:
    """Fragt alle ``abstand`` Sekunden nach und meldet nur Änderungen.

    Rein lesend. Zeigt, wie schnell ein Öffnen oder Schließen in Excel bei
    WebDAV ankommt und ob eine Sperre nach dem Schließen liegen bleibt.
    Ende mit Strg+C.
    """
    print(f"\nBeobachte {ordner!r} alle {abstand:g} s - Ende mit Strg+C\n")
    vorher: dict[str, str] = {}
    try:
        while True:
            antwort, eintraege = dav.propfind(ordner + "/", "1")
            if antwort.status_code != 207:
                bericht.notiere("Beobachten", FEHLER, f"PROPFIND HTTP {antwort.status_code}")
                return
            inhalt = eintraege[1:]
            namen = {e.name: e for e in inhalt}
            jetzt: dict[str, str] = {}
            for m in _mappen(inhalt):
                hinweise = wer_hat_offen(dav, ordner, m, namen)
                jetzt[m.name] = "GEÖFFNET - " + "; ".join(hinweise) if hinweise else "nicht geöffnet"
            uhr = datetime.now().strftime("%H:%M:%S")
            for name in sorted(set(vorher) | set(jetzt)):
                neu = jetzt.get(name, "Datei verschwunden")
                if vorher.get(name) != neu:
                    bericht.notiere(f"{uhr} {name}", INFO, neu)
            vorher = jetzt
            time.sleep(abstand)
    except KeyboardInterrupt:
        print("\nBeobachten beendet.")


# --- Phase 2: schreiben, nur im Testordner --------------------------------

def phase_schreiben(dav: Dav, testordner: str, bericht: Bericht) -> None:
    assert TESTORDNER_PRAEFIX in testordner
    t = testordner.rstrip("/") + "/"
    datei = t + "probe.xlsx"

    antwort = dav.anfrage("MKCOL", t)
    if antwort.status_code != 201:
        bericht.notiere("Testordner", FEHLER,
                        f"MKCOL gab HTTP {antwort.status_code} - Testordner nicht angelegt, "
                        "nichts weiter geschrieben.")
        return
    bericht.notiere("Testordner", OK, f"angelegt: {t}")

    try:
        if not _pruefe_put_get(dav, datei, bericht):
            return
        _pruefe_etag(dav, datei, bericht)
        _pruefe_aenderungszeit(dav, datei, bericht)
        inhalt_d = _test_mappe("Fassung D")
        _pruefe_ersetzen(dav, t, datei, inhalt_d, bericht)
        _pruefe_sperren(dav, datei, inhalt_d, bericht)
        _pruefe_lock_auf_fehlende(dav, t, bericht)
        _pruefe_umlaute(dav, t, inhalt_d, bericht)
    except requests.RequestException as exc:
        bericht.notiere("Schreibtest", FEHLER, f"abgebrochen: {exc}")
    finally:
        _aufraeumen(dav, t, bericht)


def _pruefe_put_get(dav: Dav, datei: str, bericht: Bericht) -> bool:
    """PUT und GET einer Testmappe; ``False``, wenn schon das PUT scheitert."""
    # PUT + GET, Formeln überleben die Rundreise
    inhalt_a = _test_mappe("Fassung A")
    start = time.monotonic()
    antwort = dav.anfrage("PUT", datei, data=inhalt_a)
    put_etag = antwort.headers.get("ETag")
    stand = OK if antwort.status_code in (200, 201, 204) else FEHLER
    bericht.notiere("PUT", stand, f"HTTP {antwort.status_code} ({_ms(start)}), "
                    f"ETag in der Antwort: {'ja' if put_etag else 'nein'}")
    if stand == FEHLER:
        return False
    start = time.monotonic()
    antwort = dav.anfrage("GET", datei)
    gleich = antwort.content == inhalt_a
    bericht.notiere("GET", OK if gleich else FEHLER,
                    f"HTTP {antwort.status_code} ({_ms(start)}), Inhalt "
                    f"{'unverändert' if gleich else 'WEICHT AB'}")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(antwort.content), data_only=False)
    ws = wb.active
    formel = ws["A2"].value if ws is not None else None
    bericht.notiere("openpyxl aus dem Speicher", OK if formel == "=1+1" else FEHLER,
                    f"Formel nach Rundreise: {formel!r}")
    return True


def _pruefe_etag(dav: Dav, datei: str, bericht: Bericht) -> None:
    # ETag und bedingte Anfragen. Manche Server nennen das ETag nur im
    # Kopf von GET/HEAD, nicht per PROPFIND - beides zählt.
    etag_a, quelle, _ = _versionsmerkmale(dav, datei)
    bericht.notiere("ETag", OK if etag_a else WARNUNG,
                    f"{quelle}: {etag_a!r}" if etag_a else
                    "weder per PROPFIND noch im GET/HEAD-Kopf - fremde Änderungen nur "
                    "über die Änderungszeit erkennbar (siehe If-Unmodified-Since)")
    if not etag_a:
        bericht.notiere("If-Match", UEBERSPRUNGEN, "ohne ETag nicht prüfbar")
    if etag_a:
        antwort = dav.anfrage("GET", datei, headers={"If-None-Match": etag_a})
        bericht.notiere("If-None-Match", OK if antwort.status_code == 304 else WARNUNG,
                        f"HTTP {antwort.status_code} (304 = Neuladen lässt sich sparen)")
        # Viele Server bilden das ETag aus Änderungszeit (sekundengenau) und
        # Größe. Ohne Pause und mit gleich langem Inhalt bliebe es gleich -
        # ein Messfehler, kein Befund. Daher: andere Länge, > 1 s Abstand.
        time.sleep(1.1)
        inhalt_b = _test_mappe("Fassung B, absichtlich länger als A")
        antwort = dav.anfrage("PUT", datei, data=inhalt_b, headers={"If-Match": etag_a})
        ok_b = antwort.status_code in (200, 201, 204)
        etag_b, _, _ = _versionsmerkmale(dav, datei)
        bericht.notiere("If-Match passend", OK if ok_b and etag_b != etag_a else FEHLER,
                        f"HTTP {antwort.status_code}, ETag danach "
                        f"{'neu' if etag_b != etag_a else 'UNVERÄNDERT'}")
        time.sleep(1.1)
        antwort = dav.anfrage("PUT", datei, data=_test_mappe("Fassung C, noch einmal länger"),
                              headers={"If-Match": etag_a})
        if antwort.status_code == 412:
            bericht.notiere("If-Match veraltet", OK,
                            "HTTP 412 - fremde Änderung wird nicht überschrieben")
        else:
            bericht.notiere("If-Match veraltet", FEHLER,
                            f"HTTP {antwort.status_code} statt 412 - der Server ignoriert "
                            "If-Match und würde eine fremde Änderung überschreiben")
            dav.anfrage("PUT", datei, data=inhalt_b)


def _pruefe_aenderungszeit(dav: Dav, datei: str, bericht: Bericht) -> None:
    # Rückfall ohne ETag: die Änderungszeit als Versionsmerkmal, wie heute
    # beim Netzlaufwerk. Trägt nur, wenn der Server If-Unmodified-Since
    # beim PUT auswertet.
    _, _, stand_zeit = _versionsmerkmale(dav, datei)
    if not stand_zeit:
        bericht.notiere("If-Unmodified-Since", UEBERSPRUNGEN,
                        "Server nennt keine Änderungszeit")
    else:
        time.sleep(1.1)
        antwort = dav.anfrage("PUT", datei, data=_test_mappe("Fassung E, Zeitprobe eins"),
                              headers={"If-Unmodified-Since": stand_zeit})
        passend = antwort.status_code
        time.sleep(1.1)
        antwort = dav.anfrage("PUT", datei,
                              data=_test_mappe("Fassung F, Zeitprobe zwei, länger"),
                              headers={"If-Unmodified-Since": stand_zeit})
        veraltet = antwort.status_code
        if passend in (200, 201, 204) and veraltet == 412:
            bericht.notiere("If-Unmodified-Since", OK,
                            f"passend HTTP {passend}, veraltet HTTP 412 - Änderungszeit "
                            "taugt als Schutz vor dem Überschreiben")
        else:
            bericht.notiere("If-Unmodified-Since", FEHLER if veraltet != 412 else WARNUNG,
                            f"passend HTTP {passend}, veraltet HTTP {veraltet} (erwartet 2xx "
                            "und 412) - der Server prüft die Änderungszeit beim PUT nicht")


def _pruefe_ersetzen(dav: Dav, t: str, datei: str, inhalt_d: bytes, bericht: Bericht) -> None:
    # Atomar ersetzen: Nachbardatei + MOVE
    tmp = t + ".probe.xlsx.tmp"
    dav.anfrage("PUT", tmp, data=inhalt_d)
    antwort = dav.anfrage("MOVE", tmp, headers={"Destination": dav.url(datei),
                                                "Overwrite": "T"})
    weg = dav.anfrage("PROPFIND", tmp, headers={"Depth": "0"}).status_code == 404
    gleich = dav.anfrage("GET", datei).content == inhalt_d
    bericht.notiere("MOVE überschreibt", OK if antwort.status_code in (201, 204) and weg
                    and gleich else FEHLER,
                    f"HTTP {antwort.status_code}, Ziel {'neu' if gleich else 'ALT'}, "
                    f"Nachbardatei {'weg' if weg else 'NOCH DA'}")

    # Backup per COPY in einen Unterordner
    dav.anfrage("MKCOL", t + "backups/")
    antwort = dav.anfrage("COPY", datei, headers={
        "Destination": dav.url(t + "backups/probe-sicherung.xlsx"), "Overwrite": "F"})
    bericht.notiere("COPY (Backup)", OK if antwort.status_code in (201, 204) else FEHLER,
                    f"HTTP {antwort.status_code}")


def _pruefe_sperren(dav: Dav, datei: str, inhalt_d: bytes, bericht: Bericht) -> None:
    """LOCK, Durchsetzung und UNLOCK; eine gehaltene Sperre wird auch nach einem
    Abbruch wieder freigegeben."""
    sperr_token: str | None = None
    try:
        # Sperren
        antwort = dav.anfrage("LOCK", datei, data=_LOCKINFO.encode(), headers={
            "Timeout": "Second-120", "Content-Type": "application/xml; charset=utf-8"})
        token = antwort.headers.get("Lock-Token", "").strip()
        if antwort.status_code not in (200, 201) or not token:
            bericht.notiere("LOCK", FEHLER,
                            f"HTTP {antwort.status_code}, Token {'da' if token else 'fehlt'} - "
                            "keine WebDAV-Sperren; Dashboards könnten sich nur über eine "
                            "eigene Sperrdatei abstimmen")
        else:
            sperr_token = token
            bericht.notiere("LOCK", OK, f"HTTP {antwort.status_code}, Token erhalten")
            _, e = dav.propfind(datei, "0")
            besitzer = e[0].sperr_besitzer if e else []
            bericht.notiere("Sperre sichtbar", OK if besitzer else WARNUNG,
                            f"lockdiscovery zeigt Besitzer {besitzer!r}" if besitzer else
                            "lockdiscovery zeigt die eigene Sperre nicht")
            antwort = dav.anfrage("PUT", datei, data=inhalt_d)
            bericht.notiere("PUT ohne Token", OK if antwort.status_code == 423 else FEHLER,
                            f"HTTP {antwort.status_code} (423 = Sperre wird durchgesetzt)")
            antwort = dav.anfrage("LOCK", datei, data=_LOCKINFO.encode(), headers={
                "Timeout": "Second-60", "Content-Type": "application/xml; charset=utf-8"})
            bericht.notiere("Zweiter LOCK", OK if antwort.status_code == 423 else FEHLER,
                            f"HTTP {antwort.status_code} (423 = exklusiv)")
            if antwort.status_code in (200, 201):
                zweit = antwort.headers.get("Lock-Token", "").strip()
                if zweit:
                    dav.anfrage("UNLOCK", datei, headers={"Lock-Token": zweit})
            antwort = dav.anfrage("PUT", datei, data=inhalt_d,
                                  headers={"If": f"({token})"})
            bericht.notiere("PUT mit Token", OK if antwort.status_code in (200, 201, 204)
                            else FEHLER, f"HTTP {antwort.status_code}")
            antwort = dav.anfrage("UNLOCK", datei, headers={"Lock-Token": token})
            if antwort.status_code in (200, 204):
                sperr_token = None
            bericht.notiere("UNLOCK", OK if sperr_token is None else FEHLER,
                            f"HTTP {antwort.status_code}")
    finally:
        if sperr_token:
            dav.anfrage("UNLOCK", datei, headers={"Lock-Token": sperr_token})


def _pruefe_lock_auf_fehlende(dav: Dav, t: str, bericht: Bericht) -> None:
    # LOCK auf eine Datei, die es nicht gibt. RFC 4918 erlaubt dem Server,
    # dabei eine leere Datei anzulegen. Speichert Excel am Mac über Finder,
    # fehlt die Mappe ein paar Sekunden (gemessen 2026-12-08); ein LOCK in
    # diesem Fenster dürfte dann keine 0-Byte-Mappe hinterlassen.
    fehlt = t + "gibt-es-nicht.xlsx"
    antwort = dav.anfrage("LOCK", fehlt, data=_LOCKINFO.encode(), headers={
        "Timeout": "Second-60", "Content-Type": "application/xml; charset=utf-8"})
    token = antwort.headers.get("Lock-Token", "").strip()
    _, e = dav.propfind(fehlt, "0")
    if e:
        groesse = e[0].groesse
        bericht.notiere("LOCK auf fehlende Datei", WARNUNG,
                        f"HTTP {antwort.status_code} - legt eine Datei an ({groesse} Byte); "
                        "das Dashboard darf nie eine fehlende Mappe sperren")
    else:
        bericht.notiere("LOCK auf fehlende Datei", OK,
                        f"HTTP {antwort.status_code} - es entsteht keine Datei")
    if token:
        dav.anfrage("UNLOCK", fehlt, headers={"Lock-Token": token})
    if e:
        dav.anfrage("DELETE", fehlt)


def _pruefe_umlaute(dav: Dav, t: str, inhalt_d: bytes, bericht: Bericht) -> None:
    # Umlaute im Dateinamen
    name = "Bücherlisten Prüfung äöüß.xlsx"
    antwort = dav.anfrage("PUT", t + name, data=inhalt_d)
    _, e = dav.propfind(t, "1")
    namen = [x.name for x in e[1:]]
    if name in namen:
        bericht.notiere("Umlaute", OK, "Name kommt unverändert (NFC) zurück")
    elif unicodedata.normalize("NFD", name) in namen:
        bericht.notiere("Umlaute", WARNUNG, "Name kommt als NFD zurück - beim Vergleich "
                        "normalisieren")
    else:
        bericht.notiere("Umlaute", FEHLER,
                        f"PUT HTTP {antwort.status_code}, Name nicht wiedergefunden: {namen!r}")


def _aufraeumen(dav: Dav, testordner: str, bericht: Bericht) -> None:
    assert TESTORDNER_PRAEFIX in testordner
    try:
        antwort = dav.anfrage("DELETE", testordner)
        weg = dav.anfrage("PROPFIND", testordner, headers={"Depth": "0"}).status_code == 404
    except requests.RequestException as exc:
        bericht.notiere("Aufräumen", FEHLER,
                        f"{exc} - bitte {testordner} von Hand in IServ löschen")
        return
    bericht.notiere("Aufräumen", OK if weg else FEHLER,
                    f"DELETE HTTP {antwort.status_code}, Testordner "
                    f"{'entfernt' if weg else f'NOCH DA - bitte {testordner} von Hand löschen'}")


# --- Excel-Test: an einer Testkopie, die gerade in Excel offen ist ---------

def phase_excel(dav: Dav, ordner: str, name: str, bericht: Bericht) -> None:
    """Was sieht und darf WebDAV, während Excel die Datei über SMB offen hat?

    Geschrieben wird nur ``name`` - eine Testkopie, die der Aufrufer selbst
    angelegt hat (der Name muss "test" enthalten). Geschrieben werden dabei
    genau die Bytes, die vorher heruntergeladen wurden: der Inhalt bleibt
    gleich, nur die Frage "wird das Schreiben blockiert?" wird beantwortet.
    """
    pfad = f"{ordner}/{name}"
    tmp = f"{ordner}/.{name}.webdav-probe.tmp"
    sperr_token: str | None = None

    # 1. Sieht WebDAV, dass Excel die Datei offen hat?
    _, eintraege = dav.propfind(ordner + "/", "1")
    namen = {e.name: e for e in eintraege[1:]}
    if name not in namen:
        bericht.notiere("Excel-Test", FEHLER, f"{pfad!r} gibt es nicht - erst die Testkopie anlegen")
        return
    hinweise = wer_hat_offen(dav, ordner, namen[name], namen)
    if hinweise:
        bericht.notiere("Geöffnet?", OK, "GEÖFFNET - " + "; ".join(hinweise))
    else:
        bericht.notiere("Geöffnet?", WARNUNG,
                        "WebDAV sieht weder Sperre noch Sperrdatei - ist die Datei wirklich "
                        "in Excel offen? Falls ja: dieser Weg ist für WebDAV unsichtbar")
    bericht.notiere("WebDAV-Sperre", INFO,
                    "ja" if namen[name].sperr_besitzer else "keine")

    try:
        # 2. Lesen, während Excel offen hat
        antwort = dav.anfrage("GET", pfad)
        if antwort.status_code != 200:
            bericht.notiere("GET bei offener Datei", FEHLER, f"HTTP {antwort.status_code}")
            return
        inhalt = antwort.content
        bericht.notiere("GET bei offener Datei", OK, f"HTTP 200, {len(inhalt)} Byte")

        # 3. Sperren, während Excel offen hat
        antwort = dav.anfrage("LOCK", pfad, data=_LOCKINFO.encode(), headers={
            "Timeout": "Second-300", "Content-Type": "application/xml; charset=utf-8"})
        token = antwort.headers.get("Lock-Token", "").strip()
        if antwort.status_code in (200, 201) and token:
            sperr_token = token
            bericht.notiere("LOCK bei offener Datei", WARNUNG,
                            "HTTP 200 - WebDAV sperrt, obwohl Excel die Datei offen hat")
        else:
            bericht.notiere("LOCK bei offener Datei", OK,
                            f"HTTP {antwort.status_code} - WebDAV verweigert die Sperre")

        # 4. Hält eine WebDAV-Sperre Excel vom Speichern ab? Das kann nur ein
        # Mensch beobachten - deshalb eine Anleitung, keine Messzeile. Vor dem
        # MOVE, denn der kann die Sperre aufheben.
        if sperr_token:
            inhalt = _excel_bei_skript_sperre(dav, pfad, namen[name].geaendert, inhalt, bericht)
        else:
            bericht.notiere("Excel speichert trotz Sperre?", UEBERSPRUNGEN,
                            "keine Frage an dich: das Skript bekam keine Sperre (siehe LOCK), "
                            "meist weil Excel oder Finder die Datei schon sperrt")

        sperr_token = _ueberschreiben_bei_offener_datei(dav, pfad, tmp, inhalt, sperr_token,
                                                        bericht)
    except requests.RequestException as exc:
        bericht.notiere("Excel-Test", FEHLER, f"abgebrochen: {exc}")
    finally:
        if sperr_token:
            antwort = dav.anfrage("UNLOCK", pfad, headers={"Lock-Token": sperr_token})
            bericht.notiere("UNLOCK", OK if antwort.status_code in (200, 204) else FEHLER,
                            f"HTTP {antwort.status_code}")
        if dav.anfrage("PROPFIND", tmp, headers={"Depth": "0"}).status_code != 404:
            dav.anfrage("DELETE", tmp)


def _excel_bei_skript_sperre(dav: Dav, pfad: str, vorher: str | None, inhalt: bytes,
                             bericht: Bericht) -> bytes:
    """Schritt 4 von :func:`phase_excel`: Hält eine WebDAV-Sperre Excel vom
    Speichern ab? Gibt den Inhalt zurück, mit dem weitergeschrieben wird."""
    print("\n  Die WebDAV-Sperre wird jetzt gehalten. Bitte in Excel eine Zelle der\n"
          "  Testkopie ändern und speichern (Excel offen lassen).")
    beobachtung = input("  Was hat Excel gemacht? (z. B. 'gespeichert ohne Meldung' "
                        "oder den Text der Meldung): ").strip()
    bericht.notiere("Excel bei Skript-Sperre", INFO, beobachtung or "(keine Angabe)")
    _, danach = dav.propfind(pfad, "0")
    nachher = danach[0].geaendert if danach else None
    if nachher and nachher != vorher:
        bericht.notiere("Excel speichert trotz Sperre?", WARNUNG,
                        f"ja - Änderungszeit {vorher} -> {nachher}")
    else:
        bericht.notiere("Excel speichert trotz Sperre?", INFO,
                        f"Änderungszeit unverändert ({nachher or '?'}) - nicht gespeichert "
                        "oder nicht über diesen Server")
    antwort = dav.anfrage("GET", pfad)
    if antwort.status_code == 200:
        inhalt = antwort.content  # falls Excel gespeichert hat: dessen Fassung behalten
    return inhalt


def _ueberschreiben_bei_offener_datei(dav: Dav, pfad: str, tmp: str, inhalt: bytes,
                                      sperr_token: str | None,
                                      bericht: Bericht) -> str | None:
    """Schritt 5 von :func:`phase_excel`. Gibt das Sperr-Token zurück, solange
    die Sperre noch besteht (das Ersetzen per MOVE kann sie aufheben)."""
    # 5. Überschreiben (gleiche Bytes), direkt und über Nachbardatei + MOVE
    # Getaggte If-Liste: das Token gilt nur für die Zieldatei. Ungetaggt
    # ("(<token>)") prüfte der Server es beim MOVE auch an der Nachbardatei
    # und lehnte mit 412 ab - ein Messfehler, keine Blockade durch Excel.
    kopf = {"If": f"<{dav.url(pfad)}> ({sperr_token})"} if sperr_token else {}
    antwort = dav.anfrage("PUT", pfad, data=inhalt, headers=kopf)
    if antwort.status_code in (200, 201, 204):
        bericht.notiere("PUT bei offener Datei", WARNUNG,
                        f"HTTP {antwort.status_code} - Schreiben wird NICHT blockiert; das "
                        "Dashboard muss vorher selbst auf die ~$-Datei prüfen")
    else:
        bericht.notiere("PUT bei offener Datei", OK,
                        f"HTTP {antwort.status_code} - Schreiben wird blockiert")
    dav.anfrage("PUT", tmp, data=inhalt)
    antwort = dav.anfrage("MOVE", tmp, headers={**kopf, "Destination": dav.url(pfad),
                                                "Overwrite": "T"})
    if antwort.status_code in (201, 204):
        bericht.notiere("MOVE bei offener Datei", WARNUNG,
                        f"HTTP {antwort.status_code} - Ersetzen wird NICHT blockiert")
    else:
        bericht.notiere("MOVE bei offener Datei", OK,
                        f"HTTP {antwort.status_code} - Ersetzen wird blockiert")
    if sperr_token:
        _, e = dav.propfind(pfad, "0")
        if e and not e[0].sperr_besitzer:
            bericht.notiere("Sperre nach MOVE", WARNUNG,
                            "aufgehoben - das Ersetzen per MOVE löscht die eigene Sperre; "
                            "das Dashboard muss danach neu sperren")
            sperr_token = None
        elif e:
            bericht.notiere("Sperre nach MOVE", OK, "besteht weiter")
    return sperr_token


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("--domain", help="IServ-Domain, z. B. schule.de")
    parser.add_argument("--basis-url",
                        help="statt --domain: volle WebDAV-Basis-URL (Standard "
                             "https://<domain>/webdav/; http nur für localhost)")
    parser.add_argument("--ordner", default="",
                        help="Ordner relativ zur Basis, z. B. 'Groups/schulbuchausleihe'. "
                             "Ohne: nur Übersicht der Ordner (Files, Groups und darunter)")
    parser.add_argument("--benutzer", help="IServ-Benutzername (sonst wird gefragt)")
    parser.add_argument("--nur-lesen", action="store_true",
                        help="nur Phase 1, nichts anlegen")
    parser.add_argument("--excel-test", metavar="DATEINAME",
                        help="statt Phase 2: Excel-Test an dieser Testkopie im --ordner "
                             "(Name muss 'test' enthalten; vorher in Excel öffnen)")
    parser.add_argument("--beobachten", type=float, nargs="?", const=5.0, metavar="SEKUNDEN",
                        help="statt Phase 2: nur lesend beobachten, wer Mappen öffnet und "
                             "schließt (Standard alle 5 s, Ende mit Strg+C)")
    parser.add_argument("--notiz", help="steht im Bericht, z. B. 'Schulrechner, Excel über SMB'")
    parser.add_argument("--datei", type=Path, help="Bericht zusätzlich in diese Datei")
    args = parser.parse_args(argv)
    basis, ordner = _pruefe_aufruf(parser, args)

    benutzer = args.benutzer or input("IServ-Benutzername: ").strip()
    passwort = getpass.getpass("Passwort (wird nicht angezeigt, nicht gespeichert): ")
    dav = Dav(basis, benutzer, passwort)
    del passwort

    bericht = Bericht(args.notiz)
    if not ordner:
        print("\nOrdnerübersicht - nur lesen")
        uebersicht(dav, bericht)
        return _schluss(bericht, args.datei)

    print("\nPhase 1 - nur lesen")
    if phase_lesen(dav, ordner, bericht):
        _nach_phase_eins(dav, ordner, args, bericht)
    elif args.nur_lesen:
        bericht.notiere("Schreibtest", UEBERSPRUNGEN, "--nur-lesen")
    return _schluss(bericht, args.datei)


def _pruefe_aufruf(parser: argparse.ArgumentParser,
                   args: argparse.Namespace) -> tuple[str, str]:
    """Weist gefährliche oder unvollständige Aufrufe ab; gibt Basis-URL und Ordner zurück."""
    if args.beobachten is not None and args.excel_test:
        parser.error("--beobachten und --excel-test nicht zusammen")
    if args.beobachten is not None and args.beobachten < 1:
        parser.error("--beobachten: mindestens 1 Sekunde")
    if args.excel_test and ("test" not in args.excel_test.lower()
                            or not args.excel_test.lower().endswith(".xlsx")
                            or "/" in args.excel_test):
        parser.error("--excel-test: nur ein Dateiname (ohne Ordner), der 'test' enthält und "
                     "auf .xlsx endet - damit nie eine echte Mappe beschrieben wird")

    if args.basis_url:
        basis = args.basis_url
    elif args.domain:
        basis = f"https://{args.domain.strip().strip('/')}/webdav/"
    else:
        parser.error("--domain oder --basis-url angeben")
    teile = urlparse(basis)
    if teile.scheme != "https" and teile.hostname not in ("localhost", "127.0.0.1"):
        parser.error("Nur https - das Passwort ginge sonst im Klartext übers Netz.")
    ordner = args.ordner.strip().strip("/")
    if not ordner and (args.excel_test or args.beobachten is not None):
        parser.error("--excel-test und --beobachten brauchen --ordner")
    return basis, ordner


def _nach_phase_eins(dav: Dav, ordner: str, args: argparse.Namespace, bericht: Bericht) -> None:
    """Beobachten, Excel-Test oder Phase 2 - die beiden letzten nur nach Bestätigung."""
    if args.beobachten is not None:
        beobachten(dav, ordner, args.beobachten, bericht)
    elif args.excel_test and not args.nur_lesen:
        print(f"\nExcel-Test: liest, sperrt und überschreibt (mit identischem Inhalt) NUR\n"
              f"  {dav.url(ordner + '/' + args.excel_test)}\n"
              f"Die Datei muss jetzt über das Netzlaufwerk in Excel geöffnet sein.")
        if input("Excel-Test ausführen? [j/N] ").strip().lower() in ("j", "ja"):
            print("\nExcel-Test")
            phase_excel(dav, ordner, args.excel_test, bericht)
        else:
            bericht.notiere("Excel-Test", UEBERSPRUNGEN, "nicht bestätigt")
    elif not args.nur_lesen:
        testordner = f"{ordner}/{TESTORDNER_PRAEFIX}{datetime.now():%Y%m%d-%H%M%S}/"
        print(f"\nPhase 2 würde NUR diesen neuen Ordner anlegen und am Ende löschen:\n"
              f"  {dav.url(testordner)}\n"
              f"Im Ordner {ordner!r} selbst wird nichts verändert.")
        if input("Phase 2 ausführen? [j/N] ").strip().lower() in ("j", "ja"):
            print("\nPhase 2 - schreiben im Testordner")
            phase_schreiben(dav, testordner, bericht)
        else:
            bericht.notiere("Schreibtest", UEBERSPRUNGEN, "nicht bestätigt")
    else:
        bericht.notiere("Schreibtest", UEBERSPRUNGEN, "--nur-lesen")


def _schluss(bericht: Bericht, datei: Path | None) -> int:
    """Bericht ausgeben, auf Wunsch speichern; Exit-Code 1 bei einem Fehler."""
    print("\n" + bericht.als_text())
    if datei:
        datei.write_text(bericht.als_text(), encoding="utf-8")
        print(f"Bericht gespeichert: {datei}")
    return 1 if bericht.hat_fehler else 0


if __name__ == "__main__":
    sys.exit(main())
