"""Die Bücherlisten-Seiten hinter dem Reiter "Bücherliste".

Angezeigt wird der Stand der Buchplanungs-Datei; IServ wird live geholt und
nur verglichen, Abweichungen markiert die Vorlage (``app/buecherlisten.py``,
zweiter Teil). Ohne Datei zeigen die Seiten IServ. Die Fach-PDF druckt ohne
„IServ-Stand benutzen“ nur die Datei (``app/planungsdruck.py``), mit IServ ohne
Korrekturen; Verlag und Jahrgang drucken IServ mit den Korrekturen der Datei.

Wie ``GET /`` fangen diese Routen ihre Fehler selbst ab und liefern HTML: wer
im Menü auf "Fach" klickt und nicht angemeldet ist, soll einen Satz lesen, was
zu tun ist - kein JSON aus ``app/fehler.py``.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import Any, cast
from urllib.parse import quote

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response

from buecherlisten.core.daten import (
    Ansicht,
    Buecherdaten,
    Korrekturen,
    fmt_price,
    format_isbn,
    hole_schulanschrift,
    lade_buecherdaten,
    vorjahr_kennung,
    waehle_gruppen,
)
from buecherlisten.core.erzeugen import erzeuge_buecherlisten_pdfs, erzeuge_schuelerlisten_pdfs
from buecherlisten.planung import (
    ANTRAG_ABGELEHNT,
    ANTRAG_GENEHMIGT,
    ANTRAG_OFFEN,
    ART_AUSMUSTERUNG,
    ART_EINFUEHRUNG,
    FACH_OFFEN,
    NUR_ISERV,
    OHNE_VERLAG,
    RANG_JAHRGANG,
    RANG_WECHSEL,
    Aenderung,
    Buchplanung,
    aenderungsliste,
    blockierende_antraege,
    fach_status,
    lies_datum,
    lies_rang,
    naechster_rang,
    rang_text,
    verbleib_der_buecher,
)

from .. import buchplanung as planungsdomaene
from ..ablage import buchplanung_datei
from ..aenderungsliste import baue_tabelle
from ..buecherlisten import (
    Buch,
    Buecherlisten,
    Vergleich,
    buchreihe_jahrgaenge,
    finde_gruppe,
    gruppen_nach_fach,
    gruppen_nach_fach_aus_datei,
    gruppen_nach_verlag,
    gruppen_nach_verlag_aus_datei,
    lade_buecherlisten,
    liste_aus_datei,
    listen_aus_datei,
    ohne_vergleich,
    vergleiche_mit_iserv,
)
from ..planungsansicht import leerer_kontext, planungskontext
from ..planungsdruck import Antragsdetails, fach_tabellen
from ..schuljahr import Auswahl, Schuljahr, kurzname
from ..sitzung import Abgelaufen, NichtAngemeldet
from .gemeinsam import aktuelle_einstellungen, vorlagen

router = APIRouter()

# Ansicht -> (Überschrift, Gruppierung aus IServ, Gruppierung aus der Datei).
# Jahrgang hat keine Gruppierung, weil seine Zeilen die IServ-Listen selbst sind.
_ANSICHTEN: dict[str, tuple[str, Callable[[Buecherlisten], Any] | None,
                            Callable[[Vergleich], Any] | None]] = {
    "fach": ("Fach", gruppen_nach_fach, gruppen_nach_fach_aus_datei),
    "verlag": ("Verlag", gruppen_nach_verlag, gruppen_nach_verlag_aus_datei),
    "jahrgang": ("Jahrgang", None, None),
}


def _seite(request: Request, vorlage: str, werte: dict, status: int = 200) -> Response:
    return vorlagen.TemplateResponse(
        request, vorlage, {"reiter": "buecherliste", **werte}, status_code=status,
    )


def _hinweis(request: Request, titel: str, meldung: str, status: int) -> Response:
    return _seite(request, "fehler.html",
                  {"titel": titel, "meldung": meldung, "ueberschrift": "Bücherliste"}, status)


def _korrekturen(request: Request) -> Callable[[str], Korrekturen | None]:
    """Die Angaben der Buchreihen, je Schuljahr aus der Buchplanung (dem Soll).

    Sie wirken auf jeder Bücherlisten-Seite und in jedem PDF. Fehlt die Datei
    oder ist sie unlesbar, gilt IServ unverändert - eine kaputte Datei darf
    die Bücherliste nicht abwürgen (wie in :func:`_planungskontext`).
    """
    def laden(schuljahr: str) -> Korrekturen | None:
        try:
            stand = planungsdomaene.lies(aktuelle_einstellungen(request), schuljahr)
        except Exception:  # noqa: BLE001
            return None
        return stand.planung.korrekturen_fuer_iserv() if stand else None
    return laden


def _auswahl(request: Request) -> Auswahl:
    auswahl: Auswahl = request.app.state.schuljahr
    return auswahl


def _schuljahr_id(request: Request, client: Any, schuljahr: Schuljahr) -> str | None:
    """Die Kennung für einen Abruf aus IServ - ``None`` für das laufende Schuljahr."""
    return None if schuljahr.kennung == _auswahl(request).laufendes(client) else schuljahr.kennung


def _laden(request: Request) -> Buecherlisten | Response:
    """Die Bücherlisten des ausgewählten Schuljahrs (Reiter „Schuljahr“).

    Hat IServ das Schuljahr noch nicht angelegt, kommen keine Listen, nur
    Name und Kennung: die Seiten zeigen dann die Planungsdatei allein.
    """
    try:
        client = request.app.state.anmeldung.client()
    except (NichtAngemeldet, Abgelaufen) as exc:
        return _hinweis(
            request, "Nicht angemeldet",
            f"{exc} Die Bücherlisten werden live aus IServ geladen; "
            "danach diese Seite neu laden.", 401,
        )
    try:
        schuljahr = _auswahl(request).ausgewaehltes(client)
        if not schuljahr.in_iserv:
            return Buecherlisten(schuljahr=schuljahr.name, listen=(),
                                 kennung=schuljahr.kennung, in_iserv=False)
        # Ohne Korrekturen: die Seiten zeigen die Datei, und IServ ist das,
        # womit sie verglichen wird.
        return lade_buecherlisten(client,
                                  schuljahr_id=_schuljahr_id(request, client, schuljahr))
    except Exception as exc:  # noqa: BLE001 - jeder Netz- oder API-Fehler wird zur Seite
        return _hinweis(
            request, "IServ nicht erreichbar",
            f"Die Bücherlisten konnten nicht geladen werden: {exc}", 502,
        )


def _vergleich(request: Request, daten: Buecherlisten, stand: Buchplanung | None,
               ansicht: str) -> Vergleich | None:
    """Die Datei mit IServ verglichen - ohne Vergleich, wo IServ das Schuljahr nicht kennt."""
    if stand is None:
        return None
    if not daten.in_iserv:
        return ohne_vergleich(stand, abgelehnte_gelten_nicht=ansicht == "fach")
    return vergleiche_mit_iserv(
        daten, stand, _buchreihen(request) if ansicht == "fach" else None,
        abgelehnte_gelten_nicht=ansicht == "fach")


def _listen(daten: Buecherlisten, stand: Buchplanung | None) -> tuple:
    """Die Jahrgangslisten der Seite: aus IServ, sonst je Jahrgang der Datei."""
    return daten.listen if daten.in_iserv else listen_aus_datei(stand)


def _abweichungen_zur_buchreihe(buch: Buch, serie: Any) -> tuple[tuple[str, Any], ...]:
    """Die Felder, in denen die Datei von der Buchreihe im Inventar abweicht.

    Wie beim Vergleich mit den Listen: Preise auf den Cent, Texte ohne
    Randleerzeichen. „Leihbar“ fehlt - in IServ gehört es zum Listeneintrag,
    nicht zur Buchreihe, und ein Buch ohne Liste hat keinen.
    """
    def gleich(eigen: Any, fremd: Any) -> bool:
        if isinstance(eigen, (int, float)) and isinstance(fremd, (int, float)):
            return round(float(eigen), 2) == round(float(fremd), 2)
        return str(eigen if eigen is not None else "").strip() \
            == str(fremd if fremd is not None else "").strip()

    felder = (("titel", buch.titel, serie.title), ("verlag", buch.verlag, serie.publisher),
              ("neupreis", buch.neupreis, serie.price),
              ("leihgebuehr", buch.leihgebuehr, serie.fee))
    return tuple((feld, fremd) for feld, eigen, fremd in felder if not gleich(eigen, fremd))


def _buchreihen(request: Request) -> Callable[[set[str]], dict[str, frozenset[int] | None] | None]:
    """Holt für die Fach-Ansicht die Buchreihen aus dem Inventar mit ihren
    Jahrgängen (``None``, wenn die Zuweisung nicht lesbar ist) - ein Abruf,
    nur wenn :func:`vergleiche_mit_iserv` ISBNs ohne bekannte Zuweisung hat.
    Eine angefragte ISBN ohne Eintrag hat im Inventar keine Buchreihe. Ist das
    Inventar nicht zu bekommen (``None``), wird die Buchreihe dieser Bücher
    nicht verglichen."""
    def holen(isbns: set[str]) -> dict[str, frozenset[int] | None] | None:
        try:
            client = request.app.state.anmeldung.client()
            serien = list(client.series.get_all())
        except Exception:  # noqa: BLE001 - ohne Inventar kein Buchreihen-Vergleich
            return None
        ergebnis: dict[str, frozenset[int] | None] = {}
        for serie in serien:
            if serie.isbn not in isbns:
                continue
            jahrgaenge = buchreihe_jahrgaenge(getattr(serie, "grades_flat", None) or None) \
                or buchreihe_jahrgaenge(getattr(serie, "grades", None))
            ergebnis[serie.isbn] = frozenset(jahrgaenge) if jahrgaenge is not None else None
        return ergebnis
    return holen


def _mit_inventar(request: Request, buecher: tuple[Buch, ...]) -> tuple[Buch, ...]:
    """Neue Reihen - in keiner IServ-Bücherliste (``reihe == "neu"``) - gegen das Inventar.

    * **Die Buchreihe gibt es im Inventar noch nicht:** sie muss in IServ erst
      angelegt werden; die ganze Zeile ist einheitlich kräftig blau
      (``reihe-unbekannt``).
    * **Es gibt sie schon**, nur in keiner Liste: die Zeile ist nicht
      hinterlegt. Fach und Jahrgang sind blau wie jede Einführung, und was die
      Datei bei Titel, Verlag und Preisen anders führt als die Buchreihe, ist
      gelb.

    Das Inventar wird nur geholt, wenn die Seite eine neue Reihe hat; ist es
    nicht zu bekommen, bleibt die Zeile, wie sie ist.
    """
    if not any(buch.reihe == "neu" for buch in buecher):
        return buecher
    try:
        client = request.app.state.anmeldung.client()
        inventar = {serie.isbn: serie for serie in client.series.get_all()}
    except Exception:  # noqa: BLE001 - ohne Inventar bleibt die Zeile, wie sie ist
        return buecher

    def mit(buch: Buch) -> Buch:
        if buch.reihe != "neu":
            return buch
        serie = inventar.get(buch.isbn)
        if serie is None:
            return replace(buch, reihe="unbekannt")
        return replace(buch, reihe="", iserv=_abweichungen_zur_buchreihe(buch, serie))

    return tuple(mit(buch) for buch in buecher)


def _planungskontext(request: Request, schuljahr: str) -> tuple[dict[str, Any], Buchplanung | None]:
    """Der gespeicherte Stand dieses Schuljahrs, fertig zum Anzeigen (``app/planungsansicht.py``).

    Ein Fehler an der Datei macht die Bücherliste nicht unbrauchbar: fehlt sie
    oder ist sie unlesbar, zeigt die Seite die Bücher aus IServ und einen
    Hinweis.

    Zurück kommt dazu der Stand selbst (oder ``None``): aus ihm bauen die
    Routen die Zeilen der Seite.
    """
    try:
        stand = planungsdomaene.lies(aktuelle_einstellungen(request), schuljahr)
    except Exception as exc:  # noqa: BLE001 - eine kaputte Datei darf die Seite nicht abwürgen
        return leerer_kontext(schuljahr, fehler=f"Der gespeicherte Stand ist nicht lesbar: {exc}"), None
    if stand is None:
        return leerer_kontext(schuljahr), None
    kontext = planungskontext(stand.planung, schuljahr=schuljahr, mtime=stand.zustand.mtime)
    return kontext, stand.planung


def _planung_zum_druck(request: Request, schuljahr: str) -> Buchplanung | str:
    """Der Stand der Planungsdatei für die Fach-PDF - oder warum es keinen gibt."""
    try:
        stand = planungsdomaene.lies(aktuelle_einstellungen(request), schuljahr)
    except Exception as exc:  # noqa: BLE001 - eine kaputte Datei wird zur Seite
        return f"Die Planungsdatei ist nicht lesbar: {exc}"
    if stand is None:
        return f"Für {schuljahr} gibt es keine Planungsdatei."
    return stand.planung


def _anlegen(request: Request, kennung: str, name: str, in_iserv: bool) -> dict[str, Any] | None:
    """Was das Menü „Planungsdatei anlegen“ braucht (``_buchplanung.html``, ``anlegemenue``).

    ``kopie``: gibt es die Datei des Vorjahrs? ``in_iserv``: gibt es das
    Schuljahr in IServ - sonst lässt es sich nicht aus seinen Listen anlegen.
    """
    try:
        vorjahr = vorjahr_kennung(kennung)
        datei = buchplanung_datei(aktuelle_einstellungen(request), vorjahr)
    except Exception:  # noqa: BLE001 - ohne lesbares Schuljahr oder Ordner kein Menü
        return None
    return {"schuljahr": kennung, "name": name, "vorjahr": vorjahr,
            "vorjahr_name": kurzname(vorjahr), "kopie": bool(datei and datei.gibt_es()),
            "in_iserv": in_iserv}


def _druck_sperre(ansicht: str, stand: Buchplanung | None, in_iserv: bool = True) -> str | None:
    """Warum sich das Druckmenü nicht öffnen lässt, sonst ``None``.

    Ohne „IServ-Stand benutzen“ druckt das Fach nur die Planungsdatei; ohne
    sie ist das Menü der Fächer gesperrt (Vorgabe vom 2026-11-10). Verlag und
    Jahrgang drucken IServ - für ein Schuljahr, das es dort noch nicht gibt,
    nicht.
    """
    if ansicht == "fach" and stand is None:
        return "Drucken braucht die Planungsdatei dieses Schuljahrs"
    if ansicht != "fach" and not in_iserv:
        return "Schuljahr noch nicht in IServ"
    return None


def _offene_antraege(stand: Buchplanung | None, faecher: Iterable[str]) -> dict[str, int]:
    """Fach -> Zahl der offenen Anträge, die die Liste dieses Schuljahrs ändern.

    Nur Fächer mit mindestens einem Antrag stehen darin. Solange einer offen
    ist, gibt es für das Fach keine Bestätigungsaufforderung - dieselbe Zahl
    nennt das Label „Antrag ausstehend“ (``blockierende_antraege``).
    """
    if stand is None:
        return {}
    return {fach: anzahl for fach in faecher
            if (anzahl := len(blockierende_antraege(stand, fach)))}


def _stand_offen(stand: Buchplanung | None) -> list[str]:
    """Die Fächer der Planungsdatei, die noch niemand bekommen hat (Vorgabe vom 2026-12-02).

    Nicht bestätigt, ohne offenen Antrag und nicht im Warten auf Rücklauf -
    also der Stand „offen“. Das Druckmenü hakt sie bei „offene“ an.
    """
    if stand is None:
        return []
    return sorted((fach for fach in stand.faecher
                   if fach_status(stand, fach).status == FACH_OFFEN), key=str.casefold)


def _mit_leeren_faechern(faecher: list[str], stand: Buchplanung | None) -> list[str]:
    """Die Fächer aus IServ und dazu die Fächer ohne Buchreihe der Datei."""
    bekannt = {fach.casefold() for fach in faecher}
    leer = [zeile.fach for zeile in (stand.leere_faecher if stand else ())
            if zeile.fach.casefold() not in bekannt]
    return sorted([*faecher, *leer], key=str.casefold)


def _iserv_sperre(daten: Buecherlisten) -> str | None:
    """Warum "IServ-Stand benutzen" im Druckmenü gesperrt ist, sonst ``None``.

    Gezählt werden die Listen mit Jahrgang - nur aus ihnen baut das PDF die
    Fächer (``buecherlisten.core.daten.hole_jahrgangslisten``).
    """
    if not daten.in_iserv:
        return "Schuljahr noch nicht angelegt"
    if not any(liste.jahrgang is not None for liste in daten.listen):
        return "Bücherlisten noch nicht angelegt"
    return None


def _unbekannte_ansicht(request: Request, ansicht: str) -> Response:
    return _hinweis(request, "Unbekannte Ansicht", f"Es gibt keine Ansicht „{ansicht}“.", 404)


@router.get("/buecherliste/aenderungen")
def aenderungen(request: Request, sortierung: str = "") -> Response:
    """Die Änderungsliste: jede Einführung und Ausmusterung dieses Schuljahrs, zum Entscheiden.

    Steht vor ``/buecherliste/{ansicht}``, sonst hielte die „aenderungen“ für
    eine Ansicht. Gelesen wird nur die Datei; IServ liefert allein, welches
    Schuljahr das laufende ist - eine Anfrage statt aller Bücherlisten.

    ``sortierung`` ist die Rangfolge aus Jahrgang und Wechseljahr
    (:func:`lies_rang`, z. B. ``wechsel-ab,jg``); die Köpfe der Tabelle
    verlinken auf die Rangfolge nach ihrem Klick (:func:`naechster_rang`).
    Das Raster baut :func:`app.aenderungsliste.baue_tabelle`.
    """
    rang = lies_rang(sortierung)
    try:
        client = request.app.state.anmeldung.client()
    except (NichtAngemeldet, Abgelaufen) as exc:
        return _hinweis(
            request, "Nicht angemeldet",
            f"{exc} Das laufende Schuljahr kommt aus IServ; danach diese Seite neu laden.",
            401,
        )
    try:
        schuljahr = _auswahl(request).ausgewaehltes(client)
    except Exception as exc:  # noqa: BLE001 - jeder Netz- oder API-Fehler wird zur Seite
        return _hinweis(request, "IServ nicht erreichbar",
                        f"Das Schuljahr konnte nicht geladen werden: {exc}", 502)
    kennung = schuljahr.kennung
    planung, stand = _planungskontext(request, kennung)
    abschnitte = aenderungsliste(stand, rang) if stand else ()
    # Kommt ein Buch ganz neu, geht es ganz weg? Die Kästen sind dann kräftiger.
    verbleib = verbleib_der_buecher(stand, [a for ab in abschnitte for a in ab.antraege]) \
        if stand else {}

    # Jeder Antrag bekommt eine Nummer: sie verbindet seine Jahrgangszeile mit
    # seinem Menü (<template id="antrag-N">) und das Menü mit denen seiner
    # Partner - der anderen Seite desselben Abschnitts.
    eintraege: list[dict[str, Any]] = []
    nummer: dict[int, dict[str, Any]] = {}

    def eintrag(a: Aenderung) -> dict[str, Any]:
        if id(a) not in nummer:
            nummer[id(a)] = {
                "nummer": len(eintraege),
                "isbn": a.isbn, "isbn_anzeige": format_isbn(a.isbn), "titel": a.titel,
                "verlag": "" if a.verlag == OHNE_VERLAG else a.verlag,
                "fach": a.fach, "jahrgang": a.jahrgang, "art": a.art,
                "einfuehrung": a.einfuehrung, "schuljahr": a.schuljahr, "status": a.status,
                "signatur": a.entscheidung.signatur, "datum": a.entscheidung.datum,
                "begruendung": a.begruendung, "leihbar": a.leihbar,
                "neupreis": fmt_price(a.neupreis) if a.neupreis is not None else "",
                "leihgebuehr": fmt_price(a.leihgebuehr) if a.leihgebuehr is not None else "",
                "eingefuehrt_ab": a.eingefuehrt_ab, "partner": [],
                "verbleib": verbleib.get((a.isbn, a.art)),
            }
            eintraege.append(nummer[id(a)])
        return nummer[id(a)]

    for abschnitt in abschnitte:
        for eigene, andere in ((abschnitt.ausmusterungen, abschnitt.einfuehrungen),
                               (abschnitt.einfuehrungen, abschnitt.ausmusterungen)):
            for a in eigene:
                eintrag(a)["partner"] = [eintrag(p) for p in andere]
    tabelle = baue_tabelle(abschnitte, rang, eintrag)

    # Die Köpfe „Jg.“ und „Jahr“: wohin ihr Klick führt, in welche Richtung
    # sie gerade sortieren und welcher vorn steht.
    koepfe = {
        kriterium: {
            "href": "?sortierung=" + rang_text(naechster_rang(rang, kriterium)),
            "absteigend": dict(rang)[kriterium], "vorn": rang[0][0] == kriterium,
        }
        for kriterium in (RANG_JAHRGANG, RANG_WECHSEL)
    }
    zaehler = {
        status: sum(1 for e in eintraege if e["status"] == status)
        for status in (ANTRAG_OFFEN, ANTRAG_GENEHMIGT, ANTRAG_ABGELEHNT)
    }
    zaehler.update({
        art: sum(1 for e in eintraege if e["art"] == art)
        for art in (ART_EINFUEHRUNG, ART_AUSMUSTERUNG)
    })
    zaehler["mit_partner"] = sum(1 for a in abschnitte if a.mit_partner)
    zaehler["ohne_partner"] = len(abschnitte) - zaehler["mit_partner"]
    zaehler.update({
        "ganz_" + art: sum(1 for (_, eigene), v in verbleib.items() if eigene == art and v.ganz)
        for art in (ART_EINFUEHRUNG, ART_AUSMUSTERUNG)
    })
    return _seite(request, "buecherliste_aenderungen.html", {
        "planung": planung, "schuljahr": schuljahr.name,
        "anlegen": None if stand else _anlegen(request, kennung, schuljahr.name,
                                               schuljahr.in_iserv),
        "eintraege": eintraege, "tabelle": tabelle, "koepfe": koepfe, "zaehler": zaehler,
    })


# Wie die Auswahl einer Ansicht im Druckmenü und damit in der PDF-URL heißt.
_AUSWAHLFELD = {"fach": "faecher", "verlag": "verlage", "jahrgang": "jahrgaenge"}


# Beide PDF-Routen stehen vor "/buecherliste/{ansicht}/{name:path}", sonst
# fängt diese "fach/pdf" und "fach/<Fach>/pdf" als Gruppennamen ab.
@router.get("/buecherliste/{ansicht}/pdf")
async def pdf_gruppen(request: Request, ansicht: str) -> Response:
    """PDF mehrerer Fächer, Verlage oder Jahrgänge; aus dem Druckmenü der Übersicht.

    GET statt POST, wie die PDF-Exporte von IServ (``loan-slips``,
    ``forms/export/form-students``): alle Angaben stehen in der URL, also lädt
    F5 im PDF-Tab ohne "Formular erneut senden" dasselbe PDF neu, und nach
    einer abgelaufenen Anmeldung genügt Neuladen.

    Die Gruppen kommen bei "Individuell" als fertige Liste. Das soll so
    bleiben: auch "offene" und "Alle" ohne die Fächer mit offenen Anträgen
    schickt das Menü als "individuell" mit den Namen (druckmenue.js), damit F5
    dieselben Fächer zeigt, auch wenn sich danach etwas geändert hat
    (docs/roadmap.md, Vorgabe vom 2026-12-05).
    """
    if ansicht not in _ANSICHTEN:
        return _unbekannte_ansicht(request, ansicht)
    abfrage = request.query_params
    feld = _AUSWAHLFELD[ansicht]

    def auswahl(alle: list[str]) -> tuple[list[str], str]:
        modus = abfrage.get("reihenfolge", "")
        if abfrage.get(f"{feld}_auswahl") == "individuell":
            return abfrage.getlist(feld), modus
        # "Alle" sowie alte Links mit "nicht_versendete" oder "offene".
        return alle, modus

    return await _pdf(request, cast(Ansicht, ansicht), auswahl)


@router.get("/buecherliste/{ansicht}/{name:path}/pdf")
async def pdf_gruppe(request: Request, ansicht: str, name: str) -> Response:
    """PDF eines Fachs, Verlags oder Jahrgangs, aus dem Druckmenü seiner Seite.

    Ohne "Doppelseitig": das gibt es nur beim Druck mehrerer Gruppen
    (Vorgabe vom 2026-11-11); alte Links mit ``doppelseitig`` wirken nicht.
    """
    if ansicht not in _ANSICHTEN:
        return _unbekannte_ansicht(request, ansicht)
    return await _pdf(request, cast(Ansicht, ansicht), lambda alle: ([name], "split"),
                      einzeln=True)


async def _pdf(request: Request, ansicht: Ansicht,
               auswahl: Callable[[list[str]], tuple[list[str], str]],
               *, einzeln: bool = False) -> Response:
    """Lädt die Daten, wählt die Gruppen und liefert das PDF zum Anzeigen.

    ``Content-Disposition: inline`` sorgt dafür, dass der Browser das PDF im
    neuen Tab anzeigt, statt es herunterzuladen. Gesperrte Felder schickt der
    Browser nicht - fehlt ``bestaetigung``, fehlen also auch die Rückgabe-Angaben.

    ``schuelerliste`` (nur Jahrgang) holt statt der eigenen Liste die
    Druckversion aus IServ - dieselbe PDF, die dort an den Bücherlisten hängt.

    ``iserv_stand`` (nur Fach) druckt IServ, wie es ist: ohne die Korrekturen
    der Buchplanung und ohne Bestätigung (Vorgabe vom 2026-11-10). Ohne druckt
    das Fach nur die Planungsdatei (``app/planungsdruck.py``), mit
    ``antragsinfo`` samt Jahreszahlen und Anträgen - und mit ``antrag_datum``,
    ``antrag_bearbeiter``, ``antrag_begruendung`` den Anmerkungen zu
    entschiedenen Anträgen (Vorgabe vom 2026-11-12); ohne Datei gibt es dann
    kein PDF. Ein ausgewähltes Fach, das die gedruckte Quelle nicht kennt,
    bekommt keine Liste.

    ``einzeln``: die Seite einer einzelnen Gruppe, nicht die Übersicht - dort
    gibt es kein "Doppelseitig".

    ``gesendet`` (nur Fach, ohne IServ-Stand; Vorgabe vom 2026-12-02) setzt die
    gedruckten Fächer danach auf „Warten auf Rücklauf“: mit dem Tag des
    Drucks und, mit ``bestaetigung``, dem Datum aus ``rueckgabe_bis`` (ein Datum
    ``yyyy-mm-dd`` wie aus dem Feld des Menüs). Geschrieben wird erst, wenn das
    PDF fertig ist, und nur auf eine Anfrage der Seite selbst
    (``Sec-Fetch-Site``): das ist ein GET mit Schreibwirkung. Bestätigte Fächer
    und Fächer mit offenen Anträgen bleiben unverändert
    (:func:`~buecherlisten.planung.sende_faecher`).

    Mit ``bestaetigung`` bekommt kein Fach mit offenen Anträgen eine Liste
    (``_offene_antraege``; Vorgabe vom 2026-12-02): bei "Alle" fallen diese
    Fächer weg, wählt jemand eines von ihnen, gibt es einen Hinweis statt des PDFs.
    """
    abfrage = request.query_params

    def eins(name: str) -> str:
        return (abfrage.get(name) or "").strip()

    iserv_stand = ansicht == "fach" and bool(eins("iserv_stand"))
    aus_planung = ansicht == "fach" and not iserv_stand
    antraege = aus_planung and bool(eins("antragsinfo"))
    # Das Abgabedatum kommt als yyyy-mm-dd aus dem Datumsfeld und steht im PDF
    # als dd.mm.yyyy; ein alter Link mit freiem Text bleibt, wie er ist.
    bis_text = eins("rueckgabe_bis")
    abgabe = lies_datum(bis_text) if bis_text else None
    rueckgabe_bis = abgabe.strftime("%d.%m.%Y") if abgabe else bis_text
    gesendet = aus_planung and bool(eins("gesendet"))
    if gesendet:
        herkunft = request.headers.get("sec-fetch-site", "same-origin")
        if herkunft not in {"same-origin", "none"}:
            return _hinweis(request, "Nicht gesendet",
                            "Der Stand „Warten auf Rücklauf“ lässt sich nur aus dem "
                            "Druckmenü dieser Seite setzen.", 403)
        if eins("bestaetigung") and bis_text and abgabe is None:
            return _hinweis(request, "Abgabedatum nicht lesbar",
                            f"„{bis_text}“ ist kein Datum. Bitte das Abgabedatum im "
                            "Druckmenü mit dem Datumsfeld wählen.", 400)
    try:
        client = request.app.state.anmeldung.client()
    except (NichtAngemeldet, Abgelaufen) as exc:
        return _hinweis(request, "Nicht angemeldet",
                        f"{exc} Danach diese Seite neu laden.", 401)
    try:
        schuljahr = await run_in_threadpool(lambda: _auswahl(request).ausgewaehltes(client))
        if not schuljahr.in_iserv and not aus_planung:
            # Das Menü sperrt das dann schon; das hier fängt alte Links ab.
            return _hinweis(request, "Schuljahr noch nicht in IServ",
                            f"Das {schuljahr.name} gibt es in IServ noch nicht; gedruckt "
                            "werden kann nur die Fachliste aus der Planungsdatei.", 409)
        korrekturen = None if ansicht == "fach" else _korrekturen(request)
        if schuljahr.in_iserv:
            # Das laufende Schuljahr ohne Kennung: so fragt der Kern IServ
            # nach dem laufenden statt nach einem bestimmten.
            kennung = _schuljahr_id(request, client, schuljahr)
            zusatz = {"schuljahr": kennung} if kennung else {}
            daten = await run_in_threadpool(
                lambda: lade_buecherdaten(client, korrekturen=korrekturen, **zusatz))
        else:
            schule_name, schule_ort = await run_in_threadpool(
                lambda: hole_schulanschrift(client))
            daten = Buecherdaten(schuljahr_id=schuljahr.kennung, schuljahr_name=schuljahr.name,
                                 je_fach={}, schule_name=schule_name, schule_ort=schule_ort)
    except Exception as exc:  # noqa: BLE001 - jeder Netz- oder API-Fehler wird zur Seite
        return _hinweis(request, "IServ nicht erreichbar",
                        f"Die Bücherlisten konnten nicht geladen werden: {exc}", 502)
    if iserv_stand and not daten.listen_ids:
        # Das Menü sperrt das Häkchen dann schon; das hier fängt alte Links ab.
        return _hinweis(request, "IServ-Stand nicht verfügbar",
                        f"Für das {daten.schuljahr_name} sind in IServ noch keine "
                        "Bücherlisten angelegt.", 409)
    angaben: tuple[str, ...] = ()
    gesperrt: dict[str, int] = {}
    if iserv_stand:
        # Ein Fach ohne Buchreihe („Fach hinzufügen“) kennt IServ nicht; es
        # bekommt den Satz, dass die IServ-Bücherlisten keine Buchreihen führen.
        datei = _planung_zum_druck(request, str(daten.schuljahr_id))
        if not isinstance(datei, str) and datei.leere_faecher:
            bekannt = {fach.casefold() for fach in daten.je_fach}
            daten = replace(daten, je_fach={**daten.je_fach, **{
                zeile.fach: {"leih": [], "kauf": []} for zeile in datei.leere_faecher
                if zeile.fach.casefold() not in bekannt}})
    if aus_planung:
        planung = _planung_zum_druck(request, str(daten.schuljahr_id))
        if isinstance(planung, str):
            # Das Menü lässt sich dann gar nicht öffnen; das fängt alte Links ab.
            return _hinweis(request, "Keine Planungsdatei", planung, 409)
        details = Antragsdetails(datum=bool(eins("antrag_datum")),
                                 bearbeiter=bool(eins("antrag_bearbeiter")),
                                 begruendung=bool(eins("antrag_begruendung")))
        angaben = details.angaben
        daten = replace(daten, je_fach=fach_tabellen(planung, antraege=antraege,
                                                     details=details))
        if eins("bestaetigung"):
            gesperrt = _offene_antraege(planung, daten.gruppen(ansicht))

    gewuenscht, modus = auswahl(list(daten.gruppen(ansicht)))
    if gesperrt:
        if not einzeln and abfrage.get(f"{_AUSWAHLFELD[ansicht]}_auswahl") != "individuell":
            gewuenscht = [fach for fach in gewuenscht if fach not in gesperrt]
            if not gewuenscht:
                return _hinweis(request, "Keine Bestätigungsaufforderung",
                                "Alle Fächer haben noch offene Anträge für dieses Schuljahr; "
                                "die Bestätigungsaufforderung gibt es erst, wenn sie entschieden sind.",
                                409)
        elif (blockiert := [fach for fach in gewuenscht if fach in gesperrt]):
            return _hinweis(request, "Keine Bestätigungsaufforderung",
                            "Für diese Fächer sind noch Anträge für dieses Schuljahr offen: "
                            + ", ".join(blockiert) + ". Die Bestätigungsaufforderung gibt es "
                            "erst, wenn sie entschieden sind.", 409)
    if ansicht == "fach":
        # Ein Fach nur in IServ (bzw. nur in der Datei) braucht keine Liste.
        vorhanden = {fach.casefold() for fach in daten.gruppen(ansicht)}
        ohne_liste = bool(gewuenscht)
        gewuenscht = [fach for fach in gewuenscht if fach.casefold() in vorhanden]
        if ohne_liste and not gewuenscht:
            return _hinweis(request, "Keine Bücherliste",
                            "Für die ausgewählten Fächer gibt es "
                            + ("in IServ" if iserv_stand else "in der Planungsdatei")
                            + " keine Bücherliste.", 400)
    if modus not in {"alphabet", "aufgabenfeld", "split"}:
        modus = "alphabet"
    if ansicht != "fach" and modus == "aufgabenfeld":
        modus = "alphabet"
    gruppen, unbekannt = waehle_gruppen(daten, ansicht, gewuenscht)
    if unbekannt or not gruppen:
        wort = _ANSICHTEN[ansicht][0]
        return _hinweis(request, "Keine gültige Auswahl",
                        f"Das kommt in keiner Bücherliste vor ({wort}): " + ", ".join(unbekannt)
                        if unbekannt else "Es ist nichts ausgewählt.", 400)

    schuelerliste = ansicht == "jahrgang" and bool(eins("schuelerliste"))
    doppelseitig = not einzeln and bool(eins("doppelseitig"))
    nur_falls_noetig = doppelseitig and bool(eins("falls_noetig"))
    try:
        if schuelerliste:
            (pdf, *_) = await run_in_threadpool(
                lambda: erzeuge_schuelerlisten_pdfs(
                    daten,
                    lambda listen_id: client.admin.get_booklist_pdf(daten.schuljahr_id, listen_id),
                    jahrgaenge=gruppen,
                    modus="split" if modus == "split" else "alphabet",
                    doppelseitig=doppelseitig,
                    nur_falls_noetig=nur_falls_noetig,
                )
            )
        else:
            (pdf, *_) = await run_in_threadpool(
                lambda: erzeuge_buecherlisten_pdfs(
                    daten,
                    ansicht=ansicht,
                    faecher=gruppen,
                    modus=modus,  # type: ignore[arg-type]
                    bestaetigung=(ansicht == "fach" and not iserv_stand
                                  and bool(eins("bestaetigung"))),
                    iserv_stand=iserv_stand,
                    antraege=antraege,
                    antrag_angaben=angaben,
                    rueckgabe_bis=rueckgabe_bis or None,
                    rueckgabe_an=eins("rueckgabe_an") or None,
                    doppelseitig=doppelseitig,
                    nur_falls_noetig=nur_falls_noetig,
                )
            )
    except Exception as exc:  # noqa: BLE001
        return _hinweis(request, "PDF nicht erzeugt",
                        f"Beim Erzeugen des PDFs ist ein Fehler aufgetreten: {exc}", 500)

    if gesendet:
        # Erst jetzt, wo das PDF steht: ein gescheiterter Druck setzt nichts.
        try:
            await run_in_threadpool(lambda: planungsdomaene.schreibe_gesendet(
                aktuelle_einstellungen(request), schuljahr=str(daten.schuljahr_id),
                faecher=gruppen, abgabe=abgabe if eins("bestaetigung") else None))
        except Exception as exc:  # noqa: BLE001 - jeder Fehler wird zur Seite
            return _hinweis(request, "Stand nicht gespeichert",
                            "Das PDF ist erzeugt, aber „Warten auf Rücklauf“ konnte nicht "
                            f"gespeichert werden: {exc} Bitte noch einmal drucken.", 500)

    return Response(
        pdf.inhalt,
        media_type="application/pdf",
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(pdf.dateiname)}"},
    )


@router.get("/buecherliste/{ansicht}")
def uebersicht(request: Request, ansicht: str) -> Response:
    if ansicht not in _ANSICHTEN:
        return _unbekannte_ansicht(request, ansicht)
    daten = _laden(request)
    if isinstance(daten, Response):
        return daten
    name, gruppierung, aus_datei = _ANSICHTEN[ansicht]
    iserv_gruppen = gruppierung(daten) if gruppierung else ()
    # Was im Druckmenü zur Auswahl steht: die Gruppennamen, bei Jahrgang die
    # Listen mit Jahrgang ("Jahrgang 5", wie buecherlisten.core sie nennt).
    # Aus IServ; beim Fach kommen unten die der Datei dazu.
    kontext, stand = _planungskontext(request, daten.kennung)
    listen = _listen(daten, stand)
    druck_gruppen = (
        [f"Jahrgang {liste.jahrgang}" for liste in listen if liste.jahrgang is not None]
        if ansicht == "jahrgang" else [g.name for g in iserv_gruppen]
    )
    druck_quellen = None
    druck_offen: dict[str, int] = {}
    druck_stand_offen: list[str] = []
    if ansicht == "fach":
        # Mit IServ-Stand stehen die Fächer aus IServ zur Wahl, ohne die der
        # Datei (druckmenue.js blendet je nach Häkchen um) - so viele, wie die
        # PDF dann Fächer hat (Vorgabe vom 2026-11-10).
        # Ein Fach ohne Buchreihe gibt es nur in der Datei; mit IServ-Stand
        # druckt es den Satz, dass IServ für es keine Buchreihen führt.
        druck_quellen = {"iserv": _mit_leeren_faechern(druck_gruppen, stand),
                         "planung": list(fach_tabellen(stand, antraege=True)) if stand else []}
        druck_gruppen = sorted(set(druck_quellen["iserv"]) | set(druck_quellen["planung"]),
                               key=str.casefold)
        druck_offen = _offene_antraege(stand, druck_quellen["planung"])
        druck_stand_offen = _stand_offen(stand)
    vergleich = _vergleich(request, daten, stand, ansicht)
    gruppen = aus_datei(vergleich) if vergleich and aus_datei else iserv_gruppen
    return _seite(request, "buecherliste_uebersicht.html", {
        "planung": kontext,
        "ansicht": ansicht,
        # Jede Ansicht hat ein Druckmenü; nur sein Inhalt unterscheidet sich.
        "druckbar": True,
        "druck_sperre": _druck_sperre(ansicht, stand, daten.in_iserv),
        "iserv_sperre": _iserv_sperre(daten),
        "ansicht_name": name,
        "schuljahr": daten.schuljahr,
        "in_iserv": daten.in_iserv,
        "anlegen": None if stand else _anlegen(request, daten.kennung, daten.schuljahr,
                                               daten.in_iserv),
        "listen": listen,
        "gruppen": gruppen,
        "druck_gruppen": druck_gruppen,
        "druck_quellen": druck_quellen,
        "druck_offen": druck_offen,
        "druck_stand_offen": druck_stand_offen,
        # Für „Fach hinzufügen“: die Fächer aus IServ gibt es schon.
        "iserv_faecher": [g.name for g in iserv_gruppen] if ansicht == "fach" else [],
    })


@router.get("/buecherliste/{ansicht}/{name:path}")
def gruppe(request: Request, ansicht: str, name: str) -> Response:
    if ansicht not in _ANSICHTEN:
        return _unbekannte_ansicht(request, ansicht)
    daten = _laden(request)
    if isinstance(daten, Response):
        return daten
    ansicht_name, gruppierung, aus_datei = _ANSICHTEN[ansicht]
    planung, stand = _planungskontext(request, daten.kennung)
    vergleich = _vergleich(request, daten, stand, ansicht)
    werte: dict[str, Any] = {
        "planung": planung,
        "ansicht": ansicht, "ansicht_name": ansicht_name, "schuljahr": daten.schuljahr,
        "in_iserv": daten.in_iserv,
        "anlegen": None if stand else _anlegen(request, daten.kennung, daten.schuljahr,
                                               daten.in_iserv),
        "druckbar": True,
        "druck_sperre": _druck_sperre(ansicht, stand, daten.in_iserv),
        "iserv_sperre": _iserv_sperre(daten),
        # Die Vorschläge für das Feld "Verlag" im Planungsmenü: die der
        # heutigen Listen und die der Datei (dort stehen auch die des Vorjahrs).
        "verlage": sorted(
            {g.name for g in gruppen_nach_verlag(daten) if g.name != OHNE_VERLAG}
            | set(planung["verlage"]),
            key=str.casefold,
        ) if ansicht == "fach" else [],
    }
    if gruppierung is None:
        liste = next((kandidat for kandidat in _listen(daten, stand) if name.isdigit()
                      and kandidat.jahrgang == int(name)), None)
        if liste is None:
            return _hinweis(request, "Nicht gefunden",
                            f"Für Jahrgang „{name}“ gibt es keine Bücherliste.", 404)
        fehlend: tuple = ()
        if vergleich is not None:
            liste, fehlend = liste_aus_datei(vergleich, liste)
            if daten.in_iserv:
                fehlend = _mit_inventar(request, fehlend)
        return _seite(request, "buecherliste_gruppe.html", {
            **werte, "titel": liste.titel, "liste": liste, "fehlend": fehlend,
        })
    gruppen = aus_datei(vergleich) if vergleich and aus_datei else gruppierung(daten)
    gefunden = finde_gruppe(gruppen, name)
    if gefunden is None:
        return _hinweis(request, "Nicht gefunden",
                        f"„{name}“ kommt in keiner Bücherliste vor.", 404)
    if daten.in_iserv:
        gefunden = replace(gefunden, buecher=_mit_inventar(request, gefunden.buecher))
    if ansicht == "fach":
        # Die Vorschläge des Hinzufügen-Menüs sind die Bücher, die es hier noch
        # nicht gibt - ein Buch, das schon dasteht, wird in seiner Zeile bearbeitet.
        # Eine Zeile „nur in IServ“ steht nicht in der Datei und zählt nicht.
        vorhanden = {buch.isbn for buch in gefunden.buecher if buch.herkunft != NUR_ISERV}
        werte["vorschlaege"] = [buch for buch in planung["buecher"]
                                if buch["isbn"] not in vorhanden and name not in buch["faecher"]]
        werte["druck_offen"] = _offene_antraege(stand, (gefunden.name,))
    return _seite(request, "buecherliste_gruppe.html",
                  {**werte, "titel": gefunden.name, "gruppe": gefunden})
