"""Schuljahr-Reiter und „Planungsdatei anlegen“ über HTTP (Vorgabe vom 2026-12-04).

Derselbe Fake wie in ``test_planung_http.py``: IServ kennt 2025/2026 und
2026/2027 (das laufende), 2024/2025 nicht mehr. Das Menü „Schuljahr wechseln“
bietet dazu 2027/2028 an, „noch nicht in IServ“.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from test_planung_http import _BUECHER, ALT, DEUTSCH, KAUF, TERRA, FakeClient, _anmelden

from app.main import create_app
from app.settings import Einstellungen
from conftest import TEST_BASIS_URL

pytestmark = pytest.mark.beide_ablagen


@pytest.fixture()
def seiten(einstellungen: Einstellungen) -> TestClient:
    application = create_app(einstellungen=einstellungen, client_factory=FakeClient)
    with TestClient(application, base_url=TEST_BASIS_URL) as testclient:
        _anmelden(testclient)
        yield testclient


def _zeilen(antwort: dict, isbn: str) -> list[tuple]:
    buch = next(b for b in antwort["planung"]["buecher"] if b["isbn"] == isbn)
    return sorted((z["fach"], z["jahrgang"], z["leihbar"], z["eingefuehrt_ab"],
                   z["ausgemustert_nach"]) for z in buch["planung"])


def _anlegen(seiten: TestClient, schuljahr: str, weg: str, **mehr) -> dict:
    antwort = seiten.post("/api/buchplanung/anlegen",
                          json={"schuljahr": schuljahr, "weg": weg, **mehr})
    assert antwort.status_code == 200, antwort.text
    return antwort.json()


def ausgefuellt(vorschlag: dict) -> list[dict]:
    """Die vorgeschlagenen Fächer, mit Kürzel und Kürzel der Leitung, wo sie fehlen."""
    return [{**zeile, "kuerzel": zeile["kuerzel"] or f"K{nummer}",
             "fkl_kuerzel": zeile["fkl_kuerzel"] or "Bsp"}
            for nummer, zeile in enumerate(vorschlag["zeilen"])]


def _anlegen_wie_vorgeschlagen(seiten: TestClient, schuljahr: str, weg: str, **mehr) -> dict:
    """Anlegen; fragt der Server nach Fach und Jahrgang, gilt die Vorauswahl, und
    Fächer und Regeln wie vorgeschlagen, mit erfundenen Kürzeln."""
    antwort = _anlegen(seiten, schuljahr, weg, **mehr)
    koerper = dict(mehr)
    if "token" in antwort:
        auswahl = {b["isbn"]: b["vorauswahl"] for b in antwort["auswahl"]}
        koerper.update(token=antwort["token"], auswahl=auswahl)
        if "vorschlag" not in antwort:
            antwort = _anlegen(seiten, schuljahr, weg, **koerper)
    return _anlegen(seiten, schuljahr, weg, **koerper, faecher=ausgefuellt(antwort["vorschlag"]),
                    regeln=antwort["vorschlag"]["regeln"])


def _waehle(seiten: TestClient, kennung: str) -> None:
    antwort = seiten.post("/api/schuljahr", json={"kennung": kennung})
    assert antwort.status_code == 200, antwort.text


# ── Schuljahr ────────────────────────────────────────────────────────────────


def test_die_schuljahre_mit_dem_naechsten_noch_nicht_in_iserv(seiten: TestClient) -> None:
    daten = seiten.get("/api/schuljahre").json()
    assert daten["ausgewaehlt"]["kennung"] == "2026/2027"
    assert [(j["kennung"], j["in_iserv"]) for j in daten["schuljahre"]] == [
        ("2027/2028", False), ("2026/2027", True), ("2025/2026", True)]
    assert daten["schuljahre"][0]["name"] == "Schuljahr 27/28"
    assert daten["schuljahre"][0]["zeitraum"] == "noch nicht in IServ"


def test_der_reiter_oeffnet_das_menue_ohne_aufklappen(seiten: TestClient) -> None:
    text = seiten.get("/buecherliste/fach").text
    reiter = text.split('id="schuljahr-reiter"')[1].split("</li>")[0]
    assert "glyphicon-calendar" in reiter and "dropdown" not in reiter
    assert 'id="schuljahr-menue"' in text and "Schuljahr wechseln" in text


def test_ein_schuljahr_das_es_nicht_gibt_wird_abgewiesen(seiten: TestClient) -> None:
    antwort = seiten.post("/api/schuljahr", json={"kennung": "1999/2000"})
    assert antwort.status_code == 400
    assert "steht nicht zur Wahl" in antwort.json()["fehler"]


def test_die_wahl_gilt_bis_zum_naechsten_start(einstellungen: Einstellungen) -> None:
    application = create_app(einstellungen=einstellungen, client_factory=FakeClient)
    with TestClient(application, base_url=TEST_BASIS_URL) as client:
        _anmelden(client)
        _waehle(client, "2025/2026")
        assert client.get("/api/schuljahre").json()["ausgewaehlt"]["kennung"] == "2025/2026"
    neu = create_app(einstellungen=einstellungen, client_factory=FakeClient)
    with TestClient(neu, base_url=TEST_BASIS_URL) as client:
        _anmelden(client)
        assert client.get("/api/schuljahre").json()["ausgewaehlt"]["kennung"] == "2026/2027"


# ── Anlegen aus IServ ────────────────────────────────────────────────────────


def test_aus_iserv_mit_rueckblick_und_genehmigt_vom_system(seiten: TestClient) -> None:
    frage = _anlegen(seiten, "2026/2027", "iserv")
    # Terra: zwei Fächer, und in den Listen zweier Jahrgänge (5 im Vorjahr, 6 heuer).
    assert [b["isbn"] for b in frage["auswahl"]] == [TERRA]
    antwort = _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    # 2025/2026 ist das älteste Schuljahr mit Bücherlisten.
    assert _zeilen(antwort, DEUTSCH) == [("Deutsch", 5, True, "vor 2026/2027", "")]
    assert _zeilen(antwort, KAUF) == [("Latein", 5, False, "2026/2027", "")]
    # Jg. 5 im Vorjahr, Jg. 6 heuer: dort neu, in Jg. 5 nach dem Vorjahr weg.
    assert _zeilen(antwort, TERRA) == [
        ("Erdkunde", 5, True, "vor 2026/2027", "2025/2026"),
        ("Erdkunde", 6, True, "2026/2027", ""),
        ("Politik", 5, True, "vor 2026/2027", "2025/2026"),
        ("Politik", 6, True, "2026/2027", "")]
    assert _zeilen(antwort, ALT) == [("Chemie", 9, True, "vor 2026/2027", "2025/2026")]
    for buch in antwort["planung"]["buecher"]:
        for zeile in buch["planung"]:
            assert zeile["antrag_einfuehrung"]["ergebnis"] == "genehmigt"
            assert zeile["antrag_einfuehrung"]["signatur"] == "System"
            if zeile["ausgemustert_nach"]:
                assert zeile["antrag_ausmusterung"]["signatur"] == "System"


def test_eine_eingefuehrte_zeile_zeigt_ihr_jahr_statt_eingefuehrt(seiten: TestClient) -> None:
    _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    text = seiten.get("/buecherliste/fach/Deutsch").text
    assert ('<span class="planung-gesperrt klein grau" data-gesperrt="einfuehrung" '
            'tabindex="0">vor 2026/2027</span>') in " ".join(text.split())


def test_das_buchmenue_nennt_die_entscheidung_des_systems_nur_im_aenderungsbereich(
    seiten: TestClient,
) -> None:
    """„… genehmigt am … durch System“ steht nur zu einer Einführung ab diesem
    Schuljahr und zu einer Ausmusterung nach dem Vorjahr oder später (Terra in
    Erdkunde: Jg. 6 neu 2026/2027, Jg. 5 aus nach 2025/2026). Die Einführung
    „vor 2026/2027“ in Deutsch bekommt keine; die PDFs lassen alle aus
    (``test_planungsdruck.py``)."""
    _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    deutsch = seiten.get("/buecherliste/fach/Deutsch").text
    assert "<span>Einführung</span>" not in deutsch
    assert "durch System" not in deutsch
    erdkunde = seiten.get("/buecherliste/fach/Erdkunde").text
    assert "<span>Einführung</span>" in erdkunde
    assert "<span>Ausmusterung</span>" in erdkunde
    assert "durch System" in erdkunde


def test_angelegt_wird_nie_ueber_eine_vorhandene_datei(seiten: TestClient) -> None:
    _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    antwort = seiten.post("/api/buchplanung/anlegen",
                          json={"schuljahr": "2026/2027", "weg": "iserv"})
    assert antwort.status_code == 400
    assert "schon eine Planungsdatei" in antwort.json()["fehler"]


def test_mehrere_faecher_in_mehreren_jahrgaengen_fragen_nach(
    seiten: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    jahr = {j: list(b) for j, b in _BUECHER["2026/2027"].items()}
    jahr[5].append((TERRA, "Terra 5/6", ["Erdkunde", "Politik"], "Klett", 25.0, True))
    monkeypatch.setitem(_BUECHER, "2026/2027", jahr)

    frage = _anlegen(seiten, "2026/2027", "iserv")
    assert [b["isbn"] for b in frage["auswahl"]] == [TERRA]
    terra = frage["auswahl"][0]
    assert (terra["faecher"], terra["jahrgaenge"]) == (["Erdkunde", "Politik"], [5, 6])

    # Ein Jahrgang ohne Fach wird abgewiesen; das Geholte bleibt.
    falsch = seiten.post("/api/buchplanung/anlegen", json={
        "schuljahr": "2026/2027", "weg": "iserv", "token": frage["token"],
        "auswahl": {TERRA: [["Erdkunde", 5]]}})
    assert falsch.status_code == 400
    assert "Jahrgang 6" in falsch.json()["fehler"]

    auswahl = {TERRA: [["Erdkunde", 5], ["Politik", 6]]}
    schritt = _anlegen(seiten, "2026/2027", "iserv", token=frage["token"], auswahl=auswahl)
    # Die Fächer zeigen die Auswahl: Erdkunde nur in 5, Politik nur in 6.
    status = {z["fach"]: z["status"] for z in schritt["vorschlag"]["zeilen"]}
    assert status["Erdkunde"] == {"5": "Freiwillig"}
    assert status["Politik"] == {"6": "Freiwillig"}
    antwort = _anlegen(seiten, "2026/2027", "iserv", token=frage["token"], auswahl=auswahl,
                       faecher=ausgefuellt(schritt["vorschlag"]), regeln=[])
    assert _zeilen(antwort, TERRA) == [("Erdkunde", 5, True, "vor 2026/2027", ""),
                                       ("Politik", 6, True, "2026/2027", "")]


def _mit_paketlisten(monkeypatch: pytest.MonkeyPatch, wahlbereich: dict) -> list[int]:
    """2026/2027 als Paketlisten: Jahrgang 5 mit Deutsch im Grundpaket und
    ``wahlbereich``. Gibt die Listen zurück, die IServ liefert, je Abruf einmal."""
    klasse = type(FakeClient.schoolyears)
    abgerufen: list[int] = []
    roh = klasse.get_booklist

    def get_booklists(self: object, schoolyear_id: str) -> list[dict]:
        # Keinen Rückblick: das Vorjahr hat keine Listen.
        return [{"id": 105, "grade": 5, "package": True}] if schoolyear_id == "2026/2027" else []

    def get_booklist(self: object, schoolyear_id: str, booklist_id: int) -> dict:
        abgerufen.append(booklist_id)
        liste = roh(self, schoolyear_id, booklist_id)
        return {"sections": [{"title": "default", "options": [
            {"title": "default", "items": liste["sections"][0]["options"][0]["items"]}]},
            wahlbereich]}

    monkeypatch.setitem(_BUECHER, "2026/2027", {5: _BUECHER["2026/2027"][5]})
    # An der Klasse, nicht an der Instanz: sonst bliebe nach dem Test eine
    # gebundene Methode an ihr, und spätere Tests patchten die Klasse vergebens.
    monkeypatch.setattr(klasse, "get_booklists", get_booklists)
    monkeypatch.setattr(klasse, "get_booklist", get_booklist)
    return abgerufen


def _option(titel: str, isbn: str, fach: str) -> dict:
    return {"title": titel, "items": [{"borrowable": True, "series": isbn, "series_data": {
        "isbn": isbn, "title": titel, "subjectsFlat": [fach], "publisher": "Klett"}}]}


RELI = "9783120066088"
PHILO = "9783661211015"


def test_aus_iserv_kommen_faecher_und_wahlregeln_mit(
    seiten: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    abgerufen = _mit_paketlisten(monkeypatch, {"title": "Religion", "options": [
        _option("Religion", RELI, "Religion"), {"title": "Werte und Normen", "items": []}]})
    schritt = _anlegen(seiten, "2026/2027", "iserv")
    # Rückblick und Wahlbereiche lesen dieselbe Liste: IServ wird einmal gefragt.
    assert abgerufen == [105]
    assert schritt["auswahl"] == [] and 'data-teile=' in schritt["faecher"]
    vorschlag = schritt["vorschlag"]
    assert vorschlag["jahrgaenge"] == [5]
    assert {z["fach"]: z["status"] for z in vorschlag["zeilen"]} == {
        "Deutsch": {"5": "Pflicht"}, "Latein": {"5": "Pflicht"},
        "Religion": {"5": "Wahlpflicht"}, "Werte und Normen": {"5": "Wahlpflicht"}}
    assert [(r["name"], r["jahrgaenge"], r["optionen"]) for r in vorschlag["regeln"]] == [
        ("Religion", "5", "Religion, Werte und Normen")]
    koerper = {"token": schritt["token"], "auswahl": {}}

    # Ohne Kürzel wird nichts geschrieben.
    ohne = seiten.post("/api/buchplanung/anlegen", json={
        "schuljahr": "2026/2027", "weg": "iserv", **koerper, "faecher": vorschlag["zeilen"],
        "regeln": vorschlag["regeln"]})
    assert ohne.status_code == 400
    assert ohne.json()["fehler"].startswith("Es fehlt das Kürzel bei Deutsch, Latein, ")

    faecher = [{**z, "kuerzel": z["fach"][:2], "fkl_kuerzel": "Bsp"} for z in vorschlag["zeilen"]]
    # Die Regel nennt die Fächer noch über ihre Namen: so passt sie zu keinem Kürzel.
    falsch = seiten.post("/api/buchplanung/anlegen", json={
        "schuljahr": "2026/2027", "weg": "iserv", **koerper, "faecher": faecher,
        "regeln": vorschlag["regeln"]})
    assert falsch.status_code == 400 and "bei keinem Fach" in falsch.json()["fehler"]

    regeln = [{**vorschlag["regeln"][0], "optionen": "Re, We"}]
    antwort = _anlegen(seiten, "2026/2027", "iserv", **koerper, faecher=faecher, regeln=regeln)
    assert antwort["planung"]["schuljahr"] == "2026/2027"
    seite = seiten.get("/buecherliste/fach").text
    assert 'value="Re, We"' in seite and 'value="Bsp"' in seite


def test_ein_unklarer_wahlbereich_braucht_eine_regel_von_hand(
    seiten: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mit_paketlisten(monkeypatch, {"title": "Religion", "options": [
        _option("Religion A", RELI, "Religion"), _option("Religion B", PHILO, "Religion"),
        {"title": "Werte und Normen", "items": []}]})
    schritt = _anlegen(seiten, "2026/2027", "iserv")
    vorschlag = schritt["vorschlag"]
    assert vorschlag["regeln"] == []
    assert vorschlag["offen"] == [
        "Jahrgang 5, Wahlbereich „Religion“: Religion A (Religion); Religion B (Religion); "
        "Werte und Normen (Werte und Normen) - daraus ließ sich keine Regel ablesen. Bitte "
        "von Hand eintragen."]
    assert "Nicht aus IServ übernommen" in schritt["faecher"]
    faecher = [{**z, "kuerzel": z["fach"][:2], "fkl_kuerzel": "Bsp"} for z in vorschlag["zeilen"]]
    koerper = {"schuljahr": "2026/2027", "weg": "iserv", "token": schritt["token"],
               "auswahl": {}, "faecher": faecher}
    ohne = seiten.post("/api/buchplanung/anlegen", json={**koerper, "regeln": []})
    assert ohne.status_code == 400
    assert "Wahlpflicht, aber keine Wahlregel" in ohne.json()["fehler"]
    antwort = _anlegen(seiten, **koerper, regeln=[
        {"name": "Religion", "jahrgaenge": "5", "optionen": f"{RELI}, {PHILO}, We",
         "mindestens": 1, "hoechstens": 1}])
    assert antwort["planung"]["schuljahr"] == "2026/2027"


def test_ein_unbekanntes_token_faengt_von_vorn_an(seiten: TestClient) -> None:
    antwort = seiten.post("/api/buchplanung/anlegen", json={
        "schuljahr": "2026/2027", "weg": "iserv", "token": "weg", "auswahl": {}})
    assert antwort.status_code == 409
    assert "noch einmal beginnen" in antwort.json()["fehler"]


# ── Ein Schuljahr, das IServ noch nicht kennt ────────────────────────────────


def test_das_naechste_schuljahr_aus_den_listen_des_vorjahrs(seiten: TestClient) -> None:
    _waehle(seiten, "2027/2028")
    leer = seiten.get("/buecherliste/fach").text
    assert 'id="anlegen-menue"' in leer
    assert "(Schuljahr noch nicht angelegt)" in leer
    assert 'value="iserv" disabled' in leer

    antwort = _anlegen_wie_vorgeschlagen(seiten, "2027/2028", "iserv_vorjahr")
    assert antwort["planung"]["schuljahr"] == "2027/2028"
    assert _zeilen(antwort, TERRA) == [("Erdkunde", 6, True, "2026/2027", ""),
                                       ("Politik", 6, True, "2026/2027", "")]
    # Was schon im Vorjahr fehlte, ist vor zwei Jahren ausgemustert: nicht dabei.
    assert ALT not in {b["isbn"] for b in antwort["planung"]["buecher"]}


def test_ohne_iserv_zeigen_die_seiten_die_datei_ohne_vergleich(seiten: TestClient) -> None:
    _waehle(seiten, "2027/2028")
    _anlegen_wie_vorgeschlagen(seiten, "2027/2028", "iserv_vorjahr")
    fach = seiten.get("/buecherliste/fach/Deutsch").text
    assert "Deutschbuch 5" in fach
    assert "nicht in IServ" not in fach
    assert "IServ-Vergleich" not in fach
    assert "Schuljahr noch nicht angelegt" in fach      # „IServ-Stand benutzen“ gesperrt
    jahrgaenge = seiten.get("/buecherliste/jahrgang").text
    assert 'href="/buecherliste/jahrgang/5"' in jahrgaenge
    liste = seiten.get("/buecherliste/jahrgang/5").text
    assert "Laut Planungsdatei" in liste and "Deutschbuch 5" in liste
    assert seiten.get("/buecherliste/aenderungen").status_code == 200
    # Der Jahrgang druckt IServ - das gibt es hier nicht.
    antwort = seiten.get("/buecherliste/jahrgang/pdf?jahrgaenge_auswahl=alle")
    assert antwort.status_code == 409
    # Der Verlag druckt ohne IServ-Stand die Datei, mit allem Künftigen
    # (Vorgabe vom 2026-12-12); sein Druckmenü ist offen.
    verlag = seiten.get("/buecherliste/verlag").text
    assert "Planungsdatei oder die Bücherlisten" not in verlag
    antwort = seiten.get("/buecherliste/verlag/pdf?verlage_auswahl=alle")
    assert antwort.status_code == 200, antwort.text
    assert antwort.content.startswith(b"%PDF")
    assert seiten.get("/buecherliste/verlag/pdf?verlage_auswahl=alle&iserv_stand=1"
                      ).status_code == 409


# ── Verglichen wird mit dem Schuljahr der Datei ───────────────────────────


def test_ein_frueheres_schuljahr_wird_mit_seinen_listen_verglichen(seiten: TestClient) -> None:
    """Vorgabe vom 2026-12-04: die Datei immer gegen das zugehörige Schuljahr.

    2025/2026 führt das Chemiebuch noch und das Latein-Wörterbuch nicht -
    gegen 2026/2027 verglichen, wäre beides eine Abweichung.
    """
    _waehle(seiten, "2025/2026")
    _anlegen_wie_vorgeschlagen(seiten, "2025/2026", "iserv")
    chemie = seiten.get("/buecherliste/fach/Chemie").text
    assert 'data-schuljahr="2025/2026"' in chemie
    tabelle = chemie.split("<table", 1)[1].split("</table>", 1)[0]
    assert "Chemie heute 9" in tabelle
    # Keine Markierung des Vergleichs (die Legende im Kopf zählt nicht).
    assert 'class="markierung' not in tabelle and "nur in IServ" not in tabelle
    assert seiten.get("/buecherliste/fach/Latein").status_code == 404


def test_eine_umbenannte_datei_gilt_fuer_das_schuljahr_ihres_namens(
    seiten: TestClient, einstellungen: Einstellungen,
) -> None:
    import shutil
    _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    alt, neu = (einstellungen.buchplanung_pfad(k) for k in ("2026/2027", "2027/2028"))
    assert alt is not None and neu is not None
    shutil.copy(alt, neu)
    planung = seiten.get("/api/buchplanung", params={"schuljahr": "2027/2028"}).json()["planung"]
    assert (planung["schuljahr"], planung["vorjahr"]) == ("2027/2028", "2026/2027")


def test_der_abgleich_ohne_angabe_nimmt_das_ausgewaehlte_schuljahr(
    seiten: TestClient, einstellungen: Einstellungen,
) -> None:
    _waehle(seiten, "2025/2026")
    antwort = seiten.post("/api/buchplanung/abgleich", json={})
    assert antwort.status_code == 200, antwort.text
    assert antwort.json()["planung"]["schuljahr"] == "2025/2026"
    _waehle(seiten, "2027/2028")
    antwort = seiten.post("/api/buchplanung/abgleich", json={})
    assert antwort.status_code == 400
    assert "noch nicht" in antwort.json()["fehler"]


# ── Kopie ────────────────────────────────────────────────────────────────────


def test_die_kopie_braucht_die_datei_des_vorjahrs(seiten: TestClient) -> None:
    _waehle(seiten, "2027/2028")
    antwort = seiten.post("/api/buchplanung/anlegen",
                          json={"schuljahr": "2027/2028", "weg": "kopie"})
    assert antwort.status_code == 400
    assert "keine Planungsdatei" in antwort.json()["fehler"]


def test_die_kopie_der_vorjahresdatei(seiten: TestClient, einstellungen: Einstellungen) -> None:
    _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    _waehle(seiten, "2027/2028")
    menue = seiten.get("/buecherliste/fach").text
    assert 'value="kopie" checked' in menue

    antwort = _anlegen_wie_vorgeschlagen(seiten, "2027/2028", "kopie",
                                         abgelehnte_mitnehmen=False)
    assert antwort["planung"]["schuljahr"] == "2027/2028"
    # Nach 2025/2026 ganz ausgemustert: schon im Vorjahr weg, also nicht dabei.
    assert ALT not in {b["isbn"] for b in antwort["planung"]["buecher"]}
    # TERRA lief im Vorjahr in Jg. 6 weiter: das Buch bleibt samt alter Zeile.
    assert ("Erdkunde", 5, True, "vor 2026/2027", "2025/2026") in _zeilen(antwort, TERRA)
    pfad = einstellungen.buchplanung_pfad("2027/2028")
    assert pfad is not None and pfad.is_file()


def test_alles_unter_buecherlisten_nimmt_das_ausgewaehlte_schuljahr(
    seiten: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fach, Anträge, Verlag, Jahrgang - Übersichten, Einzelseiten und die
    PDFs holen IServ für das ausgewählte Schuljahr (hier 2025/2026, nicht das
    laufende 2026/2027) und lesen dessen Planungsdatei."""
    from test_planung_http import _Schuljahre

    from app.api import buecherliste

    geholt: set[str] = set()
    echte = _Schuljahre.get_booklists
    monkeypatch.setattr(_Schuljahre, "get_booklists",
                        lambda self, kennung: geholt.add(kennung) or echte(self, kennung))
    pdf_jahre: list[str] = []

    def erzeuge(daten, **_):
        from buecherlisten.core.erzeugen import ErzeugtesPdf
        pdf_jahre.append(daten.schuljahr_id)
        return [ErzeugtesPdf(b"%PDF-1.4", "x.pdf", "t")]

    monkeypatch.setattr(buecherliste, "erzeuge_buecherlisten_pdfs", erzeuge)
    _waehle(seiten, "2025/2026")
    _anlegen_wie_vorgeschlagen(seiten, "2025/2026", "iserv")
    geholt.clear()
    for pfad in ("/buecherliste/fach", "/buecherliste/fach/Chemie", "/buecherliste/aenderungen",
                 "/buecherliste/verlag", "/buecherliste/verlag/Westermann",
                 "/buecherliste/jahrgang", "/buecherliste/jahrgang/9"):
        antwort = seiten.get(pfad)
        assert antwort.status_code == 200, pfad
        assert 'data-schuljahr="2025/2026"' in antwort.text, pfad
    for pfad in ("/buecherliste/fach/pdf?faecher_auswahl=alle",
                 "/buecherliste/verlag/pdf?verlage_auswahl=alle",
                 "/buecherliste/jahrgang/pdf?jahrgaenge_auswahl=alle"):
        assert seiten.get(pfad).status_code == 200, pfad
    assert geholt == {"2025/2026"}
    assert pdf_jahre == ["2025/2026"] * 3


def test_die_kopie_fragt_erst_nach_faechern_und_wahlregeln(
    seiten: TestClient, einstellungen: Einstellungen,
) -> None:
    """Auch die Kopie schreibt erst mit bestätigten Fächern (Vorgabe vom 2026-12-18).

    Wie in „Fächer bearbeiten“ kommen Fächer und Jahrgänge dazu oder weg;
    jedes Fach braucht Kürzel und Kürzel der Fachkonferenzleitung.
    """
    _anlegen_wie_vorgeschlagen(seiten, "2026/2027", "iserv")
    _waehle(seiten, "2027/2028")
    schritt = _anlegen(seiten, "2027/2028", "kopie")
    pfad = einstellungen.buchplanung_pfad("2027/2028")
    assert "token" not in schritt and (pfad is None or not pfad.is_file())
    assert "Planungsdatei des Vorjahrs" in schritt["faecher"]
    assert 'data-planung="jahrgaenge-bearbeiten"' in schritt["faecher"]
    assert 'data-vorlage="faecher-neue-zeile"' in schritt["faecher"]
    vorschlag = schritt["vorschlag"]
    # Die Kürzel des Vorjahrs sind schon da.
    assert vorschlag["zeilen"] and all(z["kuerzel"] and z["fkl_kuerzel"]
                                       for z in vorschlag["zeilen"])
    koerper = {"schuljahr": "2027/2028", "weg": "kopie", "regeln": vorschlag["regeln"]}

    neu = {"fach": "Informatik", "kuerzel": "Inf", "fkl_kuerzel": "", "status": {"11": "Freiwillig"}}
    ohne = seiten.post("/api/buchplanung/anlegen", json={
        **koerper, "faecher": [*vorschlag["zeilen"], neu], "jahrgaenge": [5, 6, 11]})
    assert ohne.status_code == 400
    assert ohne.json()["fehler"] == "Es fehlt das Kürzel der Fachkonferenzleitung bei Informatik."

    antwort = _anlegen(seiten, **koerper, jahrgaenge=[5, 6, 11],
                       faecher=[*vorschlag["zeilen"], {**neu, "fkl_kuerzel": "Bsp"}])
    assert antwort["planung"]["schuljahr"] == "2027/2028"
    assert pfad is not None or einstellungen.buchplanung_pfad("2027/2028") is not None
    seite = seiten.get("/buecherliste/fach").text
    assert 'value="Informatik"' in seite and 'value="Inf"' in seite


def test_beim_anlegen_aus_iserv_kommen_faecher_dazu(
    seiten: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ein Fach ohne Bücher kommt dazu, eines, das IServ nur als Option kennt, fällt weg."""
    _mit_paketlisten(monkeypatch, {"title": "Religion", "options": [
        _option("Religion", RELI, "Religion"), {"title": "Werte und Normen", "items": []}]})
    schritt = _anlegen(seiten, "2026/2027", "iserv")
    vorschlag = schritt["vorschlag"]
    gesperrt = {z["fach"] for z in vorschlag["zeilen"] if z["gesperrt"]}
    assert "Werte und Normen" not in gesperrt and "Deutsch" in gesperrt
    faecher = [{**z, "kuerzel": z["fach"][:2], "fkl_kuerzel": "Bsp"}
               for z in vorschlag["zeilen"] if z["fach"] != "Werte und Normen"]
    faecher.append({"fach": "Sport", "kuerzel": "Sp", "fkl_kuerzel": "Bsp",
                    "status": {"5": "Pflicht"}})
    koerper = {"token": schritt["token"], "auswahl": {}, "jahrgaenge": [5]}
    # Ein Fach mit Büchern lässt sich nicht weglassen.
    weg = seiten.post("/api/buchplanung/anlegen", json={
        "schuljahr": "2026/2027", "weg": "iserv", **koerper,
        "faecher": [f for f in faecher if f["fach"] != "Deutsch"], "regeln": []})
    assert weg.status_code == 400 and "passen nicht mehr" in weg.json()["fehler"]
    regeln = [{"name": "Religion", "jahrgaenge": "5", "optionen": "Re", "mindestens": 1,
               "hoechstens": 1}]
    antwort = _anlegen(seiten, "2026/2027", "iserv", **koerper, faecher=faecher, regeln=regeln)
    assert antwort["planung"]["schuljahr"] == "2026/2027"
    seite = seiten.get("/buecherliste/fach").text
    assert 'value="Sport"' in seite and 'value="Werte und Normen"' not in seite
