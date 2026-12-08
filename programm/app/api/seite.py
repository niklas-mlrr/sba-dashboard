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

from ..ablage import WebdavDatei, ablageort, mappe_im_webdav_ordner
from ..excel import BlattFehlt, ExcelFehlt, validiere_excel_mappe
from ..modelle import EinstellungenAnfrage
from ..paths import benutzer_konfigurationspfad
from ..rows import lies_tabelle
from ..settings import (
    Einstellungen,
    EinstellungsFehler,
    mappe_im_ordner,
    pruefe_domain,
    pruefe_webdav_ordner,
    speichere_benutzerwerte,
)
from ..sitzung import Abgelaufen, NichtAngemeldet
from ..webdav import AnmeldungAbgelehnt
from .gemeinsam import aktuelle_einstellungen, vorlagen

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
        benutzer_config_pfad=request.app.state.config_pfad or benutzer_konfigurationspfad(),
    )


def _fehler(text: str, status: int) -> JSONResponse:
    return JSONResponse({"fehler": text}, status_code=status)


@router.post("/api/einstellungen")
def api_einstellungen(request: Request, anfrage: EinstellungenAnfrage) -> JSONResponse:
    """Nimmt Domain und Ordner aus dem Programmfenster an, prüft sie, speichert sie.

    Die Reihenfolge ist der Punkt: erst prüfen, dann speichern. Sonst könnte ein
    Ordner ohne brauchbare Mappe den funktionierenden Stand in der
    Benutzerkonfiguration verdrängen, und der Fehler fiele erst beim nächsten
    Seitenaufbau auf - ohne jeden Hinweis darauf, was ihn ausgelöst hat.

    Jeder Wert kommt einzeln: beim ersten Start zuerst die Domain, nach der
    Anmeldung der Ordner. Ein Ordner im IServ (``webdav_ordner``) darf noch
    leer sein - dort wird gespeichert, und die Mappe kann später dazukommen.
    Liegt schon eine darin, muss sie taugen wie auf der Platte.
    """
    if anfrage.server is None and anfrage.ordner is None and anfrage.webdav_ordner is None:
        return _fehler("Es wurde nichts zum Speichern geschickt.", 400)
    if anfrage.ordner is not None and anfrage.webdav_ordner is not None:
        return _fehler("Bitte nur einen Ordner wählen: auf diesem Rechner oder im IServ.", 400)

    einstellungen = aktuelle_einstellungen(request)
    if anfrage.server is not None:
        domain_fehler = pruefe_domain(anfrage.server)
        if domain_fehler:
            return _fehler(domain_fehler, 400)
        if (anfrage.server != einstellungen.iserv_domain
                and request.app.state.anmeldung.status()["angemeldet"]):
            # Der gehaltene IServ-Client und die WebDAV-Verbindung sind an die
            # alte Domain gebunden (app/sitzung.py). Die Domain unter ihnen zu
            # wechseln ergäbe eine Anmeldung, die zu keiner Einstellung mehr
            # passt - deshalb erst abmelden, dann umstellen.
            return _fehler("Die IServ-Domain lässt sich nur im abgemeldeten Zustand "
                           "ändern. Bitte zuerst abmelden.", 409)

    mappe: str | None = None
    hinweis: str | None = None
    ordner: Path | None = None
    if anfrage.ordner is not None:
        ordner = Path(anfrage.ordner)
        if not ordner.is_dir():
            return _fehler(f"Der Ordner wurde nicht gefunden: {ordner}", 400)
        gefunden = mappe_im_ordner(ordner)
        if gefunden is None:
            return _fehler(f"In diesem Ordner liegt keine Excel-Datei (.xlsx): {ordner}", 400)
        # Wirft MappeUngeeignet -> 400 samt Klartext (app/fehler.py).
        validiere_excel_mappe(gefunden, einstellungen.blatt_raster)
        mappe = str(gefunden)

    webdav_ordner: str | None = None
    if anfrage.webdav_ordner is not None:
        webdav_ordner = anfrage.webdav_ordner.strip().strip("/")
        ordner_fehler = pruefe_webdav_ordner(webdav_ordner)
        if ordner_fehler:
            return _fehler(ordner_fehler, 400)
        # Ohne Anmeldung: NichtAngemeldet -> 401 (app/fehler.py).
        verbindung = request.app.state.anmeldung.verbindung()
        eintrag = verbindung.eintrag(webdav_ordner + "/")
        if eintrag is None or not eintrag.ist_ordner:
            return _fehler(f"Der Ordner wurde im IServ nicht gefunden: {webdav_ordner}", 400)
        name = mappe_im_webdav_ordner(verbindung, webdav_ordner)
        if name is None:
            hinweis = ("In diesem Ordner liegt noch keine Bestandsmappe. Bitte die Excel-Datei "
                       "dort ablegen; das Programm findet sie dann selbst.")
        else:
            datei = WebdavDatei(verbindung, f"{webdav_ordner}/{name}")
            # Erst laden (fehlt sie oder ist IServ weg: 503 wie überall), dann
            # prüfen - sonst würde ein Netzfehler zu "Datei ungeeignet".
            wb = datei.lade()
            validiere_excel_mappe(lambda: wb, einstellungen.blatt_raster)
            mappe = datei.ort

    try:
        request.app.state.einstellungen = speichere_benutzerwerte(
            _zielkonfiguration(request, einstellungen),
            iserv_domain=anfrage.server, excel_ordner=ordner, webdav_ordner=webdav_ordner,
        )
    except (OSError, ValueError) as exc:
        # Kein Fall für app/fehler.py: OSError und ValueError sind zu weit, um
        # sie anwendungsweit auf einen Status abzubilden. Hier ist die Bedeutung
        # dagegen eindeutig - die Eingabe ließ sich nicht ablegen.
        return _fehler(f"Die Einstellungen konnten nicht gespeichert werden: {exc}", 500)
    return JSONResponse({"ok": True, "mappe": mappe, "hinweis": hinweis})


def _mappe_im_iserv(request: Request, einstellungen: Einstellungen) -> str | None:
    """Die Mappe im eingestellten IServ-Ordner - nur, wenn schon jemand angemeldet ist.

    Das Fenster soll auch vor der Anmeldung zeigen können, was eingestellt
    ist; eine fehlende Anmeldung oder ein nicht erreichbares IServ ist hier
    deshalb "keine Mappe bekannt" und kein Fehler.
    """
    anmeldung = request.app.state.anmeldung
    if not anmeldung.status()["angemeldet"] or einstellungen.webdav_ordner is None:
        return None
    try:
        verbindung = anmeldung.verbindung()
        name = mappe_im_webdav_ordner(verbindung, einstellungen.webdav_ordner)
    except (NichtAngemeldet, Abgelaufen, AnmeldungAbgelehnt, ExcelFehlt):
        return None
    return f"{ablageort(einstellungen)}/{name}" if name else None


@router.get("/api/einstellungen")
def api_einstellungen_lesen(request: Request) -> JSONResponse:
    """Was im Fenster vorbelegt stehen soll - und welcher Einrichtungsschritt fehlt.

    Das Fenster fragt hier und liest nicht selbst die Konfiguration: es soll
    denselben Stand sehen, mit dem der Server arbeitet, auch wenn der gerade
    durch ein zweites Fenster geändert wurde.

    ``einrichtung`` ist ``"domain"``, solange keine Domain eingestellt ist (der
    erste Start), ``"ordner"``, solange weder ein Ordner eingestellt ist noch
    eine der ausgelieferten Fundstellen eine Mappe liefert, sonst ``None``.
    """
    einstellungen = aktuelle_einstellungen(request)
    if einstellungen.webdav_ordner is not None:
        mappe = _mappe_im_iserv(request, einstellungen)
        geprueft: list[str] = []
        ordner_fehlt = False
    else:
        pfad = einstellungen.excel_pfad()
        mappe = str(pfad) if pfad else None
        geprueft = [str(p) for p, _ in einstellungen.gepruefte_pfade()]
        ordner_fehlt = einstellungen.excel_ordner is None and pfad is None
    einrichtung = ("domain" if not einstellungen.iserv_domain
                   else "ordner" if ordner_fehlt else None)
    return JSONResponse({
        "server": einstellungen.iserv_domain or None,
        "ordner": str(einstellungen.excel_ordner) if einstellungen.excel_ordner else None,
        "webdav_ordner": einstellungen.webdav_ordner,
        "ort": ablageort(einstellungen),
        "mappe": mappe,
        "geprueft": geprueft,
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
        return vorlagen.TemplateResponse(
            request, "einrichtung.html", {
                "pfade": einstellungen.gepruefte_pfade(),
                "ordner": ablageort(einstellungen),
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
