"""Die HTML-Oberfläche und die Einstellungen, die das Programmfenster schreibt.

``GET /`` fängt seine Fehler selbst ab, und das ist Absicht: es liefert HTML.
Eine Lehrkraft, die die Startseite aufruft, bekommt bei einem
Konfigurationsfehler eine lesbare Fehlerseite - drei Zeilen JSON im
Browserfenster wären für genau diese Person die schlechteste aller Antworten.
Dasselbe gilt für die anderen HTML-Seiten (``app/api/buecherliste.py``,
``app/api/mehrjahresbaende.py``); alle JSON-Routen überlassen die Abbildung
``app/fehler.py``.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.responses import Response

from ..ablage import (
    Hauptordner,
    PfadHauptordner,
    WebdavHauptordner,
    ablageort,
    bestandsmappe,
    kennung,
    kennung_frisch,
    kennzeichne,
    laufendes_schuljahr,
    lose_dateien,
    mit_kennung,
)
from ..excel import BlattFehlt, ExcelFehlt, MappeUngeeignet, validiere_excel_mappe
from ..modelle import EinstellungenAnfrage
from ..paths import benutzer_konfigurationspfad
from ..rows import lies_tabelle
from ..settings import (
    KENNUNGSDATEI,
    Einstellungen,
    EinstellungsFehler,
    ist_jahresordner,
    jahresordner_name,
    pruefe_domain,
    pruefe_webdav_ordner,
    speichere_benutzerwerte,
)
from ..sitzung import Abgelaufen, NichtAngemeldet
from ..webdav import AnmeldungAbgelehnt
from ..zustand import zustand
from .gemeinsam import aktuelle_einstellungen, lokale_einstellungen, vorlagen

router = APIRouter()


def _fehlerseite(request: Request, titel: str, meldung: str, status: int) -> Response:
    """Dieselbe Aussage wie ``app/fehler.py``, nur als Seite statt als JSON.

    Die Statuscodes sind absichtlich dieselben wie dort (500 für Konfiguration
    und fehlendes Blatt, 503 für die verschwundene Datei) - eine Seite, die
    anders antwortet als die API daneben, wäre genau die Drift, gegen die die
    zentrale Abbildung angetreten ist.
    """
    return vorlagen.TemplateResponse(
        request, "fehler.html", {"titel": titel, "meldung": meldung}, status_code=status,
    )


def _zielkonfiguration(request: Request, einstellungen: Einstellungen) -> Einstellungen:
    """Die Einstellungen mit bekanntem Ziel für ``speichere_benutzerwerte``.

    Einstellungen, die nicht über Einstellungen.laden() entstanden sind
    (Dependency Injection in Tests), kennen ihren Zielpfad nicht von sich aus.
    Dann gilt der config_pfad der App-Instanz (--config-Modus) und sonst die
    Benutzerkonfiguration im plattformabhängigen Ordner.

    Nie der ausgelieferte Standard im Repo als Rückfall: der wird nie
    beschrieben (app/settings.py), sonst trägt ein Test ohne eigenen
    config_pfad seinen tmp_path in die versionierte config.json ein.
    benutzer_konfigurationspfad() achtet auf SBA_CONFIG_DIR und landet in
    Tests damit automatisch im tmp_path.
    """
    if einstellungen.benutzer_config_pfad is not None:
        return einstellungen
    return replace(
        einstellungen,
        benutzer_config_pfad=zustand(request).config_pfad or benutzer_konfigurationspfad(),
    )


def _fehler(text: str, status: int) -> JSONResponse:
    return JSONResponse({"fehler": text}, status_code=status)


def _frage(ordner: Hauptordner) -> str:
    return (f"Der Ordner „{ordner.ort}“ ist noch kein Ordner des SBA Dashboards. Soll er "
            f"dafür benutzt werden? Das Programm legt darin die Datei {KENNUNGSDATEI} an und "
            "je Schuljahr einen Ordner wie „2026-2027“. Was schon darin liegt, bleibt "
            "unverändert.")


def _uebergeordnet(ordner: Hauptordner) -> Hauptordner | None:
    """Der Ordner über einem Jahresordner (``…/2026-2027``), sonst ``None``."""
    if isinstance(ordner, PfadHauptordner):
        if ist_jahresordner(ordner.pfad.name):
            return PfadHauptordner(ordner.pfad.parent)
        return None
    if isinstance(ordner, WebdavHauptordner):
        eltern, _, name = ordner.ordner.rpartition("/")
        if ist_jahresordner(name) and eltern and pruefe_webdav_ordner(eltern) is None:
            return WebdavHauptordner(ordner.verbindung, eltern)
    return None


def _waehle_hauptordner(ordner: Hauptordner, *, kennzeichnen: bool,
                        einstellungen: Einstellungen) -> tuple[Hauptordner, str | None] | JSONResponse:
    """Prüft den gewählten Ordner und kennzeichnet ihn auf Wunsch.

    Drei Fälle: gekennzeichnet - gut. Ein Jahresordner unter einem
    gekennzeichneten Ordner - dann gilt der darüber, mit Hinweis (wer sich
    durchklickt, landet leicht eine Ebene zu tief). Sonst die Frage, ob der
    Ordner es werden soll; mit ``kennzeichnen`` wird er es.
    """
    if not ordner.gibt_es():
        return _fehler(f"Der Ordner wurde nicht gefunden: {ordner.ort}", 400)
    if kennung_frisch(ordner) is not None:
        return ordner, None
    darueber = _uebergeordnet(ordner)
    if darueber is not None and kennung_frisch(darueber) is not None:
        return darueber, (f"Gewählt war der Jahresordner „{ordner.ort}“; eingestellt ist der "
                          f"Ordner darüber: {darueber.ort}")
    if not kennzeichnen:
        frage = _frage(ordner)
        return JSONResponse({"fehler": frage, "frage": frage}, status_code=409)
    kennzeichne(ordner, einstellungen)
    return ordner, None


def _bestandszeile(einstellungen: Einstellungen) -> str | None:
    """Die Bestandsmappe im Ordner des laufenden Schuljahrs, zum Anzeigen - oder None."""
    try:
        datei = bestandsmappe(einstellungen)
    except (EinstellungsFehler, NichtAngemeldet, Abgelaufen, AnmeldungAbgelehnt, ExcelFehlt):
        return None
    return datei.ort if datei is not None else None


def _pruefe_bestandsmappe(einstellungen: Einstellungen) -> tuple[str | None, str | None]:
    """Die Bestandsmappe des laufenden Schuljahrs und, falls sie nicht taugt, warum.

    Eine untaugliche Mappe hält das Speichern nicht auf (anders als bis
    2026-12-09): der Ordner trägt auch die Bücherlisten, und die sollen nicht an
    einer kaputten Bestandsmappe hängen. Gesagt wird es trotzdem sofort.
    """
    try:
        datei = bestandsmappe(einstellungen)
    except (EinstellungsFehler, NichtAngemeldet, Abgelaufen, AnmeldungAbgelehnt, ExcelFehlt):
        return None, None
    if datei is None:
        return None, None
    try:
        validiere_excel_mappe(lambda: datei.lade(), einstellungen.blatt_raster)
    except MappeUngeeignet as exc:
        return datei.ort, f"Die Bestandsmappe taugt so nicht: {exc}"
    except ExcelFehlt:
        return datei.ort, None
    return datei.ort, None


@router.post("/api/einstellungen")
def api_einstellungen(request: Request, anfrage: EinstellungenAnfrage) -> JSONResponse:
    """Nimmt Domain und Ordner aus dem Programmfenster an, prüft sie, speichert sie.

    Die Reihenfolge ist der Punkt: erst prüfen, dann speichern. Sonst könnte
    ein unbrauchbarer Ordner den funktionierenden Stand in der
    Benutzerkonfiguration verdrängen, und der Fehler fiele erst beim nächsten
    Seitenaufbau auf - ohne jeden Hinweis darauf, was ihn ausgelöst hat.

    Jeder Wert kommt einzeln: beim ersten Start zuerst die Domain, nach der
    Anmeldung der Ordner. Ein Ordner muss keine Bestandsmappe enthalten (das
    Dashboard führt auch die Bücherlisten), aber die Kennungsdatei tragen
    oder sie auf Nachfrage bekommen (:func:`_waehle_hauptordner`).
    """
    if anfrage.server is None and anfrage.ordner is None and anfrage.webdav_ordner is None:
        return _fehler("Es wurde nichts zum Speichern geschickt.", 400)
    if anfrage.ordner is not None and anfrage.webdav_ordner is not None:
        return _fehler("Bitte nur einen Ordner wählen: auf diesem Rechner oder im IServ.", 400)

    einstellungen = lokale_einstellungen(request)
    if anfrage.server is not None:
        abgelehnt = _domain_abgelehnt(request, anfrage.server, einstellungen)
        if abgelehnt is not None:
            return abgelehnt

    gewaehlt = _angefragter_ordner(request, anfrage)
    if isinstance(gewaehlt, JSONResponse):
        return gewaehlt

    hinweis: str | None = None
    ordner: Path | None = None
    webdav: str | None = None
    if gewaehlt is not None:
        ergebnis = _waehle_hauptordner(gewaehlt, kennzeichnen=anfrage.kennzeichnen,
                                       einstellungen=einstellungen)
        if isinstance(ergebnis, JSONResponse):
            return ergebnis
        gewaehlt, hinweis = ergebnis
        if isinstance(gewaehlt, PfadHauptordner):
            ordner = gewaehlt.pfad
        elif isinstance(gewaehlt, WebdavHauptordner):
            webdav = gewaehlt.ordner

    try:
        neu = speichere_benutzerwerte(
            _zielkonfiguration(request, einstellungen),
            iserv_domain=anfrage.server, excel_ordner=ordner, webdav_ordner=webdav,
        )
    except (OSError, ValueError) as exc:
        # Kein Fall für app/fehler.py: OSError und ValueError sind zu weit, um
        # sie anwendungsweit auf einen Status abzubilden. Hier ist die Bedeutung
        # dagegen eindeutig - die Eingabe ließ sich nicht ablegen.
        return _fehler(f"Die Einstellungen konnten nicht gespeichert werden: {exc}", 500)
    zustand(request).einstellungen = neu

    mappe: str | None = None
    if gewaehlt is not None:
        mappe, hinweis = _hinweise_zum_ordner(neu, hinweis)
    return JSONResponse({"ok": True, "mappe": mappe, "hinweis": hinweis})


def _domain_abgelehnt(request: Request, server: str,
                      einstellungen: Einstellungen) -> JSONResponse | None:
    """Die Antwort, wenn die neue Domain nicht gilt oder jetzt nicht wechseln darf."""
    domain_fehler = pruefe_domain(server)
    if domain_fehler:
        return _fehler(domain_fehler, 400)
    if server != einstellungen.iserv_domain and zustand(request).anmeldung.status()["angemeldet"]:
        # Der gehaltene IServ-Client und die WebDAV-Verbindung sind an die
        # alte Domain gebunden (app/sitzung.py). Die Domain unter ihnen zu
        # wechseln ergäbe eine Anmeldung, die zu keiner Einstellung mehr
        # passt - deshalb erst abmelden, dann umstellen.
        return _fehler("Die IServ-Domain lässt sich nur im abgemeldeten Zustand "
                       "ändern. Bitte zuerst abmelden.", 409)
    return None


def _angefragter_ordner(request: Request,
                        anfrage: EinstellungenAnfrage) -> Hauptordner | JSONResponse | None:
    """Der Ordner aus der Anfrage (höchstens einer, das prüft der Aufrufer vorher)."""
    if anfrage.ordner is not None:
        return PfadHauptordner(Path(anfrage.ordner))
    if anfrage.webdav_ordner is not None:
        webdav_ordner = anfrage.webdav_ordner.strip().strip("/")
        ordner_fehler = pruefe_webdav_ordner(webdav_ordner)
        if ordner_fehler:
            return _fehler(ordner_fehler, 400)
        # Ohne Anmeldung: NichtAngemeldet -> 401 (app/fehler.py).
        return WebdavHauptordner(zustand(request).anmeldung.verbindung(), webdav_ordner)
    return None


def _hinweise_zum_ordner(neu: Einstellungen, hinweis: str | None) -> tuple[str | None, str | None]:
    """Nach dem Speichern eines Ordners: die Bestandsmappe darin und was der
    Lehrkraft dazu zu sagen ist (an ``hinweis`` angehängt)."""
    mappe, warnung = _pruefe_bestandsmappe(mit_kennung(neu))
    if warnung:
        hinweis = f"{hinweis} {warnung}" if hinweis else warnung
    lose = lose_dateien(neu)
    if lose:
        satz = (f"Direkt im Ordner liegen noch Excel-Dateien, die das Dashboard nicht "
                f"liest: {', '.join(lose)}. Bitte in den Ordner ihres Schuljahrs "
                "(z. B. 2026-2027) verschieben.")
        hinweis = f"{hinweis} {satz}" if hinweis else satz
    return mappe, hinweis


def _kennung_bekannt(einstellungen: Einstellungen) -> bool | None:
    """Trägt der Hauptordner die Kennungsdatei? ``None``, wenn das gerade nicht zu sehen ist."""
    try:
        return kennung(einstellungen) is not None
    except (EinstellungsFehler, NichtAngemeldet, Abgelaufen, AnmeldungAbgelehnt, ExcelFehlt):
        return None


@router.get("/api/einstellungen")
def api_einstellungen_lesen(request: Request) -> JSONResponse:
    """Was im Fenster vorbelegt stehen soll - und welcher Einrichtungsschritt fehlt.

    Das Fenster fragt hier und liest nicht selbst die Konfiguration: es soll
    denselben Stand sehen, mit dem der Server arbeitet, auch wenn der gerade
    durch ein zweites Fenster geändert wurde.

    ``einrichtung`` ist ``"domain"``, solange keine Domain eingestellt ist (der
    erste Start), ``"ordner"``, solange weder ein Ordner eingestellt ist noch
    eine der ausgelieferten Fundstellen eine Mappe liefert, ``"kennung"``,
    wenn der eingestellte Ordner keine Kennungsdatei trägt, sonst ``None``.
    Im IServ wird nur mit Anmeldung nachgesehen; davor ist nichts bekannt.
    """
    einstellungen = lokale_einstellungen(request)
    anmeldung = zustand(request).anmeldung
    sehen = einstellungen.webdav_ordner is None or anmeldung.status()["angemeldet"]
    gekennzeichnet: bool | None = None
    mappe: str | None = None
    if einstellungen.mit_hauptordner:
        if sehen:
            gekennzeichnet = _kennung_bekannt(einstellungen)
            if gekennzeichnet:
                mappe = _bestandszeile(mit_kennung(einstellungen))
        ordner_fehlt = False
    else:
        pfad = einstellungen.excel_pfad()
        mappe = str(pfad) if pfad else None
        ordner_fehlt = pfad is None
    einrichtung = ("domain" if not einstellungen.iserv_domain
                   else "ordner" if ordner_fehlt
                   else "kennung" if gekennzeichnet is False else None)
    return JSONResponse({
        "server": einstellungen.iserv_domain or None,
        "ordner": str(einstellungen.excel_ordner) if einstellungen.excel_ordner else None,
        "webdav_ordner": einstellungen.webdav_ordner,
        "ort": ablageort(einstellungen),
        "gekennzeichnet": gekennzeichnet,
        "mappe": mappe,
        "geprueft": [str(p) for p, _ in einstellungen.gepruefte_pfade()],
        "einrichtung": einrichtung,
    })


@router.get("/")
def index(request: Request) -> Response:
    """Die Tabelle als Seite - oder die Einrichtung, wenn es noch keine Mappe gibt."""
    try:
        einstellungen = aktuelle_einstellungen(request)
        stand = lies_tabelle(einstellungen)
    except EinstellungsFehler as exc:
        return _fehlerseite(request, "Konfiguration", str(exc), 500)
    except BlattFehlt as exc:
        # BlattFehlt erbt von KeyError, dessen __str__ das repr des Arguments
        # liefert - str(exc) stünde sonst in Anführungszeichen auf der Seite.
        return _fehlerseite(request, "Tabellenblatt fehlt", str(exc.args[0]), 500)
    except ExcelFehlt as exc:
        # Die Datei war beim Prüfen der Kandidaten noch da und beim Laden nicht
        # mehr: Netzlaufwerk weg, IServ nicht erreichbar, oder jemand hat sie
        # verschoben.
        return _fehlerseite(request, "Excel-Datei", str(exc), 503)
    except (NichtAngemeldet, Abgelaufen, AnmeldungAbgelehnt) as exc:
        # Die Mappen liegen im IServ, und ohne Anmeldung gibt es keinen Weg
        # dorthin: das Passwort wird nirgends gespeichert (app/sitzung.py).
        return _fehlerseite(request, "Anmeldung", str(exc), 401)

    if stand is None:
        jahresordner = None
        lose: list[str] = []
        if einstellungen.mit_hauptordner:
            jahresordner = (f"{ablageort(einstellungen)}/"
                            f"{jahresordner_name(laufendes_schuljahr())}")
            lose = lose_dateien(einstellungen)
        return vorlagen.TemplateResponse(
            request, "einrichtung.html", {
                "pfade": einstellungen.gepruefte_pfade(),
                "ordner": ablageort(einstellungen),
                "jahresordner": jahresordner,
                "lose": lose,
                "iserv": einstellungen.webdav_ordner is not None,
            },
            status_code=503,
        )
    return vorlagen.TemplateResponse(request, "index.html", {
        "zeilen": stand.zeilen,
        "datei": stand.datei,
        "zustand": stand.zustand,
        "cache": stand.cache,
        # Nur, was index.html liest: ein Vorlagenwert, den keine Vorlage
        # benutzt, sieht bei der nächsten Änderung aus wie eine Zusage.
        "in_excel_geoeffnet": stand.datei.geoeffnet(),
        "sperr_benutzer": stand.datei.geoeffnet_von(),
        "bedarf_gesamt": stand.bedarf_gesamt,
    })
