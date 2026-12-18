"""Die Bücherlisten nach Fach, Verlag und Jahrgang - Domäne und Seiten.

Der Fake-Client liefert Daten in der Form, die IServ am 2026-09-17 tatsächlich
geschickt hat (``GET /schoolyears/:id/booklists/`` und ``…/booklists/:id``),
auf das Nötigste gekürzt.
"""
from __future__ import annotations

import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.buecherlisten import (
    OHNE_FACH,
    buchreihe_jahrgaenge,
    finde_gruppe,
    gruppen_nach_fach,
    gruppen_nach_verlag,
    isbn_zahl,
    lade_buecherlisten,
)
from app.main import create_app
from buecherlisten.core.erzeugen import Zuordnungen
from conftest import TEST_BASIS_URL, OhneVerwalterrechte, nicht_gefunden


def _item(isbn: str, titel: str, faecher: list[str], verlag: str, leihbar: bool = True) -> dict:
    return {
        "series": isbn,
        "borrowable": leihbar,
        "series_data": {
            "isbn": isbn, "title": titel, "subjectsFlat": faecher, "publisher": verlag,
            "price": 26.95, "fee": 5.4,
        },
    }


_CHEMIE_5_6 = _item("9783127563313", "Elemente Chemie 5/6", ["Chemie"], "Klett")
_FORMELN = _item("9783661670003", "Formelsammlung", ["Mathematik", "Chemie"], "C. C. Buchner",
                 leihbar=False)

_DETAILS = {
    1295: {"sections": [
        {"title": "default", "position": 0, "options": [{"title": "default", "items": [
            _CHEMIE_5_6,
            _item("9783661310510", "Das waren Zeiten 1", ["Geschichte"], "Buchner"),
        ]}]},
        {"title": "Religion und W & N", "position": 1, "options": [
            {"title": "Religion", "items": [_item("9783120066088", "Moment mal! 1", ["Religion"], "Klett")]},
            {"title": "Werte & Normen", "items": [_item("9783661211015", "LebensWert 1", [], "")]},
        ]},
    ]},
    1296: {"sections": [
        {"title": "default", "position": 0, "options": [{"title": "default", "items": [
            _CHEMIE_5_6, _FORMELN,
        ]}]},
    ]},
}


def _kopf(listen_id: int, jahrgang: int, paket: bool = True) -> dict:
    return {
        "id": listen_id, "title": f"Jahrgang {jahrgang}", "grade": jahrgang, "package": paket,
        "package_fee": None, "e_begin": "2026-05-06T00:00:00.000Z",
        "e_end": "2026-06-07T00:00:00.000Z", "e_payment_deadline": "2026-06-10T00:00:00.000Z",
        "released": True, "Schoolyear": {"enrollment_enabled": True},
        "BankAccount": {"bank": "Sparkasse Osterode"},
    }


class _Schuljahre:
    def get_current(self) -> dict:
        return {"id": "2026/2027", "name": "Schuljahr 26/27"}

    def get_by_id(self, schoolyear_id: str) -> dict:
        # Nur das laufende: weiter zurück kennt dieser Fake keines.
        if schoolyear_id != "2026/2027":
            raise nicht_gefunden(schoolyear_id)
        return self.get_current()

    def get_booklists(self, schoolyear_id: str) -> list[dict]:
        # Absichtlich nicht nach Jahrgang sortiert.
        return [_kopf(1296, 6, paket=False), _kopf(1295, 5)]

    def get_booklist(self, schoolyear_id: str, booklist_id: int) -> dict:
        return _DETAILS[booklist_id]


class FakeBuecherlistenClient:
    schoolyears = _Schuljahre()
    admin = OhneVerwalterrechte()

    def __init__(self, *args, **kwargs) -> None:
        pass

    def login(self) -> bool:
        return True


@pytest.fixture()
def daten():
    return lade_buecherlisten(FakeBuecherlistenClient(), heute=date(2026, 9, 17))


# ── Domäne ───────────────────────────────────────────────────────────────────

def test_listen_sind_nach_jahrgang_sortiert_und_tragen_die_kopfdaten(daten):
    assert [liste.jahrgang for liste in daten.listen] == [5, 6]
    liste = daten.listen[0]
    assert liste.leihmodalitaet == "Paket"
    assert liste.beginn == date(2026, 5, 6)
    assert liste.zahlungsfrist == date(2026, 6, 10)
    assert liste.bank == "Sparkasse Osterode"
    assert daten.schuljahr == "Schuljahr 26/27"


def test_anmeldung_ist_nur_im_zeitraum_moeglich():
    im_zeitraum = lade_buecherlisten(FakeBuecherlistenClient(), heute=date(2026, 5, 20))
    danach = lade_buecherlisten(FakeBuecherlistenClient(), heute=date(2026, 9, 17))
    assert im_zeitraum.listen[0].anmeldung_moeglich is True
    assert danach.listen[0].anmeldung_moeglich is False


def test_grundpaket_und_wahlbereiche_werden_getrennt(daten):
    liste = daten.liste_fuer_jahrgang(5)
    assert liste.grundpaket.titel == "Grundpaket"
    assert [b.titel for b in liste.wahlbereiche] == ["Religion und W & N"]
    assert [o.titel for o in liste.wahlbereiche[0].optionen] == ["Religion", "Werte & Normen"]


def test_alle_buecher_sind_grundpaket_und_dann_die_wahlbereiche(daten):
    titel = [b.titel for b in daten.liste_fuer_jahrgang(5).alle_buecher]
    assert titel == ["Elemente Chemie 5/6", "Das waren Zeiten 1", "Moment mal! 1", "LebensWert 1"]


def test_mehrjahresband_wird_ein_eintrag_mit_beiden_jahrgaengen(daten):
    chemie = finde_gruppe(gruppen_nach_fach(daten), "Chemie")
    elemente = [b for b in chemie.buecher if b.isbn == "9783127563313"]
    assert len(elemente) == 1
    assert elemente[0].jahrgaenge == (5, 6)
    assert elemente[0].jahrgang_anzeige == "5, 6"


def test_buch_mit_zwei_faechern_steht_in_beiden(daten):
    gruppen = gruppen_nach_fach(daten)
    for fach in ("Mathematik", "Chemie"):
        assert "Formelsammlung" in [b.titel for b in finde_gruppe(gruppen, fach).buecher]


def test_faecher_sind_alphabetisch_und_buch_ohne_fach_hat_eine_gruppe(daten):
    namen = [g.name for g in gruppen_nach_fach(daten)]
    assert namen == sorted(namen, key=str.lower)
    assert OHNE_FACH in namen


def test_gruppen_nach_verlag(daten):
    gruppen = gruppen_nach_verlag(daten)
    klett = finde_gruppe(gruppen, "Klett")
    assert {b.titel for b in klett.buecher} == {"Elemente Chemie 5/6", "Moment mal! 1"}


def test_isbn_wird_mit_bindestrichen_angezeigt(daten):
    buch = finde_gruppe(gruppen_nach_fach(daten), "Geschichte").buecher[0]
    assert buch.isbn_anzeige == "978-3-661-31051-0"


# ── Seiten ───────────────────────────────────────────────────────────────────

@pytest.fixture()
def seiten(einstellungen) -> TestClient:
    application = create_app(einstellungen=einstellungen,
                             client_factory=FakeBuecherlistenClient)
    with TestClient(application, base_url=TEST_BASIS_URL) as testclient:
        yield testclient


def _anmelden(client: TestClient) -> None:
    antwort = client.post("/api/anmeldung", json={"benutzer": "b.lehrer", "passwort": "x"})
    assert antwort.status_code == 200, antwort.text


def test_ohne_anmeldung_erscheint_ein_hinweis_statt_json(seiten: TestClient):
    antwort = seiten.get("/buecherliste/fach")
    assert antwort.status_code == 401
    assert "text/html" in antwort.headers["content-type"]
    assert "Programmfenster" in antwort.text


@pytest.mark.parametrize("ansicht, erwartet", [
    ("fach", "/buecherliste/fach/Chemie"),
    ("verlag", "/buecherliste/verlag/Klett"),
    ("jahrgang", "/buecherliste/jahrgang/5"),
])
def test_uebersichten_verlinken_ihre_gruppen(seiten: TestClient, ansicht: str, erwartet: str):
    _anmelden(seiten)
    antwort = seiten.get(f"/buecherliste/{ansicht}")
    assert antwort.status_code == 200
    assert f'href="{erwartet}"' in antwort.text
    # Ein Status steht nur beim Fach: die Freigabe der Fachkonferenzleitung.
    # Ohne Planungsdatei kommt die Liste aus IServ, der Status sagt das.
    iserv = '<span class="label label-iserv"'
    assert (iserv in antwort.text) == (ansicht == "fach")
    assert "Liste hinzufügen" not in antwort.text


def test_fachliste_ohne_planungsdatei_traegt_im_kopf_iserv(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/fach/Chemie").text
    kopf = text.split("<h1>")[1].split("</h1>")[0]
    assert "label-iserv" in kopf
    assert ">IServ</span>" in kopf
    assert ">offen</span>" not in kopf


def test_jahrgangsuebersicht_hat_die_iserv_spalten(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/jahrgang").text
    for spalte in ("Leihmodalität", "Festpreis", "Anmeldung", "Beginn", "Ende",
                   "Zahlungsfrist", "Bankverbindung"):
        assert f">{spalte}</th>" in text
    assert ">Status</th>" not in text
    assert "Veröffentlicht" not in text


def test_gruppenseite_zeigt_die_buecher(seiten: TestClient):
    _anmelden(seiten)
    antwort = seiten.get("/buecherliste/verlag/C.%20C.%20Buchner")
    assert antwort.status_code == 200
    assert "Formelsammlung" in antwort.text
    assert "Zurück zur Übersicht" in antwort.text


def test_jahrgangsseite_zeigt_grundpaket_und_wahlbereiche(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/jahrgang/5").text
    assert "Grundpaket" in text and "Wahlbereiche" in text and "Moment mal! 1" in text


@pytest.mark.parametrize("pfad", [
    "/buecherliste/fach/Alchemie", "/buecherliste/jahrgang/42", "/buecherliste/farbe",
])
def test_unbekanntes_ergibt_404_seite(seiten: TestClient, pfad: str):
    _anmelden(seiten)
    assert seiten.get(pfad).status_code == 404


def test_reiter_buecherliste_ist_aktiv(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/fach").text
    assert 'class="dropdown aktiv" id="buecherliste"' in text


# ── Sortieren ────────────────────────────────────────────────────────────────

class _Tabellen(HTMLParser):
    """Sammelt je sortierbarer Tabelle die Überschriften und Zeilen."""

    def __init__(self) -> None:
        super().__init__()
        self.tabellen: list[dict] = []
        self._zeile: list[dict] | None = None

    def handle_starttag(self, tag, attrs):
        werte = dict(attrs)
        if tag == "table" and "sortierbar" in (werte.get("class") or ""):
            self.tabellen.append({"koepfe": [], "zeilen": [], "attrs": werte})
        elif not self.tabellen:
            return
        elif tag == "th":
            self.tabellen[-1]["koepfe"].append(werte)
        elif tag == "tr" and self.tabellen[-1]["koepfe"]:
            self._zeile = []
            self.tabellen[-1]["zeilen"].append(self._zeile)
        elif tag == "td" and self._zeile is not None:
            self._zeile.append(werte)


@pytest.mark.parametrize("pfad", [
    "/buecherliste/fach", "/buecherliste/verlag", "/buecherliste/jahrgang",
    "/buecherliste/fach/Chemie", "/buecherliste/jahrgang/5",
])
def test_jede_tabelle_ist_sortierbar_und_vollstaendig(seiten: TestClient, pfad: str):
    """Der Vertrag mit static/sortieren.js: es greift über den Spaltenindex."""
    _anmelden(seiten)
    text = seiten.get(pfad).text
    assert '<script src="/static/sortieren.js"></script>' in text
    sammler = _Tabellen()
    sammler.feed(text)
    assert sammler.tabellen
    for tabelle in sammler.tabellen:
        assert all(k.get("data-sort") in {"text", "zahl", "liste"} for k in tabelle["koepfe"])
        assert tabelle["zeilen"]
        for zeile in tabelle["zeilen"]:
            assert len(zeile) == len(tabelle["koepfe"])


def test_zahlenspalten_haben_zahlen_als_schluessel(seiten: TestClient):
    _anmelden(seiten)
    sammler = _Tabellen()
    sammler.feed(seiten.get("/buecherliste/fach/Chemie").text)
    tabelle = sammler.tabellen[0]
    zahlen = [i for i, k in enumerate(tabelle["koepfe"]) if k["data-sort"] == "zahl"]
    assert zahlen
    for zeile in tabelle["zeilen"]:
        for i in zahlen:
            wert = zeile[i].get("data-wert")
            assert wert is not None and (wert == "" or re.fullmatch(r"-?\d+(\.\d+)?", wert)), wert


# ── Paketansicht ─────────────────────────────────────────────────────────────

def test_paketliste_hat_den_umschalter_und_eine_versteckte_gesamttabelle(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/jahrgang/5").text
    assert '<input type="checkbox" id="paketansicht" checked>' in text
    assert '<div id="gesamtansicht" hidden>' in text
    assert '<script src="/static/paketansicht.js"></script>' in text
    sammler = _Tabellen()
    sammler.feed(text)
    gesamt = [t for t in sammler.tabellen if "data-gesamt" in t["attrs"]]
    assert len(gesamt) == 1
    assert len(gesamt[0]["zeilen"]) == 4


def test_individuelle_liste_hat_keinen_umschalter(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/jahrgang/6").text
    assert 'id="paketansicht"' not in text
    assert "gesamtansicht" not in text


def test_skripte_finden_ihre_ids_auf_der_paketseite(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/jahrgang/5").text
    statisch = Path(__file__).resolve().parent.parent / "app" / "static"
    js = (statisch / "paketansicht.js").read_text(encoding="utf-8")
    for kennung in re.findall(r'getElementById\("([^"]+)"\)', js):
        assert f'id="{kennung}"' in text, kennung


# ── Druckmenü ────────────────────────────────────────────────────────────────

def test_druckknopf_und_menue_auf_der_fachuebersicht(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/fach").text
    assert 'id="druck-oeffnen"' in text and 'id="druckmenue"' in text
    assert "Druck Bücherliste Fächer" in text
    assert 'name="faecher_auswahl"' in text and 'name="reihenfolge"' in text
    for fach in ("Chemie", "Geschichte", "Mathematik"):
        assert f'name="faecher" value="{fach}"' in text
    statisch = Path(__file__).resolve().parent.parent / "app" / "static"
    js = (statisch / "druckmenue.js").read_text(encoding="utf-8")
    for kennung in re.findall(r'getElementById\("([^"]+)"\)', js):
        assert f'id="{kennung}"' in text, kennung


def test_druckmenue_eines_fachs_ohne_faecherauswahl(seiten: TestClient):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/fach/Chemie").text
    assert "Druck Bücherliste Chemie" in text
    assert 'action="/buecherliste/fach/Chemie/pdf"' in text and 'method="get"' in text
    assert 'name="einzeln"' not in text
    assert 'name="faecher_auswahl"' not in text and 'name="reihenfolge"' not in text


@pytest.mark.parametrize("pfad", [
    "/buecherliste/fach", "/buecherliste/verlag", "/buecherliste/jahrgang",
    "/buecherliste/fach/Chemie", "/buecherliste/verlag/Klett", "/buecherliste/jahrgang/5",
])
def test_jede_seite_hat_das_druckmenue(seiten: TestClient, pfad: str):
    _anmelden(seiten)
    text = seiten.get(pfad).text
    assert 'id="druck-oeffnen"' in text and 'id="druckmenue"' in text
    assert '<script src="/static/druckmenue.js"></script>' in text


def test_druckmenue_der_verlage_und_jahrgaenge(seiten: TestClient):
    _anmelden(seiten)
    verlage = seiten.get("/buecherliste/verlag").text
    assert "Druck Bücherliste Verlage" in verlage
    assert 'name="verlage" value="Klett"' in verlage
    # Bestätigung und Reihenfolge sind an die Fachkonferenzen gebunden.
    assert 'name="bestaetigung"' not in verlage and 'name="reihenfolge"' not in verlage
    assert 'name="schuelerliste"' not in verlage

    jahrgaenge = seiten.get("/buecherliste/jahrgang").text
    assert "Druck Bücherliste Jahrgänge" in jahrgaenge
    assert 'name="jahrgaenge" value="Jahrgang 5"' in jahrgaenge
    assert 'name="schuelerliste"' in jahrgaenge

    einzeln = seiten.get("/buecherliste/jahrgang/5").text
    assert 'action="/buecherliste/jahrgang/Jahrgang%205/pdf"' in einzeln
    assert 'name="jahrgaenge_auswahl"' not in einzeln


@pytest.mark.parametrize("pfad, weg, bleibt", [
    ("/buecherliste/fach/Chemie", "Fach", "Verlag"),
    ("/buecherliste/verlag/Klett", "Verlag", "Fach"),
])
def test_die_spalte_der_ueberschrift_entfaellt(seiten: TestClient, pfad: str, weg: str, bleibt: str):
    """Auf einer Fach-Seite steht in jeder Zeile dasselbe Fach - das spart die Spalte."""
    _anmelden(seiten)
    sammler = _Tabellen()
    sammler.feed(seiten.get(pfad).text)
    koepfe = re.findall(r"<th[^>]*>([^<]+)</th>", seiten.get(pfad).text)
    assert weg not in koepfe and bleibt in koepfe


def _planung(*faecher: str):
    """Eine Planungsdatei mit je einem Buch für ``faecher`` (Jahrgang 5, leihbar).

    Jedes Fach steht mit Kürzel und Kürzel der Leitung auf ``Fächer`` - ohne
    beides wird es nicht gedruckt.
    """
    from buecherlisten.planung import Buch, Buchplanung, Fachangabe, Planungszeile
    buecher = tuple(Buch(isbn=f"97830600000{i:02d}", titel=f"{fach}buch", verlag="Klett",
                         kombinationen=((fach, 5),)) for i, fach in enumerate(faecher))
    return Buchplanung(schuljahr="2026/2027", buecher=buecher, planung=tuple(
        Planungszeile(isbn=buch.isbn, fach=fach, jahrgang=5, leihbar=True)
        for buch, fach in zip(buecher, faecher, strict=True)),
        fachangaben=tuple(Fachangabe(fach, kuerzel=fach[:2], fkl_kuerzel="Fkl")
                          for fach in faecher))


@pytest.fixture()
def planungsdatei(monkeypatch):
    """Ersetzt das Lesen der Planungsdatei; ``halter["planung"] = None`` heißt: keine Datei."""
    from types import SimpleNamespace

    from app import buchplanung as planungsdomaene
    halter = {"planung": _planung("Chemie", "Deutsch", "Mathematik")}

    def lies(einstellungen, schuljahr):
        planung = halter["planung"]
        return None if planung is None else SimpleNamespace(
            planung=planung, zustand=SimpleNamespace(mtime=1.0))

    monkeypatch.setattr(planungsdomaene, "lies", lies)
    return halter


class _Erzeuger:
    """Ersetzt Laden und Erzeugen; merkt sich, womit aufgerufen wurde."""

    def __init__(self) -> None:
        self.aufrufe: list[dict] = []
        self.daten: list = []
        # Was lade() als korrekturen bekam, je Aufruf.
        self.korrekturen: list = []
        self.listen_ids = {"Jahrgang 5": 1295, "Jahrgang 6": 1296}

    def lade(self, client, korrekturen=None):
        from buecherlisten.core.daten import Buecherdaten
        self.korrekturen.append(korrekturen)
        leer = {"leih": [], "kauf": []}
        return Buecherdaten(
            "2026/2027", "Schuljahr 26/27",
            {"Chemie": leer, "Deutsch": leer, "Mathematik": leer},
            je_verlag={"Klett": leer, "Westermann": leer},
            je_jahrgang={"Jahrgang 5": leer, "Jahrgang 6": leer},
            listen_ids=self.listen_ids,
        )

    def erzeuge(self, daten, **optionen):
        from buecherlisten.core.erzeugen import ErzeugtesPdf
        self.aufrufe.append(optionen)
        self.daten.append(daten)
        return [ErzeugtesPdf(b"%PDF-1.4 test", "Bücherliste Fächer 2026-2027.pdf", "t")]

    def erzeuge_schueler(self, daten, hole_pdf, **optionen):
        from buecherlisten.core.erzeugen import ErzeugtesPdf
        self.aufrufe.append({"schuelerliste": True, **optionen})
        return [ErzeugtesPdf(b"%PDF-1.4 iserv", "Bücherliste Jahrgänge 2026-2027 (Schülerliste).pdf", "t")]


@pytest.fixture()
def erzeuger(monkeypatch, planungsdatei) -> _Erzeuger:
    from app.api import buecherliste
    ersatz = _Erzeuger()
    monkeypatch.setattr(buecherliste, "lade_buecherdaten", ersatz.lade)
    monkeypatch.setattr(buecherliste, "erzeuge_buecherlisten_pdfs", ersatz.erzeuge)
    monkeypatch.setattr(buecherliste, "erzeuge_schuelerlisten_pdfs", ersatz.erzeuge_schueler)
    return ersatz


def _drucken(client: TestClient, felder: list[tuple[str, str]], pfad: str = "/buecherliste/fach/pdf"):
    from urllib.parse import urlencode
    return client.get(f"{pfad}?{urlencode(felder)}")


def test_drucken_ohne_anmeldung_zeigt_hinweis(seiten: TestClient, erzeuger: _Erzeuger):
    antwort = _drucken(seiten, [("faecher_auswahl", "alle")])
    assert antwort.status_code == 401
    assert erzeuger.aufrufe == []


def test_drucken_liefert_pdf_zum_anzeigen(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    antwort = _drucken(seiten, [("faecher_auswahl", "alle"), ("reihenfolge", "alphabet")])
    assert antwort.status_code == 200
    assert antwort.headers["content-type"] == "application/pdf"
    assert antwort.headers["content-disposition"].startswith("inline;")
    assert antwort.content.startswith(b"%PDF")
    (aufruf,) = erzeuger.aufrufe
    assert aufruf["faecher"] == ["Chemie", "Deutsch", "Mathematik"]
    assert aufruf["modus"] == "alphabet"
    assert aufruf["bestaetigung"] is False and aufruf["doppelseitig"] is False
    assert aufruf["ansicht"] == "fach"


@pytest.mark.parametrize("auswahl", ["veraenderte", "nicht_bestaetigte"])
def test_platzhalter_waehlen_alle_faecher(seiten: TestClient, erzeuger: _Erzeuger, auswahl: str):
    _anmelden(seiten)
    # Auch wenn noch Häkchen mitkämen: ohne "Individuell" zählen sie nicht.
    _drucken(seiten, [("faecher_auswahl", auswahl), ("faecher", "Chemie")])
    assert erzeuger.aufrufe[0]["faecher"] == ["Chemie", "Deutsch", "Mathematik"]


def test_individuell_mit_allen_optionen(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    antwort = _drucken(seiten, [
        ("bestaetigung", "1"), ("rueckgabe_bis", "08.10.2026"), ("rueckgabe_an", "Ml"),
        ("faecher_auswahl", "individuell"), ("faecher", "mathematik"), ("faecher", "Chemie"),
        ("reihenfolge", "aufgabenfeld"), ("doppelseitig", "1"),
    ])
    assert antwort.status_code == 200
    (aufruf,) = erzeuger.aufrufe
    assert aufruf == {
        "ansicht": "fach",
        "faecher": ["Chemie", "Mathematik"], "modus": "aufgabenfeld", "bestaetigung": True,
        "rueckgabe_bis": "08.10.2026", "rueckgabe_an": "Ml",
        "doppelseitig": True, "iserv_stand": False,
        "antraege": True, "antrag_angaben": (),
        # Das Blatt „Fächer“ ist leer: keine Leitung, kein Aufgabenfeld.
        "zuordnungen": Zuordnungen(fkl={"Chemie": "Fkl", "Deutsch": "Fkl", "Mathematik": "Fkl"},
                                   kollegium={"Fkl": "Fkl"}),
    }


def test_einzelnes_fach_wird_eigenes_pdf(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    _drucken(seiten, [], "/buecherliste/fach/Chemie/pdf")
    assert erzeuger.aufrufe[0]["faecher"] == ["Chemie"]
    assert erzeuger.aufrufe[0]["modus"] == "split"


@pytest.mark.parametrize("pfad", ["/buecherliste/fach/Chemie/pdf", "/buecherliste/jahrgang/Jahrgang 5/pdf"])
def test_einzelne_gruppe_druckt_nie_doppelseitig(seiten: TestClient, erzeuger: _Erzeuger, pfad: str):
    _anmelden(seiten)
    assert _drucken(seiten, [("doppelseitig", "1")], pfad).status_code == 200
    (aufruf,) = erzeuger.aufrufe
    assert aufruf["doppelseitig"] is False


@pytest.mark.parametrize("pfad, da", [
    ("/buecherliste/fach", True), ("/buecherliste/fach/Chemie", False),
    ("/buecherliste/jahrgang", True),
])
def test_doppelseitig_steht_nur_im_menue_der_uebersicht(seiten: TestClient, pfad: str, da: bool):
    _anmelden(seiten)
    menue = seiten.get(pfad).text.split('<dialog id="druckmenue"')[1].split("</dialog>")[0]
    assert ('id="druck-doppelseitig"' in menue) is da
    assert 'falls_noetig' not in menue


@pytest.mark.parametrize("felder, pfad", [
    ([("faecher_auswahl", "individuell")], "/buecherliste/fach/pdf"),
    ([("faecher_auswahl", "individuell"), ("faecher", "Alchemie")], "/buecherliste/fach/pdf"),
    ([], "/buecherliste/fach/Alchemie/pdf"),
])
def test_ungueltige_auswahl_ergibt_400(seiten: TestClient, erzeuger: _Erzeuger, felder, pfad):
    _anmelden(seiten)
    assert _drucken(seiten, felder, pfad).status_code == 400
    assert erzeuger.aufrufe == []


def test_fachnamen_stehen_fest_in_der_pdf_url(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    assert _drucken(seiten, [], "/buecherliste/fach/Deutsch/pdf").status_code == 200
    assert _drucken(seiten, [("faecher_auswahl", "individuell"), ("faecher", "Chemie"),
                             ("faecher", "Deutsch")]).status_code == 200
    assert [a["faecher"] for a in erzeuger.aufrufe] == [["Deutsch"], ["Chemie", "Deutsch"]]


def test_alte_post_route_gibt_es_nicht_mehr(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    assert seiten.post("/buecherliste/fach/druck").status_code in (404, 405)


def test_verlage_und_jahrgaenge_werden_gedruckt(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    assert _drucken(seiten, [("verlage_auswahl", "individuell"), ("verlage", "klett")],
                    "/buecherliste/verlag/pdf").status_code == 200
    assert _drucken(seiten, [], "/buecherliste/jahrgang/Jahrgang 5/pdf").status_code == 200
    assert [(a["ansicht"], a["faecher"], a["modus"]) for a in erzeuger.aufrufe] == [
        ("verlag", ["Klett"], "alphabet"),
        ("jahrgang", ["Jahrgang 5"], "split"),
    ]


def test_schuelerliste_nimmt_die_iserv_druckversion(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    antwort = _drucken(seiten, [("schuelerliste", "1"), ("doppelseitig", "1")],
                       "/buecherliste/jahrgang/pdf")
    assert antwort.status_code == 200
    assert antwort.content == b"%PDF-1.4 iserv"
    (aufruf,) = erzeuger.aufrufe
    assert aufruf == {"schuelerliste": True, "jahrgaenge": ["Jahrgang 5", "Jahrgang 6"],
                      "modus": "alphabet", "doppelseitig": True}


def test_schuelerliste_gibt_es_nur_beim_jahrgang(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    assert _drucken(seiten, [("schuelerliste", "1")], "/buecherliste/verlag/pdf").status_code == 200
    assert "schuelerliste" not in erzeuger.aufrufe[0]


def test_aufgabenfeld_und_bestaetigung_bleiben_beim_fach(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    _drucken(seiten, [("reihenfolge", "aufgabenfeld"), ("bestaetigung", "1")],
             "/buecherliste/verlag/pdf")
    (aufruf,) = erzeuger.aufrufe
    assert aufruf["modus"] == "alphabet" and aufruf["bestaetigung"] is False


# ── IServ-Stand (Vorgabe vom 2026-11-10) ─────────────────────────────────────

@pytest.mark.parametrize("pfad", ["/buecherliste/fach/pdf", "/buecherliste/fach/Chemie/pdf"])
def test_iserv_stand_druckt_ohne_korrekturen_und_ohne_bestaetigung(
    seiten: TestClient, erzeuger: _Erzeuger, pfad: str,
):
    _anmelden(seiten)
    antwort = _drucken(seiten, [("iserv_stand", "1"), ("bestaetigung", "1"),
                                ("faecher_auswahl", "alle")], pfad)
    assert antwort.status_code == 200
    (aufruf,) = erzeuger.aufrufe
    assert aufruf["iserv_stand"] is True and aufruf["bestaetigung"] is False
    assert erzeuger.korrekturen == [None]


def test_ohne_iserv_stand_druckt_das_fach_die_planungsdatei(
    seiten: TestClient, erzeuger: _Erzeuger, planungsdatei,
):
    """Vorgabe vom 2026-11-10: ohne IServ-Stand zählt nur die Datei."""
    _anmelden(seiten)
    planungsdatei["planung"] = _planung("Chemie", "Physik")
    assert _drucken(seiten, [("faecher_auswahl", "alle")]).status_code == 200
    (aufruf,) = erzeuger.aufrufe
    assert aufruf["iserv_stand"] is False and aufruf["antraege"] is True
    assert aufruf["faecher"] == ["Chemie", "Physik"]
    assert erzeuger.korrekturen == [None]
    (daten,) = erzeuger.daten
    assert daten.je_fach["Physik"]["leih"][0]["titel"] == "Physikbuch"


def test_ohne_iserv_stand_stehen_die_jahreszahlen_immer_im_pdf(
    seiten: TestClient, erzeuger: _Erzeuger,
):
    """Vorgabe vom 2026-12-11: kein Häkchen „Jahreszahlen“ mehr; ein alter
    Link mit ``antragsinfo`` ändert nichts."""
    _anmelden(seiten)
    _drucken(seiten, [("faecher_auswahl", "alle")])
    _drucken(seiten, [("faecher_auswahl", "alle"), ("antragsinfo", "1")])
    _drucken(seiten, [("faecher_auswahl", "alle"), ("iserv_stand", "1")])
    assert [a["antraege"] for a in erzeuger.aufrufe] == [True, True, False]
    assert "klasse_teile" in erzeuger.daten[0].je_fach["Chemie"]["leih"][0]


def test_haekchen_der_antragsinformationen_gehen_an_die_tabellen(
    seiten: TestClient, erzeuger: _Erzeuger, monkeypatch,
):
    """Vorgabe vom 2026-11-12: Bearbeitungsdatum, Bearbeitender, Begründung."""
    from app.api import buecherliste as modul
    from app.planungsdruck import KEINE_DETAILS, Antragsdetails

    gesehen: list[Antragsdetails] = []
    echt = modul.fach_tabellen

    def fach_tabellen(planung, *, details=KEINE_DETAILS):
        gesehen.append(details)
        return echt(planung, details=details)

    monkeypatch.setattr(modul, "fach_tabellen", fach_tabellen)
    _anmelden(seiten)
    _drucken(seiten, [("faecher_auswahl", "alle"),
                      ("antrag_datum", "1"), ("antrag_begruendung", "1")])
    _drucken(seiten, [("faecher_auswahl", "alle"), ("antrag_bearbeiter", "1")])
    assert gesehen == [Antragsdetails(datum=True, begruendung=True),
                       Antragsdetails(bearbeiter=True)]
    # Der Absatz zu den Anmerkungen nennt nur, was angehakt ist, in dieser Reihenfolge.
    assert [a["antrag_angaben"] for a in erzeuger.aufrufe] == [
        ("Bearbeitungsdatum", "Begründung"), ("Bearbeitender",)]


def test_ohne_planungsdatei_druckt_das_fach_nicht(
    seiten: TestClient, erzeuger: _Erzeuger, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = None
    antwort = _drucken(seiten, [("faecher_auswahl", "alle")])
    assert antwort.status_code == 409 and "keine Planungsdatei" in antwort.text
    # Mit IServ-Stand braucht es die Datei nicht.
    assert _drucken(seiten, [("faecher_auswahl", "alle"),
                             ("iserv_stand", "1")]).status_code == 200
    assert len(erzeuger.aufrufe) == 1


def test_ein_fach_nur_in_iserv_bekommt_keine_liste(
    seiten: TestClient, erzeuger: _Erzeuger, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = _planung("Chemie", "Physik")
    auswahl = [("faecher_auswahl", "individuell"), ("faecher", "Chemie"), ("faecher", "Deutsch")]
    assert _drucken(seiten, auswahl).status_code == 200
    assert erzeuger.aufrufe[0]["faecher"] == ["Chemie"]
    antwort = _drucken(seiten, [("faecher_auswahl", "individuell"), ("faecher", "Deutsch")])
    assert antwort.status_code == 400 and "in der Planungsdatei keine Bücherliste" in antwort.text
    # Mit IServ-Stand umgekehrt: Physik steht nur in der Datei. Mathematik
    # kennt nur IServ - gedruckt wird es erst mit Kürzel und Leitung.
    mit_iserv = [("iserv_stand", "1"), ("faecher_auswahl", "individuell"),
                 ("faecher", "Physik"), ("faecher", "Mathematik")]
    ohne_angaben = _drucken(seiten, mit_iserv)
    assert ohne_angaben.status_code == 409 and "Für Mathematik fehlen" in ohne_angaben.text
    from dataclasses import replace

    from buecherlisten.planung import Fachangabe
    stand = planungsdatei["planung"]
    planungsdatei["planung"] = replace(stand, fachangaben=(
        *stand.fachangaben, Fachangabe("Mathematik", kuerzel="Ma", fkl_kuerzel="Fkl")))
    assert _drucken(seiten, mit_iserv).status_code == 200
    assert erzeuger.aufrufe[-1]["faecher"] == ["Mathematik"]


# ── Bestätigung und offene Anträge (Vorgabe vom 2026-12-02) ─────────────────

def _mit_offenem_antrag(*faecher: str):
    """Die Planungsdatei der Tests, in der jedes der ``faecher`` eine zum laufenden
    Schuljahr beantragte, noch nicht entschiedene Einführung hat."""
    from dataclasses import replace
    stand = _planung("Chemie", "Deutsch", "Mathematik")
    return replace(stand, planung=tuple(
        replace(z, eingefuehrt_ab="2026/2027") if z.fach in faecher else z for z in stand.planung))


def _menue(text: str) -> str:
    return text.split('<dialog id="druckmenue"')[1].split("</dialog>")[0]


def test_bestaetigung_eines_fachs_mit_offenem_antrag_ist_gesperrt(
    seiten: TestClient, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = _mit_offenem_antrag("Chemie")
    chemie = _menue(seiten.get("/buecherliste/fach/Chemie").text)
    assert "data-gesperrt" in chemie and "1 Antrag ausstehend" in chemie
    assert "data-gesperrt" not in _menue(seiten.get("/buecherliste/fach/Deutsch").text)


def test_fachuebersicht_nennt_die_faecher_mit_offenen_antraegen(
    seiten: TestClient, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = _mit_offenem_antrag("Chemie")
    text = seiten.get("/buecherliste/fach").text
    assert re.findall(r'<li data-offen="(\d+)" data-quellen="[^"]*"><label><input type="checkbox" '
                      r'name="faecher" value="([^"]+)"', text) == [("1", "Chemie")]
    assert 'id="druck-alle-hinweis"' in text and 'id="druck-bestaetigung-hinweis"' in text
    assert "data-gesperrt" not in _menue(text)
    assert "alle Fächer haben offene Anträge" in text


def test_alle_ohne_faecher_mit_offenen_antraegen_bei_bestaetigung(
    seiten: TestClient, erzeuger: _Erzeuger, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = _mit_offenem_antrag("Chemie")
    assert _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1")]).status_code == 200
    assert erzeuger.aufrufe[-1]["faecher"] == ["Deutsch", "Mathematik"]
    assert erzeuger.aufrufe[-1]["bestaetigung"] is True
    # Ohne Bestätigung gehören sie dazu.
    _drucken(seiten, [("faecher_auswahl", "alle")])
    assert erzeuger.aufrufe[-1]["faecher"] == ["Chemie", "Deutsch", "Mathematik"]
    # Mit IServ-Stand gibt es keine Bestätigung, also auch keine Sperre.
    _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1"), ("iserv_stand", "1")])
    assert "Chemie" in erzeuger.aufrufe[-1]["faecher"]


def test_bestaetigung_fuer_ein_gesperrtes_fach_gibt_einen_hinweis(
    seiten: TestClient, erzeuger: _Erzeuger, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = _mit_offenem_antrag("Chemie")
    for antwort in (
        _drucken(seiten, [("bestaetigung", "1")], "/buecherliste/fach/Chemie/pdf"),
        _drucken(seiten, [("faecher_auswahl", "individuell"), ("faecher", "Chemie"),
                          ("faecher", "Deutsch"), ("bestaetigung", "1")]),
    ):
        assert antwort.status_code == 409 and "Chemie" in antwort.text
    assert erzeuger.aufrufe == []
    # Ohne Bestätigung druckt das Fach, und ein Fach ohne offenen Antrag auch mit.
    assert _drucken(seiten, [], "/buecherliste/fach/Chemie/pdf").status_code == 200
    assert _drucken(seiten, [("bestaetigung", "1")], "/buecherliste/fach/Deutsch/pdf").status_code == 200


def test_bestaetigung_wenn_alle_faecher_offene_antraege_haben(
    seiten: TestClient, erzeuger: _Erzeuger, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = _mit_offenem_antrag("Chemie", "Deutsch", "Mathematik")
    antwort = _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1")])
    assert antwort.status_code == 409 and "Alle Fächer" in antwort.text
    assert erzeuger.aufrufe == []


def _druckknopf(text: str) -> str:
    return text.split('id="druck-oeffnen"')[1].split(">")[0]


@pytest.mark.parametrize("pfad", ["/buecherliste/fach", "/buecherliste/fach/Chemie"])
def test_druckmenue_der_faecher_braucht_die_planungsdatei(
    seiten: TestClient, planungsdatei, pfad: str,
):
    _anmelden(seiten)
    planungsdatei["planung"] = None
    assert "disabled" in _druckknopf(seiten.get(pfad).text)
    # Verlag und Jahrgang drucken weiter aus IServ.
    assert "disabled" not in _druckknopf(seiten.get("/buecherliste/verlag").text)
    planungsdatei["planung"] = _planung("Chemie", "Physik")
    assert "disabled" not in _druckknopf(seiten.get(pfad).text)


def test_druckmenue_nennt_je_fach_seine_quellen(seiten: TestClient, planungsdatei):
    """Mit IServ-Stand stehen die Fächer aus IServ zur Wahl, ohne die der Datei
    (druckmenue.js blendet nach data-quellen um; Vorgabe vom 2026-11-10)."""
    _anmelden(seiten)
    planungsdatei["planung"] = _planung("Chemie", "Physik")
    text = seiten.get("/buecherliste/fach").text
    quellen = {fach: quelle for quelle, fach in re.findall(
        r'<li data-quellen="([^"]*)"><label><input type="checkbox" name="faecher" '
        r'value="([^"]+)"', text)}
    assert {fach: quellen[fach] for fach in ("Chemie", "Geschichte", "Physik")} == {
        "Chemie": "iserv planung", "Geschichte": "iserv", "Physik": "planung"}
    assert [fach for fach, quelle in quellen.items() if "planung" in quelle] == [
        "Chemie", "Physik"]
    # Jahrgänge haben nur eine Quelle.
    assert "data-quellen" not in seiten.get("/buecherliste/jahrgang").text


def test_der_verlag_druckt_ohne_iserv_stand_die_planungsdatei(
    seiten: TestClient, erzeuger: _Erzeuger,
):
    """Vorgabe vom 2026-12-12: wie das Fach - die Tabellen der Datei
    (``verlag_tabellen``), mit Jahreszahlen und den gewählten Antragsangaben."""
    _anmelden(seiten)
    antwort = _drucken(seiten, [("verlage_auswahl", "alle"), ("antrag_datum", "1")],
                       "/buecherliste/verlag/pdf")
    assert antwort.status_code == 200, antwort.text
    (aufruf,) = erzeuger.aufrufe
    assert aufruf["iserv_stand"] is False and aufruf["antraege"] is True
    assert aufruf["antrag_angaben"] == ("Bearbeitungsdatum",)
    assert aufruf["bestaetigung"] is False
    # Die Verlage der Datei, nicht die aus IServ (dort auch Westermann).
    assert aufruf["faecher"] == ["Klett"]
    (daten,) = erzeuger.daten
    assert list(daten.je_verlag) == ["Klett"]
    assert [z["titel"] for z in daten.je_verlag["Klett"]["leih"]] == [
        "Chemiebuch", "Deutschbuch", "Mathematikbuch"]
    assert erzeuger.korrekturen == [None]


def test_ohne_planungsdatei_druckt_der_verlag_nur_iserv(
    seiten: TestClient, erzeuger: _Erzeuger, planungsdatei,
):
    _anmelden(seiten)
    planungsdatei["planung"] = None
    text = seiten.get("/buecherliste/verlag").text
    assert "disabled" not in _druckknopf(text)
    haekchen = re.search(r'<input type="checkbox" name="iserv_stand"[^>]*>', text)
    assert haekchen is not None
    assert " checked" in haekchen.group(0) and " disabled" in haekchen.group(0)
    # Gesperrt schickt der Browser es nicht mit: ein verstecktes Feld tut es.
    assert '<input type="hidden" name="iserv_stand" value="1">' in text
    assert "(keine Planungsdatei)" in text
    # Eine alte URL ohne IServ-Stand findet keine Datei.
    antwort = _drucken(seiten, [("verlage_auswahl", "alle")], "/buecherliste/verlag/pdf")
    assert antwort.status_code == 409


def test_das_druckmenue_des_verlags_hat_stand_und_antragsinformationen(
    seiten: TestClient, planungsdatei,
):
    _anmelden(seiten)
    text = seiten.get("/buecherliste/verlag").text
    assert 'id="druck-iserv-stand"' in text and 'id="druck-antraege"' in text
    assert "Genehmigungsaufforderung" not in text and 'id="druck-rueckgabe"' not in text
    haekchen = re.search(r'<input type="checkbox" name="iserv_stand"[^>]*>', text)
    assert haekchen is not None and " checked" not in haekchen.group(0)
    quellen = dict((verlag, quelle) for quelle, verlag in re.findall(
        r'<li data-quellen="([^"]*)"><label><input type="checkbox" name="verlage" '
        r'value="([^"]+)"', text))
    assert quellen["Klett"] == "iserv planung"
    assert all(quelle == "iserv" for verlag, quelle in quellen.items() if verlag != "Klett")


def test_iserv_stand_gibt_es_bei_fach_und_verlag(seiten: TestClient, erzeuger: _Erzeuger):
    """Beim Verlag seit 2026-12-12: mit Häkchen IServ, wie es ist - ohne die
    Korrekturen der Datei. Der Jahrgang druckt IServ mit ihnen."""
    _anmelden(seiten)
    assert _drucken(seiten, [("iserv_stand", "1")], "/buecherliste/verlag/pdf").status_code == 200
    assert erzeuger.aufrufe[0]["iserv_stand"] is True
    assert erzeuger.korrekturen[0] is None
    assert _drucken(seiten, [("iserv_stand", "1")],
                    "/buecherliste/jahrgang/pdf").status_code == 200
    assert erzeuger.aufrufe[1]["iserv_stand"] is False
    assert callable(erzeuger.korrekturen[1])


def test_iserv_stand_ohne_buecherlisten_druckt_nicht(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    erzeuger.listen_ids = {}
    antwort = _drucken(seiten, [("iserv_stand", "1"), ("faecher_auswahl", "alle")])
    assert antwort.status_code == 409
    assert "noch keine Bücherlisten angelegt" in antwort.text
    assert erzeuger.aufrufe == []


def _iserv_haekchen(text: str) -> str:
    menue = text.split('<dialog id="druckmenue"')[1].split("</dialog>")[0]
    return menue.split('id="druck-iserv-stand"')[1].split("</label>")[0]


@pytest.mark.parametrize("pfad", ["/buecherliste/fach", "/buecherliste/fach/Chemie"])
def test_iserv_stand_ist_mit_buecherlisten_waehlbar(seiten: TestClient, pfad: str):
    _anmelden(seiten)
    haekchen = _iserv_haekchen(seiten.get(pfad).text)
    assert "disabled" not in haekchen and "noch nicht angelegt" not in haekchen


def test_iserv_stand_ist_ohne_buecherlisten_gesperrt(seiten: TestClient, monkeypatch):
    monkeypatch.setattr(_Schuljahre, "get_booklists", lambda self, schoolyear_id: [])
    _anmelden(seiten)
    haekchen = _iserv_haekchen(seiten.get("/buecherliste/fach").text)
    assert haekchen.split(">")[0].rstrip().endswith("disabled")
    assert "IServ-Stand benutzen (Bücherlisten noch nicht angelegt)" in haekchen


def test_unbekannte_ansicht_druckt_nicht(seiten: TestClient, erzeuger: _Erzeuger):
    _anmelden(seiten)
    assert _drucken(seiten, [], "/buecherliste/schrank/pdf").status_code == 404
    assert erzeuger.aufrufe == []


@pytest.mark.parametrize("roh, erwartet", [
    ([6, 5, "7"], (5, 6, 7)),                  # gradesFlat
    ([{"grade": 8}, {"grade": 5}], (5, 8)),    # grades aus dem Inventar
    ([], ()),                                  # keinem Jahrgang zugewiesen
    (None, None),                              # nicht mitgeschickt
    (["?", {"x": 1}], None),                   # nichts Lesbares
])
def test_buchreihe_jahrgaenge(roh, erwartet):
    assert buchreihe_jahrgaenge(roh) == erwartet


@pytest.mark.parametrize(("isbn", "erwartet"), [
    ("9783060000005", 9783060000005),
    ("312345678X", 3123456790),               # „X“ am Ende zählt als 10
    ("3-12-345678-9", 3123456789),
    ("OHNE-ISBN-1", None),                     # Platzhalter: ans Ende
])
def test_isbn_zahl(isbn, erwartet):
    """Wie ``sortierIsbn`` in static/sortieren.js (Entscheidung 2026-11-04)."""
    assert isbn_zahl(isbn) == erwartet


# ── Status: Warten auf Rücklauf (Vorgabe vom 2026-12-02) ─────────────────

@pytest.fixture()
def gesendet(monkeypatch):
    """Ersetzt das Schreiben; merkt sich, was gesetzt werden sollte."""
    from app import buchplanung as planungsdomaene
    aufrufe: list[dict] = []

    def schreibe(einstellungen, **angaben):
        aufrufe.append(angaben)
        return None, list(angaben["faecher"]), {}

    monkeypatch.setattr(planungsdomaene, "schreibe_gesendet", schreibe)
    return aufrufe


def test_gesendet_setzt_die_gedruckten_faecher_mit_dem_abgabedatum(
    seiten: TestClient, erzeuger: _Erzeuger, gesendet,
):
    from datetime import date
    _anmelden(seiten)
    antwort = _drucken(seiten, [
        ("faecher_auswahl", "individuell"), ("faecher", "Mathematik"), ("faecher", "Chemie"),
        ("bestaetigung", "1"), ("rueckgabe_bis", "2026-12-15"), ("gesendet", "1")])
    assert antwort.status_code == 200
    # Das PDF nennt das Datum deutsch, die Datei bekommt ein Datum.
    assert erzeuger.aufrufe[-1]["rueckgabe_bis"] == "15.12.2026"
    (aufruf,) = gesendet
    assert aufruf["faecher"] == ["Chemie", "Mathematik"]
    assert aufruf["abgabe"] == date(2026, 12, 15) and aufruf["schuljahr"] == "2026/2027"


def test_gesendet_ohne_abgabedatum_wartet_ohne_datum(
    seiten: TestClient, erzeuger: _Erzeuger, gesendet,
):
    _anmelden(seiten)
    _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1"), ("gesendet", "1")])
    assert gesendet[0]["abgabe"] is None


def test_gesendet_gibt_es_nur_mit_genehmigungsaufforderung(
    seiten: TestClient, erzeuger: _Erzeuger, gesendet,
):
    """Ohne Genehmigungsaufforderung ist „Status“ im Menü gesperrt; eine URL
    mit ``gesendet`` allein druckt nur."""
    _anmelden(seiten)
    antwort = _drucken(seiten, [("faecher_auswahl", "alle"), ("rueckgabe_bis", "2026-12-15"),
                                ("gesendet", "1")])
    assert antwort.status_code == 200 and erzeuger.aufrufe
    assert gesendet == []


def test_ohne_gesendet_wird_nichts_geschrieben(seiten: TestClient, erzeuger: _Erzeuger, gesendet):
    _anmelden(seiten)
    _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1"),
                      ("rueckgabe_bis", "2026-12-15")])
    # Mit IServ-Stand gibt es das Warten nicht.
    _drucken(seiten, [("faecher_auswahl", "alle"), ("iserv_stand", "1"),
                      ("bestaetigung", "1"), ("gesendet", "1")])
    assert gesendet == []


def test_gesendet_einzelnes_fach(seiten: TestClient, erzeuger: _Erzeuger, gesendet):
    _anmelden(seiten)
    _drucken(seiten, [("bestaetigung", "1"), ("gesendet", "1")], "/buecherliste/fach/Chemie/pdf")
    assert gesendet[0]["faecher"] == ["Chemie"]


def test_ein_unlesbares_abgabedatum_gibt_einen_hinweis_statt_pdf(
    seiten: TestClient, erzeuger: _Erzeuger, gesendet,
):
    _anmelden(seiten)
    antwort = _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1"),
                                ("rueckgabe_bis", "Freitag"), ("gesendet", "1")])
    assert antwort.status_code == 400 and "kein Datum" in antwort.text
    assert erzeuger.aufrufe == [] and gesendet == []


def test_gesendet_nur_aus_der_eigenen_seite(seiten: TestClient, erzeuger: _Erzeuger, gesendet):
    """Ein GET mit Schreibwirkung: eine fremde Seite darf es nicht auslösen."""
    from urllib.parse import urlencode
    _anmelden(seiten)
    adresse = "/buecherliste/fach/pdf?" + urlencode([("faecher_auswahl", "alle"),
                                                      ("bestaetigung", "1"), ("gesendet", "1")])
    fremd = seiten.get(adresse, headers={"Sec-Fetch-Site": "cross-site"})
    assert fremd.status_code == 403
    assert gesendet == []
    for eigene in ("same-origin", "none"):
        assert seiten.get(adresse, headers={"Sec-Fetch-Site": eigene}).status_code == 200
    assert len(gesendet) == 2


def test_gescheitertes_pdf_setzt_nichts(seiten: TestClient, erzeuger: _Erzeuger, gesendet, monkeypatch):
    from app.api import buecherliste

    def kaputt(daten, **optionen):
        raise RuntimeError("kein Platz")

    monkeypatch.setattr(buecherliste, "erzeuge_buecherlisten_pdfs", kaputt)
    _anmelden(seiten)
    assert _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1"),
                             ("gesendet", "1")]).status_code == 500
    assert gesendet == []


def test_scheitert_das_speichern_gibt_es_einen_hinweis_statt_pdf(
    seiten: TestClient, erzeuger: _Erzeuger, monkeypatch,
):
    from app import buchplanung as planungsdomaene

    def kaputt(einstellungen, **angaben):
        raise OSError("Die Datei ist gerade in Excel geöffnet.")

    monkeypatch.setattr(planungsdomaene, "schreibe_gesendet", kaputt)
    _anmelden(seiten)
    antwort = _drucken(seiten, [("faecher_auswahl", "alle"), ("bestaetigung", "1"), ("gesendet", "1")])
    assert antwort.status_code == 500
    assert "nicht gespeichert" in antwort.text and "in Excel geöffnet" in antwort.text


def test_offene_sind_die_faecher_im_stand_offen(
    seiten: TestClient, planungsdatei,
):
    from datetime import date

    from buecherlisten.planung import bestaetige_fach, sende_faecher
    _anmelden(seiten)
    stand = _mit_offenem_antrag("Mathematik")
    stand, _ = bestaetige_fach(stand, fach="Chemie", kuerzel="ABC", datum=date(2026, 12, 1))
    stand, _, _ = sende_faecher(stand, faecher=["Deutsch"], abgabe=None, heute=date(2026, 12, 2))
    planungsdatei["planung"] = stand
    text = seiten.get("/buecherliste/fach").text
    option = _menue(text).split('value="offene"')[1].split("</label>")[0]
    # Chemie ist bestätigt, Deutsch wartet, Mathematik hat einen offenen Antrag.
    assert "data-gruppen='[]'" in option
    planungsdatei["planung"] = _planung("Chemie", "Deutsch", "Mathematik")
    option = _menue(seiten.get("/buecherliste/fach").text).split('value="offene"')[1] \
        .split("</label>")[0]
    assert 'data-gruppen=\'["Chemie", "Deutsch", "Mathematik"]\'' in option
