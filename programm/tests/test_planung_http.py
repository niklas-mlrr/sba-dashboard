"""Die Buchplanung über HTTP: abgleichen und die fünf Arten einzutragen.

Ohne Netz: der Fake-Client liefert zwei Schuljahre, deren Unterschied die drei
Fälle abdeckt, um die es geht - ein Buch bleibt, eines kommt neu dazu, eines
gibt es nur noch im Vorjahr (ausgemustert, Rücklage-Kandidat).

Der Fake gibt dem Schuljahr einen **anderen Namen als seine Kennung**
("Schuljahr 26/27" gegenüber "2026/2027"), so wie das echte IServ. Das ist
kein Detail: die Kennung adressiert das Jahr in der API, steht im Dateinamen
und wird mit anderen Schuljahren verglichen; der Name ist nur Beschriftung.
Ein Fake, in dem beide gleich sind, verwechselt sie folgenlos - die Anwendung
tat es am 2026-09-19 nicht folgenlos ("Nicht gefunden:
/schoolyears/Schuljahr%2026%2F27").

Was diese Datei festhält, sind die Zusagen der Schreibkette: ohne gültige
``mtime`` wird nicht geschrieben (409), ohne Datei gibt es nichts einzutragen
(503), und jede Fehlermeldung ist ein deutscher Satz.
"""
from __future__ import annotations

import io
import json
import re
from dataclasses import replace
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Einstellungen
from buecherlisten.planung import lies_datei, schreibe_datei
from conftest import TEST_BASIS_URL, OhneVerwalterrechte, nicht_gefunden

pytestmark = pytest.mark.beide_ablagen

DEUTSCH = "9783060000005"
TERRA = "9783121000562"
ALT = "9783120000009"
KAUF = "9783140000000"

# Schuljahr -> Jahrgang -> (ISBN, Titel, Fächer, Verlag, Preis, leihbar)
_BUECHER: dict[str, dict[int, list[tuple[str, str, list[str], str, float, bool]]]] = {
    "2025/2026": {
        5: [(DEUTSCH, "Deutschbuch 5", ["Deutsch"], "Cornelsen", 22.5, True),
            (TERRA, "Terra 5/6", ["Erdkunde", "Politik"], "Klett", 25.0, True)],
        9: [(ALT, "Chemie heute 9", ["Chemie"], "Westermann", 30.0, True)],
    },
    "2026/2027": {
        5: [(DEUTSCH, "Deutschbuch 5", ["Deutsch"], "Cornelsen", 22.5, True),
            (KAUF, "Wörterbuch Latein", ["Latein"], "Langenscheidt", 19.9, False)],
        6: [(TERRA, "Terra 5/6", ["Erdkunde", "Politik"], "Klett", 25.0, True)],
    },
}


# ISBN -> Jahrgänge, denen die Buchreihe in IServ zugewiesen ist (``gradesFlat``).
# Fehlt eine ISBN, schickt der Fake das Feld nicht mit: dann wird nicht verglichen.
_BUCHREIHEN: dict[str, list[int]] = {}

NAME = "Schuljahr 26/27"


class _Schuljahre:
    def get_current(self) -> dict:
        return {"id": "2026/2027", "name": NAME}

    def get_by_id(self, schoolyear_id: str) -> dict:
        if schoolyear_id not in _BUECHER:
            raise nicht_gefunden(schoolyear_id)
        return {"id": schoolyear_id, "name": NAME}

    def get_booklists(self, schoolyear_id: str) -> list[dict]:
        if schoolyear_id not in _BUECHER:
            raise nicht_gefunden(schoolyear_id)
        return [{"id": 100 + grade, "grade": grade}
                for grade in sorted(_BUECHER[schoolyear_id])]

    def get_booklist(self, schoolyear_id: str, booklist_id: int) -> dict:
        items = [
            {"borrowable": leihbar, "series": isbn,
             "series_data": {"isbn": isbn, "title": titel, "subjectsFlat": faecher,
                             "publisher": verlag, "price": preis, "fee": 5.0,
                             **({"gradesFlat": _BUCHREIHEN[isbn]} if isbn in _BUCHREIHEN else {})}}
            for isbn, titel, faecher, verlag, preis, leihbar in
            _BUECHER[schoolyear_id][booklist_id - 100]
        ]
        return {"sections": [{"options": [{"items": items}]}]}


class _Serien:
    """Das Inventar: jede Buchreihe, die in irgendeiner Liste steht."""

    def get_all(self, detailed: bool = False) -> list[SimpleNamespace]:
        return [SimpleNamespace(isbn=isbn, title=titel, publisher=verlag, price=preis, fee=5.0,
                                **({"grades": [{"grade": j} for j in _BUCHREIHEN[isbn]],
                                    "grades_flat": _BUCHREIHEN[isbn]}
                                   if isbn in _BUCHREIHEN else {}))
                for jahr in _BUECHER.values() for liste in jahr.values()
                for isbn, titel, _, verlag, preis, _ in liste]


class FakeClient:
    schoolyears = _Schuljahre()
    admin = OhneVerwalterrechte()
    series = _Serien()

    def __init__(self, *args: object, **kwargs: object) -> None:
        pass

    def login(self) -> bool:
        return True


@pytest.fixture()
def seiten(einstellungen: Einstellungen) -> TestClient:
    application = create_app(einstellungen=einstellungen, client_factory=FakeClient)
    with TestClient(application, base_url=TEST_BASIS_URL) as testclient:
        yield testclient


def _anmelden(client: TestClient) -> None:
    antwort = client.post("/api/anmeldung", json={"benutzer": "b.lehrer", "passwort": "x"})
    assert antwort.status_code == 200, antwort.text


def _datei(einstellungen: Einstellungen) -> Path:
    pfad = einstellungen.buchplanung_pfad("2026/2027")
    assert pfad is not None
    return pfad


@pytest.fixture()
def abgeglichen(seiten: TestClient) -> dict:
    """Der Stand nach dem ersten Abgleich - die Vorbedingung jeder Eintragung."""
    _anmelden(seiten)
    antwort = seiten.post("/api/buchplanung/abgleich", json={})
    assert antwort.status_code == 200, antwort.text
    return antwort.json()


# ── Abgleich ─────────────────────────────────────────────────────────────────


def test_abgleich_ohne_anmeldung_ist_401(seiten: TestClient) -> None:
    antwort = seiten.post("/api/buchplanung/abgleich", json={})
    assert antwort.status_code == 401
    assert "fehler" in antwort.json()


def test_die_seite_reicht_die_kennung_weiter_nicht_den_namen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Der Rückfall vom 2026-09-19: der Anzeigename ging als Kennung an IServ.

    Die Seite trägt die Kennung in ``data-schuljahr``, und genau sie kommt bei
    jeder Eintragung zurück. Stünde dort der Name, verlangte der nächste
    Abgleich von IServ ein Schuljahr namens „Schuljahr 26/27" - das es nicht
    gibt.
    """
    text = seiten.get("/buecherliste/fach").text
    assert 'data-schuljahr="2026/2027"' in text
    assert NAME not in text.split("<main>")[0].split('data-schuljahr')[1][:40]
    # Und ein zweiter Abgleich von der Seite aus läuft durch.
    assert seiten.post("/api/buchplanung/abgleich",
                       json={"schuljahr": "2026/2027"}).status_code == 200


@pytest.mark.nur_pfad
def test_abgleich_schreibt_die_datei_je_schuljahr(
    abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    pfad = _datei(einstellungen)
    assert pfad.is_file()
    # Das Schuljahr steht im Dateinamen, mit Bindestrich statt Schrägstrich.
    assert "2026-2027" in pfad.name
    assert abgeglichen["datei"] == str(pfad)

    planung = abgeglichen["planung"]
    # Die Kennung, nicht der Anzeigename: sie steht im Dateinamen und wird mit
    # den Schuljahren der Planung verglichen.
    assert planung["schuljahr"] == "2026/2027"
    assert planung["vorjahr"] == "2025/2026"
    je_isbn = {buch["isbn"]: buch for buch in planung["buecher"]}
    assert je_isbn[DEUTSCH]["jahrgaenge"] == [5]
    # Nur im Vorjahr, aber leihbar: steht weiter in der Datei - dafür gibt es
    # die Ausmusterung und die Rücklage.
    assert je_isbn[ALT]["jahrgaenge"] == [9]
    # Ein Buch mit zwei Fächern steht in beiden.
    assert {f["fach"] for f in planung["faecher"]} == {
        "Chemie", "Deutsch", "Erdkunde", "Latein", "Politik"}


def test_lesen_ohne_datei_meldet_keinen_stand(seiten: TestClient) -> None:
    antwort = seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"})
    assert antwort.status_code == 200
    assert antwort.json()["planung"] is None


def test_lesen_gibt_den_gespeicherten_stand_zurueck(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"})
    assert antwort.status_code == 200
    assert antwort.json()["planung"]["schuljahr"] == "2026/2027"
    assert antwort.json()["mtime"] == abgeglichen["mtime"]


# ── Fachbestätigung ──────────────────────────────────────────────────────────


def test_fachbestaetigung_haelt_kuerzel_und_datum_fest(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC",
        "datum": "2026-09-03", "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    fach = next(f for f in antwort.json()["planung"]["faecher"] if f["fach"] == "Deutsch")
    assert fach["status"] == "bestätigt"
    assert (fach["kuerzel"], fach["datum"]) == ("ABC", "2026-09-03")
    assert antwort.json()["bestaetigt"] == 1


def test_ein_neues_buch_macht_das_fach_wieder_unbestaetigt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    bestaetigt = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"],
    }).json()

    _BUECHER["2026/2027"][5].append(
        ("9783060000012", "Deutschbuch 6", ["Deutsch"], "Cornelsen", 23.0, True))
    try:
        antwort = seiten.post("/api/buchplanung/abgleich", json={})
    finally:
        _BUECHER["2026/2027"][5].pop()

    assert antwort.status_code == 200, antwort.text
    assert bestaetigt["mtime"] != antwort.json()["mtime"]
    fach = next(f for f in antwort.json()["planung"]["faecher"] if f["fach"] == "Deutsch")
    # Ganz oder gar nicht: mit einer unbestätigten Zeile ist die Liste offen.
    assert (fach["status"], fach["text"]) == ("offen", "offen")
    # Das Kürzel bleibt lesbar stehen - man soll sehen, wer zuletzt bestätigt hat.
    assert fach["kuerzel"] == "ABC"


# ── Planung und Rücklage ─────────────────────────────────────────────────────


def test_planungsstatus_wird_gegen_die_kennung_gerechnet(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Mit dem Anzeigenamen als Schuljahr stünde hier immer „im Einsatz"."""
    antwort = seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 5,
        "ausgemustert_nach": "2025/2026", "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert next(z for z in buch["planung"] if z["jahrgang"] == 5)["status"] == "ausgemustert"


def test_einfuehrung_in_einen_kuenftigen_jahrgang(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "eingefuehrt_ab": "2028/2029", "bemerkung_einfuehrung": "FK 12.05.2026",
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    zeile = next(z for z in buch["planung"] if z["jahrgang"] == 7)
    assert zeile["fach"] == "Deutsch"
    assert zeile["eingefuehrt_ab"] == "2028/2029"
    assert zeile["status"] == "geplant"
    assert (zeile["bemerkung_einfuehrung"], zeile["bemerkung_ausmusterung"]) \
        == ("FK 12.05.2026", "")


def test_auch_ein_kaufbuch_wird_ausgemustert(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Ausgemustert wird die Bücherliste, nicht der Bestand der Schule.

    Bis 2026-09-20 wies der Server das ab. Auch ein Buch, das die Familien
    selbst kaufen, steht bis zu einem Schuljahr auf der Liste und danach nicht
    mehr - und genau das hält die Spalte fest.
    """
    antwort = seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": KAUF, "fach": "Latein", "jahrgang": 7,
        "ausgemustert_nach": "2026/2027", "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == KAUF)
    assert next(z for z in buch["planung"] if z["jahrgang"] == 7)["status"] == "läuft aus"


def test_fuer_ein_kaufbuch_gibt_es_keine_ruecklage(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Die Schule besitzt keine Exemplare davon - es ist nichts zurückzulegen."""
    antwort = seiten.post("/api/buchplanung/ruecklage", json={
        "schuljahr": "2026/2027", "isbn": KAUF, "fach": "Latein", "anzahl": 3,
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert "lässt sich nichts zurücklegen" in antwort.json()["fehler"]


def test_das_menue_eines_kaufbuchs_zeigt_keinen_ruecklage_block(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Latein").text
    vorlage = text.split('class="planung-vorlage"')[1].split("</template>")[0]
    assert "Rücklage für die Fachschaft" not in vorlage
    # Einführung und Ausmusterung stehen trotzdem offen.
    assert 'data-planung-feld="ausgemustert_nach"' in vorlage


def test_ausmusterung_mit_ruecklage_fuer_die_fachschaft(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": ALT, "fach": "Chemie", "jahrgang": 9,
        "ausgemustert_nach": "2025/2026", "mtime": abgeglichen["mtime"],
    }).json()

    antwort = seiten.post("/api/buchplanung/ruecklage", json={
        "schuljahr": "2026/2027", "isbn": ALT, "fach": "Chemie", "anzahl": 5,
        "kuerzel": "FK", "bemerkung": "für die Sammlung", "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == ALT)
    assert next(z for z in buch["planung"] if z["jahrgang"] == 9)["status"] == "ausgemustert"
    assert buch["ruecklagen"] == [{
        "fach": "Chemie", "anzahl": 5, "status": "gewünscht", "kuerzel": "FK",
        "datum": None, "bemerkung": "für die Sammlung",
    }]


def test_ruecklage_fuer_ein_fremdes_fach_wird_abgelehnt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.post("/api/buchplanung/ruecklage", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Chemie", "anzahl": 3,
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert "gehört nicht zum Fach" in antwort.json()["fehler"]


def test_schuljahr_ohne_schraegstrich_wird_abgelehnt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "eingefuehrt_ab": "2028", "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert "2026/2027" in antwort.json()["fehler"]


# ── Das Planungsmenü: alles zu einem Buch in einem Zug ───────────────────────


def _zeilen(antwort: dict, isbn: str, fach: str) -> dict[int, dict]:
    buch = next(b for b in antwort["planung"]["buecher"] if b["isbn"] == isbn)
    return {z["jahrgang"]: z for z in buch["planung"] if z["fach"] == fach}


def test_menue_schreibt_mehrere_jahrgaenge_und_die_ruecklage_auf_einmal(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Ein Menü, ein Knopf, eine Anfrage - sonst käme die zweite auf ein 409."""
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [
            {"jahrgang": 5, "ausgemustert_nach": "2029/2030",
             "bemerkung_ausmusterung": "FK 05/26"},
            {"jahrgang": 7, "eingefuehrt_ab": "2028/2029", "bemerkung_einfuehrung": "Probe"},
            {"jahrgang": 8, "eingefuehrt_ab": "2029/2030"},
        ],
        "ruecklage": {"anzahl": 4, "bemerkung": "für die Sammlung"},
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    zeilen = _zeilen(antwort.json(), DEUTSCH, "Deutsch")
    assert zeilen[5]["ausgemustert_nach"] == "2029/2030"
    assert (zeilen[5]["bemerkung_einfuehrung"], zeilen[5]["bemerkung_ausmusterung"]) \
        == ("", "FK 05/26")
    assert (zeilen[7]["bemerkung_einfuehrung"], zeilen[7]["bemerkung_ausmusterung"]) \
        == ("Probe", "")
    assert zeilen[5]["status"] == "läuft aus"
    assert zeilen[7]["status"] == "geplant"
    assert zeilen[8]["eingefuehrt_ab"] == "2029/2030"
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert buch["ruecklagen"] == [{
        "fach": "Deutsch", "anzahl": 4, "status": "gewünscht", "kuerzel": "",
        "datum": None, "bemerkung": "für die Sammlung",
    }]


def test_ein_nicht_mitgeschickter_jahrgang_verschwindet(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Das Menü zeigt den ganzen Stand, also schickt es ihn auch ganz zurück."""
    stand = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5}, {"jahrgang": 7, "eingefuehrt_ab": "2028/2029"}],
        "mtime": abgeglichen["mtime"],
    }).json()
    assert 7 in _zeilen(stand, DEUTSCH, "Deutsch")

    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5}], "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    # Jahrgang 5 steht in einer Bücherliste und bleibt deshalb als Zeile stehen;
    # der nur geplante Jahrgang 7 ist weg.
    assert 7 not in _zeilen(antwort.json(), DEUTSCH, "Deutsch")


def test_derselbe_jahrgang_zweimal_wird_abgelehnt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 7, "eingefuehrt_ab": "2028/2029"},
                   {"jahrgang": 7, "eingefuehrt_ab": "2028/29"}],
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert "zweimal" in antwort.json()["fehler"]


def test_kuenftige_ausmusterung_laesst_die_bestaetigung_stehen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Was erst in drei Jahren greift, ändert die bestätigte Liste nicht."""
    stand = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"],
    }).json()

    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2029/2030"}],
        "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    assert _zeilen(antwort.json(), DEUTSCH, "Deutsch")[5]["status"] == "läuft aus"
    fach = next(f for f in antwort.json()["planung"]["faecher"] if f["fach"] == "Deutsch")
    assert fach["status"] == "bestätigt"
    assert fach["kuerzel"] == "ABC"


def test_ausmusterung_im_laufenden_schuljahr_nimmt_die_bestaetigung_zurueck(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Jetzt fehlt das Buch in der Liste, die bestätigt wurde - also neu prüfen."""
    stand = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"],
    }).json()

    eintragung = {
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026"}],
        "mtime": stand["mtime"],
    }
    # Erst die Warnung - geschrieben wird nichts …
    antwort = seiten.post("/api/buchplanung/buch", json=eintragung)
    assert antwort.status_code == 200, antwort.text
    assert antwort.json() == {"ok": False,
                              "warnung": ["Jg. 5: Ausmusterung nach 2025/2026 (leihbar)"]}
    # … dann „Trotzdem speichern“. Die mtime ist noch dieselbe.
    antwort = seiten.post("/api/buchplanung/buch", json={**eintragung, "verfall_ok": True})
    assert antwort.status_code == 200, antwort.text
    assert _zeilen(antwort.json(), DEUTSCH, "Deutsch")[5]["status"] == "ausgemustert"
    fach = next(f for f in antwort.json()["planung"]["faecher"] if f["fach"] == "Deutsch")
    # Die Ausmusterung nach dem Vorjahr ist ein offener Antrag: bis er
    # entschieden ist, lässt sich die Liste nicht wieder bestätigen.
    assert (fach["status"], fach["text"]) == ("Antrag ausstehend", "1 Antrag ausstehend")
    assert fach["kuerzel"] == ""


def test_das_menue_weist_ein_fremdes_fach_ab(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Chemie",
        "zeilen": [{"jahrgang": 5}], "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert "gehört nicht zum Fach" in antwort.json()["fehler"]


def test_die_jahrgang_spalte_zeigt_einfuehrung_und_ausmusterung(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Geplantes sieht man in der Liste selbst, nicht erst im Menü.

    Terra steht in Erdkunde in Jahrgang 6. Ein geplanter Jahrgang 7 kommt in
    der Spalte dazu, obwohl er in keiner Bücherliste steht - sonst wäre die
    Einführung nirgends zu sehen.
    """
    stand = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        # Jahrgang 5 schickt das Menü mit, wie es ihn zeigt: ausgemustert
        # nach dem Vorjahr. Fehlte er, wäre er laut Datei wieder im Einsatz.
        "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026"},
                   {"jahrgang": 6, "ausgemustert_nach": "2029/2030"},
                   {"jahrgang": 7, "eingefuehrt_ab": "2028/2029", "leihbar": True}],
        "mtime": abgeglichen["mtime"],
    }).json()
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    # Verschiedene Zusätze: jeder hängt an seinem Jahrgang.
    # (Offene Anträge hängen als Kasten an der Jahreszahl: Art, Jahr, Status.)
    assert ("5 (bis Ausmusterung2025/2026offen), 6 (bis Ausmusterung2029/2030offen), "
            "7 (ab Einführung2028/2029offen)") in _ohne_tags(text)
    # Sortiert wird nach den nackten Jahrgängen: alle, die dastehen.
    assert 'data-wert="5,6,7"' in text
    # Die Schrift zeigt die Planung je Jahrgang: nach dem Vorjahr ausgemustert
    # rot und durchgestrichen, auslaufend rot, die Einführung ab
    # 2028/2029 blau; der Strich vorn hat je Farbe einen Abschnitt, in der
    # Reihenfolge des Lesens (Entscheidung 2026-10-31).
    zeile = _zeile_von(text, TERRA)
    # Der Tooltip hängt an der Zahl, nicht am Zusatz (Entscheidung 2026-11-04).
    assert ('<span class="schrift-ausmusterung">5</span></span> '
            '<span class="jahreszusatz">(<span class="zusatzzeile">bis ') in zeile
    assert ('<span title="Ausmusterung der Buchreihe in Jahrgang 6 nach 2029/2030 beantragt">'
            '<span class="schrift-ausmusterung-spaeter">6</span></span> <span class="jahreszusatz">('
            '<span class="zusatzzeile">bis ') \
        in zeile
    assert ('<span title="Einführung der Buchreihe in Jahrgang 7 für 2028/2029 beantragt">'
            '<span class="schrift-einfuehrung-spaeter">7</span></span> <span class="jahreszusatz">('
            '<span class="zusatzzeile">ab ') \
        in zeile
    assert ('class="aufklappbar strich" style="--strich: linear-gradient('
            'var(--ausmusterung-strich) 0% 33.333%, '
            'var(--ausmusterung-spaeter-strich) 33.333% 66.667%, '
            'var(--einfuehrung-spaeter-strich) 66.667% 100%)"') in zeile.split(">")[0]
    assert "band-" not in zeile

    # Derselbe Zusatz für alle: er steht trotzdem an jedem Jahrgang einzeln.
    seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [{"jahrgang": 6, "ausgemustert_nach": "2029/2030"},
                   {"jahrgang": 7, "eingefuehrt_ab": "2028/2029", "leihbar": True},
                   {"jahrgang": 8, "eingefuehrt_ab": "2028/2029", "leihbar": True}],
        "mtime": stand["mtime"],
    })
    text = _ohne_tags(seiten.get("/buecherliste/fach/Erdkunde").text)
    assert ("6 (bis Ausmusterung2029/2030offen), 7 (ab Einführung2028/2029offen), "
            "8 (ab Einführung2028/2029offen)") in text
    assert "7, 8 (ab" not in text


def test_ein_buch_fuer_nur_ein_schuljahr_zeigt_nur_dieses_jahr(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Eingeführt und ausgemustert im selben Schuljahr: nur das Jahr, ohne „ab“/„bis“ -
    aber erst, wenn beide Anträge genehmigt sind; bis dahin steht „von … bis …“.

    Ist es das laufende Schuljahr, steht die Einführung mit ihrem Kasten da, bis
    sie genehmigt ist.
    """
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [{"jahrgang": 8, "eingefuehrt_ab": "2026/2027",
                    "ausgemustert_nach": "2026/2027", "leihbar": True},
                   {"jahrgang": 7, "eingefuehrt_ab": "2028/2029",
                    "ausgemustert_nach": "2028/2029", "leihbar": True}],
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    assert ("8 (von Einführung2026/2027offen bis Ausmusterung2026/2027offen)"
            in _ohne_tags(text))
    assert "7 (von Einführung2028/2029offen bis Ausmusterung2028/2029offen)" in _ohne_tags(text)


def test_die_ruecklagen_spalte_erscheint_erst_mit_einer_ruecklage(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Eine Spalte aus lauter leeren Zellen sagt nichts - und ist der Normalfall."""
    ohne = seiten.get("/buecherliste/fach/Erdkunde").text
    assert ">Rücklagen<" not in ohne

    seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [], "ruecklage": {"anzahl": 12}, "mtime": abgeglichen["mtime"],
    })
    mit = seiten.get("/buecherliste/fach/Erdkunde").text
    assert ">Rücklagen<" in mit
    # Hinter "Leihbar", und als Zahl sortierbar.
    assert mit.index(">Leihbar<") < mit.index(">Rücklagen<")
    assert '<td class="eigene-schrift" data-wert="12">12</td>' in mit


def test_die_verlagsseite_hat_keine_ruecklagen_spalte(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Eine Rücklage gehört einer Fachschaft: sie steht im Fach, nicht beim Verlag."""
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [], "ruecklage": {"anzahl": 12}, "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    assert ">Rücklagen<" in seiten.get("/buecherliste/fach/Erdkunde").text
    tabelle = _haupttabelle(seiten.get("/buecherliste/verlag/Klett").text)
    assert ">Rücklagen<" not in tabelle
    assert 'data-wert="12"' not in _zeile_von(tabelle, TERRA)


def test_der_stand_einer_ruecklage_bleibt_beim_speichern_stehen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Das Menü kennt den Stand nicht - also darf es ihn auch nicht überschreiben."""
    stand = seiten.post("/api/buchplanung/ruecklage", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde", "anzahl": 8,
        "status": "zugesagt", "mtime": abgeglichen["mtime"],
    }).json()

    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde", "zeilen": [],
        "ruecklage": {"anzahl": 9, "bemerkung": "doch mehr"}, "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == TERRA)
    wunsch = next(r for r in buch["ruecklagen"] if r["fach"] == "Erdkunde")
    assert (wunsch["anzahl"], wunsch["status"]) == (9, "zugesagt")


# ── Die Schreibkette ─────────────────────────────────────────────────────────


def test_veraltete_mtime_wird_mit_409_abgelehnt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"],
    })
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Erdkunde", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 409
    assert "neu laden" in antwort.json()["fehler"]


def test_eintragen_ohne_datei_meldet_die_fehlende_datei(seiten: TestClient) -> None:
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03", "mtime": 1.0,
    })
    assert antwort.status_code == 503
    assert "Planungsdatei anlegen" in antwort.json()["fehler"]


def test_unbekannte_isbn_wird_abgelehnt(seiten: TestClient, abgeglichen: dict) -> None:
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": "9780000000000", "fach": "Deutsch",
        "zeilen": [], "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert "kein Buch" in antwort.json()["fehler"]


def test_fehlende_mtime_ist_ein_deutscher_satz(seiten: TestClient, abgeglichen: dict) -> None:
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
    })
    assert antwort.status_code == 400
    assert antwort.json()["fehler"] == "Es fehlt eine gültige Änderungszeit der geladenen Datei."


# ── Die Bedienelemente in den Bücherlisten-Seiten ────────────────────────────


def test_ohne_datei_steht_der_knopf_zum_anlegen(seiten: TestClient) -> None:
    _anmelden(seiten)
    text = seiten.get("/buecherliste/fach").text
    assert 'data-menue="anlegen-menue"' in text and 'id="anlegen-menue"' in text
    assert 'class="hinweis"' not in text


def test_verlagsseite_bietet_keine_preispruefung(seiten: TestClient, abgeglichen: dict) -> None:
    text = seiten.get("/buecherliste/verlag/Klett").text
    assert 'data-planung="preise"' not in text
    assert 'data-planung="preis"' not in text
    assert ">Status<" not in text
    # Die Fach-Bedienelemente gehören nicht auf diese Seite: kein Bestätigen,
    # kein Jahrgang, kein Hinzufügen. Die Zeile öffnet das Buchmenü des Verlags.
    assert 'data-planung="fach"' not in text
    assert 'data-planung="jahrgang-anfuegen"' not in text
    assert 'data-planung="buch-neu"' not in text


def test_fachseite_bietet_freigabe_und_planungsmenue(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Die Buchzeile ist der Knopf, und das Menü steht fertig als Vorlage da."""
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert 'data-menue="bestaetigen-menue"' in text          # Freigabe, oben
    assert '<dialog id="bestaetigen-menue"' in text
    assert 'class="aufklappbar"' in text                     # die Zeile öffnet das Menü
    assert 'data-planung="aufklappen"' in text
    assert 'class="planung-vorlage"' in text
    assert '<dialog id="planungsmenue"' in text
    assert 'data-planung="jahrgang-anfuegen"' in text        # "+ Jahrgang"
    assert 'data-planung="speichern"' in text
    assert 'data-planung="abbrechen"' in text
    # Gemeldet wird im Menü, nicht auf der Seite dahinter - die ist beim
    # offenen Dialog abgedunkelt.
    assert "data-planung-meldung" in text
    assert 'data-planung-feld="eingefuehrt_ab"' in text
    assert 'data-planung-feld="ausgemustert_nach"' in text
    # Je Schuljahr eine Bemerkung, direkt dahinter (seit 2026-12-04).
    assert 'data-planung-feld="bemerkung_einfuehrung"' in text
    assert 'data-planung-feld="bemerkung_ausmusterung"' in text
    kopf = text.split("<thead><tr><th>Jahrgang</th>")[1].split("</thead>")[0]
    assert [teil.split("<")[0] for teil in kopf.split("<th>")[1:]] \
        == ["Leihbar", "Einführung", "Bemerkung", "Ausmusterung", "Bemerkung", ""]
    # Kürzel und Datum stehen nur oben an der Freigabe, nicht je Zeile: die
    # Fachkonferenzleitung bestätigt die Liste als Ganzes.
    assert text.count('data-planung-feld="kuerzel"') == 1
    assert text.count('data-planung-feld="datum"') == 1
    # Preise werden beim Verlag geprüft, nicht beim Fach.
    assert 'data-planung="preis"' not in text


def test_fachseite_hat_oben_die_farblegende(seiten: TestClient, abgeglichen: dict) -> None:
    """Zwischen Überschrift und Knöpfen, in der Reihenfolge Schrift,
    Hinterlegung, Markierung - mit den Klassen der Tabelle."""
    text = seiten.get("/buecherliste/fach/Deutsch").text
    kopf = text[text.index('<header class="kopf listenkopf mit-mitte">'):text.index("</header>")]
    legende = kopf[kopf.index('class="kopfmitte farblegende"'):]
    assert kopf.index('class="kopfaktionen"') < kopf.index("farblegende") < kopf.index("<h1>")
    gruppen = [legende.index(k) for k in ("Jahrgang", "Buchreihe</label>", "IServ-Vergleich")]
    assert gruppen == sorted(gruppen)
    # Buchreihe: der Text steht im Kästchen.
    for klasse, text in (("einfuehrung", "Einführung"), ("ausmusterung", "Ausmusterung")):
        assert (f'<span class="flaeche ganz-{klasse}">{text}</span> '
                f'<span class="flaeche ganz-{klasse}-spaeter">zukünftig</span>') in legende
    assert '<div class="flaeche ganz-grau">Einführung abgelehnt</div>' in legende
    # Rot in einer Zeile, erst normal, dann durchgestrichen.
    assert ('<span class="schrift-ausmusterung">7</span> <span class="schrift-ausmusterung-spaeter">'
            '7</span></span> Ausmusterung (zukünftig)</div>') in legende
    assert "durchgestrichen" not in legende and "nach Vorjahr" not in legende
    # Bei IServ blau, dann gelb, dann rot; ganze Felder stehen selbst markiert
    # da, am Jahrgang blau erst Strich oben, dann unten.
    stellen = [legende.index(k) for k in (
        '<span class="markierung markierung-einfuehrung markierung-oben">Buchreihe anlegen</span>',
        "markierung-oben\">7</span></span> in Buchreihe ergänzen",
        "in Bücherliste eintragen",
        '<span class="markierung markierung-aenderung markierung-oben">Wert lautet in IServ anders</span>',
        '<span class="markierung markierung-ausmusterung markierung-oben">nur in IServ</span>',
        "aus Bücherliste entfernen",
        '<span class="markierung markierung-ausmusterung markierung-oben-unten">Buchreihe '
        'ausgemustert</span> <span class="markierung markierung-ausmusterung">(vorübergehend)</span>')]
    assert stellen == sorted(stellen)
    # Die rechte IServ-Spalte beginnt auf Höhe der Überschrift: die steht in der linken.
    links, rechts = legende.split('<div class="farblegende-spalten">', 1)[1].split("</div>\n      <div>", 1)
    assert "IServ-Vergleich für 2026/2027</label>" in links and "Wert lautet in IServ anders" in rechts
    # Rot am Jahrgang: ohne und mit Strich oben nebeneinander, in einer Zeile.
    assert ('<span class="markierung markierung-ausmusterung">7</span> <span class="markierung '
            'markierung-ausmusterung markierung-oben-unten">7</span></span> aus Bücherliste '
            'entfernen') in legende
    assert "Abc" not in legende
    for klasse in ("schrift-einfuehrung", "schrift-ausmusterung", "schrift-grau",
                   "flaeche ganz-einfuehrung", "flaeche ganz-ausmusterung", "flaeche ganz-grau",
                   "markierung-einfuehrung markierung-oben", "markierung-ausmusterung markierung-oben-unten",
                   "markierung-aenderung"):
        assert klasse in legende, klasse


_HAKEN = ("zeigt-planung", "zeigt-buchreihe", "iserv-vergleich")


def _haken(text: str) -> list[tuple[str, str]]:
    legende = text[text.index('class="kopfmitte farblegende"'):text.index("</header>")]
    return re.findall(r'<input type="checkbox" class="farblegende-haken" '
                      r'data-markierung="([^"]+)"[^>]*?( checked)?>', legende)


@pytest.mark.parametrize(("pfad", "gruppe", "markiert"), [
    ("/buecherliste/fach/Deutsch", "fach", ["zeigt-planung", "zeigt-buchreihe"]),
    ("/buecherliste/verlag/Klett", "fach", ["zeigt-planung", "zeigt-buchreihe"]),
    ("/buecherliste/jahrgang/5", "jahrgang", ["iserv-vergleich"]),
])
def test_jede_gruppe_der_legende_hat_einen_haken_vorausgewaehlt_nach_dem_start(
    seiten: TestClient, abgeglichen: dict, pfad: str, gruppe: str, markiert: list[str],
) -> None:
    """Schrift, Buchreihe und IServ-Vergleich haben je einen Haken. Nach dem
    Programmstart sind in Fach und Verlag Schrift und Buchreihe gesetzt, in der
    Jahrgangsliste der IServ-Vergleich (``body.farbschalter``, static/app.css).
    Danach bleibt jeder, wie er gesetzt wurde, bis zum nächsten Start - Fach und
    Verlag gemeinsam, die Jahrgangsliste für sich: static/farblegende.js merkt
    sich dafür je Gruppe das Kennzeichen des Starts, das auf jeder Seite gleich
    ist."""
    text = seiten.get(pfad).text
    assert _haken(text) == [(k, " checked" if k in markiert else "") for k in _HAKEN]
    assert f'<body class="farbschalter {" ".join(markiert)}">' in text
    legende = text[text.index('class="kopfmitte farblegende"'):text.index("</header>")]
    assert f'data-schaltergruppe="{gruppe}"' in legende
    start = re.search(r'data-programmstart="(\d+)"', legende).group(1)
    assert f'data-programmstart="{start}"' in seiten.get("/buecherliste/fach/Deutsch").text
    assert '<script src="/static/farblegende.js"></script>' in text
    assert 'id="iserv-vergleich"' not in text
    css = seiten.get("/static/app.css").text
    for klasse in _HAKEN:
        assert f"body.farbschalter:not(.{klasse})" in css


@pytest.mark.parametrize(("suche", "markiert"), [
    ("", ["iserv-vergleich", "zeigt-buchreihe", "zeigt-planung"]),
    ("?filter=planung", ["zeigt-planung"]),
    ("?filter=buchreihe", ["zeigt-buchreihe"]),
    ("?filter=iserv", ["iserv-vergleich"]),
])
def test_uebersicht_markiert_nur_was_der_reiter_zeigt(
    seiten: TestClient, abgeglichen: dict, suche: str, markiert: list[str],
) -> None:
    """Auf der Übersicht trägt jede Gruppe der Legende einen Haken, den der
    Reiter so setzt, wie er markiert (bei „Alle“ alles); umschalten lässt er
    sich danach trotzdem. Die Markierungen der Tabelle schalten Klassen am
    ``body`` (static/app.css, static/uebersichtsfilter.js)."""
    text = seiten.get("/buecherliste/uebersicht" + suche).text
    assert f'<body class="farbschalter {" ".join(markiert)}">' in text
    legende = text[text.index('class="kopfmitte farblegende"'):text.index("</header>")]
    assert _haken(text) == [(k, " checked" if k in markiert else "") for k in _HAKEN]
    # Der Reiter wählt, gemerkt wird nichts (static/uebersichtsfilter.js).
    assert "data-schaltergruppe" not in legende and "farblegende.js" not in text
    # Anklickbar: im Label, nicht gesperrt.
    assert legende.count('<label class="farblegende-kopf farblegende-schalter"><input type="checkbox" '
                         'class="farblegende-haken"') == 3
    assert "disabled" not in legende
    assert 'data-filter="buchreihe" data-markiert="zeigt-buchreihe"' in _filterleiste(text)


@pytest.mark.parametrize("pfad", ["/buecherliste/verlag", "/buecherliste/fach",
                                  "/buecherliste/jahrgang"])
def test_farblegende_nur_auf_den_seiten_eines_fachs_oder_verlags(
    seiten: TestClient, abgeglichen: dict, pfad: str,
) -> None:
    text = seiten.get(pfad).text
    assert "farblegende" not in text
    assert "mit-mitte" not in text


@pytest.mark.parametrize("pfad", ["/buecherliste/fach/Deutsch", "/buecherliste/verlag/Klett",
                                  "/buecherliste/jahrgang/5"])
def test_die_farblegende_steht_auf_der_seite_eines_fachs_und_eines_verlags(
    seiten: TestClient, abgeglichen: dict, pfad: str,
) -> None:
    text = seiten.get(pfad).text
    assert 'class="kopfmitte farblegende"' in text
    kopf = {"fach": "Zeile, Jahrgang", "verlag": "Jahrgang, Fach",
            "jahrgang": "Zeile, Fach"}[pfad.split("/")[2]]
    assert re.search(r'data-markierung="zeigt-planung" autocomplete="off"( checked)?> '
                     + rf"Planung \({kopf}\)</label>", text)


def test_ohne_datei_keine_farblegende(seiten: TestClient) -> None:
    _anmelden(seiten)
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert "farblegende" not in text
    jahrgang = seiten.get("/buecherliste/jahrgang/5").text
    assert "farblegende" not in jahrgang and "fach-tabelle" not in jahrgang


def test_die_jahrgangsliste_faerbt_die_ganze_zeile_wie_sonst_den_jahrgang(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Schrift, Hinterlegung und Markierung wie der Jahrgang in der
    Fach-Ansicht, nur an der ganzen Zeile (Vorgabe vom 2026-12-18)."""
    _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde", "Politik")
    text = seiten.get("/buecherliste/jahrgang/5").text
    # Terra ist in Jg. 5 nach dem Vorjahr ausgemustert und in IServ schon weg:
    # es steht da wie in der Fach-Ansicht (``gezeigte_paare``), rot hinterlegt
    # und rot durchgestrichen. Solange die Ausmusterung offen ist, gehört es in
    # die Liste: jedes Feld blau markiert, Strich unten; das Häkchen nicht.
    zeile = _zeile_von(text.split("Nicht in IServ")[1], TERRA)
    assert zeile.startswith(' class="strich ganz-ausmusterung zeilenschrift-ausmusterung" '
                            'style="--strich: var(--ausmusterung-strich)">')
    hinzufuegen = "Buchreihe ist Bücherliste für Jahrgang 5 hinzuzufügen"
    for feld in ("Terra 5/6", "Klett", "<samp>978-3-12-100056-2</samp>", "25,00&nbsp;€"):
        assert (f'<span class="markierung markierung-einfuehrung" title="{hinzufuegen}">'
                f'{feld}</span>') in zeile, feld
    # Am Fach ist in IServ nichts zu tun: nur seine Schrift, keine Markierung.
    assert ('<span title="Ausmusterung der Buchreihe in Jahrgang 5 beantragt">'
            '<span class="schrift-ausmusterung">Erdkunde</span></span>') in zeile
    assert '<td data-wert="0" class="gilt-nicht"><input type="checkbox"' in zeile
    assert "aufklappbar" not in zeile
    # Die Legende: die Schrift für die Zeile, die Hinterlegung der Planung
    # und die Striche wie in Fach und Verlag, dazu das gelbe Häkchen.
    legende = text.split('class="kopfmitte farblegende"')[1].split("</header>")[0]
    assert '<span class="schrift-einfuehrung">Sport</span>' in legende
    assert '<span class="flaeche ganz-ausmusterung">Ausmusterung</span>' in legende
    assert "aufgabe-" not in legende
    assert ('<span class="markierung markierung-einfuehrung">Buchreihe in Bücherliste '
            'eintragen</span>') in legende
    assert ('<span class="markierung markierung-aenderung"><input type="checkbox" '
            'class="nur-lesen"') in legende and "„leihbar“ umstellen" in legende
    # Die Einträge stehen Spalte für Spalte in dieser Reihenfolge.
    stellen = [legende.index(k) for k in (
        "Buchreihe anlegen</span> oder", "Jahrgang in Buchreihe ergänzen",
        "Fach in Buchreihe ergänzen", "Buchreihe in Bücherliste eintragen",
        "Wert lautet in IServ anders", "„leihbar“ umstellen", "nur in IServ",
        "Fach aus Buchreihe entfernen", "Buchreihe aus Bücherliste entfernen", "(vorübergehend)")]
    assert stellen == sorted(stellen)
    assert "Buchreihe ausgemustert" not in legende and "Mathe" not in legende
    # Abgelehnt ist grau und durchgestrichen, ein Fach anderer Jahrgänge grau.
    assert '<span class="schrift-grau durch">Sport</span></span> Einführung abgelehnt' in legende
    assert '<span class="fach-anderswo">Sport</span></span> nur in anderen Jahrgängen' in legende
    assert "gilt nicht in" not in legende and "rein grau" not in legende
    assert '<table class="iserv-tabelle sortierbar fach-tabelle">' in text


def test_jahrgang_eines_laufenden_buchs_traegt_nur_die_ausmusterung(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Jahrgang 5 steht in einer Bücherliste - daran ist nichts mehr zu planen.

    Die Einführung ist Geschichte und darf nicht als Eingabefeld aussehen; der
    Jahrgang selbst schon gar nicht. Offen ist nur noch die Ausmusterung.
    """
    text = seiten.get("/buecherliste/fach/Deutsch").text
    vorlage = text.split('class="planung-vorlage"')[1].split("</template>")[0]
    zeile = " ".join(vorlage.split("<tbody data-planung-zeile")[1].split("</tbody>")[0].split())
    assert "data-aktuell" in zeile
    # Jahrgang und Einführung nur als verstecktes Feld - der Server bekommt sie
    # zurück, aber niemand tippt sie um.
    assert 'type="hidden" data-planung-feld="jahrgang"' in zeile
    assert 'type="hidden" data-planung-feld="eingefuehrt_ab"' in zeile
    # Offen ist die Ausmusterung, und die beiden Bemerkungen zu dieser Zeile.
    assert 'data-planung-feld="ausgemustert_nach"' in zeile
    assert "disabled" not in zeile
    assert zeile.index('data-planung-feld="eingefuehrt_ab"') \
        < zeile.index('data-planung-feld="bemerkung_einfuehrung"') \
        < zeile.index('data-planung-feld="ausgemustert_nach"') \
        < zeile.index('data-planung-feld="bemerkung_ausmusterung"')
    # Ein laufender Jahrgang lässt sich nicht wegklicken.
    assert 'data-planung="jahrgang-entfernen"' not in zeile


def test_fachseite_zeigt_die_freigabe_und_ihren_verfall(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": abgeglichen["mtime"],
    })
    text = seiten.get("/buecherliste/fach/Deutsch").text
    kopf = text.split("<h1>")[1].split("</h1>")[0]
    assert '<span class="label label-success">bestätigt</span>' in kopf
    assert "Bestätigung zurückziehen" in text
    assert '<dialog id="zurueckziehen-menue"' in text
    assert "Bestätigt von ABC am 03.09.2026." in text

    _BUECHER["2026/2027"][5].append(
        ("9783060000012", "Deutschbuch 6", ["Deutsch"], "Cornelsen", 23.0, True))
    try:
        seiten.post("/api/buchplanung/abgleich", json={})
        text = seiten.get("/buecherliste/fach/Deutsch").text
    finally:
        _BUECHER["2026/2027"][5].pop()
    kopf = text.split("<h1>")[1].split("</h1>")[0]
    assert '<span class="label label-status">offen</span>' in kopf
    assert "2026/2027" not in kopf
    assert ">Liste bestätigen</button>" in text
    # Keine Zeile mit Hinweisen mehr unter dem Kopf.
    assert 'class="hinweis warnung"' not in text


def test_druckmenue_der_faecher_folgt_der_vorgabe_vom_2026_11_06(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Felder und Reihenfolge: Stand, Fächer, Reihenfolge, Bestätigung, Rückgabe,
    Status, Antragsinformationen, Doppelseitig; "offene" (bis 2026-12-05 "nicht
    versendete") ersetzt die alten Optionen und bringt seit dem 2026-12-02 die
    Fächer im Stand "offen" mit."""
    text = seiten.get("/buecherliste/fach").text
    menue = text.split('<dialog id="druckmenue"')[1].split("</dialog>")[0]
    folge = ["Stand:", "Fächer:", "Reihenfolge:", "Genehmigung:", "Rückgabe:", "Status:",
             "Antragsinformationen:", "Doppelseitig:"]
    stellen = [menue.index(f">{name}<") for name in folge]
    assert stellen == sorted(stellen)
    # "IServ-Stand benutzen" ist beim Öffnen aus.
    stand = menue.split('name="iserv_stand"')[1].split(">")[0]
    assert "checked" not in stand
    # Unter "Antragsinformationen:" die drei Häkchen der Anmerkungen (Vorgabe vom
    # 2026-11-12); "Jahreszahlen" gibt es nicht mehr, sie stehen immer im PDF
    # (Vorgabe vom 2026-12-11). Hinter jedem Häkchen ein grauer Hinweis in
    # einer Zeile, kein Hilfetext darunter.
    antraege = menue.split('id="druck-antraege"')[1].split("Doppelseitig:")[0]
    assert "help-block" not in antraege
    assert "Jahreszahlen" not in antraege and "antragsinfo" not in menue
    assert antraege.count("help-inline") == 3
    for name, hinweis in (("Bearbeitungsdatum", "wann entschieden"),
                          ("Bearbeitender", "IServ-Benutzername"),
                          ("Begründung", "falls vorhanden")):
        assert (f'&nbsp;{name}</label>\n            <span class="small help-inline">{hinweis}</span>'
                in antraege)
    assert 'value="offene"' in menue and ">offene</label>" in menue
    assert "nicht_bestaetigte" not in menue and "veraenderte" not in menue
    assert "nicht_versendete" not in menue
    offene = menue.split('value="offene"')[1].split("</label>")[0]
    assert "disabled" not in offene
    assert "data-gruppen='[" in offene
    # "Status" ist gesperrt, bis die Genehmigungsaufforderung angehakt ist
    # (druckmenue.js); das Datum der Rückgabe kommt aus einem Datumsfeld.
    assert 'name="gesendet"' in menue
    assert "disabled" in menue.split('name="gesendet"')[1].split(">")[0]
    assert "&nbsp;Auf Rücklauf(-datum) setzen</label>" in menue
    assert 'type="date" class="form-control" name="rueckgabe_bis"' in menue
    # Die Fächer im Dropdown stehen alphabetisch.
    liste = menue.split('class="dropdown-menu faecherauswahl"')[1].split("</ul>")[0]
    namen = [teil.split("&nbsp;")[1].split("<")[0] for teil in liste.split('value="')[1:]]
    assert namen == sorted(namen, key=str.casefold)


def test_druckmenue_im_fach_hat_keine_auswahl_und_keine_reihenfolge(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    menue = seiten.get("/buecherliste/fach/Deutsch").text.split('<dialog id="druckmenue"')[1] \
        .split("</dialog>")[0]
    assert ">Stand:<" in menue and ">Antragsinformationen:<" in menue
    assert "Fächer:" not in menue and "Reihenfolge:" not in menue


def test_druckmenue_von_verlag_und_jahrgang_hat_nur_ihre_felder(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Genehmigung, Rückgabe und Status gibt es nur beim Fach; Stand und
    Antragsinformationen auch beim Verlag (Vorgabe vom 2026-12-12)."""
    for ansicht, eigene in (("verlag", ("Stand:", "Antragsinformationen:")), ("jahrgang", ())):
        menue = seiten.get(f"/buecherliste/{ansicht}").text.split('<dialog id="druckmenue"')[1] \
            .split("</dialog>")[0]
        for name in ("Stand:", "Genehmigung:", "Rückgabe:", "Status:", "Antragsinformationen:"):
            assert (f">{name}<" in menue) == (name in eigene), (ansicht, name)


def test_kaputte_datei_macht_die_buecherliste_nicht_unbrauchbar(
    seiten: TestClient, einstellungen: Einstellungen, abgeglichen: dict,
) -> None:
    """Ohne lesbare Datei zeigt die Seite IServ - und sagt, warum."""
    _datei(einstellungen).write_bytes(b"kein Excel")
    antwort = seiten.get("/buecherliste/fach/Deutsch")
    assert antwort.status_code == 200
    assert "Deutschbuch 5" in antwort.text
    # Gesagt wird es im Fehlermenü, das sich beim Laden gleich öffnet.
    fehlermenue = antwort.text.split('<dialog id="fehlermenue"')[1].split("</dialog>")[0]
    assert "data-sofort" in fehlermenue
    assert "nicht lesbar" in fehlermenue


def test_vorjahresbuch_steht_mit_dem_vorjahr_als_ausmusterung_in_der_datei(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """ALT stand nur 2025/2026 in Chemie/Jg. 9: der Abgleich trägt die Ausmusterung ein."""
    buch = next(b for b in abgeglichen["planung"]["buecher"] if b["isbn"] == ALT)
    zeile = next(z for z in buch["planung"] if z["jahrgang"] == 9)
    assert zeile["ausgemustert_nach"] == "2025/2026"


def test_fach_seite_hat_keine_eigene_tabelle_fuer_ausmusterungen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Seit 2026-11-04 gibt es „Ausmusterungen zu diesem Schuljahr“ nicht mehr."""
    _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde")
    for fach in ("Erdkunde", "Latein", "Politik"):
        text = seiten.get(f"/buecherliste/fach/{fach}").text
        assert "Ausmusterungen zu diesem Schuljahr" not in text
        assert 'id="ausmusterungen"' not in text


def _mustere_terra_aus(seiten: TestClient, mtime: float, *faecher: str) -> float:
    """Jg. 5 und 6 von Terra in diesen Fächern: ausgemustert nach dem Vorjahr."""
    for fach in faecher:
        antwort = seiten.post("/api/buchplanung/buch", json={
            "schuljahr": "2026/2027", "isbn": TERRA, "fach": fach,
            "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026"},
                       {"jahrgang": 6, "ausgemustert_nach": "2025/2026"}],
            "mtime": mtime,
        })
        assert antwort.status_code == 200, antwort.text
        mtime = antwort.json()["mtime"]
    return mtime


def test_ein_jahrgang_eines_anderen_fachs_steht_nicht_in_der_fachtabelle(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    """IServ kennt kein Fach je Jahrgang (Entscheidung 2026-11-06): Terra hat
    die Fächer Erdkunde und Politik, die Jg.-6-Liste führt es also für beide.
    Plant die Datei Jg. 6 nur für Erdkunde, steht er in Politik weder da noch
    markiert. Plant ihn kein Fach mehr, ist er in jedem Fach rot.

    Die aus IServ übernommene Zeile (Politik, 6) ist eingeführt und lässt sich
    im Menü nicht löschen, nur ausmustern - hier lange vor dem Vorjahr, was
    nur von Hand in Excel geht (``_wie_in_excel``)."""
    def zeile(fach: str) -> str:
        return _zeile_von(_haupttabelle(seiten.get(f"/buecherliste/fach/{fach}").text), TERRA)

    def nur_jahrgang_5(fach: str, mtime: float, jg6_bis: str) -> float:
        antwort = seiten.post("/api/buchplanung/buch", json={
            "schuljahr": "2026/2027", "isbn": TERRA, "fach": fach,
            "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026"}],
            "mtime": mtime,
        })
        assert antwort.status_code == 200, antwort.text
        return _wie_in_excel(seiten, einstellungen, TERRA, fach, 6, ausgemustert_nach=jg6_bis)

    mtime = nur_jahrgang_5("Politik", abgeglichen["mtime"], "2023/2024")
    politik = zeile("Politik")
    assert '<td data-wert="5"' in politik
    assert ">6</span>" not in politik and "markierung-ausmusterung" not in politik

    nur_jahrgang_5("Erdkunde", mtime, "2023/2024")
    for fach in ("Politik", "Erdkunde"):
        assert ('title="Buchreihe ist aus Bücherliste für Jahrgang 6 zu entfernen">6</span>'
                in zeile(fach))


def _genehmige(seiten: TestClient, mtime: float, isbn: str, art: str,
               *paare: tuple[str, int]) -> float:
    """Genehmigt den Antrag dieser Art je (Fach, Jahrgang) - erst dann wird markiert."""
    for fach, jahrgang in paare:
        antwort = seiten.post("/api/buchplanung/antrag", json={
            "schuljahr": "2026/2027", "isbn": isbn, "fach": fach, "jahrgang": jahrgang,
            "art": art, "ergebnis": "genehmigt", "mtime": mtime,
        })
        assert antwort.status_code == 200, antwort.text
        mtime = antwort.json()["mtime"]
    return mtime


def _haupttabelle(text: str) -> str:
    """Die Bücherliste der Seite - die erste Tabelle."""
    return text.split("</table>")[0]


def test_ausgemustertes_buch_laesst_sich_wie_die_anderen_planen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Läuft Terra in Erdkunde ganz mit dem Vorjahr aus, steht es klickbar in der Liste."""
    _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde")
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    zeile = _zeile_von(_haupttabelle(text), TERRA)
    assert 'data-planung="aufklappen"' in zeile
    assert f'<template class="planung-vorlage" data-isbn="{TERRA}" data-fach="Erdkunde"' in text
    assert 'data-planung-feld="anzahl"' in _vorlage(text, TERRA, "Erdkunde")


def test_ganz_ausgemustertes_buch_steht_in_der_liste_mit_ruecklage(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    mtime = _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde")
    mtime = seiten.post("/api/buchplanung/ruecklage", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde", "anzahl": 4,
        "mtime": mtime,
    }).json()["mtime"]
    tabelle = _haupttabelle(seiten.get("/buecherliste/fach/Erdkunde").text)
    assert re.findall(r"<th [^>]*>([^<]*)</th>", tabelle) == [
        "Titel", "Leihbar", "Jahrgang", "Verlag", "ISBN", "Neupreis", "Leihgebühr", "Rücklagen"]
    zeile = _zeile_von(tabelle, TERRA)
    assert '<td class="eigene-schrift" data-wert="4">4</td>' in zeile
    # In Politik läuft Terra weiter, es ist also nicht ganz weg: rot sind der
    # Strich und die Jahrgänge (Schrift). Solange die Ausmusterung nicht
    # genehmigt ist, läuft das Buch noch (Entscheidung 2026-11-05): Jg. 6 führt
    # IServ, nicht markiert; Jg. 5 hat IServ schon entfernt - blau.
    assert 'style="--strich: var(--ausmusterung-strich)"' in zeile.split(">")[0]
    assert "ganz-" not in zeile.split(">")[0]
    assert ('<span class="markierung markierung-einfuehrung" title="Ausmusterung der '
            'Buchreihe in Jahrgang 5 beantragt\nBuchreihe ist Bücherliste für Jahrgang 5 '
            'hinzuzufügen"><span class="schrift-ausmusterung">5</span></span>') in zeile
    assert ('<span title="Ausmusterung der Buchreihe in Jahrgang 6 beantragt">'
            '<span class="schrift-ausmusterung">6</span></span>') in zeile
    assert "markierung-ausmusterung" not in zeile
    assert "<td>Terra 5/6</td>" in zeile
    assert "nur in IServ" not in zeile
    assert "5 (bis Ausmusterung2025/2026offen), 6 (bis Ausmusterung2025/2026offen)" in _ohne_tags(zeile)
    _genehmige(seiten, mtime, TERRA, "ausmusterung", ("Erdkunde", 6))
    zeile = _zeile_von(_haupttabelle(seiten.get("/buecherliste/fach/Erdkunde").text), TERRA)
    # IServ kennt kein Fach je Jahrgang (Entscheidung 2026-11-06): Politik führt
    # Terra in Jg. 6 weiter, also steht es in IServ dort zu Recht - nicht markiert.
    assert ('<span title="Ausmusterung der Buchreihe in Jahrgang 6">'
            '<span class="schrift-ausmusterung">6</span></span>') in zeile
    assert "markierung-ausmusterung" not in zeile


def test_ein_ueberall_ausgemustertes_buch_das_iserv_noch_fuehrt_ist_ganz_rot(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Die Datei führt Terra danach nirgends mehr: in den Fächern die ganze Zeile hinterlegt.

    Die Datei kennt die ISBN aber: kein Zusatz „nur in IServ“, und das Menü
    bleibt (2026-11-04). Die Jahrgangsansicht vergleicht weiter mit IServ -
    dort führt IServ Terra dieses Jahr noch in Jg. 6.
    """
    mtime = _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde", "Politik")
    # Solange die Ausmusterungen offen sind, läuft Terra noch (Entscheidung
    # 2026-11-05): die Zeile ist nicht rot markiert, nur Jg. 5, den IServ schon
    # entfernt hat, blau - hinterlegt ist sie trotzdem, das zeigt die Planung.
    zeile = _zeile_von(_haupttabelle(seiten.get("/buecherliste/fach/Erdkunde").text), TERRA)
    assert "ganz-ausmusterung" in zeile.split(">")[0]
    assert "markierung-ausmusterung" not in zeile and "<td>Terra 5/6</td>" in zeile
    assert zeile.count("markierung-einfuehrung") == 1
    _genehmige(seiten, mtime, TERRA, "ausmusterung", ("Erdkunde", 5), ("Erdkunde", 6),
               ("Politik", 5), ("Politik", 6))
    for fach in ("Erdkunde", "Politik"):
        zeile = _zeile_von(_haupttabelle(seiten.get(f"/buecherliste/fach/{fach}").text), TERRA)
        kopf = zeile.split(">")[0]
        assert "ganz-ausmusterung" in kopf and "aufklappbar" in kopf
        # Die Datei kennt das Buch: es wird ausgemustert (Entscheidung 2026-11-04).
        # Die Buchreihe geht ganz: jedes Feld auch mit Strich oben; darunter,
        # aus welcher Bücherliste sie zu entfernen ist (2026-11-06).
        assert ('<span class="markierung markierung-ausmusterung markierung-oben-unten" '
                'title="Buchreihe wird ausgemustert\nBuchreihe ist aus Bücherliste für '
                'Jahrgang 6 zu entfernen">Terra 5/6</span></td>') in zeile
        assert "nur in IServ</span>" not in zeile
    # Die Jahrgangsliste färbt die ganze Zeile wie die Fach-Ansicht den
    # Jahrgang: rot hinterlegt, rot durchgestrichen, jedes Feld rot markiert,
    # unten aus der Liste zu entfernen, oben geht die Buchreihe ganz.
    zeile = _zeile_von(seiten.get("/buecherliste/jahrgang/6").text, TERRA)
    assert zeile.startswith(' class="strich ganz-ausmusterung zeilenschrift-ausmusterung"')
    weg = "Buchreihe wird ausgemustert\nBuchreihe ist aus Bücherliste für Jahrgang 6 zu entfernen"
    assert ('<span class="markierung markierung-ausmusterung markierung-oben-unten" '
            f'title="{weg}">Terra 5/6</span>') in zeile
    for fach in ("Erdkunde", "Politik"):
        assert ('<span title="Ausmusterung der Buchreihe in Jahrgang 6">'
                f'<span class="schrift-ausmusterung">{fach}</span></span>') in zeile


def test_buch_das_in_einem_anderen_fach_bleibt_steht_in_beiden_listen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """In Erdkunde ausgelaufen, in Politik weiter im Einsatz: in beiden Fach-Listen."""
    _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde")
    erdkunde = _zeile_von(_haupttabelle(seiten.get("/buecherliste/fach/Erdkunde").text), TERRA)
    assert '<span class="schrift-ausmusterung">5</span>' in erdkunde
    # Nur in Erdkunde ausgemustert, nicht die ganze Reihe: keine hinterlegte Zeile.
    assert "ganz-" not in erdkunde.split(">")[0]
    politik = _zeile_von(seiten.get("/buecherliste/fach/Politik").text, TERRA)
    assert "ganz-" not in politik.split(">")[0]


def test_buch_das_im_selben_fach_weiterlaeuft_steht_in_der_normalen_liste(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Terra: in Erdkunde Jg. 5 mit dem Vorjahr ausgelaufen, Jg. 6 läuft weiter."""
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    assert "Ausmusterungen zu diesem Schuljahr" not in text
    assert f'<tr data-isbn="{TERRA}"' in text
    assert "5 (bis Ausmusterung2025/2026offen), 6" in _ohne_tags(text)


def _wie_in_excel(seiten: TestClient, einstellungen: Einstellungen, isbn: str, fach: str,
                  jahrgang: int, **felder: object) -> float:
    """Eine Zeile, von Hand in Excel geändert - etwa eine Ausmusterung vor dem
    Vorjahr, die das Menü nicht mehr annimmt. Gibt die neue ``mtime`` zurück,
    wie die Anwendung sie sieht (über WebDAV auf die Sekunde)."""
    pfad = _datei(einstellungen)
    stand = lies_datei(pfad)
    planung = tuple(replace(z, **felder) if (z.isbn, z.fach, z.jahrgang) == (isbn, fach, jahrgang)
                    else z for z in stand.planung)
    schreibe_datei(pfad, replace(stand, planung=planung))
    antwort = seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"})
    assert antwort.status_code == 200, antwort.text
    return antwort.json()["mtime"]


def test_handeingetragene_ausmusterung_bleibt_beim_naechsten_abgleich(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    _wie_in_excel(seiten, einstellungen, ALT, "Chemie", 9, ausgemustert_nach="2024/2025")
    neu = seiten.post("/api/buchplanung/abgleich", json={"schuljahr": "2026/2027"}).json()
    buch = next(b for b in neu["planung"]["buecher"] if b["isbn"] == ALT)
    assert next(z for z in buch["planung"] if z["jahrgang"] == 9)["ausgemustert_nach"] == "2024/2025"


def test_die_fachtabelle_zeigt_iserv_und_die_datei_ab_dem_vorjahr(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    """Welche Buchreihen in der Tabelle eines Fachs stehen (Regel 2026-11-06):
    jede, die IServ dieses Schuljahr im Fach führt, und jede, die die Datei im
    Fach im Vorjahr oder später führt. Was in der Datei vor dem Vorjahr endete,
    steht nur dann da, wenn IServ es noch führt."""
    def isbns(fach: str) -> set[str]:
        antwort = seiten.get(f"/buecherliste/fach/{fach}")
        assert antwort.status_code == 200, antwort.text
        return set(re.findall(r'<tr data-isbn="([^"]+)"', _haupttabelle(antwort.text)))

    neu = "9783140000017"
    _hinzufuegen(seiten, abgeglichen["mtime"], neu, "Chemie", **_buchreihe("Chemie 7", "Klett"))
    # IServ dieses Schuljahr; nach dem Vorjahr ausgemustert; erst ab 2027/2028.
    assert KAUF in isbns("Latein")
    assert isbns("Chemie") == {ALT, neu}

    for isbn, fach, jahrgang in ((ALT, "Chemie", 9), (DEUTSCH, "Deutsch", 5)):
        _wie_in_excel(seiten, einstellungen, isbn, fach, jahrgang, ausgemustert_nach="2024/2025")
    # Vor dem Vorjahr zu Ende und nicht in IServ: steht nicht mehr da.
    assert isbns("Chemie") == {neu}
    # Vor dem Vorjahr zu Ende, aber IServ führt es noch: steht da.
    assert DEUTSCH in isbns("Deutsch")


# ── Buchreihe: Titel, Verlag, Preise im Menü korrigieren ─────────────────────


def _buchreihe(titel: str, verlag: str, neupreis: float | None = 22.5,
               leihgebuehr: float | None = 5.0) -> dict:
    return {"titel": titel, "verlag": verlag, "neupreis": neupreis, "leihgebuehr": leihgebuehr}


def _korrigiere_deutsch(seiten: TestClient, mtime: float, **felder) -> dict:
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5}],
        "buchreihe": {**_buchreihe("Deutschbuch 5", "Cornelsen"), **felder},
        "mtime": mtime,
    })
    assert antwort.status_code == 200, antwort.text
    return antwort.json()


def test_das_menue_zeigt_die_buchreihe_vor_der_planung(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    vorlage = text.split(f'data-isbn="{DEUTSCH}" data-fach="Deutsch"')[1].split("</template>")[0]
    # Erst die Buchreihe, dann Einführung/Ausmusterung, dann die Rücklage.
    assert vorlage.index("data-buchreihe") < vorlage.index("Einführung und Ausmusterung") \
        < vorlage.index("Rücklage für")
    for feld in ("isbn", "titel", "verlag", "neupreis", "leihgebuehr"):
        assert f'data-buchreihe-feld="{feld}"' in vorlage
    assert 'value="22.50"' in vorlage
    # Die ISBN ist offen: ein Tippfehler lässt sich korrigieren (2026-11-12).
    isbn_feld = vorlage.split('data-buchreihe-feld="isbn"')[1].split(">")[0]
    assert "disabled" not in isbn_feld and 'value="978-3-06-000000-5"' in isbn_feld
    # Die Verlage für die Vorschläge, einmal je Seite.
    verlage = text.split('id="planung-verlage">')[1].split("</script>")[0]
    assert json.loads(verlage) == ["Cornelsen", "Klett", "Langenscheidt", "Westermann"]


def test_korrigierte_buchreihe_steht_in_allen_bucherlisten(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = _korrigiere_deutsch(seiten, abgeglichen["mtime"],
                                titel="Deutschbuch 5 NRW", verlag="Cornelsen Schulverlage",
                                neupreis=24.0)
    buch = next(b for b in stand["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert buch["titel"] == "Deutschbuch 5 NRW"
    # Die Datei nennt IServ nicht mehr, nur ihre eigenen Werte.
    assert "iserv" not in buch

    fach = seiten.get("/buecherliste/fach/Deutsch").text
    assert "Deutschbuch 5 NRW" in fach
    assert "24,00" in fach
    # Das Menü nennt, was IServ sagt - live verglichen.
    assert "in IServ: Deutschbuch 5" in fach
    assert "in IServ: 22,50&nbsp;€" in fach

    verlag = seiten.get("/buecherliste/verlag").text
    assert "Cornelsen Schulverlage" in verlag
    assert seiten.get("/buecherliste/verlag/Cornelsen Schulverlage").status_code == 200


def test_korrektur_uebersteht_den_abgleich(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    _korrigiere_deutsch(seiten, abgeglichen["mtime"], titel="Deutschbuch 5 NRW")

    neu = seiten.post("/api/buchplanung/abgleich", json={"schuljahr": "2026/2027"}).json()
    buch = next(b for b in neu["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert buch["titel"] == "Deutschbuch 5 NRW"
    assert not neu["planung"]["warnungen"]
    # Die Abweichung zeigt die Seite, live gegen IServ.
    assert "in IServ: Deutschbuch 5" in seiten.get("/buecherliste/fach/Deutsch").text


def test_die_isbn_eines_anderen_buchs_wird_abgewiesen_und_nichts_gespeichert(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Korrigieren ja (2026-11-12), aber nicht auf ein Buch, das es schon gibt:
    zwei Einträge liefen sonst still zusammen. Auch Titel und Verlag bleiben."""
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5}],
        "buchreihe": {**_buchreihe("Deutschbuch 5 neu", "Cornelsen"), "isbn": TERRA},
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert "gehört schon zu" in antwort.json()["fehler"]
    stand = seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"}).json()
    deutsch = next(b for b in stand["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert deutsch["titel"] == "Deutschbuch 5"


def test_leerer_titel_wird_mit_einem_satz_abgewiesen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "zeilen": [],
        "buchreihe": _buchreihe("", "Cornelsen"),
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert antwort.json()["fehler"] == "Bitte einen Titel eintragen."


# ── Eine Buchreihe hinzufügen ────────────────────────────────────────────────

NEU = "9783161484100"


def _hinzufuegen(seiten: TestClient, mtime: float, isbn: str, fach: str = "Deutsch",
                 **buchreihe) -> object:
    return seiten.post("/api/buchplanung/buch/neu", json={
        "schuljahr": "2026/2027", "isbn": isbn, "fach": fach,
        "zeilen": [{"jahrgang": 7, "eingefuehrt_ab": "2027/2028"}],
        "buchreihe": {**_buchreihe("Terra 5/6", "Klett", 25.0), **buchreihe},
        "mtime": mtime,
    })


def test_fachseite_bietet_buch_hinzufuegen_mit_vorschlaegen_aus_anderen_faechern(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert 'data-planung="buch-neu"' in text
    vorlage = text.split('id="planung-neu-vorlage"')[1].split("</template>")[0]
    # Dasselbe Menü, aber die ISBN ist frei und schlägt vor.
    isbn_feld = vorlage.split('data-buchreihe-feld="isbn"')[1].split(">")[0]
    assert "disabled" not in isbn_feld
    assert 'data-vorschlag="isbn"' in isbn_feld
    assert 'data-vorschlag="titel"' in vorlage
    assert "Rücklage" not in vorlage
    vorschlaege = json.loads(text.split('id="planung-buecher">')[1].split("</script>")[0])
    isbns = {buch["isbn"] for buch in vorschlaege}
    # Die Bücher anderer Fächer (auch des Vorjahrs), nicht das eigene.
    assert isbns == {TERRA, ALT, KAUF}
    terra = next(buch for buch in vorschlaege if buch["isbn"] == TERRA)
    assert terra["titel"] == "Terra 5/6"
    assert terra["faecher"] == ["Erdkunde", "Politik"]
    assert terra["neupreis"] == 25.0

    # Nur in der Fach-Ansicht, und erst mit Datei.
    assert 'data-planung="buch-neu"' not in seiten.get("/buecherliste/verlag/Klett").text


def test_ein_hinzugefuegtes_buch_steht_danach_in_der_liste(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = _hinzufuegen(seiten, abgeglichen["mtime"], "978-3-12-100056-2")
    assert antwort.status_code == 200, antwort.text

    text = seiten.get("/buecherliste/fach/Deutsch").text
    zeile = text.split(f'<tr data-isbn="{TERRA}"')[1].split("</tr>")[0]
    assert "Terra 5/6" in zeile
    assert "7 (ab Einführung2027/2028offen)" in _ohne_tags(zeile)
    assert 'data-planung="aufklappen"' in zeile
    # Und es lässt sich öffnen wie jede andere Zeile.
    assert f'data-isbn="{TERRA}" data-fach="Deutsch"' in text
    # Aus den Vorschlägen ist es verschwunden.
    vorschlaege = json.loads(text.split('id="planung-buecher">')[1].split("</script>")[0])
    assert TERRA not in {buch["isbn"] for buch in vorschlaege}
    # In Erdkunde bleibt alles, wie es war.
    assert "7 (ab" not in _ohne_tags(seiten.get("/buecherliste/fach/Erdkunde").text)


def test_eine_neue_isbn_steht_ohne_zusatz_in_der_liste_und_bleibt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = _hinzufuegen(seiten, abgeglichen["mtime"], NEU, titel="Neues Deutschbuch 7",
                         verlag="Cornelsen").json()
    assert any(b["isbn"] == NEU for b in stand["planung"]["buecher"])

    text = seiten.get("/buecherliste/fach/Deutsch").text
    zeile = text.split(f'<tr data-isbn="{NEU}"')[1].split("</tr>")[0]
    assert "Neues Deutschbuch 7" in zeile
    # Noch nicht in IServ, aber nicht dieses Jahr eingeführt: ein Buch, das wohl
    # noch kommt - kein Zusatz „nicht in IServ“ an der Zeile.
    assert "nicht in IServ" not in zeile
    assert "Dieses Buch steht nicht in IServ" in text

    neu = seiten.post("/api/buchplanung/abgleich", json={"schuljahr": "2026/2027"}).json()
    assert any(b["isbn"] == NEU for b in neu["planung"]["buecher"])
    assert not neu["planung"]["warnungen"]


def test_hinzufuegen_meldet_fehler_als_satz(seiten: TestClient, abgeglichen: dict) -> None:
    antwort = _hinzufuegen(seiten, abgeglichen["mtime"], DEUTSCH)
    assert antwort.status_code == 400
    assert "gehört schon zum Fach Deutsch" in antwort.json()["fehler"]

    antwort = _hinzufuegen(seiten, abgeglichen["mtime"], "12345")
    assert antwort.status_code == 400
    assert "keine gültige ISBN" in antwort.json()["fehler"]


def test_hinzufuegen_mit_veralteter_mtime_ist_409(seiten: TestClient, abgeglichen: dict) -> None:
    assert _hinzufuegen(seiten, abgeglichen["mtime"], TERRA).status_code == 200
    assert _hinzufuegen(seiten, abgeglichen["mtime"], NEU).status_code == 409


def test_das_menue_heisst_wie_in_iserv_und_fragt_nach_leihbar(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    vorlage = text.split(f'data-isbn="{DEUTSCH}" data-fach="Deutsch"')[1].split("</template>")[0]
    assert "Buchreihe bearbeiten" in vorlage
    # „Leihbar“ steht nicht bei der Buchreihe, sondern je Zeile - als Spalte
    # hinter dem Jahrgang.
    assert 'data-buchreihe-feld="leihbar"' not in vorlage
    assert vorlage.index("Einführung und Ausmusterung") < vorlage.index("<th>Leihbar</th>") \
        < vorlage.index("Einführung<br>zum Schuljahr")
    zeile = vorlage.split("<tbody data-planung-zeile")[1].split("</tbody>")[0]
    leihbar = zeile.split('data-planung-feld="leihbar"')[1].split(">")[0]
    assert "checked" in leihbar and "disabled" not in leihbar
    assert 'data-bisher-ab=""' in zeile and "data-alt" in zeile
    neu = text.split('id="planung-neu-vorlage"')[1].split("</template>")[0]
    assert "Buchreihe hinzufügen" in neu
    assert "<th>Leihbar</th>" in neu and 'data-buchreihe-feld="leihbar"' not in neu
    leer = text.split('id="planung-leerzeile"')[1].split("</template>")[0]
    assert 'data-planung-feld="leihbar"' in leer
    # Das Menü kennt Schuljahr und Vorjahr, um eine Zeile beim Umschalten zu teilen.
    assert 'data-planungsjahr="2026/2027" data-vorjahr="2025/2026"' in text


@pytest.mark.nur_pfad
def test_korrigiertes_leihbar_steht_in_der_liste(seiten: TestClient, abgeglichen: dict) -> None:
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": KAUF, "fach": "Latein",
        "zeilen": [{"jahrgang": 5, "leihbar": True, "bisher_ab": ""}],
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    wb = openpyxl.load_workbook(antwort.json()["datei"])
    assert "leihbar" not in [z.value for z in wb["Buchreihen"][1]]
    text = seiten.get("/buecherliste/fach/Latein").text
    zeile = _zeile_von(text, KAUF)
    # „Leihbar“ hängt am Jahrgang (2026-10-31): laut Datei ist Jg. 5 jetzt
    # leihbar, IServ führt ihn als Kaufbuch. Die Fach-Ansicht zeigt beide
    # Teilzeilen - als Leihbuch fehlt Jg. 5 in IServ, als Kaufbuch steht er
    # dort noch. Das Häkchen selbst bleibt ungefärbt.
    assert 'data-wert="0.5" class="teilzeilen"' in zeile
    # Rot in der einen, blau in der anderen Teilzeile: in IServ ist nur
    # „leihbar“ umzustellen (Entscheidung 2026-11-04).
    umstellen = "Buchreihe ist in Bücherliste für Jahrgang 5 auf leihbar zu setzen"
    assert (f'<span class="markierung markierung-einfuehrung" title="{umstellen}">'
            '5</span>') in zeile
    assert (f'<span class="markierung markierung-ausmusterung" title="{umstellen}">'
            '5</span>') in zeile
    assert "in IServ: nein" not in _vorlage(text, KAUF, "Latein")
    # Die Jahrgangsliste: eine Zeile, nur „leihbar“ ist umzustellen - nur das
    # Häkchen gelb markiert (Strich unten, es gehört der Bücherliste), mit dem
    # Wert der Datei, und der gelbe Strich vorn; das Fach ohne Markierung.
    jahrgang = _zeile_von(seiten.get("/buecherliste/jahrgang/5").text, KAUF)
    assert jahrgang.startswith(' class="strich-gelb">')
    assert "teilzeile" not in jahrgang
    assert '<td class="eigene-schrift" data-wert="Latein">Latein</td>' in jahrgang
    assert (f'<td data-wert="0"><span class="markierung markierung-aenderung" title="{umstellen}\n'
            'In IServ: nicht leihbar"><input type="checkbox" class="nur-lesen" tabindex="-1" '
            'aria-readonly="true" checked aria-label="leihbar"></span></td>') in jahrgang
    assert jahrgang.count("markierung") == 2
    # Jetzt gibt es auch den Rücklage-Block.
    assert "Rücklage für die Fachschaft Latein" in text


def test_leihbar_umschalten_teilt_die_zeile(seiten: TestClient, abgeglichen: dict) -> None:
    """Was das Menü beim Umschalten schickt: die alte Zeile endet mit dem
    Vorjahr, eine neue beginnt. Danach ist die alte gesperrt."""
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "leihbar": True, "ausgemustert_nach": "2025/2026",
                    "bisher_ab": ""},
                   {"jahrgang": 5, "leihbar": False, "eingefuehrt_ab": "2026/2027", "neu": True}],
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    planung = next(b for b in antwort.json()["planung"]["buecher"]
                   if b["isbn"] == DEUTSCH)["planung"]
    assert [(z["jahrgang"], z["leihbar"], z["eingefuehrt_ab"], z["ausgemustert_nach"])
            for z in planung] == [(5, True, "", "2025/2026"), (5, False, "2026/2027", "")]
    vorlage = _deutsch_vorlage(seiten)
    alt, neu = vorlage.split("<tbody data-planung-zeile")[1:3]
    assert "disabled" in alt.split('data-planung-feld="leihbar"')[1].split(">")[0]
    assert 'data-bisher-ab="2026/2027"' in neu and "data-alt" not in neu.split(">")[0]
    # Auf der Seite steht das Buch weiter in Jahrgang 5 - als Kaufbuch. Der
    # Wechsel ist eine Ausmusterung als Leihbuch und eine Einführung als
    # Kaufbuch, je in ihrer Teilzeile; beide sind ganz weg bzw. ganz neu.
    text = seiten.get("/buecherliste/fach/Deutsch").text
    zeile = text.split(f'<tr data-isbn="{DEUTSCH}"')[1].split("</tr>")[0]
    # re.S: ein Tooltip kann mehrere Zeilen haben.
    teile = re.findall(r'<div class="teilzeile([^"]*)"[^>]*>(.*?)</div>', zeile, re.S)
    # Die Jahrgang-Zelle (hinten) trägt zusätzlich ``mit-antrag``: an beiden Jahren hängt ein Kasten.
    assert [klasse for klasse, _ in teile] == [
        " ganz-ausmusterung", " ganz-einfuehrung",
        " ganz-ausmusterung mit-antrag", " ganz-einfuehrung mit-antrag"]
    assert '<span class="schrift-ausmusterung">5</span></span>' in teile[2][1]
    assert '<span class="schrift-einfuehrung">5</span>' in teile[3][1]
    # Die Jahrgangsliste: eine Zeile, das Fach ungefärbt (es wechselt nur
    # „leihbar“), Teilzeilen nur am Häkchen mit ihren Jahreszahlen, hinterlegt
    # wie die Teilzeilen der Fach-Ansicht; das Leihbuch gilt dieses Schuljahr
    # nicht mehr und ist grau. Beide Anträge sind offen: IServ ist noch
    # richtig, gelb ist nichts.
    jahrgang = _zeile_von(seiten.get("/buecherliste/jahrgang/5").text, DEUTSCH)
    assert '<td class="eigene-schrift" data-wert="Deutsch">Deutsch</td>' in jahrgang
    haekchen = re.findall(r'<div class="teilzeile([^"]*)" data-leihbar="(\d)">(.*?)</div>',
                          jahrgang, re.S)
    assert [(klasse, leihbar) for klasse, leihbar, _ in haekchen] == [
        (" ganz-ausmusterung gilt-nicht mit-antrag", "0"), (" ganz-einfuehrung mit-antrag", "1")]
    # Blass ist nur das Häkchen; die Jahre haben die Farbe ihres Ereignisses.
    assert '<span class="zusatzzeile">bis ' in haekchen[0][2]
    assert '<span class="zusatzzeile">ab ' in haekchen[1][2]
    assert '<td data-wert="1" class="teilzeilen mit-jahren">' in jahrgang
    assert "aufgabe-" not in jahrgang
    # Die Änderungsliste führt beides als Antrag.
    liste = seiten.get("/buecherliste/aenderungen").text
    assert liste.count(f'data-isbn="{DEUTSCH}"') == 2
    assert 'data-eingefuehrt-ab="2026/2027"' in liste


@pytest.mark.nur_pfad
def test_gleich_leihbar_anschliessende_zeilen_werden_fortlaufend_gespeichert(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Erst geteilt, dann die neue Zeile von Hand wieder auf leihbar: gespeichert
    wird eine durchgehende Zeile - in der Antwort und in der Datei."""
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "leihbar": True, "ausgemustert_nach": "2025/2026",
                    "bisher_ab": ""},
                   {"jahrgang": 5, "leihbar": True, "eingefuehrt_ab": "2026/2027",
                    "ausgemustert_nach": "2028/2029", "neu": True}],
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    planung = next(b for b in antwort.json()["planung"]["buecher"]
                   if b["isbn"] == DEUTSCH)["planung"]
    assert [(z["leihbar"], z["eingefuehrt_ab"], z["ausgemustert_nach"]) for z in planung] \
        == [(True, "", "2028/2029")]
    ws = openpyxl.load_workbook(antwort.json()["datei"])["Fächer & Jahrgang"]
    assert sum(1 for z in ws.iter_rows(min_row=2, values_only=True) if z[0] == DEUTSCH) == 1


def _deutsch_vorlage(seiten: TestClient) -> str:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    return text.split(f'data-isbn="{DEUTSCH}" data-fach="Deutsch"')[1].split("</template>")[0]


def test_das_menue_fragt_unter_den_preisen_nach_der_bemerkung(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    vorlage = _deutsch_vorlage(seiten)
    assert vorlage.index('data-buchreihe-feld="leihgebuehr"') \
        < vorlage.index('data-buchreihe-feld="bemerkung"') \
        < vorlage.index("Einführung und Ausmusterung")
    neu = seiten.get("/buecherliste/fach/Deutsch").text \
        .split('id="planung-neu-vorlage"')[1].split("</template>")[0]
    assert 'data-buchreihe-feld="bemerkung"' in neu


@pytest.mark.nur_pfad
def test_bemerkung_zum_buch_steht_in_der_datei_und_im_menue(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = _korrigiere_deutsch(seiten, abgeglichen["mtime"], bemerkung="  Neuauflage 2027  ")
    buch = next(b for b in stand["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert buch["bemerkung"] == "Neuauflage 2027"
    wb = openpyxl.load_workbook(stand["datei"])
    ws = wb["Buchreihen"]
    kopf = [zelle.value for zelle in ws[1]]
    zeile = next(z for z in ws.iter_rows(min_row=2, values_only=True)
                 if z[kopf.index("ISBN")] == DEUTSCH)
    assert zeile[kopf.index("Bemerkung")] == "Neuauflage 2027"
    assert ">Neuauflage 2027</textarea>" in _deutsch_vorlage(seiten)

    # Ohne ``bemerkung`` im Körper bleibt sie; leer löscht sie.
    stand = _korrigiere_deutsch(seiten, stand["mtime"])
    assert next(b for b in stand["planung"]["buecher"]
                if b["isbn"] == DEUTSCH)["bemerkung"] == "Neuauflage 2027"
    stand = _korrigiere_deutsch(seiten, stand["mtime"], bemerkung="")
    assert next(b for b in stand["planung"]["buecher"]
                if b["isbn"] == DEUTSCH)["bemerkung"] == ""


def test_bemerkung_zum_buch_uebersteht_den_abgleich(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    _korrigiere_deutsch(seiten, abgeglichen["mtime"], bemerkung="Neuauflage 2027")
    neu = seiten.post("/api/buchplanung/abgleich", json={"schuljahr": "2026/2027"}).json()
    buch = next(b for b in neu["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert buch["bemerkung"] == "Neuauflage 2027"


def test_neues_buch_bringt_seine_bemerkung_mit(seiten: TestClient, abgeglichen: dict) -> None:
    antwort = _hinzufuegen(seiten, abgeglichen["mtime"], NEU, bemerkung="nur Klassensatz")
    assert antwort.status_code == 200, antwort.text
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == NEU)
    assert buch["bemerkung"] == "nur Klassensatz"
    # Und „Buchreihe hinzufügen“ schlägt sie in anderen Fächern mit vor.
    text = seiten.get("/buecherliste/fach/Latein").text
    vorschlaege = json.loads(text.split('id="planung-buecher">')[1].split("</script>")[0])
    assert next(b for b in vorschlaege if b["isbn"] == NEU)["bemerkung"] == "nur Klassensatz"


# ── Die Datei als Soll, IServ als Vergleich ──────────────────────────────────


def _iserv_aendern(monkeypatch: pytest.MonkeyPatch, jahrgang: int,
                   buecher: list[tuple[str, str, list[str], str, float, bool]]) -> None:
    """Ändert, was der Fake für dieses Schuljahr in IServ listet - erst NACH dem Abgleich."""
    monkeypatch.setitem(_BUECHER["2026/2027"], jahrgang, buecher)


def _zeile_von(text: str, isbn: str) -> str:
    return text.split(f'<tr data-isbn="{isbn}"')[1].split("</tr>")[0]


def _ohne_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def _markiert(text: str) -> bool:
    # Erst hinter dem Kopf: dort oben steht die Farblegende mit allen Mustern.
    text = text.split("</header>", 1)[-1]
    # Markiert wird mit Klassen; Feldnamen wie „bemerkung_einfuehrung“ in
    # den Menüs (Feld und Schnappschuss ``data-vorher``) zählen nicht.
    klassen = " ".join(re.findall(r'class="([^"]*)"', text)).split()
    return any(klasse.endswith(art) for klasse in klassen
               for art in ("aenderung", "einfuehrung", "ausmusterung"))


def test_ohne_abweichung_stimmt_die_seite_mit_iserv_ueberein(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert not _markiert(text)
    assert not re.search(r"reihe-(neu|weg)", text)


def test_ein_anderer_preis_in_iserv_wird_markiert_und_die_datei_gezeigt(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _iserv_aendern(monkeypatch, 5, [
        (DEUTSCH, "Deutschbuch 5", ["Deutsch"], "Cornelsen", 24.0, True),
        (KAUF, "Wörterbuch Latein", ["Latein"], "Langenscheidt", 19.9, False)])
    text = seiten.get("/buecherliste/fach/Deutsch").text
    zeile = _zeile_von(text, DEUTSCH)
    assert "22,50" in zeile
    # Titel, Verlag und Preise vergleicht auch die Fach-Ansicht mit IServ: gelb
    # markiert. Ohne Planungsfarbe steht nur der gelbe Strich vorn (2026-10-31).
    # Der Tooltip nennt den bisherigen Wert (Entscheidung 2026-11-04).
    assert ('<span class="markierung markierung-aenderung markierung-oben" title="Bisher: 24,00 €">'
            '22,50&nbsp;€</span>') in zeile
    assert 'class="aufklappbar strich-gelb"' in zeile.split(">")[0]
    assert "--strich" not in zeile.split(">")[0]
    assert "markierung-einfuehrung" not in zeile and "markierung-ausmusterung" not in zeile
    # Graue Hinweiskästen gibt es auf den Bücherlisten nicht.
    assert 'class="hinweis"' not in text

    # Die Übersicht trägt keinen Hinweis auf die Abweichung.
    assert "weicht von IServ ab" not in seiten.get("/buecherliste/fach").text
    # Auch Verlag und Jahrgang zeigen die Datei.
    assert "22,50" in _zeile_von(seiten.get("/buecherliste/verlag/Cornelsen").text, DEUTSCH)
    assert "22,50" in _zeile_von(seiten.get("/buecherliste/jahrgang/5").text, DEUTSCH)


def test_ein_buch_nur_in_iserv_steht_markiert_und_ohne_menue(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    neu = "9783060000012"
    _iserv_aendern(monkeypatch, 5, [*_BUECHER["2026/2027"][5],
                                    (neu, "Deutschbuch 6", ["Deutsch"], "Cornelsen", 23.0, True)])
    text = seiten.get("/buecherliste/fach/Deutsch").text
    # Was nur IServ führt, steht wieder in der Fach-Ansicht (2026-10-31): jedes
    # Feld rot markiert, Jg. 5 nicht durchgestrichen, ohne Planungsmenü.
    zeile = _zeile_von(text, neu)
    # Die Felder nur mit Strich oben (Entscheidung 2026-11-05), im Tooltip
    # dazu, aus welchen Bücherlisten sie zu entfernen ist (2026-11-06).
    rot = ('<span class="markierung markierung-ausmusterung markierung-oben" '
           'title="Buchreihe existiert nur in IServ\n'
           'Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen">')
    assert (f'{rot}Deutschbuch 6</span> <span class="klein grau">nur in IServ</span>') in zeile
    assert f'{rot}Cornelsen</span>' in zeile
    assert f'{rot}<samp>' in zeile
    assert f'{rot}23,00&nbsp;€</span>' in zeile
    # Der Jahrgang je Jahrgang (Variante 2, Entscheidung 2026-11-04), wie die
    # Felder nur mit Strich oben (Entscheidung 2026-11-06).
    assert ('<span class="markierung markierung-ausmusterung markierung-oben" '
            'title="Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen">5</span>') in zeile
    assert "durch" not in zeile
    assert "aufklappbar" not in zeile and "strich" not in zeile.split(">")[0]
    assert f'data-isbn="{neu}" data-fach="Deutsch"' not in text
    # Die Jahrgangsliste wie die Fach-Ansicht: jedes Feld rot, das Fach statt des Jahrgangs.
    zeile = _zeile_von(seiten.get("/buecherliste/jahrgang/5").text, neu)
    assert (f'{rot}Deutschbuch 6</span></span> <span class="klein grau">nur in IServ</span>') in zeile
    assert '<td class="eigene-schrift" data-wert="Deutsch">Deutsch</td>' in zeile
    assert "aufklappbar" not in zeile


def test_ein_aus_iserv_verschwundenes_buch_fehlt_in_iserv(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _iserv_aendern(monkeypatch, 5, [
        (KAUF, "Wörterbuch Latein", ["Latein"], "Langenscheidt", 19.9, False)])
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    # In keiner IServ-Liste mehr, die Buchreihe steht aber im Inventar: nicht
    # die ganze Zeile, nur Jg. 5 ist blau markiert - in die Bücherliste
    # einzutragen (Variante B, Entscheidung 2026-11-04). Die Zuweisung der
    # Buchreihe kennt das Inventar hier nicht: kein Strich oben. Geplant ist
    # nichts, also kein Strich vorn.
    assert "<td>Deutschbuch 5</td>" in zeile
    assert ('<span class="markierung markierung-einfuehrung" title="Buchreihe ist Bücherliste '
            'für Jahrgang 5 hinzuzufügen">5</span>') in zeile
    assert "strich" not in zeile.split(">")[0]
    # Das Menü bleibt: das Buch steht in der Datei.
    assert "aufklappbar" in zeile

    jahrgang = seiten.get("/buecherliste/jahrgang/5").text
    assert "Nicht in IServ" in jahrgang
    fehlend = _zeile_von(jahrgang.split("Nicht in IServ")[1], DEUTSCH)
    # Jedes Feld blau mit Strich unten: in die Bücherliste einzutragen.
    blau = ('<span class="markierung markierung-einfuehrung" title="Buchreihe ist Bücherliste '
            'für Jahrgang 5 hinzuzufügen">')
    assert fehlend.startswith(">")
    assert f"{blau}Deutschbuch 5</span>" in fehlend
    assert ('markierung-oben" title="Fach Deutsch ist der Buchreihe hinzuzufügen">Deutsch</span>'
            in fehlend)

    # Weicht die Datei von der Buchreihe im Inventar ab, ist das Feld gelb, mit
    # dem Titel der Buchreihe im Tooltip.
    _korrigiere_deutsch(seiten, abgeglichen["mtime"], titel="Deutschbuch 5 NRW")
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert ('<span class="markierung markierung-aenderung markierung-oben" title="Bisher: Deutschbuch 5">'
            'Deutschbuch 5 NRW</span>') in zeile


def test_fehlt_der_jahrgang_an_der_buchreihe_ist_er_blau_markiert(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Erst die Buchreihe dem Jahrgang zuweisen, dann in die Bücherliste
    (2026-10-31). Zu viele Jahrgänge an der Buchreihe schaden nicht."""
    monkeypatch.setitem(_BUCHREIHEN, DEUTSCH, [5, 9])
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert "markierung" not in zeile
    monkeypatch.setitem(_BUCHREIHEN, DEUTSCH, [6])
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    # Die Bücherliste führt Jg. 5 schon: nichts markiert - der Strich oben
    # kommt nur zusammen mit dem unten (Entscheidung 2026-11-06).
    assert "markierung" not in zeile


def test_die_buchreihe_eines_buchs_in_keiner_liste_kommt_aus_dem_inventar(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(_BUCHREIHEN, DEUTSCH, [6])
    _iserv_aendern(monkeypatch, 5, [
        (KAUF, "Wörterbuch Latein", ["Latein"], "Langenscheidt", 19.9, False)])
    # Das Inventar kennt Deutschbuch 5 aus dem Vorjahr - zugewiesen nur Jg. 6.
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert ('<span class="markierung markierung-einfuehrung markierung-oben-unten" '
            'title="Jahrgang 5 ist der Buchreihe hinzuzufügen\nBuchreihe ist Bücherliste für '
            'Jahrgang 5 hinzuzufügen">5</span>') in zeile
    # Die Buchreihe gibt es: die Zeile ist nicht ganz blau.
    assert "<td>Deutschbuch 5</td>" in zeile

    # Ist das Inventar nicht zu bekommen, wird die Buchreihe nicht verglichen -
    # und die Zeile gilt als neu: ganz blau.
    def kaputt(self: object, detailed: bool = False) -> list:
        raise RuntimeError("IServ antwortet nicht")
    monkeypatch.setattr(_Serien, "get_all", kaputt)
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert ('title="Buchreihe muss in IServ angelegt werden\nBuchreihe ist Bücherliste für '
            'Jahrgang 5 hinzuzufügen">5</span>') in zeile
    assert ('<span class="markierung markierung-einfuehrung markierung-oben" title="Buchreihe muss in IServ '
            'angelegt werden">Deutschbuch 5</span>') in zeile


def test_eine_neue_reihe_ohne_buchreihe_im_inventar_ist_ganz_blau(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Die ISBN gibt es in IServ gar nicht: einheitlich kräftig blau.

    Deutschbuch 5 aus dem vorigen Test steht dagegen im Inventar und bleibt
    hell blau mit kräftigem Fach und Jahrgang (``reihe-neu``).
    """
    antwort = seiten.post("/api/buchplanung/buch/neu", json={
        "schuljahr": "2026/2027", "isbn": NEU, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "eingefuehrt_ab": "2026/2027"}],
        "buchreihe": _buchreihe("Neues Deutschbuch", "Cornelsen"),
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    # In der Fach-Ansicht: zum ersten Mal überhaupt eingeführt, zum laufenden
    # Schuljahr - die ganze Zeile hinterlegt, die Jahrgangszahl blau. Markiert
    # ist noch nichts: der Antrag ist offen (Entscheidung 2026-11-04).
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, NEU)
    assert ('class="aufklappbar strich ganz-einfuehrung zeilenschrift-einfuehrung" style="--strich: '
            'var(--einfuehrung-strich)"') in zeile.split(">")[0]
    assert "markierung" not in zeile
    # Genehmigt: weil IServ es nicht kennt, ist jedes Feld blau markiert.
    _genehmige(seiten, antwort.json()["mtime"], NEU, "einfuehrung", ("Deutsch", 5))
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, NEU)
    blau = ('<span class="markierung markierung-einfuehrung markierung-oben" '
            'title="Buchreihe muss in IServ angelegt werden">')
    assert f"{blau}Neues Deutschbuch</span>" in zeile
    assert f"{blau}<samp>" in zeile
    # Der Jahrgang: beide Striche, erst die Schrift, dann was in IServ zu tun ist
    # (Variante 2, Entscheidung 2026-11-04).
    assert ('<span class="markierung markierung-einfuehrung markierung-oben-unten" title="'
            'Einführung der Buchreihe in Jahrgang 5\n'
            'Buchreihe muss in IServ angelegt werden\n'
            'Jahrgang 5 ist der Buchreihe hinzuzufügen\n'
            'Buchreihe ist Bücherliste für Jahrgang 5 hinzuzufügen">'
            '<span class="schrift-einfuehrung">5</span></span>') in zeile
    # Die Jahrgangsliste ebenso, das Fach statt des Jahrgangs.
    fehlend = seiten.get("/buecherliste/jahrgang/5").text.split("Nicht in IServ")[1]
    # Die ganze Zeile blau hinterlegt und geschrieben; jedes Feld mit beiden
    # Strichen: die Buchreihe anzulegen, die Bücherliste einzutragen.
    zeile = _zeile_von(fehlend, NEU)
    assert zeile.startswith(' class="strich ganz-einfuehrung zeilenschrift-einfuehrung"')
    anlegen = ('<span class="markierung markierung-einfuehrung markierung-oben-unten" '
               'title="Buchreihe muss in IServ angelegt werden\n'
               'Jahrgang 5 ist der Buchreihe hinzuzufügen\n'
               'Buchreihe ist Bücherliste für Jahrgang 5 hinzuzufügen">')
    assert f"{anlegen}Neues Deutschbuch</span>" in zeile
    assert ('<span class="markierung markierung-einfuehrung markierung-oben" title="'
            'Einführung der Buchreihe in Jahrgang 5\n'
            'Buchreihe muss in IServ angelegt werden">'
            '<span class="schrift-einfuehrung">Deutsch</span></span>') in zeile


def test_fuehrt_iserv_eine_reihe_vor_genehmigter_einfuehrung_ist_sie_ganz_rot(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Die Datei plant das Buch nur mit einer offenen Einführung zu diesem
    Schuljahr, IServ führt es schon: noch nicht eingeführt, also ganz rot, mit
    eigenem Tooltip (Entscheidung 2026-11-05). Genehmigt ist nichts markiert."""
    antwort = seiten.post("/api/buchplanung/buch/neu", json={
        "schuljahr": "2026/2027", "isbn": NEU, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "eingefuehrt_ab": "2026/2027", "leihbar": True}],
        "buchreihe": _buchreihe("Neues Deutschbuch", "Cornelsen"),
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    _iserv_aendern(monkeypatch, 5, [*_BUECHER["2026/2027"][5],
                                    (NEU, "Neues Deutschbuch", ["Deutsch"], "Cornelsen", 22.5, True)])
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, NEU)
    # Eine offene Einführung hält den Strich oben nicht auf (2026-11-06): nur
    # eine genehmigte zählt.
    rot = ('<span class="markierung markierung-ausmusterung markierung-oben-unten" '
           'title="IServ führt Buchreihe bereits, obwohl die Einführung noch nicht genehmigt ist.">')
    assert f"{rot}Neues Deutschbuch</span>" in zeile
    assert "nur in IServ" not in zeile
    assert ('<span class="markierung markierung-ausmusterung markierung-oben-unten" '
            'title="Einführung der Buchreihe in Jahrgang 5 beantragt\nBuchreihe ist aus '
            'Bücherliste für Jahrgang 5 zu entfernen"><span class="schrift-einfuehrung">5'
            '</span></span>') in zeile
    _genehmige(seiten, antwort.json()["mtime"], NEU, "einfuehrung", ("Deutsch", 5))
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, NEU)
    assert "markierung-ausmusterung" not in zeile and "noch nicht genehmigt" not in zeile


def test_ein_zusaetzlicher_jahrgang_in_iserv_markiert_die_jahrgangsspalte(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _iserv_aendern(monkeypatch, 6, [*_BUECHER["2026/2027"][6],
                                    (DEUTSCH, "Deutschbuch 5", ["Deutsch"], "Cornelsen", 22.5, True)])
    # Geplant ist nichts (kein Strich); Jg. 6 steht nur in IServ: rot
    # markiert, nicht durchgestrichen.
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert "strich" not in zeile.split(">")[0]
    # Jeder Jahrgang einzeln, mit seinen Schriftfarben - so ordnet
    # static/sortieren.js ihn um und setzt den Strich vorn (2026-11-06).
    assert ('<td data-wert="5,6" class="eigene-schrift"><span class="jahrgangswerte">'
            '<span class="jahrgangswert" data-jahrgang="5" data-farben="">5</span>, '
            '<span class="jahrgangswert" data-jahrgang="6" data-farben="">'
            '<span class="markierung markierung-ausmusterung" '
            'title="Buchreihe ist aus Bücherliste für Jahrgang 6 zu entfernen">6</span>') \
        in zeile
    # Auf der Jahrgangsseite ist jedes Feld rot markiert, oben und unten: in
    # diese Liste kommt das Buch nicht zurück.
    zeile = _zeile_von(seiten.get("/buecherliste/jahrgang/6").text, DEUTSCH)
    assert zeile.startswith(">")
    rot = ('<span class="markierung markierung-ausmusterung markierung-oben-unten" '
           'title="Buchreihe ist aus Bücherliste für Jahrgang 6 zu entfernen">')
    assert '<td class="eigene-schrift" data-wert="Deutsch">Deutsch</td>' in zeile
    assert f"{rot}Cornelsen</span>" in zeile


def test_eine_eingefuehrte_planung_gleicht_iserv(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Eingeführt ab diesem Schuljahr heißt: laut Datei dieses Jahr da."""
    mtime = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5}, {"jahrgang": 6, "eingefuehrt_ab": "2026/2027", "leihbar": True}],
        "mtime": abgeglichen["mtime"],
    }).json()["mtime"]
    _iserv_aendern(monkeypatch, 6, [*_BUECHER["2026/2027"][6],
                                    (DEUTSCH, "Deutschbuch 5", ["Deutsch"], "Cornelsen", 22.5, True)])
    # In der Fach-Ansicht ist es eine Einführung zum laufenden Schuljahr,
    # blau geschrieben. Solange sie nicht genehmigt ist, ist Jg. 6 noch nicht
    # eingeführt: IServ ist vorgeprescht - rot markiert (Entscheidung 2026-11-05).
    # Die Jahrgangsliste: blau geschrieben - neu in Jg. 6, die Buchreihe gibt es -,
    # jedes Feld rot markiert: aus der Liste zu entfernen.
    jahrgang = _zeile_von(seiten.get("/buecherliste/jahrgang/6").text, DEUTSCH)
    assert jahrgang.startswith(' class="strich zeilenschrift-einfuehrung"')
    assert ('<span title="Einführung der Buchreihe in Jahrgang 6 beantragt">'
            '<span class="schrift-einfuehrung">Deutsch</span></span>') in jahrgang
    assert ('<span class="markierung markierung-ausmusterung markierung-oben-unten" '
            'title="Buchreihe ist aus Bücherliste für Jahrgang 6 zu entfernen">'
            'Deutschbuch 5</span>') in jahrgang
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert ('<span class="markierung markierung-ausmusterung" title="Einführung der '
            'Buchreihe in Jahrgang 6 beantragt\nBuchreihe ist aus Bücherliste für '
            'Jahrgang 6 zu entfernen"><span class="schrift-einfuehrung">6</span>') \
        in zeile
    assert 'style="--strich: var(--einfuehrung-strich)"' in zeile.split(">")[0]
    # Genehmigt: IServ ist schon nachgezogen, ohne Markierung.
    _genehmige(seiten, mtime, DEUTSCH, "einfuehrung", ("Deutsch", 6))
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert '<span class="schrift-einfuehrung">6</span>' in zeile
    assert "markierung" not in zeile
    jahrgang = _zeile_von(seiten.get("/buecherliste/jahrgang/6").text, DEUTSCH)
    assert '<span class="schrift-einfuehrung">Deutsch</span>' in jahrgang
    assert "markierung" not in jahrgang


def test_der_abgleich_zieht_die_datei_nicht_auf_iserv_nach(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _iserv_aendern(monkeypatch, 5, [
        (DEUTSCH, "Deutschbuch 5", ["Deutsch"], "Cornelsen", 24.0, True),
        (KAUF, "Wörterbuch Latein", ["Latein"], "Langenscheidt", 19.9, False)])
    assert seiten.post("/api/buchplanung/abgleich", json={}).status_code == 200
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert "22,50" in zeile and "Bisher: 24,00 €" in zeile



class _Zellen(HTMLParser):
    """Zählt je Tabelle die Spaltenköpfe und je Zeile die Zellen."""

    def __init__(self) -> None:
        super().__init__()
        self.tabellen: list[tuple[list[int], list[tuple[str | None, int]]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.tabellen.append(([0], []))
        elif not self.tabellen:
            return
        elif tag == "th":
            self.tabellen[-1][0][0] += 1
        elif tag == "tr":
            self.tabellen[-1][1].append((dict(attrs).get("data-isbn"), 0))
        elif tag == "td":
            isbn, anzahl = self.tabellen[-1][1][-1]
            self.tabellen[-1][1][-1] = (isbn, anzahl + 1)


@pytest.mark.parametrize("ansicht", ["fach/Deutsch", "verlag/Cornelsen", "jahrgang/5"])
def test_markierte_zeilen_haben_alle_zellen(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch, ansicht: str,
) -> None:
    """Eine markierte Zelle darf ihre Nachbarn nicht verschlucken: ``<tdclass=…>``
    ist für den Browser keine Zelle, und alles dahinter rückt eine Spalte vor."""
    _iserv_aendern(monkeypatch, 5, [
        (DEUTSCH, "Deutschbuch 5 (alt)", ["Deutsch"], "Cornelsen", 24.0, False),
        (KAUF, "Wörterbuch Latein", ["Latein"], "Langenscheidt", 19.9, False)])
    text = seiten.get(f"/buecherliste/{ansicht}").text
    assert "<tdclass" not in text
    zellen = _Zellen()
    # Ohne „Fächer bearbeiten“: dessen Tabellen haben zweizeilige Köpfe.
    zellen.feed(re.sub(r'<dialog id="faecher-menue".*?</dialog>', "", text, flags=re.DOTALL))
    for (koepfe,), zeilen in zellen.tabellen:
        for isbn, anzahl in zeilen:
            assert anzahl in (0, koepfe), f"{isbn}: {anzahl} Zellen, {koepfe} Spalten"


# ── Die Änderungsliste ───────────────────────────────────────────────────────


def _mit_einfuehrung(seiten: TestClient, abgeglichen: dict) -> dict:
    """Nach dem Abgleich: eine Einführung zu den Ausmusterungen des Vorjahrs."""
    antwort = seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "eingefuehrt_ab": "2027/2028", "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    return antwort.json()


def test_die_aenderungsliste_zeigt_einfuehrungen_und_ausmusterungen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    _mit_einfuehrung(seiten, abgeglichen)
    text = seiten.get("/buecherliste/aenderungen").text
    assert 'href="/buecherliste/aenderungen"' in text
    assert 'data-schuljahr="2026/2027"' in text
    # Kürzel und Datum kommen aus der Anmeldung, nicht aus einem Feld.
    assert 'id="antrag-kuerzel"' not in text
    # Deutsch 7 ab 2027/2028, und aus dem Abgleich: Chemie 9, Erdkunde 5, Politik 5
    # nach 2025/2026 - je eine Jahrgangszeile und ein Buchmenü.
    assert text.count('class="kasten einfuehrung"') == 1
    assert text.count('class="kasten ausmusterung"') == 2
    # Chemie heute steht danach in keiner Liste mehr: kräftiger gefärbt.
    # Terra bleibt in Jahrgang 6, das Deutschbuch steht schon in Jahrgang 5.
    assert text.count('class="kasten ausmusterung ganz"') == 1
    assert "ganz weg, steht danach in keiner Bücherliste mehr" in text
    assert "bleibt in der Bücherliste Erdkunde 6; Politik 6 (kein Antrag)" in text
    assert "steht schon in der Bücherliste Deutsch 5" in text
    assert "ganz neu: <b>0</b>" in text and "ganz weg: <b>1</b>" in text
    assert text.count('<template id="antrag-') == 4
    assert "ab 2027/28" in text and "bis 2025/26" in text
    assert 'data-ergebnis="genehmigt"' in text and 'data-ergebnis="abgelehnt"' in text
    # Deutsch 7 kommt ohne Vorgänger, Chemie heute geht ersatzlos.
    assert "kein Vorgänger" in text and "kein Nachfolger" in text
    assert '<script src="/static/mittelspalte.js"></script>' in text


class _Raster(HTMLParser):
    """Je Gruppe der Änderungsliste: Fach, Zeilen und ihre Zellen mit rowspan, Stufe und Titel."""

    def __init__(self) -> None:
        super().__init__()
        self.faecher: list[str] = []
        self.gruppen: list[dict] = []
        self._zelle: dict | None = None
        self._in_gruppe = False

    def handle_starttag(self, tag, attrs):
        werte = dict(attrs)
        klasse = (werte.get("class") or "").split()
        if tag == "tbody" and "aenderungen-fach" in klasse:
            self.faecher.append(werte["data-fach"])
        elif tag == "tbody" and "aenderungen-gruppe" in klasse:
            self._in_gruppe = True
            self.gruppen.append({"fach": werte["data-fach"], "partner": werte["data-partner"],
                                 "zeilen": []})
        elif tag == "tr" and self._in_gruppe:
            self.gruppen[-1]["zeilen"].append([])
        elif tag == "td" and self._in_gruppe:
            self._zelle = {"klasse": klasse, "rowspan": int(werte.get("rowspan", 1)),
                           "titel": False, "stufe": None}
            self.gruppen[-1]["zeilen"][-1].append(self._zelle)
        elif tag == "div" and self._zelle is not None and "kasten" in klasse:
            self._zelle["stufe"] = int(werte["style"].split(":")[1])
        elif tag == "span" and self._zelle is not None and "titel" in klasse:
            self._zelle["titel"] = True

    def handle_endtag(self, tag):
        if tag == "td":
            self._zelle = None
        elif tag == "tbody":
            self._in_gruppe = False


def test_die_aenderungsliste_stellt_jahrgaenge_eines_buchs_untereinander(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = _mit_einfuehrung(seiten, abgeglichen)
    antwort = seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 8,
        "eingefuehrt_ab": "2027/2028", "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    sammler = _Raster()
    sammler.feed(seiten.get("/buecherliste/aenderungen").text)
    # Terra 5/6 gehört zu Erdkunde und Politik und steht unter beiden.
    assert sammler.faecher == ["Chemie", "Deutsch", "Erdkunde", "Politik"]
    deutsch = [g for g in sammler.gruppen if g["fach"] == "Deutsch"]
    # Jg. 7 und 8 je eine Gruppe; Jg. 7 hat den Titel, Jg. 8 nur die Zeile.
    assert len(deutsch) == 2
    rechts = [g["zeilen"][0][-1] for g in deutsch]
    assert [z["titel"] for z in rechts] == [True, False]
    # Jg. 8 hängt am Kasten darüber: kein Spalt, also keine Einrückung.
    assert "anfang" not in rechts[1]["klasse"] and rechts[1]["stufe"] == 0


def test_die_kuerzere_seite_eines_abschnitts_reicht_bis_unten(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Chemie heute 9 geht, zwei Bücher kommen: der alte Kasten ist so hoch wie beide."""
    mtime = abgeglichen["mtime"]
    for isbn, titel, leihbar in ((NEU, "Elemente Chemie", True), (KAUF, "Arbeitsheft Chemie", False)):
        antwort = seiten.post("/api/buchplanung/buch/neu", json={
            "schuljahr": "2026/2027", "isbn": isbn, "fach": "Chemie",
            "zeilen": [{"jahrgang": 9, "eingefuehrt_ab": "2026/2027", "leihbar": leihbar}],
            "buchreihe": _buchreihe(titel, "Klett"),
            "mtime": mtime,
        })
        assert antwort.status_code == 200, antwort.text
        mtime = antwort.json()["mtime"]
    text = seiten.get("/buecherliste/aenderungen").text
    sammler = _Raster()
    sammler.feed(text)
    (chemie,) = [g for g in sammler.gruppen if g["fach"] == "Chemie"]
    assert chemie["partner"] == "ja"
    # Titelzeile und Jahrgangszeile je neues Buch: vier Zeilen, links eine
    # gestreckte Zelle, in der Mitte der Jahrgang als Paar.
    erste = chemie["zeilen"][0]
    assert [(z["klasse"][0], z["rowspan"]) for z in erste] == [("r", 4), ("mitte-wert", 4), ("r", 2)]
    assert "paar" in erste[1]["klasse"]
    tabelle = text.split('id="aenderungen"')[1].split("</table>")[0]
    assert tabelle.index("Elemente Chemie") < tabelle.index("Arbeitsheft Chemie")
    menue = next(teil for teil in text.split("<template ")[1:] if "Chemie heute 9" in
                 teil.split("modal-title")[1][:80])
    assert "Ersetzt durch" in menue
    assert "Elemente Chemie" in menue and "Arbeitsheft Chemie" in menue


def test_die_koepfe_jahrgang_und_jahr_stellen_die_sortierung_um(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    _mit_einfuehrung(seiten, abgeglichen)

    def koepfe(text: str) -> dict[str, tuple[bool, str, str]]:
        return {m[1]: (bool(m[0]), m[2], m[3]) for m in re.findall(
            r'class="sortknopf( vorn)?" href="\?sortierung=([^"]*)" data-sorte="(\w+)"\s+'
            r'data-richtung="(\w+)"', text) for m in [(m[0], m[2], m[1], m[3])]}

    standard = koepfe(seiten.get("/buecherliste/aenderungen").text)
    # Jahrgang vorn und aufsteigend; ein Klick darauf dreht ihn, einer auf Jahr stellt Jahr vor.
    assert standard == {"jg": (True, "jg-ab,wechsel", "auf"), "wechsel": (False, "wechsel,jg", "auf")}
    nach_jahr = koepfe(seiten.get("/buecherliste/aenderungen?sortierung=wechsel-ab").text)
    assert nach_jahr["wechsel"] == (True, "wechsel,jg", "ab") and not nach_jahr["jg"][0]
    # Was die Seite nicht kennt, ist die Standardreihenfolge.
    assert koepfe(seiten.get("/buecherliste/aenderungen?sortierung=quatsch").text) == standard


def test_die_aenderungsliste_ohne_anmeldung_zeigt_einen_hinweis(seiten: TestClient) -> None:
    antwort = seiten.get("/buecherliste/aenderungen")
    assert antwort.status_code == 401
    assert "Nicht angemeldet" in antwort.text


def test_die_aenderungsliste_ohne_datei_bietet_das_anlegen_an(seiten: TestClient) -> None:
    _anmelden(seiten)
    text = seiten.get("/buecherliste/aenderungen").text
    assert 'data-menue="anlegen-menue"' in text
    assert "<table" not in text


def test_ein_antrag_wird_genehmigt_und_zurueckgesetzt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = _mit_einfuehrung(seiten, abgeglichen)
    # Ein Kürzel oder Datum aus dem Browser zählt nicht: entschieden wird mit
    # dem Namen der Anmeldung und dem heutigen Tag.
    antwort = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "art": "einfuehrung", "ergebnis": "genehmigt", "kuerzel": "MÜ",
        "datum": "2026-09-30", "begruendung": "neuer Lehrplan", "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    heute = date.today()
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    zeile = next(z for z in buch["planung"] if z["jahrgang"] == 7)
    assert zeile["antrag_einfuehrung"] == {
        "ergebnis": "genehmigt", "signatur": "b.lehrer", "datum": heute.isoformat(),
        "begruendung": "neuer Lehrplan"}
    # Jeder Antrag hat seine eigene Begründung (2026-11-06).
    assert zeile["antrag_ausmusterung"]["ergebnis"] == "offen"
    assert zeile["antrag_ausmusterung"]["begruendung"] == ""

    text = seiten.get("/buecherliste/aenderungen").text
    assert 'data-status="genehmigt"' in text and "neuer Lehrplan" in text
    assert f"b.lehrer, {heute:%d.%m.%Y}" in text
    # Das Planungsmenü zeigt die Entscheidung unter der Zeile, nur zum Lesen -
    # jeder Teil in seiner Spalte, damit er in allen Zeilen bündig beginnt.
    menue = " ".join(_vorlage(seiten.get("/buecherliste/fach/Deutsch").text,
                              DEUTSCH, "Deutsch").split())
    assert ('<tr class="planung-entscheidung"><td colspan="7"><div class="entscheidungen"> '
            '<div class="entscheidung entscheidung-genehmigt" data-art="einfuehrung">'
            '<span>Einführung</span>'
            '<span><span class="label label-success">genehmigt</span></span>'
            f'<span>am {heute:%d.%m.%Y}</span><span>durch b.lehrer</span>'
            '<span>Begründung:</span><span>neuer Lehrplan</span></div> </div></td></tr>') in menue

    zurueck = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "art": "einfuehrung", "ergebnis": "", "mtime": antwort.json()["mtime"],
    })
    assert zurueck.status_code == 200, zurueck.text
    buch = next(b for b in zurueck.json()["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    zeile = next(z for z in buch["planung"] if z["jahrgang"] == 7)
    assert zeile["antrag_einfuehrung"]["ergebnis"] == "offen"
    assert zeile["antrag_einfuehrung"]["begruendung"] == "neuer Lehrplan"
    # Offen, aber begründet: das Menü zeigt die Begründung ohne Entscheidung.
    menue = " ".join(_vorlage(seiten.get("/buecherliste/fach/Deutsch").text,
                              DEUTSCH, "Deutsch").split())
    assert ('<div class="entscheidung entscheidung-offen" data-art="einfuehrung">'
            '<span>Einführung</span>'
            '<span></span><span></span><span></span>'
            '<span>Begründung:</span><span>neuer Lehrplan</span></div>') in menue


def test_ein_antrag_ohne_anmeldung_wird_nicht_entschieden(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = _mit_einfuehrung(seiten, abgeglichen)
    assert seiten.delete("/api/anmeldung").status_code == 200
    for ergebnis in ("genehmigt", "abgelehnt"):
        antwort = seiten.post("/api/buchplanung/antrag", json={
            "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
            "art": "einfuehrung", "ergebnis": ergebnis, "mtime": stand["mtime"],
        })
        assert antwort.status_code == 401
        assert "angemeldet" in antwort.json()["fehler"]
    # Eine Begründung allein braucht keinen Namen.
    antwort = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "art": "einfuehrung", "begruendung": "später", "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text


def test_ein_antrag_auf_eine_alte_fassung_ist_409(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    _mit_einfuehrung(seiten, abgeglichen)
    antwort = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "art": "einfuehrung", "ergebnis": "genehmigt", "kuerzel": "MÜ",
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 409


# ── Entscheidungen 2026-10-10 ────────────────────────────────────────────────

def _vorlage(text: str, isbn: str, fach: str) -> str:
    """Das gerenderte Planungsmenü eines Buchs in einem Fach."""
    kopf = f'<template class="planung-vorlage" data-isbn="{isbn}" data-fach="{fach}"'
    return text.split(kopf)[1].split("</template>")[0]


def test_ein_nach_dem_vorjahr_ausgemustertes_kaufbuch_steht_mit_menue_in_der_liste(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Terra in Erdkunde als Kaufbuch nach dem Vorjahr ausgemustert (2026-11-04).

    Es steht in der Liste, rot und durchgestrichen, mit Menü. IServ führt es
    dort noch als Leihbuch in Jg. 6: das ist rot markiert. „nur in IServ“
    steht nicht dabei - die Datei kennt die ISBN.

    Politik führt Terra genauso: IServ kennt „leihbar“ nur je Jahrgang, nicht
    je Fach (Entscheidung 2026-11-06) - ein Leihbuch in Politik hielte den
    Leihbuch-Eintrag in Jg. 6 auch für Erdkunde.
    """
    mtime = abgeglichen["mtime"]
    for fach in ("Politik", "Erdkunde"):
        antwort = seiten.post("/api/buchplanung/buch", json={
            "schuljahr": "2026/2027", "isbn": TERRA, "fach": fach,
            "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026", "leihbar": False},
                       {"jahrgang": 6, "ausgemustert_nach": "2025/2026", "leihbar": False}],
            "mtime": mtime,
        })
        assert antwort.status_code == 200, antwort.text
        mtime = antwort.json()["mtime"]
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    zeile = _zeile_von(text, TERRA)
    assert "nur in IServ</span>" not in zeile
    assert "aufklappbar" in zeile.split(">")[0]
    teile = re.findall(r'<div class="teilzeile([^"]*)"[^>]*>(.*?)</div>', zeile, re.S)
    # Oben die Teilzeile mit den kleineren Jahrgängen (Kaufbuch 5, 6), darunter das,
    # was nur IServ als Leihbuch führt (6). Jeder Jahrgang der Datei wird in
    # jedem Fach ausgemustert: die ganze Zeile ist rot hinterlegt.
    assert "ganz-ausmusterung" in zeile.split(">")[0]
    assert [klasse for klasse, _ in teile] == ["", "", " mit-antrag", ""]
    # Solange die Ausmusterung nicht genehmigt ist, läuft Terra als Kaufbuch
    # noch (Entscheidung 2026-11-05): in IServ ist Jg. 6 nur auf „nicht
    # leihbar“ zu stellen.
    assert ('<span class="markierung markierung-ausmusterung" title="Buchreihe ist in '
            'Bücherliste für Jahrgang 6 auf nicht leihbar zu setzen">6</span>') in teile[3][1]
    assert _ohne_tags(teile[2][1]) == (
        "5 (bis Ausmusterung2025/2026offen), 6 (bis Ausmusterung2025/2026offen)")
    # Genehmigt (in beiden Fächern): IServ hat den Leihbuch-Jahrgang zu
    # entfernen, und weil die Buchreihe ganz geht, mit Strich oben.
    _genehmige(seiten, antwort.json()["mtime"], TERRA, "ausmusterung",
               ("Erdkunde", 5), ("Erdkunde", 6), ("Politik", 5), ("Politik", 6))
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Erdkunde").text, TERRA)
    teile = re.findall(r'<div class="teilzeile([^"]*)"[^>]*>(.*?)</div>', zeile, re.S)
    assert ('<span class="markierung markierung-ausmusterung markierung-oben-unten" '
            'title="Buchreihe ist aus Bücherliste für Jahrgang 6 zu entfernen">6</span>') \
        in teile[3][1]


def test_ausgemustert_ist_im_menue_rot(seiten: TestClient, abgeglichen: dict) -> None:
    _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde")
    menue = _vorlage(seiten.get("/buecherliste/fach/Erdkunde").text, TERRA, "Erdkunde")
    assert '<span class="label label-danger">ausgemustert</span>' in menue


def test_genehmigte_zeilen_sind_in_der_farbe_ihres_status_hinterlegt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = _mit_einfuehrung(seiten, abgeglichen)

    def zeile_ab(ab: str) -> str:
        menue = _vorlage(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH, "Deutsch")
        treffer = re.search(rf'<tbody data-planung-zeile data-bisher-jahrgang="\d+"\s+'
                            rf'data-bisher-ab="{re.escape(ab)}"\s+class="([^"]*)"', menue)
        assert treffer, menue
        return treffer.group(1)

    # Ohne Antrag ist nichts offen: ganz hinterlegt. Die offene Einführung weiß.
    assert zeile_ab("") == "status-im-einsatz oben-genehmigt unten-genehmigt"
    assert zeile_ab("2027/2028") == "status-geplant oben-offen unten-offen"

    antwort = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "art": "einfuehrung", "ergebnis": "abgelehnt", "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    assert zeile_ab("2027/2028") == "status-geplant oben-abgelehnt unten-abgelehnt abgelehnt"

    antwort = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "art": "einfuehrung", "ergebnis": "genehmigt", "mtime": antwort.json()["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    assert zeile_ab("2027/2028") == "status-geplant oben-genehmigt unten-genehmigt"


def test_eine_zeile_mit_zwei_antraegen_ist_halb_halb(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Oben die Einführung, unten die Ausmusterung - je nach ihrer Entscheidung."""
    stand = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "bisher_ab": ""},
                   {"jahrgang": 8, "eingefuehrt_ab": "2027/2028",
                    "ausgemustert_nach": "2028/2029", "neu": True}],
        "mtime": abgeglichen["mtime"],
    }).json()
    for art, ergebnis in (("einfuehrung", "genehmigt"), ("ausmusterung", "abgelehnt")):
        stand = seiten.post("/api/buchplanung/antrag", json={
            "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 8,
            "art": art, "ergebnis": ergebnis, "mtime": stand["mtime"],
        }).json()
    menue = " ".join(_vorlage(seiten.get("/buecherliste/fach/Deutsch").text,
                              DEUTSCH, "Deutsch").split())
    assert 'class="status-geplant oben-genehmigt unten-abgelehnt abgelehnt"' in menue
    assert "<span>Einführung</span><span><span" in menue and "<span>Ausmusterung</span><span><span" in menue


def test_liste_bestaetigen_braucht_ein_datum(seiten: TestClient, abgeglichen: dict) -> None:
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC",
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 400
    assert antwort.json()["fehler"] == "Bitte das Datum der Bestätigung eintragen."
    # Zurücknehmen geht ohne.
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "",
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    assert 'id="bestaetigen-datum" data-planung-feld="datum"' in seiten.get(
        "/buecherliste/fach/Deutsch").text


def test_liste_mit_offenem_antrag_laesst_sich_nicht_bestaetigen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    stand = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026"}],
        "mtime": abgeglichen["mtime"],
    }).json()
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-09-03",
        "mtime": stand["mtime"],
    })
    assert antwort.status_code == 400
    assert "1 Antrag ausstehend" in antwort.json()["fehler"]
    # Übersicht und Kopf zeigen den Stand; der Knopf ist grau und sagt warum.
    assert '<span class="label label-danger">1 Antrag ausstehend</span>' in seiten.get(
        "/buecherliste/fach").text
    text = seiten.get("/buecherliste/fach/Deutsch").text
    knopf = text.split('data-menue="bestaetigen-menue"')[1].split("</button>")[0]
    assert "disabled" in knopf and 'title="1 Antrag noch nicht entschieden"' in knopf


def test_antraege_zeigen_null_euro_als_betrag(seiten: TestClient, abgeglichen: dict) -> None:
    stand = _mit_einfuehrung(seiten, abgeglichen)
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [z for z in (
            {"jahrgang": p["jahrgang"], "eingefuehrt_ab": p["eingefuehrt_ab"] or "",
             "ausgemustert_nach": p["ausgemustert_nach"] or "", "leihbar": p["leihbar"],
             "bisher_ab": p["eingefuehrt_ab"] or ""}
            for b in stand["planung"]["buecher"] if b["isbn"] == DEUTSCH
            for p in b["planung"] if p["fach"] == "Deutsch")],
        "buchreihe": {"titel": "Deutschbuch", "verlag": "Cornelsen",
                      "neupreis": 0, "leihgebuehr": 0},
        "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/aenderungen").text
    assert "<dt>Leihgebühr</dt><dd>0,00 €</dd>" in text
    assert "<dt>Neupreis</dt><dd>0,00 €</dd>" in text


# ── Entscheidungen 2026-10-30: Konflikt je Eintrag ───────────────────────────


def _vorher(text: str, isbn: str, fach: str) -> dict:
    """Der Schnappschuss, den das Menü eines Buchs beim Öffnen gesehen hat."""
    kopf = f'<template class="planung-vorlage" data-isbn="{isbn}" data-fach="{fach}"'
    return json.loads(text.split(kopf)[1].split("data-vorher='")[1].split("'>")[0])


def _menueeintrag(vorher: dict, **zusatz) -> dict:
    """Was das Buchmenü von Deutschbuch 5 unverändert speichern würde."""
    return {
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": z["jahrgang"], "eingefuehrt_ab": z["eingefuehrt_ab"],
                    "ausgemustert_nach": z["ausgemustert_nach"], "leihbar": z["leihbar"],
                    "bemerkung_einfuehrung": z["bemerkung_einfuehrung"],
                    "bemerkung_ausmusterung": z["bemerkung_ausmusterung"],
                    "bisher_ab": z["eingefuehrt_ab"]}
                   for z in vorher["zeilen"].values()],
        "buchreihe": vorher["buchreihe"], "ruecklage": vorher["ruecklage"],
        "vorher": vorher, **zusatz,
    }


def test_das_menue_traegt_den_eintrag_wie_er_in_der_datei_steht(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    vorher = _vorher(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH, "Deutsch")
    assert vorher["buchreihe"]["titel"] == "Deutschbuch 5"
    assert list(vorher["zeilen"]) == ["5|"]
    assert vorher["ruecklage"] == {"anzahl": None, "bemerkung": ""}


def test_eine_aenderung_an_einem_anderen_buch_stoert_nicht(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Die Datei ist inzwischen eine andere (mtime), der Eintrag aber derselbe."""
    vorher = _vorher(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH, "Deutsch")
    anderes = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [{"jahrgang": 5, "bisher_ab": "", "bemerkung_ausmusterung": "neu"},
                   {"jahrgang": 6, "bisher_ab": ""}],
        "mtime": abgeglichen["mtime"],
    })
    assert anderes.status_code == 200, anderes.text
    eintragung = _menueeintrag(vorher, mtime=abgeglichen["mtime"])
    eintragung["buchreihe"] = {**vorher["buchreihe"], "titel": "Deutschbuch 5 neu"}
    antwort = seiten.post("/api/buchplanung/buch", json=eintragung)
    assert antwort.status_code == 200, antwort.text
    buch = next(b for b in antwort.json()["planung"]["buecher"] if b["isbn"] == DEUTSCH)
    assert buch["titel"] == "Deutschbuch 5 neu"


def test_ein_inzwischen_geaenderter_eintrag_ist_409_mit_dem_neuen_stand(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    vorher = _vorher(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH, "Deutsch")
    erst = _menueeintrag(vorher)
    erst["zeilen"][0]["ausgemustert_nach"] = "2028/2029"
    assert seiten.post("/api/buchplanung/buch", json=erst).status_code == 200
    # Ein zweites Menü, mit demselben alten Stand geöffnet, speichert danach.
    zweit = _menueeintrag(vorher)
    zweit["zeilen"][0]["bemerkung_ausmusterung"] = "von mir"
    antwort = seiten.post("/api/buchplanung/buch", json=zweit)
    assert antwort.status_code == 409
    aktuell = antwort.json()["konflikt"]
    assert aktuell["zeilen"]["5|"]["ausgemustert_nach"] == "2028/2029"
    # Mit dem neuen Stand als ``vorher`` geht es durch.
    zweit["vorher"] = aktuell
    zweit["zeilen"][0]["ausgemustert_nach"] = "2028/2029"
    antwort = seiten.post("/api/buchplanung/buch", json=zweit)
    assert antwort.status_code == 200, antwort.text
    zeile = _zeilen(antwort.json(), DEUTSCH, "Deutsch")[5]
    assert (zeile["ausgemustert_nach"], zeile["bemerkung_ausmusterung"]) \
        == ("2028/2029", "von mir")


def test_die_kopfmenues_vergleichen_die_bestaetigung(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    vorher = json.loads(text.split('<dialog id="bestaetigen-menue"')[1]
                        .split("data-vorher='")[1].split("'>")[0])
    assert vorher == {"fach": {"kuerzel": "", "datum": None}}
    bestaetigt = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC",
        "datum": "2026-09-03", "vorher": vorher,
    })
    assert bestaetigt.status_code == 200, bestaetigt.text
    # Wer mit dem alten Stand noch einmal bestätigt, sieht den neuen.
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "XY",
        "datum": "2026-09-04", "vorher": vorher,
    })
    assert antwort.status_code == 409
    assert antwort.json()["konflikt"] == {"fach": {"kuerzel": "ABC", "datum": "2026-09-03"}}


def test_ein_neues_buch_kommt_ohne_mtime_dazu(seiten: TestClient, abgeglichen: dict) -> None:
    """„Buchreihe hinzufügen“ ändert keinen bestehenden Eintrag."""
    seiten.post("/api/buchplanung/planung", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 5,
        "bemerkung_einfuehrung": "derweil", "mtime": abgeglichen["mtime"],
    })
    antwort = seiten.post("/api/buchplanung/buch/neu", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Deutsch", "mtime": None,
        "buchreihe": {"titel": "Terra 5/6", "verlag": "Klett"},
        "zeilen": [{"jahrgang": 7, "eingefuehrt_ab": "2027/2028"}],
    })
    assert antwort.status_code == 200, antwort.text


def test_ein_buch_ohne_isbn_steht_unter_isbn_folgt_bis_sie_nachgetragen_ist(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = _hinzufuegen(seiten, abgeglichen["mtime"], "", titel="Neues Lesebuch")
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Deutsch").text
    zeile = _zeile_von(text, "OHNE-ISBN-1")
    assert "<samp>ISBN folgt</samp>" in zeile
    # Im Menü ist das Feld offen - und leer, bis die ISBN da ist.
    menue = _vorlage(text, "OHNE-ISBN-1", "Deutsch")
    feld = menue.split('data-buchreihe-feld="isbn"')[1].split(">")[0]
    assert 'placeholder="ISBN folgt"' in feld and "disabled" not in feld
    vorher = _vorher(text, "OHNE-ISBN-1", "Deutsch")
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": "OHNE-ISBN-1", "fach": "Deutsch",
        "zeilen": [{**z, "bisher_ab": z["eingefuehrt_ab"]} for z in vorher["zeilen"].values()],
        "buchreihe": {**vorher["buchreihe"], "isbn": "978-3-16-148410-0"},
        "ruecklage": vorher["ruecklage"], "vorher": vorher,
    })
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert "OHNE-ISBN-1" not in text
    assert "<samp>978-3-16-148410-0</samp>" in _zeile_von(text, NEU)


def test_eine_vertippte_isbn_wird_im_menue_korrigiert(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    vorher = _vorher(text, DEUTSCH, "Deutsch")
    koerper = {
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{**z, "bisher_ab": z["eingefuehrt_ab"]} for z in vorher["zeilen"].values()],
        "ruecklage": vorher["ruecklage"], "vorher": vorher,
    }
    # Unverändert mitgeschickt - so, wie das Menü sie anzeigt - ändert sie nichts.
    antwort = seiten.post("/api/buchplanung/buch", json={
        **koerper, "buchreihe": {**vorher["buchreihe"], "isbn": "978-3-06-000000-5"}})
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert f'<tr data-isbn="{DEUTSCH}"' in text
    vorher = _vorher(text, DEUTSCH, "Deutsch")
    antwort = seiten.post("/api/buchplanung/buch", json={
        **koerper, "vorher": vorher,
        "buchreihe": {**vorher["buchreihe"], "isbn": "978-3-16-148410-0"}})
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Deutsch").text
    stand = seiten.get("/api/buchplanung", params={"schuljahr": "2026/2027"}).json()
    isbns = {b["isbn"] for b in stand["planung"]["buecher"]}
    assert NEU in isbns and DEUTSCH not in isbns
    assert "<samp>978-3-16-148410-0</samp>" in _zeile_von(text, NEU)
    # IServ führt noch die alte ISBN: der Vergleich zeigt sie, bis sie dort
    # ebenfalls korrigiert ist.
    assert "nur in IServ" in _zeile_von(text, DEUTSCH)


def test_teils_leihbar_steht_in_zwei_teilzeilen_je_fuer_sich_gefaerbt(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Leihbar vor dem Jahrgang; oben die leihbaren, unten die Kaufbuch-Jahrgänge (2026-10-31)."""
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026", "bisher_ab": ""},
                   {"jahrgang": 6, "bisher_ab": ""},
                   {"jahrgang": 7, "eingefuehrt_ab": "2028/2029", "leihbar": False, "neu": True}],
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    kopf = _haupttabelle(text).split("<thead>")[1].split("</thead>")[0]
    assert re.findall(r"<th [^>]*>([^<]*)</th>", kopf)[:3] == ["Titel", "Leihbar", "Jahrgang"]
    zeile = " ".join(_zeile_von(text, TERRA).split())
    assert '<td data-wert="0.5" class="teilzeilen">' in zeile
    teile = re.findall(r'<div class="teilzeile([^"]*)"[^>]*>(.*?)</div>', zeile)
    assert len(teile) == 4
    (haken_ja, _), (haken_nein, _), (jg_ja, text_ja), (jg_nein, text_nein) = teile
    # Kaufbuch ist Terra zum ersten Mal: die Teilzeile ist ganz neu hinterlegt.
    assert (haken_ja, haken_nein) == ("", " ganz-einfuehrung-spaeter")
    assert (jg_ja, jg_nein) == (" mit-antrag", " ganz-einfuehrung-spaeter mit-antrag")
    assert _ohne_tags(text_ja) == "5 (bis Ausmusterung2025/2026offen), 6"
    assert _ohne_tags(text_nein) == "7 (ab Einführung2028/2029offen)"
    assert '<span class="schrift-ausmusterung">5</span>' in text_ja
    assert '<span class="schrift-einfuehrung-spaeter">7</span>' in text_nein
    assert 'checked aria-label="leihbar: 5, 6"' in zeile
    assert 'aria-label="Kaufbuch: 7"' in zeile


def _entscheide(seiten: TestClient, stand: dict, art: str, ergebnis: str) -> dict:
    antwort = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch", "jahrgang": 7,
        "art": art, "ergebnis": ergebnis, "mtime": stand["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    return antwort.json()


def test_eine_abgelehnte_einfuehrung_steht_grau_im_kasten_und_zaehlt_nicht(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Jahrgang 7 ab 2027/2028 ist abgelehnt: der Kasten „abgelehnt“ hängt an der
    grauen Jahreszahl, der Jahrgang hat keine Farbe, der Strich vorn ist grau."""
    stand = _mit_einfuehrung(seiten, abgeglichen)
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    assert '<span class="zusatzantrag zusatzantrag-offen">' in zeile
    _entscheide(seiten, stand, "einfuehrung", "abgelehnt")
    zeile = _zeile_von(seiten.get("/buecherliste/fach/Deutsch").text, DEUTSCH)
    # Der Tooltip der Jahreszahl nennt Entscheidung, Datum und Signatur.
    heute = date.today().strftime("%d.%m.%Y")
    assert ('<span class="zusatzantrag zusatzantrag-abgelehnt" title="Einführung der '
            f'Buchreihe in Jahrgang 7 abgelehnt\nam {heute}\ndurch b.lehrer">'
            '<span class="zusatzantrag-art">Einführung</span>'
            '<span class="zusatzantrag-jahr"><span class="schrift-grau durch">2027/2028</span></span>'
            '<span class="zusatzantrag-status">abgelehnt</span></span>') in zeile
    assert 'class="schrift-einfuehrung">7<' not in zeile
    assert 'style="--strich: var(--grau-strich)"' in zeile


def test_eine_abgelehnte_ausmusterung_laesst_das_buch_in_der_liste(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Erdkunde 5 ist nach 2025/2026 ausgemustert (Abgleich): ist die Ausmusterung
    abgelehnt, bleibt das Buch in der Liste, ohne Durchstreichen."""
    erst = seiten.get("/buecherliste/fach/Erdkunde").text
    assert 'class="schrift-ausmusterung">5<' in erst
    antwort = seiten.post("/api/buchplanung/antrag", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde", "jahrgang": 5,
        "art": "ausmusterung", "ergebnis": "abgelehnt", "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Erdkunde").text
    zeile = _zeile_von(text, TERRA)
    assert 'class="schrift-ausmusterung">5<' not in zeile


def test_eine_zelle_mit_antragskasten_hat_den_engen_zellrand(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Der Abstand des Kastens zur Zeilengrenze ist so groß wie zwischen zwei Kästen
    (``mit-antrag`` in app.css): nur die Teilzeile mit Kasten trägt die Klasse, die
    Leihbar-Spalte nie."""
    _mit_einfuehrung(seiten, abgeglichen)
    text = seiten.get("/buecherliste/fach/Deutsch").text
    zeile = " ".join(_zeile_von(text, DEUTSCH).split())
    teile = re.findall(r'<div class="teilzeile([^"]*)"[^>]*>', zeile)
    # Leihbar: zwei Teilzeilen ohne die Klasse; Jahrgang: nur die mit dem Kasten (Jg. 7).
    assert teile == ["", " ganz-einfuehrung-spaeter", "",
                     " ganz-einfuehrung-spaeter mit-antrag"]
    # Eine Zelle ohne Teilzeilen trägt sie selbst.
    einfach = " ".join(_zeile_von(seiten.get("/buecherliste/fach/Erdkunde").text, TERRA).split())
    assert re.search(r'<td data-wert="[^"]*" class="eigene-schrift mit-antrag">', einfach)


def test_eine_verkehrte_zeile_aus_excel_wird_beim_laden_gemeldet() -> None:
    """ASJ < ESJ lässt sich im Menü nicht eintragen; steht es in Excel, nennt die
    Seite die Stelle im Fehlermenü (Entscheidung 2026-11-04)."""
    from app.planungsansicht import planungskontext, verkehrte_zeitraeume
    from buecherlisten.planung import Buch, Buchplanung, Planungszeile

    buch = Buch(isbn="9783060000005", titel="Deutsch 7", verlag="Cornelsen",
                kombinationen=())
    gut = Planungszeile(isbn=buch.isbn, fach="Deutsch", jahrgang=7,
                        eingefuehrt_ab="2027/2028", ausgemustert_nach="2027/2028")
    stand = Buchplanung(schuljahr="2026/2027", buecher=(buch,), planung=(gut,))
    assert verkehrte_zeitraeume(stand) is None
    verkehrt = Planungszeile(isbn=buch.isbn, fach="Deutsch", jahrgang=8,
                             eingefuehrt_ab="2028/2029", ausgemustert_nach="2027/2028")
    stand = Buchplanung(schuljahr="2026/2027", buecher=(buch,), planung=(gut, verkehrt))
    meldung = planungskontext(stand, schuljahr="2026/2027", mtime=1.0)["fehler"]
    assert meldung is not None
    assert "„Deutsch 7“ in Deutsch, Jahrgang 8 (ab 2028/2029, nach 2027/2028)" in meldung


# ── Warten auf Rücklauf (Vorgabe vom 2026-12-02) ─────────────────────────


def _gesendet(einstellungen: Einstellungen, faecher: list[str], abgabe: date | None) -> None:
    from app import buchplanung as domaene
    domaene.schreibe_gesendet(einstellungen, schuljahr="2026/2027", faecher=faecher,
                              abgabe=abgabe)


def _fach_stand(antwort_json: dict, fach: str) -> dict:
    return next(f for f in antwort_json["planung"]["faecher"] if f["fach"] == fach)


def test_gesendet_steht_wie_eine_bestaetigung_in_der_datei(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    _gesendet(einstellungen, ["Deutsch", "Latein"], date.today())
    # Einmal je Fach, auf „Fächer“ (die Fächer haben sonst nichts eingetragen).
    blatt = openpyxl.load_workbook(_datei(einstellungen))["Fächer"]
    kopf = {zelle.value: zelle.column - 1 for zelle in blatt[1]}
    zeilen = {z[kopf["Fach"]]: z for z in ([c.value for c in zeile]
                                           for zeile in blatt.iter_rows(min_row=2))}
    assert set(zeilen) == {"Deutsch", "Latein"}
    for fach in ("Deutsch", "Latein"):
        kuerzel = zeilen[fach][kopf["Fachlistenbestätigung Kürzel"]]
        datum = zeilen[fach][kopf["Fachlistenbestätigung Datum"]]
        # Kürzel: das Abgabedatum; Datum: der Tag des Drucks.
        assert kuerzel == date.today().strftime("%d.%m.%Y")
        assert datum is not None and datum.date() == date.today()


def test_die_seiten_zeigen_den_stand_mit_den_tagen(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    _gesendet(einstellungen, ["Deutsch"], date.today())
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert 'label-warning"' in text and ">Rücklauf spätestens heute</span>" in text
    assert ">Warten zurücknehmen</button>" in text and ">Liste bestätigen</button>" in text
    assert ">Rücklauf spätestens heute</span>" in seiten.get("/buecherliste/fach").text
    # Ohne Abgabedatum steht der Text selbst da.
    _gesendet(einstellungen, ["Deutsch"], None)
    assert ">Warten auf Rücklauf</span>" in seiten.get("/buecherliste/fach/Deutsch").text


def test_warten_zuruecknehmen_und_bestaetigen_ueber_die_api(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    _gesendet(einstellungen, ["Deutsch"], None)
    # Ein Datum oder der Text als „Kürzel“ würde wieder das Warten setzen: abgewiesen.
    for kuerzel in ("15.12.2026", "Warten auf Rücklauf"):
        antwort = seiten.post("/api/buchplanung/fach", json={
            "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": kuerzel,
            "datum": "2026-12-02", "mtime": None, "vorher": {"fach": {"kuerzel": "", "datum": None}}})
        assert antwort.status_code == 400 and "kein Kürzel" in antwort.json()["fehler"]
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Deutsch", "kuerzel": "ABC", "datum": "2026-12-02",
        "vorher": {"fach": {"kuerzel": "", "datum": None}}})
    assert antwort.status_code == 200, antwort.text
    assert _fach_stand(antwort.json(), "Deutsch")["status"] == "bestätigt"

    _gesendet(einstellungen, ["Latein"], None)
    antwort = seiten.post("/api/buchplanung/fach", json={
        "schuljahr": "2026/2027", "fach": "Latein", "kuerzel": "", "datum": None,
        "vorher": {"fach": {"kuerzel": "", "datum": None}}})
    assert antwort.status_code == 200, antwort.text
    assert _fach_stand(antwort.json(), "Latein")["status"] == "offen"


@pytest.mark.nur_pfad
def test_eine_eintragung_fuer_das_laufende_jahr_beendet_das_warten_ohne_warnung(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    _gesendet(einstellungen, ["Deutsch"], date.today())
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2025/2026"}],
        "mtime": _mtime(einstellungen)})
    assert antwort.status_code == 200, antwort.text
    # Keine Warnung wie bei der Bestätigung: der Stand ist einfach weg.
    assert "warnung" not in antwort.json()
    assert _fach_stand(antwort.json(), "Deutsch")["status"] == "Antrag ausstehend"


@pytest.mark.nur_pfad
def test_eine_eintragung_fuer_spaeter_laesst_das_warten_stehen(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    _gesendet(einstellungen, ["Deutsch"], date.today())
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": DEUTSCH, "fach": "Deutsch",
        "zeilen": [{"jahrgang": 5, "ausgemustert_nach": "2029/2030"}],
        "mtime": _mtime(einstellungen)})
    assert antwort.status_code == 200, antwort.text
    assert _fach_stand(antwort.json(), "Deutsch")["status"] == "Warten auf Rücklauf"


def _mtime(einstellungen: Einstellungen) -> float:
    return _datei(einstellungen).stat().st_mtime


# ── Ein neues Fach: in „Fächer bearbeiten“ (Vorgabe vom 2026-12-18) ─────────

_ISERV_FAECHER = ["Deutsch", "Erdkunde", "Latein", "Politik"]


def _seiten_mtime(seiten: TestClient) -> float:
    return float(re.search(r'data-mtime="([^"]+)"', seiten.get("/buecherliste/fach").text)[1])


def _fach_neu(seiten: TestClient, fach: str, bisher: str = "") -> object:
    """Ein Fach ohne Buchreihe, wie „Fächer bearbeiten“ es als neue Zeile schickt."""
    return seiten.post("/api/buchplanung/faecher", json={
        "schuljahr": "2026/2027", "mtime": _seiten_mtime(seiten),
        "faecher": [{"fach": fach, "bisher": bisher}], "regeln": [],
        "vorhandene": _ISERV_FAECHER,
    })


def _fachzeile(seite: str, fach: str) -> str:
    """Die Zeile des Fachs in „Fächer bearbeiten“."""
    menue = seite.split('id="faecher-menue"')[1].split("</tbody>")[0]
    return menue.split(f'data-bisher="{fach}"')[1].split("</tr>")[0]


def test_ein_fach_kommt_nur_noch_ueber_faecher_bearbeiten_dazu(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach").text
    kopf = text.split('class="kopfaktionen')[1].split("</div>")[0]
    assert "Fach hinzufügen" not in kopf and "fach-neu-menue" not in text
    assert 'data-menue="faecher-menue"' in kopf
    # Im Menü: eine neue Zeile; es kennt die Fächer aus IServ - die gibt es schon.
    menue = text.split('id="faecher-menue"')[1].split("</dialog>")[0]
    assert 'data-vorlage="faecher-neue-zeile"' in menue and ">Fach hinzufügen</button>" in menue
    assert json.loads(text.split('id="faecher-menue"')[1].split("data-vorhandene='")[1]
                      .split("'")[0]) == _ISERV_FAECHER
    assert seiten.post("/api/buchplanung/fach/neu", json={
        "schuljahr": "2026/2027", "fach": "Kunst"}).status_code in (404, 405)


def test_ein_neues_fach_steht_in_datei_uebersicht_und_eigener_seite(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    antwort = _fach_neu(seiten, " Darstellendes  Spiel ")
    assert antwort.status_code == 200, antwort.text
    assert _fach_stand(antwort.json(), "Darstellendes Spiel")["status"] == "offen"

    # In Excel: eine Zeile auf „Fächer“, auf „Fächer & Jahrgang“ keine.
    wb = openpyxl.load_workbook(_datei(einstellungen))
    assert [z.value for z in wb["Fächer"]["B"][1:]] == ["Darstellendes Spiel"]
    assert "Darstellendes Spiel" not in [z.value for z in wb["Fächer & Jahrgang"]["B"]]

    uebersicht = seiten.get("/buecherliste/fach").text
    assert '<a href="/buecherliste/fach/Darstellendes%20Spiel">Darstellendes Spiel</a>' \
        in uebersicht
    seite = seiten.get("/buecherliste/fach/Darstellendes%20Spiel")
    assert seite.status_code == 200
    assert 'data-planung="buch-neu"' in seite.text
    assert "Liste bestätigen" in seite.text
    # Im Druckmenü steht es mit und ohne IServ-Stand zur Wahl.
    menue = uebersicht.split('id="druckmenue"')[1].split("</dialog>")[0]
    eintrag = menue.split('value="Darstellendes Spiel"')[0].rsplit("<li", 1)[1]
    assert 'data-quellen="iserv planung"' in eintrag
    offene = json.loads(menue.split('data-gruppen=\'')[1].split("'")[0])
    assert "Darstellendes Spiel" in offene


def test_ein_fach_mit_buechern_ist_im_menue_gesperrt_eines_ohne_nicht(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    assert _fach_neu(seiten, "Kunst").status_code == 200
    seite = seiten.get("/buecherliste/fach").text
    deutsch = _fachzeile(seite, "Deutsch")
    assert 'class="faecher-gesperrt"' in deutsch
    assert "readonly" in deutsch and 'data-planung="zeile-entfernen"' not in deutsch
    kunst = _fachzeile(seite, "Kunst")
    assert "faecher-gesperrt" not in kunst and "readonly" not in kunst
    assert 'data-planung="zeile-entfernen"' in kunst
    # Die Tabelle ist sortierbar.
    menue = seite.split('id="faecher-menue"')[1]
    assert 'data-faecher-sort="aufgabenfeld"' in menue and 'data-faecher-sort="fach"' in menue


def test_ein_fach_ohne_buecher_wird_umbenannt_eines_mit_nicht(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    assert _fach_neu(seiten, "Kunst").status_code == 200
    antwort = _fach_neu(seiten, "Kunst und Design", bisher="Kunst")
    assert antwort.status_code == 200, antwort.text
    stand = lies_datei(_datei(einstellungen))
    assert [z.fach for z in stand.leere_faecher] == ["Kunst und Design"]
    assert "Kunst" not in stand.faecher

    antwort = _fach_neu(seiten, "Deutsch 2", bisher="Deutsch")
    assert antwort.status_code == 400
    assert "Deutsch hat Bücher" in antwort.json()["fehler"]
    # Auf ein Fach, das es schon gibt, auch anders geschrieben.
    antwort = _fach_neu(seiten, "latein", bisher="Kunst und Design")
    assert antwort.status_code == 400
    assert "Das Fach Latein gibt es schon" in antwort.json()["fehler"]


def test_ein_leeres_fach_bekommt_seine_erste_buchreihe(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    mtime = _fach_neu(seiten, "Kunst").json()["mtime"]
    antwort = _hinzufuegen(seiten, mtime, NEU, "Kunst", titel="Kunst entdecken")
    assert antwort.status_code == 200, antwort.text
    text = seiten.get("/buecherliste/fach/Kunst").text
    assert "Kunst entdecken" in text


def test_buchreihe_hinzufuegen_steht_gruen_unter_der_liste_ohne_plus(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach/Deutsch").text
    kopf = text.split('class="kopfaktionen')[1].split("</div>")[0]
    assert "buch-neu" not in kopf
    davor, danach = text.split('data-planung="buch-neu"')
    # Unter der Tabelle der Fach-Liste, wie vorher „+ Buch hinzufügen“.
    assert davor.rindex("</table>") > davor.index("fach-tabelle")
    assert davor.rsplit("<p", 1)[1].startswith(' class="planung-anfuegen"')
    assert 'class="btn btn-success"' in davor.rsplit("<button", 1)[1]
    assert danach.split("</button>")[0].endswith(">Buchreihe hinzufügen")
    assert "+ Buch" not in text and "Buch hinzufügen" not in text


def _pdf_text(antwort: object) -> str:
    from pypdf import PdfReader
    assert antwort.status_code == 200, antwort.text
    return " ".join(" ".join(seite.extract_text().split())
                    for seite in PdfReader(io.BytesIO(antwort.content)).pages)


def _mit_kuerzeln(seiten: TestClient, *faecher: str) -> None:
    """Die ``faecher`` mit Kürzel und Kürzel der Leitung - ohne wird nicht gedruckt."""
    antwort = seiten.post("/api/buchplanung/faecher", json={
        "schuljahr": "2026/2027", "mtime": _seiten_mtime(seiten), "regeln": [],
        "faecher": [{"fach": fach, "kuerzel": fach[:2], "fkl_kuerzel": "Bsp"} for fach in faecher],
        "vorhandene": _ISERV_FAECHER,
    })
    assert antwort.status_code == 200, antwort.text


def test_das_pdf_eines_neuen_fachs(seiten: TestClient, abgeglichen: dict) -> None:
    _fach_neu(seiten, "Kunst")
    # Ohne Kürzel und Leitung wird nicht gedruckt.
    ohne = seiten.get("/buecherliste/fach/Kunst/pdf")
    assert ohne.status_code == 409 and "Für Kunst fehlen" in ohne.text
    _mit_kuerzeln(seiten, *_ISERV_FAECHER, "Kunst")
    # Aus der Planungsdatei: ein eigener Satz, die Tabellen leer.
    text = _pdf_text(seiten.get("/buecherliste/fach/Kunst/pdf"))
    assert "Für das Fach Kunst sind im Schuljahr 26/27 derzeit keine Buchreihen " \
        "vorgesehen." in text
    assert "Keine leihbaren Buchreihen in diesem Fach." in text
    # Mit Prüfauftrag vorerst der gewohnte Text.
    text = _pdf_text(seiten.get("/buecherliste/fach/Kunst/pdf?bestaetigung=1"))
    assert "Bitte prüfen Sie als Fachkonferenzleitung Kunst" in text
    assert "keine Buchreihen vorgesehen" not in text
    # Mit IServ-Stand: IServ kennt das Fach nicht.
    text = _pdf_text(seiten.get("/buecherliste/fach/Kunst/pdf?iserv_stand=1"))
    assert "Die IServ-Bücherlisten führen für das Fach Kunst im Schuljahr 26/27 keine " \
        "Buchreihen." in text
    assert "Folgende" not in text
    # Auch im Sammeldruck aus der Übersicht.
    text = _pdf_text(seiten.get("/buecherliste/fach/pdf?iserv_stand=1&faecher_auswahl=alle"))
    assert "für das Fach Kunst im Schuljahr 26/27 keine Buchreihen" in text
    assert "Folgende Buchreihe führen die IServ-Bücherlisten für das Fach Deutsch" in text


# ── Die Verlags-Seite: Fach wie in der Fach-Ansicht der Jahrgang ─────────────


def test_das_menue_nennt_fach_verlag_antraege_uebersicht_jahrgang_in_dieser_reihenfolge(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/fach").text
    menue = text.split('aria-labelledby="buecherliste-oeffnen"')[1].split("</ul>")[0]
    assert re.findall(r'href="([^"]+)"', menue) == [
        "/buecherliste/fach", "/buecherliste/verlag",
        "/buecherliste/aenderungen", "/buecherliste/uebersicht", "/buecherliste/jahrgang"]


def _politik_ausmustern(seiten: TestClient, mtime: float, *, genehmigt: bool) -> float:
    """Terra geht in Politik nach dem Vorjahr (Jg. 5 und 6); IServ nennt das Fach noch."""
    mtime = _mustere_terra_aus(seiten, mtime, "Politik")
    for jahrgang in (5, 6) if genehmigt else ():
        antwort = seiten.post("/api/buchplanung/antrag", json={
            "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Politik", "jahrgang": jahrgang,
            "art": "ausmusterung", "ergebnis": "genehmigt", "mtime": mtime})
        assert antwort.status_code == 200, antwort.text
        mtime = antwort.json()["mtime"]
    return mtime


def test_die_verlagsseite_hat_eine_teilzeile_je_fach_und_oeffnet_das_buchmenue_des_verlags(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    text = seiten.get("/buecherliste/verlag/Klett").text
    tabelle = _haupttabelle(text)
    kopf = tabelle.split("<thead>")[1].split("</thead>")[0]
    assert re.findall(r"<th [^>]*>([^<]*)</th>", kopf) == [
        "Titel", "Fach", "Leihbar", "Jahrgang", "ISBN", "Neupreis", "Leihgebühr"]
    # Ebenen: Fach, Jahrgang, ISBN - wie die Fach-Ansicht, mit dem Fach davor.
    assert re.findall(r'data-ebene="(\d)"[^>]*>([^<]*)</th>', kopf) == [
        ("1", "Fach"), ("2", "Jahrgang"), ("3", "ISBN")]
    assert " data-ebenen" in tabelle
    zeile = _zeile_von(tabelle, TERRA)
    # Terra steht in Erdkunde und Politik: je Fach eine Teilzeile in jeder Spalte.
    zellen = zeile.split(">", 1)[1]
    assert re.findall(r'data-fach="([^"]*)"', zellen) == ["Erdkunde", "Politik"] * 3
    assert '<td data-wert="Erdkunde|Politik" class="teilzeilen">' in zeile
    assert '<td data-wert="5,6" class="teilzeilen">' in zeile
    # Die Zeile öffnet das Buchmenü des Verlags - keinem Fach zugeordnet. Planen
    # (Jahrgänge, Rücklage, Hinzufügen) bleibt dem Fach.
    assert "aufklappbar" in zeile and 'data-planung="aufklappen" data-fach=""' in zeile
    assert f'class="planung-vorlage" data-isbn="{TERRA}" data-fach="" data-verlag' in text
    assert 'data-verfuegbarkeit-feld="ab"' in text and 'data-verfuegbarkeit-feld="nach"' in text
    assert 'data-planung="buch-neu"' not in text and "Buchreihe hinzufügen" not in text
    assert 'data-planung="jahrgang-anfuegen"' not in text
    assert '<dialog id="planungsmenue"' in text


def test_das_fach_steht_einmal_da_und_reicht_ueber_seine_leihbar_und_kaufbuch_teilzeilen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Erdkunde hat leihbare Jahrgänge (5, 6) und einen Kaufbuch-Jahrgang (7): in
    Leihbar und Jahrgang zwei Teilzeilen, das Fach aber einmal, über beide."""
    antwort = seiten.post("/api/buchplanung/buch", json={
        "schuljahr": "2026/2027", "isbn": TERRA, "fach": "Erdkunde",
        "zeilen": [{"jahrgang": 5, "bisher_ab": ""}, {"jahrgang": 6, "bisher_ab": ""},
                   {"jahrgang": 7, "eingefuehrt_ab": "2028/2029", "leihbar": False, "neu": True}],
        "mtime": abgeglichen["mtime"],
    })
    assert antwort.status_code == 200, antwort.text
    zeile = " ".join(_zeile_von(seiten.get("/buecherliste/verlag/Klett").text, TERRA).split())
    zellen = re.findall(r'<td data-wert="([^"]*)" class="teilzeilen">(.*?)</td>', zeile)
    fach, leihbar, jahrgang, *_ = zellen
    assert fach[0] == "Erdkunde|Politik"
    assert re.findall(r'data-fach="([^"]*)"\s+data-umfasst="(\d)"', fach[1]) == [
        ("Erdkunde", "2"), ("Politik", "1")]
    assert fach[1].count("fachwert") == 2
    assert re.findall(r'data-fach="([^"]*)"', leihbar[1]) == ["Erdkunde", "Erdkunde", "Politik"]
    assert re.findall(r'data-fach="([^"]*)"', jahrgang[1]) == ["Erdkunde", "Erdkunde", "Politik"]


def test_ein_fach_das_die_datei_nicht_mehr_fuehrt_iserv_aber_nennt_ist_rot_mit_strich_oben(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    _politik_ausmustern(seiten, abgeglichen["mtime"], genehmigt=True)
    zeile = " ".join(_zeile_von(seiten.get("/buecherliste/verlag/Klett").text, TERRA).split())
    politik = re.search(r'<span class="fachwert"[^>]*>(<span class="markierung[^"]*"[^>]*>'
                        r'(?:(?!</span></span>).)*</span>)</span>', zeile)
    assert politik is not None
    assert 'class="markierung markierung-ausmusterung markierung-oben"' in politik.group(1)
    assert "Fach Politik ist aus der Buchreihe zu entfernen" in politik.group(1)
    # Schrift: beide Jahrgänge sind nach dem Vorjahr ausgemustert, also das Fach auch.
    assert 'class="schrift-ausmusterung">Politik</span>' in politik.group(1)
    # Erdkunde bleibt ungefärbt und unmarkiert.
    assert '<span class="fachwert" data-farben="">Erdkunde</span>' in zeile


def test_geht_die_buchreihe_ganz_ist_kein_fach_aus_ihr_zu_entfernen(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Terra geht in Erdkunde und Politik, beides genehmigt: es läuft dieses
    Schuljahr in keinem Fach mehr. Die Fächer in IServ bleiben, wie sie sind -
    rot sind nur die Jahrgänge."""
    mtime = _mustere_terra_aus(seiten, abgeglichen["mtime"], "Erdkunde", "Politik")
    for fach in ("Erdkunde", "Politik"):
        for jahrgang in (5, 6):
            antwort = seiten.post("/api/buchplanung/antrag", json={
                "schuljahr": "2026/2027", "isbn": TERRA, "fach": fach, "jahrgang": jahrgang,
                "art": "ausmusterung", "ergebnis": "genehmigt", "mtime": mtime})
            assert antwort.status_code == 200, antwort.text
            mtime = antwort.json()["mtime"]
    zeile = " ".join(_zeile_von(seiten.get("/buecherliste/verlag/Klett").text, TERRA).split())
    assert "aus der Buchreihe zu entfernen" not in zeile
    assert not re.search(r'<span class="fachwert"[^>]*><span class="markierung', zeile)
    assert "markierung-ausmusterung" in zeile


def test_ein_fach_mit_offener_ausmusterung_ist_rot_geschrieben_aber_nicht_markiert(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Solange die Ausmusterung nicht genehmigt ist, läuft das Buch in IServ noch:
    die Schrift zeigt die Planung, die Markierung schweigt."""
    _politik_ausmustern(seiten, abgeglichen["mtime"], genehmigt=False)
    zeile = " ".join(_zeile_von(seiten.get("/buecherliste/verlag/Klett").text, TERRA).split())
    assert 'class="schrift-ausmusterung">Politik</span>' in zeile
    assert "Fach Politik ist aus der Buchreihe zu entfernen" not in zeile
    assert "Ausmusterung der Buchreihe in Politik (Jahrgänge 5-6) beantragt" in zeile


# ── Übersicht ────────────────────────────────────────────────────────────────


def _koepfe(tabelle: str) -> list[str]:
    return [_ohne_tags(kopf) for kopf in re.findall(r"<th[^>]*>.*?</th>", tabelle)]


def test_uebersicht_zeigt_jede_buchreihe_in_einer_tabelle(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Fach wie in der Verlags-Ansicht, Verlag wie in der Fach-Ansicht - alles in einer Tabelle."""
    antwort = seiten.get("/buecherliste/uebersicht")
    assert antwort.status_code == 200
    text = antwort.text
    assert text.count("<table") == 1
    tabelle = _haupttabelle(text)
    assert _koepfe(tabelle) == ["Titel", "Fach", "Leihbar", "Jahrgang", "Verlag", "ISBN",
                                "Neupreis", "Leihgebühr"]
    assert "data-ebenen" in tabelle and "fach-tabelle" in tabelle
    for isbn, verlag in ((DEUTSCH, "Cornelsen"), (TERRA, "Klett"), (KAUF, "Langenscheidt")):
        zeile = _zeile_von(tabelle, isbn)
        assert f"<td>{verlag}</td>" in zeile
        # Das Fach als Teilspalte wie in der Verlags-Ansicht.
        assert 'class="fachwert"' in zeile
    # Terra steht in zwei Fächern, aber nur einmal.
    assert tabelle.count(f'data-isbn="{TERRA}"') == 1
    assert ">Erdkunde<" in _zeile_von(tabelle, TERRA) and ">Politik<" in _zeile_von(tabelle, TERRA)
    # Farblegende wie beim Verlag; nur lesen, kein Druck, kein Zurück.
    assert re.search(r'<label class="farblegende-kopf farblegende-schalter"><input[^>]*> '
                     r'Planung \(Jahrgang, Fach\)</label>', text)
    assert 'data-planung="aufklappen"' not in tabelle
    assert 'id="druck-oeffnen"' not in text
    assert "Zurück zur Übersicht" not in text


def test_uebersicht_markiert_einen_verlag_wie_die_fachseite(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    _korrigiere_deutsch(seiten, abgeglichen["mtime"], titel="Deutschbuch 5",
                        verlag="Cornelsen Schulverlage", neupreis=22.5)
    zeile = _zeile_von(_haupttabelle(seiten.get("/buecherliste/uebersicht").text), DEUTSCH)
    assert ('<span class="markierung markierung-aenderung markierung-oben" title="Bisher: Cornelsen">'
            "Cornelsen Schulverlage</span>") in zeile
    # Der Hinweis unter dem Titel gehört der Verlags-Seite, wo die Spalte fehlt.
    assert "Verlag in IServ" not in zeile


def test_uebersicht_ohne_datei_zeigt_iserv_mit_fach_und_verlag(seiten: TestClient) -> None:
    _anmelden(seiten)
    text = seiten.get("/buecherliste/uebersicht").text
    tabelle = _haupttabelle(text)
    assert _koepfe(tabelle) == ["Titel", "Jahrgang", "Fach", "Verlag", "ISBN", "Neupreis",
                                "Leihgebühr", "Leihbar"]
    assert "Erdkunde, Politik" in _zeile_von(tabelle, TERRA)
    assert "farblegende" not in text
    assert "Planungsdatei anlegen" in text


def _filterzeilen(text: str) -> dict[str, tuple[str, bool]]:
    """ISBN -> (``data-filter``, verborgen) je Zeile der Übersicht."""
    return {isbn: (arten, bool(verborgen)) for isbn, arten, verborgen in re.findall(
        r'<tr data-isbn="(\d+)"[^>]*?data-filter="([^"]*)"( hidden)?', _haupttabelle(text))}


def _filterleiste(text: str) -> str:
    return text.split('id="uebersichtsfilter"')[1].split("</ul>")[0]


def _knoepfe(leiste: str) -> list[tuple[str, str, str]]:
    """(Filter, gewählt, Beschriftung mit Zahl) je Reiter; gewählt nur mit ``li.active``."""
    reiter = re.findall(r'<li( class="active")?><a href="#" role="button" data-filter="([^"]*)" '
                        r'(?:data-markiert="[^"]*" )?aria-pressed="(\w+)">'
                        r'([^&]*)&nbsp;<span class="badge">(\d+)</span>',
                        leiste)
    for aktiv, _, gedrueckt, _, _ in reiter:
        assert bool(aktiv) == (gedrueckt == "true")
    return [(art, gedrueckt, f"{wort} ({zahl})") for _, art, gedrueckt, wort, zahl in reiter]


def test_der_filter_der_uebersicht_steht_unter_dem_titel_und_in_der_url(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Politik nach dem Vorjahr aus Terra: ein Fach geht, IServ nennt es noch."""
    _mustere_terra_aus(seiten, abgeglichen["mtime"], "Politik")
    text = seiten.get("/buecherliste/uebersicht").text
    leiste = _filterleiste(text)
    # Reiter wie bei IServ unter „Anmeldungen“, mit der Zahl der Zeilen als Badge.
    assert 'class="nav nav-tabs"' in leiste
    # Direkt über der Tabelle, nicht im Kopf.
    assert text.index('id="uebersichtsfilter"') > text.index("</header>")
    assert text.index('id="uebersichtsfilter"') < text.index("<table")
    assert _knoepfe(leiste) == [
        ("", "true", "Alle (4)"), ("planung", "false", "Fach- und Jahrgangsänderungen (1)"),
        ("buchreihe", "false", "Buchreihen (1)"), ("iserv", "false", "IServ-Vergleich (2)")]
    assert "Zurück" not in text
    zeilen = _filterzeilen(text)
    # Politik geht ganz (Fach), in Erdkunde nur Jg. 5 (Jahrgang): beides zählt
    # einmal für „Fach- und Jahrgangsänderungen“; IServ führt beides noch.
    assert zeilen[TERRA] == ("planung iserv", False)
    assert zeilen[DEUTSCH] == ("", False) and zeilen[KAUF] == ("", False)
    # Chemie heute ist nach dem Vorjahr ganz ausgemustert: die Buchreihe geht.
    assert zeilen[ALT] == ("buchreihe iserv", False)
    assert "/static/uebersichtsfilter.js" in text

    # Gefiltert: nur ein Reiter, bei mehreren in der URL der erste der Leiste.
    text = seiten.get("/buecherliste/uebersicht?filter=iserv&filter=planung").text
    assert [gedrueckt for _, gedrueckt, _ in _knoepfe(_filterleiste(text))] == [
        "false", "true", "false", "false"]
    zeilen = _filterzeilen(text)
    assert not zeilen[TERRA][1] and zeilen[DEUTSCH][1] and zeilen[KAUF][1] and zeilen[ALT][1]
    assert 'id="filter-leer" hidden' in text

    # Unbekanntes wird übergangen.
    text = seiten.get("/buecherliste/uebersicht?filter=buchreihe&filter=fach").text
    assert [isbn for isbn, (_, verborgen) in _filterzeilen(text).items() if not verborgen] \
        == [ALT]
    assert 'data-filter="fach"' not in text


def test_ohne_datei_hat_die_uebersicht_keinen_filter(seiten: TestClient) -> None:
    _anmelden(seiten)
    text = seiten.get("/buecherliste/uebersicht?filter=fach").text
    assert 'id="uebersichtsfilter"' not in text and "data-filter" not in text
    assert "uebersichtsfilter.js" not in text


# ── Fächer bearbeiten (Vorgabe vom 2026-12-15) ──────────────


def _jg(status: str, von: int, bis: int) -> dict[int, str]:
    """Derselbe Status in den Jahrgängen ``von`` bis ``bis``."""
    return {jahrgang: status for jahrgang in range(von, bis + 1)}


_RELI_REGEL = {"name": "Religion/WuN", "jahrgaenge": "5-10", "optionen": "Re, WN",
               "mindestens": 1, "hoechstens": 1, "bemerkung": ""}


def _faecher_speichern(seiten: TestClient, mtime: float, faecher: list[dict],
                       regeln: list[dict]) -> object:
    return seiten.post("/api/buchplanung/faecher", json={
        "schuljahr": "2026/2027", "mtime": mtime, "faecher": faecher, "regeln": regeln,
        "vorhandene": ["Deutsch", "Erdkunde", "Latein", "Politik"],
    })


def test_faecher_bearbeiten_schreibt_beide_blaetter(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    antwort = _faecher_speichern(seiten, abgeglichen["mtime"], [
        {"fach": "Deutsch", "kuerzel": "De", "aufgabenfeld": "A", "fkl_kuerzel": "Bsp",
         "status": _jg("Pflicht", 5, 13)},
        {"fach": "Religion", "kuerzel": "Re", "status": _jg("Wahlpflicht", 5, 10)},
        {"fach": "Werte und Normen", "kuerzel": "WN", "status": _jg("Wahlpflicht", 5, 10)},
    ], [_RELI_REGEL])
    assert antwort.status_code == 200, antwort.text
    stand = lies_datei(_datei(einstellungen))
    assert [a.fach for a in stand.fachangaben] == ["Deutsch", "Religion", "Werte und Normen"]
    assert stand.fachangabe("Deutsch").fkl_kuerzel == "Bsp"
    assert [r.name for r in stand.wahlregeln] == ["Religion/WuN"]
    # Religion und WuN haben kein Buch: sie sind Fächer ohne Buchreihe.
    assert [z.fach for z in stand.leere_faecher] == ["Religion", "Werte und Normen"]

    seite = seiten.get("/buecherliste/fach").text
    assert 'data-menue="faecher-menue"' in seite
    assert 'id="faecher-menue"' in seite
    assert 'value="Bsp"' in seite
    assert 'value="Re, WN"' in seite


def test_faecher_bearbeiten_lehnt_einen_fehler_mit_einem_satz_ab(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = _faecher_speichern(seiten, abgeglichen["mtime"], [
        {"fach": "Religion", "kuerzel": "Re", "status": _jg("Wahlpflicht", 5, 10)},
    ], [{**_RELI_REGEL, "optionen": "Re, WN"}])
    assert antwort.status_code == 400
    assert antwort.json()["fehler"] == ("Wahlregel „Religion/WuN“: Das Kürzel WN steht bei "
                                        "keinem Fach.")
    # Anders geschrieben als ein Fach aus IServ.
    antwort = _faecher_speichern(seiten, abgeglichen["mtime"], [{"fach": "LATEIN"}], [])
    assert antwort.status_code == 400
    assert "Das Fach Latein gibt es schon" in antwort.json()["fehler"]


def test_faecher_bearbeiten_mit_alter_mtime_ist_409(seiten: TestClient,
                                                   abgeglichen: dict) -> None:
    assert _faecher_speichern(seiten, abgeglichen["mtime"], [], []).status_code == 200
    assert _faecher_speichern(seiten, abgeglichen["mtime"] - 100, [], []).status_code == 409


def test_fach_bearbeiten_oeffnet_die_uebersicht_mit_markiertem_fach(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    antwort = _faecher_speichern(seiten, abgeglichen["mtime"], [
        {"fach": "Deutsch", "kuerzel": "De", "status": _jg("Wahlpflicht", 5, 10)},
        {"fach": "Religion", "kuerzel": "Re", "status": _jg("Wahlpflicht", 5, 10)},
        {"fach": "Werte und Normen", "kuerzel": "WN", "status": _jg("Wahlpflicht", 5, 10)},
    ], [_RELI_REGEL, {**_RELI_REGEL, "name": "Deutsch", "optionen": "De"}])
    assert antwort.status_code == 200, antwort.text

    seite = seiten.get("/buecherliste/fach/Religion").text
    assert 'data-menue="faecher-menue"' in seite
    menue = seite.split('<dialog id="faecher-menue"')[1].split("</dialog>")[0]
    assert 'data-fach="Religion"' in menue
    # Alle Fächer und Regeln, markiert nur die von Religion.
    assert 'data-bisher="Deutsch"' in menue and 'value="Deutsch"' in menue
    zeilen = re.findall(r'<tr data-(?:faecher|regel)-zeile[^>]*class="faecher-markiert".*?</tr>',
                        menue, re.DOTALL)
    assert len(zeilen) == 2
    assert 'value="Religion"' in zeilen[0] and 'value="Religion/WuN"' in zeilen[1]
    # Ohne Fach-Seite ist nichts markiert.
    assert "faecher-markiert" not in seiten.get("/buecherliste/fach").text


def test_ohne_kuerzel_zeigt_die_fachseite_nur_faecher_bearbeiten(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    """Ein Fach ohne Kürzel oder Leitung - etwa eines, das IServ erst nach dem
    Anlegen bekommen hat: seine Seite öffnet gleich „Fächer bearbeiten“, Abbrechen
    führt zurück zur Übersicht, gedruckt wird nicht (Vorgabe vom 2026-12-18)."""
    seite = seiten.get("/buecherliste/fach/Latein").text
    menue = seite.split('<dialog id="faecher-menue"')[1].split(">")[0]
    assert "data-sperre" in menue and 'data-zurueck="/buecherliste/fach"' in menue
    assert "Für Latein fehlen noch Angaben." in seite
    knopf = seite.split('id="druck-oeffnen"')[1].split(">")[0]
    assert "disabled" in knopf

    _mit_kuerzeln(seiten, "Latein")
    seite = seiten.get("/buecherliste/fach/Latein").text
    assert "data-sperre" not in seite.split('<dialog id="faecher-menue"')[1].split(">")[0]


def test_vor_dem_druck_aller_faecher_erst_faecher_bearbeiten(
    seiten: TestClient, abgeglichen: dict,
) -> None:
    """Fehlen Fächern Kürzel oder Leitung, öffnet der Druckknopf der Übersicht
    erst „Fächer bearbeiten“; gespeichert wird dann nur mit beidem."""
    seite = seiten.get("/buecherliste/fach").text
    knopf = seite.split('id="druck-oeffnen"')[1].split(">")[0]
    zuerst = json.loads(knopf.split("data-faecher-zuerst='")[1].split("'")[0])
    assert set(_ISERV_FAECHER) <= set(zuerst)
    # Jedes Fach aus IServ steht im Menü, auch ohne Zeile auf „Fächer“.
    menue = seite.split('id="faecher-menue"')[1].split("</tbody>")[0]
    assert all(f'data-bisher="{fach}"' in menue for fach in zuerst)
    assert "data-druck-hinweis hidden" in seite

    ohne = seiten.post("/api/buchplanung/faecher", json={
        "schuljahr": "2026/2027", "mtime": _seiten_mtime(seiten), "regeln": [],
        "faecher": [{"fach": "Deutsch", "kuerzel": "De"}], "vorhandene": _ISERV_FAECHER,
        "pflicht": zuerst,
    })
    assert ohne.status_code == 400 and "Es fehlt das Kürzel bei" in ohne.json()["fehler"]
    _mit_kuerzeln(seiten, *zuerst)
    knopf = seiten.get("/buecherliste/fach").text.split('id="druck-oeffnen"')[1].split(">")[0]
    assert "data-faecher-zuerst" not in knopf


def test_ohne_planungsdatei_ist_faecher_bearbeiten_gesperrt(seiten: TestClient) -> None:
    _anmelden(seiten)
    seite = seiten.get("/buecherliste/fach").text
    knopf = seite.split('data-menue="faecher-menue"')[1].split(">")[0]
    assert "disabled" in knopf
    assert 'id="faecher-menue"' not in seite


def test_jahrgaenge_bearbeiten_oeffnet_dasselbe_menue(seiten: TestClient, abgeglichen: dict) -> None:
    def menue(ansicht: str) -> str:
        seite = seiten.get(f"/buecherliste/{ansicht}").text
        return seite.split('<dialog id="faecher-menue"')[1].split("</dialog>")[0]

    kopf = seiten.get("/buecherliste/jahrgang").text.split('data-menue="faecher-menue"')[1]
    assert kopf.split("</button>")[0] == ">Jahrgänge bearbeiten"
    assert menue("jahrgang") == menue("fach")
    assert "faecher-menue" not in seiten.get("/buecherliste/verlag").text


def test_ohne_planungsdatei_ist_jahrgaenge_bearbeiten_gesperrt(seiten: TestClient) -> None:
    _anmelden(seiten)
    seite = seiten.get("/buecherliste/jahrgang").text
    assert "disabled" in seite.split('data-menue="faecher-menue"')[1].split(">")[0]
    assert 'id="faecher-menue"' not in seite


def test_der_vorschlag_kommt_aus_den_iserv_listen(seiten: TestClient, abgeglichen: dict) -> None:
    """Die Listen des Fakes sind individuell: jedes Fach ist dort Freiwillig."""
    seite = seiten.get("/buecherliste/fach").text
    vorschlag = json.loads(seite.split("data-vorschlag='")[1].split("'")[0])
    assert vorschlag["Latein"] == {"5": "Freiwillig"}
    assert vorschlag["Erdkunde"] == {"6": "Freiwillig"}


def test_eine_regel_ueber_isbns_und_ihre_titel_im_menue(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    regel = {"name": "Deutsch 5", "jahrgaenge": "5", "optionen": "978-3-06-000000-5",
             "mindestens": 1, "hoechstens": 1}
    antwort = _faecher_speichern(seiten, abgeglichen["mtime"], [
        {"fach": "Deutsch", "kuerzel": "De", "status": {5: "Wahlpflicht"}}], [regel])
    assert antwort.status_code == 200, antwort.text
    menue = seiten.get("/buecherliste/fach/Deutsch").text.split(
        'id="faecher-menue"')[1].split("</dialog>")[0]
    assert "978-3-06-000000-5: Deutschbuch 5" in menue

    # Ein Buch, das in Jahrgang 6 nicht steht, hält das Speichern auf.
    antwort = _faecher_speichern(seiten, antwort.json()["mtime"], [
        {"fach": "Deutsch", "kuerzel": "De", "status": {5: "Wahlpflicht", 6: "Wahlpflicht"}}],
        [{**regel, "jahrgaenge": "5-6"}])
    assert antwort.status_code == 400
    assert "Das Buch 978-3-06-000000-5 steht in diesem Schuljahr nicht in Jahrgang 6." \
        in antwort.json()["fehler"]


def test_faecher_bearbeiten_aendert_die_jahrgangsspalten(
    seiten: TestClient, abgeglichen: dict, einstellungen: Einstellungen,
) -> None:
    antwort = seiten.post("/api/buchplanung/faecher", json={
        "schuljahr": "2026/2027", "mtime": abgeglichen["mtime"], "jahrgaenge": [7, 5, 6],
        "faecher": [{"fach": "Deutsch", "kuerzel": "De", "status": {5: "Pflicht", 9: "Pflicht"}}],
        "regeln": []})
    assert antwort.status_code == 200, antwort.text
    stand = lies_datei(_datei(einstellungen))
    assert stand.jahrgangsspalten == (5, 6, 7)
    # Jahrgang 9 gibt es nicht mehr: sein Status fällt weg.
    assert stand.fachangabe("Deutsch").status == ((5, "Pflicht"),)
    menue = seiten.get("/buecherliste/fach").text.split('id="faecher-menue"')[1]
    koepfe = re.findall(r'class="jahrgang-eingabe"[^>]*value="(\d*)"', menue)
    assert koepfe[:3] == ["5", "6", "7"]

    antwort = seiten.post("/api/buchplanung/faecher", json={
        "schuljahr": "2026/2027", "mtime": antwort.json()["mtime"], "jahrgaenge": [5, 5],
        "faecher": [], "regeln": []})
    assert antwort.status_code == 400
    assert antwort.json()["fehler"] == "Jahrgang 5 steht zweimal da."


# ── Wahlbereiche aus den Wahlregeln ──────────────────────────────────────────


def _als_paket(monkeypatch: pytest.MonkeyPatch, abschnitte: list[tuple[str, dict[str, list[str]]]],
               ) -> None:
    """Der Fake führt Jahrgang 5 als Paketliste mit diesen Abschnitten (Titel → ISBNs)."""
    liste, kopf = _Schuljahre.get_booklist, _Schuljahre.get_booklists

    def get_booklist(self: _Schuljahre, schoolyear_id: str, booklist_id: int) -> dict:
        roh = liste(self, schoolyear_id, booklist_id)
        if (schoolyear_id, booklist_id) != ("2026/2027", 105):
            return roh
        items = {i["series"]: i for i in roh["sections"][0]["options"][0]["items"]}
        return {"sections": [
            {"title": titel, "position": n, "options": [
                {"title": name, "items": [items[isbn] for isbn in isbns]}
                for name, isbns in optionen.items()]}
            for n, (titel, optionen) in enumerate(abschnitte)]}

    monkeypatch.setattr(_Schuljahre, "get_booklist", get_booklist)
    monkeypatch.setattr(_Schuljahre, "get_booklists", lambda self, jahr: [
        {**k, "package": k["grade"] == 5, "title": f"Jahrgang {k['grade']}"}
        for k in kopf(self, jahr)])


def test_die_jahrgangsliste_schlaegt_wahlbereiche_vor(
    seiten: TestClient, abgeglichen: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vorgabe vom 2026-12-29: das Wahlbuch steht im Grundpaket, der
    Wahlbereich der Regel fehlt in IServ."""
    antwort = _faecher_speichern(seiten, abgeglichen["mtime"], [
        {"fach": "Deutsch", "kuerzel": "De", "status": {"5": "Pflicht"}},
        {"fach": "Latein", "kuerzel": "La", "status": {"5": "Wahlpflicht"}},
        {"fach": "Französisch", "kuerzel": "Fr", "status": {"5": "Wahlpflicht"}},
    ], [{"name": "2. Fremdsprache", "jahrgaenge": "5", "optionen": "La, Fr",
         "mindestens": 1, "hoechstens": 1}])
    assert antwort.status_code == 200, antwort.text
    _als_paket(monkeypatch, [("default", {"default": [DEUTSCH, KAUF]})])
    seite = seiten.get("/buecherliste/jahrgang/5").text
    teile = seite.split('id="paketteile"')[1].split('id="gesamtansicht"')
    grund, wahl = teile[0].split("Wahlbereiche</h2>")
    assert ('<span class="markierung markierung-stelle-ausmusterung" title="Buchreihe gehört '
            'nicht ins Grundpaket">Wörterbuch Latein</span>') in _zeile_von(grund, KAUF)
    assert "markierung" not in _zeile_von(grund, DEUTSCH)
    blau = 'class="markierung markierung-einfuehrung markierung-ohne-strich" title='
    assert f'{blau}"Wahlbereich fehlt in IServ">2. Fremdsprache</span></h3>' in wahl
    assert f'{blau}"Option fehlt in IServ">Französisch</span></h4>' in wahl
    assert ('<span class="markierung markierung-stelle-einfuehrung" title="Buchreihe gehört '
            'in die Option „Latein“">Wörterbuch Latein</span>') in _zeile_von(wahl, KAUF)
    # In einer Tabelle steht das Buch einmal, ohne Stelle.
    gesamt = teile[1].split("</table>")[0]
    assert gesamt.count(f'<tr data-isbn="{KAUF}"') == 1 and "markierung-stelle" not in gesamt
    assert "Wahlbereiche prüfen" in seiten.get("/buecherliste/jahrgang").text

    # Richtig eingeteilt, nur anders benannt: kein Vorschlag.
    richtig = [("default", {"default": [DEUTSCH]}), ("Sprachen", {"L": [KAUF], "F": []})]
    monkeypatch.undo()
    _als_paket(monkeypatch, richtig)
    seite = seiten.get("/buecherliste/jahrgang/5").text.split('id="paketteile"')[1]
    assert "Sprachen</h3>" in seite and "markierung-stelle" not in seite
    assert "Wahlbereiche prüfen" not in seiten.get("/buecherliste/jahrgang").text
