"""Die Buchplanung als API: lesen, abgleichen und sieben Arten einzutragen.

Es gibt hier **keine eigene Seite**. Eingetragen wird dort, wo die Bücher
ohnehin stehen - in der Verlags- und der Fach-Ansicht der Bücherlisten
(``app/api/buecherliste.py``). Diese Routen sind das, was die Knöpfe dort
aufrufen.

Gelesen wird ohne Anmeldung: die Datei liegt lokal, und ihr Stand ist eine
Entscheidung, keine Abfrage. Erst der Abgleich holt zwei Schuljahre aus IServ
und braucht deshalb eine Anmeldung.

Die Fehlerabbildung steht wie überall in ``app/fehler.py``.
"""
from __future__ import annotations

import secrets
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from buecherlisten.planung import (
    ART_AUSMUSTERUNG,
    ART_EINFUEHRUNG,
    WEG_KOPIE,
    Buchplanung,
    Buchreiheneingabe,
    Fachangabe,
    Jahrgangseingabe,
    Ruecklageneingabe,
    Wahlregel,
    fach_bestaetigung,
    fach_status,
    planungs_status,
)

from .. import buchplanung as domaene
from ..modelle import (
    AbgleichAnfrage,
    AnlegenAnfrage,
    AntragAnfrage,
    BuchHinzufuegenAnfrage,
    BuchplanungsAnfrage,
    FachangabeAnfrage,
    FachangabeEingabe,
    FachbestaetigungAnfrage,
    FaecherAnfrage,
    JahrgangEingabe,
    PlanungsAnfrage,
    RuecklageAnfrage,
    VerlagsmenueAnfrage,
    WahlregelEingabe,
)
from ..settings import EinstellungsFehler
from ..zustand import zustand
from .gemeinsam import aktuelle_einstellungen, vorlagen

router = APIRouter()


def _als_dict(stand: Buchplanung) -> dict[str, Any]:
    """Der Stand als JSON - die Status gerechnet, nicht aus der Datei gelesen.

    Die Oberfläche bekommt genau das, was sie anzeigt, und rechnet selbst
    nichts: welcher Status gilt, entscheidet eine Stelle
    (``buecherlisten/planung/modelle.py``), nicht zusätzlich noch ein Skript.
    """
    buecher = []
    for buch in stand.buecher:
        bemerkung = stand.bemerkung(buch.isbn)
        verfuegbar = stand.verfuegbarkeit(buch.isbn)
        buecher.append({
            "isbn": buch.isbn,
            "titel": buch.titel,
            "verlag": buch.verlag,
            "faecher": list(buch.faecher),
            "jahrgaenge": list(buch.jahrgaenge),
            "leihbar": stand.leihbar(buch.isbn),
            "neupreis": buch.neupreis,
            "leihgebuehr": buch.leihgebuehr,
            "bemerkung": bemerkung.bemerkung if bemerkung else "",
            "verfuegbarkeit": {
                "ab": verfuegbar.ab, "ab_signatur": verfuegbar.ab_signatur,
                "ab_datum": verfuegbar.ab_datum.isoformat() if verfuegbar.ab_datum else None,
                "nach": verfuegbar.nach, "nach_signatur": verfuegbar.nach_signatur,
                "nach_datum": verfuegbar.nach_datum.isoformat() if verfuegbar.nach_datum
                else None,
            } if verfuegbar else None,
            # Je Zeile - ein Jahrgang kann nach einem Wechsel von „leihbar“
            # zwei haben, unterschieden an der Einführung.
            "planung": [
                {
                    "fach": fach,
                    "jahrgang": jahrgang,
                    "leihbar": zeile.leihbar,
                    "eingefuehrt_ab": zeile.eingefuehrt_ab,
                    "ausgemustert_nach": zeile.ausgemustert_nach,
                    "kuerzel": zeile.kuerzel,
                    "datum": zeile.datum.isoformat() if zeile.datum else None,
                    "bemerkung_einfuehrung": zeile.bemerkung_einfuehrung,
                    "bemerkung_ausmusterung": zeile.bemerkung_ausmusterung,
                    "status": planungs_status(zeile, stand.schuljahr),
                    **{
                        f"antrag_{art}": {
                            "ergebnis": antrag.status,
                            "signatur": antrag.signatur,
                            "datum": antrag.datum.isoformat() if antrag.datum else None,
                            "begruendung": zeile.begruendung(art),
                        }
                        for art in (ART_EINFUEHRUNG, ART_AUSMUSTERUNG)
                        for antrag in (zeile.antrag(art),)
                    },
                }
                for fach, jahrgang in stand.zeilen_des_buchs(buch)
                for zeile in stand.zeilen_des_paars(buch.isbn, fach, jahrgang)
            ],
            "ruecklagen": [
                {
                    "fach": eintrag.fach,
                    "anzahl": eintrag.anzahl,
                    "status": eintrag.status,
                    "kuerzel": eintrag.kuerzel,
                    "datum": eintrag.datum.isoformat() if eintrag.datum else None,
                    "bemerkung": eintrag.bemerkung,
                }
                for eintrag in stand.ruecklagen if eintrag.isbn == buch.isbn
            ],
        })

    faecher = []
    for fach in stand.faecher:
        status = fach_status(stand, fach)
        kuerzel, datum = fach_bestaetigung(stand, fach)
        faecher.append({
            "fach": fach,
            "status": status.status,
            "text": status.text,
            "ausstehend": status.ausstehend,
            "kuerzel": kuerzel,
            "datum": datum.isoformat() if datum else None,
            "abgabe": status.abgabe.isoformat() if status.abgabe else None,
            "gesendet": status.gesendet.isoformat() if status.gesendet else None,
        })

    return {
        "schuljahr": stand.schuljahr,
        "vorjahr": stand.vorjahr,
        "stand": stand.stand.isoformat() if stand.stand else None,
        "buecher": buecher,
        "faecher": faecher,
        "verlage": list(stand.verlage),
        "warnungen": list(stand.warnungen),
    }


def _jahrgaenge(zeilen: list[JahrgangEingabe]) -> list[Jahrgangseingabe]:
    return [
        Jahrgangseingabe(
            jahrgang=zeile.jahrgang, eingefuehrt_ab=zeile.eingefuehrt_ab,
            ausgemustert_nach=zeile.ausgemustert_nach,
            bemerkung_einfuehrung=zeile.bemerkung_einfuehrung,
            bemerkung_ausmusterung=zeile.bemerkung_ausmusterung,
            leihbar=zeile.leihbar, bisher_ab=zeile.bisher_ab, neu=zeile.neu,
        )
        for zeile in zeilen
    ]


def _antwort(stand: domaene.Stand, **zusatz: object) -> JSONResponse:
    return JSONResponse({
        "ok": True,
        "datei": stand.datei.ort,
        "mtime": stand.zustand.mtime,
        "geaendert": stand.zustand.geaendert.isoformat(timespec="seconds"),
        "planung": _als_dict(stand.planung),
        **zusatz,
    })


@router.get("/api/buchplanung")
def api_lesen(request: Request, schuljahr: str) -> JSONResponse:
    """Der gespeicherte Stand eines Schuljahrs; ohne Datei ``planung: null``."""
    stand = domaene.lies(aktuelle_einstellungen(request), schuljahr)
    if stand is None:
        return JSONResponse({"ok": True, "planung": None, "mtime": None, "datei": None})
    return _antwort(stand)


@router.post("/api/buchplanung/abgleich")
async def api_abgleich(request: Request, anfrage: AbgleichAnfrage) -> JSONResponse:
    """Holt beide Schuljahre aus IServ und schreibt die Datei neu.

    Läuft im Threadpool: zwei Schuljahre sind je ein Dutzend HTTP-Anfragen an
    IServ, dazu das Schreiben der Mappe - nichts davon darf die
    Ereignisschleife blockieren.
    """
    einstellungen = aktuelle_einstellungen(request)
    client = zustand(request).anmeldung.client()
    try:
        schuljahr = anfrage.schuljahr
        if schuljahr is None:
            # Ohne Angabe das Schuljahr des Reiters, nicht das laufende in
            # IServ: Datei und Vergleich gehören zum selben Schuljahr.
            ausgewaehlt = await run_in_threadpool(
                lambda: zustand(request).schuljahr.ausgewaehltes(client))
            if not ausgewaehlt.in_iserv:
                return JSONResponse(
                    {"fehler": f"Das {ausgewaehlt.name} gibt es in IServ noch nicht; "
                               "abgleichen lässt es sich erst danach."}, status_code=400)
            schuljahr = ausgewaehlt.kennung
        stand = await run_in_threadpool(
            lambda: domaene.gleiche_ab(client, einstellungen,
                                       schuljahr=schuljahr, vorjahr=anfrage.vorjahr)
        )
    except (EinstellungsFehler, OSError):
        raise
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - jeder Netz- oder API-Fehler wird zur Meldung
        return JSONResponse(
            {"fehler": f"Die Bücherlisten konnten nicht geladen werden: {exc}"},
            status_code=502,
        )
    return _antwort(stand)


@router.post("/api/buchplanung/anlegen")
async def api_anlegen(request: Request, anfrage: AnlegenAnfrage) -> JSONResponse:
    """Legt die Planungsdatei eines Schuljahrs an (Vorgabe vom 2026-12-04).

    * ``kopie`` antwortet zuerst mit Fächern und Wahlregeln des Vorjahrs
      (``faecher``, ``vorschlag``, ohne ``token``); geschrieben wird mit der
      Anfrage, die ``faecher`` und ``regeln`` bringt.
    * ``iserv``/``iserv_vorjahr`` holen die Bücherlisten samt Rückblick aus
      IServ und antworten mit einem ``token`` und ``auswahl``: den Büchern,
      die nach Fach und Jahrgang fragen. Ist sie leer, steht der nächste
      Schritt gleich dabei (``faecher``: Fächer und Wahlregeln, als HTML des
      Menüs); sonst kommt er auf die Anfrage mit ``token`` und ``auswahl``.
      Geschrieben wird erst mit der Anfrage, die dazu ``faecher`` und
      ``regeln`` bringt. Gehalten wird je Anwendung eine Vorschau: das
      Geholte sind ein Dutzend Anfragen je Schuljahr, die beim Antworten
      nicht noch einmal laufen sollen.
    """
    einstellungen = aktuelle_einstellungen(request)
    domaene.pruefe_ohne_datei(einstellungen, anfrage.schuljahr)
    if anfrage.weg == WEG_KOPIE:
        if anfrage.faecher is None:
            kontext = await run_in_threadpool(lambda: domaene.faecher_zur_kopie(
                einstellungen, anfrage.schuljahr,
                abgelehnte_mitnehmen=anfrage.abgelehnte_mitnehmen))
            return JSONResponse({"ok": True, **_anlegeschritt(kontext, kopie=True)})
        kopie_angaben = [_fachangabe(f) for f in anfrage.faecher]
        stand = await run_in_threadpool(lambda: domaene.lege_als_kopie_an(
            einstellungen, anfrage.schuljahr, abgelehnte_mitnehmen=anfrage.abgelehnte_mitnehmen,
            angaben=kopie_angaben, regeln=_wahlregeln(anfrage.regeln),
            jahrgaenge=anfrage.jahrgaenge))
        return _antwort(stand)

    vorschauen = zustand(request).anlegen
    if anfrage.token is not None:
        gemerkt = vorschauen.get(anfrage.token)
        if gemerkt is None or (gemerkt.schuljahr, gemerkt.weg) != (anfrage.schuljahr,
                                                                     anfrage.weg):
            return JSONResponse(
                {"fehler": "Die geholten Bücherlisten sind nicht mehr da. Bitte das Anlegen "
                           "noch einmal beginnen."}, status_code=409)
        auswahl = anfrage.auswahl or {}
        gehalten = gemerkt
        if anfrage.faecher is None:
            kontext = await run_in_threadpool(
                lambda: domaene.faecher_zum_anlegen(gehalten, auswahl))
            return JSONResponse({"ok": True, "token": anfrage.token, **_anlegeschritt(kontext)})
        angaben = [_fachangabe(f) for f in anfrage.faecher]
        regeln = _wahlregeln(anfrage.regeln)
        stand = await run_in_threadpool(lambda: domaene.lege_aus_iserv_an(
            einstellungen, gehalten, auswahl, angaben, regeln, anfrage.jahrgaenge))
        vorschauen.clear()
        return _antwort(stand)

    client = zustand(request).anmeldung.client()
    schuljahre = zustand(request).schuljahr
    try:
        vorschau = await run_in_threadpool(lambda: domaene.lade_vorschau(
            client, einstellungen, anfrage.schuljahr, anfrage.weg,
            [j.kennung for j in schuljahre.schuljahre(client) if j.in_iserv]))
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 - jeder Netz- oder API-Fehler wird zur Meldung
        return JSONResponse(
            {"fehler": f"Die Bücherlisten konnten nicht geladen werden: {exc}"},
            status_code=502,
        )
    token = secrets.token_urlsafe(16)
    vorschauen.clear()
    vorschauen[token] = vorschau
    antwort: dict[str, Any] = {
        "ok": True, "token": token,
        "auswahl": [
            {"isbn": k.isbn, "titel": k.titel, "verlag": k.verlag, "faecher": list(k.faecher),
             "jahrgaenge": list(k.jahrgaenge), "vorauswahl": [list(p) for p in k.vorauswahl]}
            for k in vorschau.fragen
        ],
    }
    if not vorschau.fragen:
        kontext = await run_in_threadpool(lambda: domaene.faecher_zum_anlegen(vorschau, {}))
        antwort.update(_anlegeschritt(kontext))
    return JSONResponse(antwort)


def _anlegeschritt(kontext: dict[str, Any], kopie: bool = False) -> dict[str, Any]:
    """Der Schritt „Fächer und Wahlregeln“ des Anlegens: ``faecher`` das HTML,
    das das Menü einsetzt, ``vorschlag`` dasselbe als Daten."""
    html = vorlagen.env.get_template("_faechermenue.html").module.anlegeschritt(  # type: ignore[attr-defined]
        kontext, kopie)
    return {"faecher": str(html), "vorschlag": {
        schluessel: kontext[schluessel] for schluessel in ("jahrgaenge", "zeilen", "regeln", "offen")}}


def _menueantwort(schreiben: Callable[[], domaene.Stand],
                  zusatz: Callable[[], dict[str, Any]] | None = None) -> JSONResponse:
    """Schreibt für ein Menü der Fach-Seite - und sagt, wenn erst nachzufragen ist.

    * ``warnung`` (200, nichts geschrieben): die Eintragung kostet die
      Bestätigung der Liste. Das Menü zeigt die Gründe und fragt nach.
    * ``konflikt`` (409, nichts geschrieben): der Eintrag steht nicht mehr so
      in der Datei, wie das Menü ihn gesehen hat. Mit dem neuen Stand legt der
      Browser beide nebeneinander.
    """
    try:
        stand = schreiben()
    except domaene.BestaetigungVerfaellt as exc:
        return JSONResponse({"ok": False, "warnung": list(exc.gruende)})
    except domaene.EintragGeaendert as exc:
        return JSONResponse({"fehler": str(exc), "konflikt": exc.aktuell}, status_code=409)
    return _antwort(stand, **(zusatz() if zusatz else {}))


@router.post("/api/buchplanung/fach")
def api_fach(request: Request, anfrage: FachbestaetigungAnfrage) -> JSONResponse:
    """Die Freigabe einer Fach-Bücherliste durch die Fachkonferenzleitung."""
    gezaehlt: list[int] = []

    def schreiben() -> domaene.Stand:
        stand, anzahl = domaene.schreibe_fachbestaetigung(
            aktuelle_einstellungen(request),
            schuljahr=anfrage.schuljahr, fach=anfrage.fach, kuerzel=anfrage.kuerzel,
            datum=anfrage.datum, mtime=anfrage.mtime, vorher=anfrage.vorher,
        )
        gezaehlt.append(anzahl)
        return stand

    return _menueantwort(schreiben, lambda: {"bestaetigt": gezaehlt[0]})


@router.post("/api/buchplanung/buch")
def api_buch(request: Request, anfrage: BuchplanungsAnfrage) -> JSONResponse:
    """Das Planungsmenü eines Buchs in einem Fach: alle Jahrgänge und die Rücklage.

    Das ist der Weg, den die Oberfläche geht - ein Menü, ein Knopf, ein
    Schreibvorgang. Die beiden Einzelrouten darunter bleiben als kleinste
    mögliche Eintragung bestehen.
    """
    return _menueantwort(lambda: domaene.schreibe_buchplanung(
        aktuelle_einstellungen(request),
        schuljahr=anfrage.schuljahr, isbn=anfrage.isbn, fach=anfrage.fach,
        zeilen=_jahrgaenge(anfrage.zeilen),
        ruecklage=None if anfrage.ruecklage is None else Ruecklageneingabe(
            anzahl=anfrage.ruecklage.anzahl, bemerkung=anfrage.ruecklage.bemerkung,
        ),
        buchreihe=None if anfrage.buchreihe is None else Buchreiheneingabe(
            titel=anfrage.buchreihe.titel, verlag=anfrage.buchreihe.verlag,
            neupreis=anfrage.buchreihe.neupreis, leihgebuehr=anfrage.buchreihe.leihgebuehr,
            bemerkung=anfrage.buchreihe.bemerkung, isbn=anfrage.buchreihe.isbn,
        ),
        mtime=anfrage.mtime, vorher=anfrage.vorher, verfall_ok=anfrage.verfall_ok,
    ))


@router.post("/api/buchplanung/buchreihe")
def api_buchreihe(request: Request, anfrage: VerlagsmenueAnfrage) -> JSONResponse:
    """Das Buchmenü der Verlags-Ansicht: Buchreihe, Erscheinen und Auslaufen.

    Die Signatur ist der Name der IServ-Anmeldung und wird nur gefragt, wenn
    sich Erscheinen oder Auslaufen ändern; ohne Anmeldung ist das 401.
    """
    return _menueantwort(lambda: domaene.schreibe_verlagsmenue(
        aktuelle_einstellungen(request),
        schuljahr=anfrage.schuljahr, isbn=anfrage.isbn,
        buchreihe=Buchreiheneingabe(
            titel=anfrage.buchreihe.titel, verlag=anfrage.buchreihe.verlag,
            neupreis=anfrage.buchreihe.neupreis, leihgebuehr=anfrage.buchreihe.leihgebuehr,
            bemerkung=anfrage.buchreihe.bemerkung, isbn=anfrage.buchreihe.isbn,
        ),
        ab=anfrage.verfuegbarkeit.ab, nach=anfrage.verfuegbarkeit.nach,
        signatur=lambda: zustand(request).anmeldung.benutzer(),
        mtime=anfrage.mtime, vorher=anfrage.vorher,
    ))


@router.post("/api/buchplanung/buch/neu")
def api_buch_neu(request: Request, anfrage: BuchHinzufuegenAnfrage) -> JSONResponse:
    """„Buchreihe hinzufügen“ auf der Fach-Seite: Buchreihe und Jahrgänge in einem Zug."""
    return _menueantwort(lambda: domaene.schreibe_neues_buch(
        aktuelle_einstellungen(request),
        schuljahr=anfrage.schuljahr, isbn=anfrage.isbn, fach=anfrage.fach,
        buchreihe=Buchreiheneingabe(
            titel=anfrage.buchreihe.titel, verlag=anfrage.buchreihe.verlag,
            neupreis=anfrage.buchreihe.neupreis, leihgebuehr=anfrage.buchreihe.leihgebuehr,
            bemerkung=anfrage.buchreihe.bemerkung,
        ),
        zeilen=_jahrgaenge(anfrage.zeilen),
        mtime=anfrage.mtime, verfall_ok=anfrage.verfall_ok, ohne_mtime=anfrage.mtime is None,
    ))


def _fachangabe(eingabe: FachangabeEingabe) -> Fachangabe:
    return Fachangabe(
        fach=eingabe.fach, kuerzel=eingabe.kuerzel, aufgabenfeld=eingabe.aufgabenfeld,
        fkl_kuerzel=eingabe.fkl_kuerzel,
        status=tuple(eingabe.status.items()), bemerkung=eingabe.bemerkung,
    )


def _wahlregeln(eingaben: list[WahlregelEingabe]) -> list[Wahlregel]:
    return [Wahlregel(name=r.name, jahrgaenge=r.jahrgaenge, optionen=r.optionen,
                      mindestens=r.mindestens, hoechstens=r.hoechstens, bemerkung=r.bemerkung)
            for r in eingaben]


@router.post("/api/buchplanung/faecher")
def api_faecher(request: Request, anfrage: FaecherAnfrage) -> JSONResponse:
    """„Fächer bearbeiten“ in der Fach-Übersicht: die Blätter ``Fächer`` und ``Wahlregeln``."""
    stand = domaene.schreibe_faecher(
        aktuelle_einstellungen(request), schuljahr=anfrage.schuljahr,
        angaben=[_fachangabe(f) for f in anfrage.faecher], regeln=_wahlregeln(anfrage.regeln),
        vorhandene=anfrage.vorhandene, jahrgaenge=anfrage.jahrgaenge,
        umbenannt=[(f.bisher, f.fach) for f in anfrage.faecher if f.bisher],
        pflicht=anfrage.pflicht, mtime=anfrage.mtime,
    )
    return _antwort(stand)


@router.post("/api/buchplanung/fach/angaben")
def api_fachangabe(request: Request, anfrage: FachangabeAnfrage) -> JSONResponse:
    """„Fach bearbeiten“ auf der Fach-Seite: ein Fach und die Regeln, die es nennen."""
    stand = domaene.schreibe_fachangabe(
        aktuelle_einstellungen(request), schuljahr=anfrage.schuljahr, fach=anfrage.fach,
        angabe=_fachangabe(anfrage.angabe), regeln=_wahlregeln(anfrage.regeln),
        vorhandene=anfrage.vorhandene, mtime=anfrage.mtime,
    )
    return _antwort(stand)


@router.post("/api/buchplanung/planung")
def api_planung(request: Request, anfrage: PlanungsAnfrage) -> JSONResponse:
    """Eine Zeile der Planung: ein Buch in einem Fach und einem Jahrgang."""
    stand = domaene.schreibe_planung(
        aktuelle_einstellungen(request),
        schuljahr=anfrage.schuljahr, isbn=anfrage.isbn, fach=anfrage.fach,
        jahrgang=anfrage.jahrgang, eingefuehrt_ab=anfrage.eingefuehrt_ab,
        ausgemustert_nach=anfrage.ausgemustert_nach, kuerzel=anfrage.kuerzel,
        datum=anfrage.datum, bemerkung_einfuehrung=anfrage.bemerkung_einfuehrung,
        bemerkung_ausmusterung=anfrage.bemerkung_ausmusterung, leihbar=anfrage.leihbar,
        mtime=anfrage.mtime,
    )
    return _antwort(stand)


@router.post("/api/buchplanung/antrag")
def api_antrag(request: Request, anfrage: AntragAnfrage) -> JSONResponse:
    """Eine Zeile der Änderungsliste: genehmigen, ablehnen, zurücksetzen, begründen.

    Wer genehmigt oder ablehnt, entscheidet mit dem Namen seiner
    IServ-Anmeldung und mit dem heutigen Datum - beides kommt nicht aus dem
    Browser. Zurücksetzen und eine Begründung allein brauchen keinen Namen.
    """
    entscheidet = bool(anfrage.ergebnis and anfrage.ergebnis.strip())
    signatur = zustand(request).anmeldung.benutzer() if entscheidet else ""
    stand = domaene.schreibe_antrag(
        aktuelle_einstellungen(request),
        schuljahr=anfrage.schuljahr, isbn=anfrage.isbn, fach=anfrage.fach,
        jahrgang=anfrage.jahrgang, art=anfrage.art, ergebnis=anfrage.ergebnis,
        signatur=signatur, begruendung=anfrage.begruendung,
        eingefuehrt_ab=anfrage.eingefuehrt_ab, mtime=anfrage.mtime,
    )
    return _antwort(stand)


@router.post("/api/buchplanung/ruecklage")
def api_ruecklage(request: Request, anfrage: RuecklageAnfrage) -> JSONResponse:
    """Wie viele Exemplare eine Fachschaft behalten möchte."""
    stand = domaene.schreibe_ruecklage(
        aktuelle_einstellungen(request),
        schuljahr=anfrage.schuljahr, isbn=anfrage.isbn, fach=anfrage.fach,
        anzahl=anfrage.anzahl, status=anfrage.status, kuerzel=anfrage.kuerzel,
        datum=anfrage.datum, bemerkung=anfrage.bemerkung, mtime=anfrage.mtime,
    )
    return _antwort(stand)
