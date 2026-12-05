"""Fach-PDF: Kopf der Bestätigung und Seitenumbruch vor geteilten Tabellen."""

from __future__ import annotations

import io

import pypdf

from buecherlisten.core import layout as L


def _zeile(i: int) -> dict:
    return {"klasse": "5", "titel": f"Buch Nummer {i}", "verlag": "Verlag",
            "isbn": f"978000000{i:04d}", "neupreis": "10,00 EUR", "leihgebuehr": "3,00 EUR",
            "jahrgang_anzahl": 1}


def _tabellen(leih: int, kauf: int) -> dict[str, list[dict]]:
    return {"leih": [_zeile(i) for i in range(leih)], "kauf": [_zeile(100 + i) for i in range(kauf)]}


def _seiten(story: list) -> list[list[str]]:
    puffer = io.BytesIO()
    L.write_pdf(puffer, story, title="t", footer_center="t", blank_pages=set(), quelle=None)
    return [p.extract_text().splitlines() for p in pypdf.PdfReader(puffer).pages]


def _story(tabellen: dict, **kw):
    return L.subject_story("Deutsch", tabellen, "2026/2027", confirmation=True,
                           fkl_map={}, kollegium_map={}, **kw)


def test_kopf_der_bestaetigung_heisst_auszufuellen_durch():
    seiten = _seiten(_story(_tabellen(3, 3)))
    assert "Auszufüllen durch" in seiten[0]
    assert "Zu bestätigen durch" not in seiten[0]


def test_kopf_mit_rueckgabe_heisst_auszufuellen_durch():
    seiten = _seiten(_story(_tabellen(3, 3), return_by="08.09.2026", return_to="AB"))
    assert "Auszufüllen durch" in seiten[0]


def test_geteilte_tabelle_beginnt_auf_der_naechsten_seite_ohne_mehr_blaetter():
    tabellen = _tabellen(16, 10)
    ohne = L._seitenzahl(L._fach_story(
        "Deutsch", tabellen, "2026/2027", confirmation=True, fkl_map={}, kollegium_map={},
        duplex=False, blank_pages=None, confirmation_page_count=None, return_by=None,
        return_to=None, art=L.FACH_LISTE, zusammen=frozenset()))
    seiten = _seiten(_story(tabellen))
    assert len(seiten) == ohne
    assert "Selbst anzuschaffende Buchreihen" not in seiten[0]
    assert "Selbst anzuschaffende Buchreihen" in seiten[1]


def test_tabelle_laenger_als_eine_seite_bleibt_geteilt():
    # 40 Buchreihen passen auch allein nicht auf eine Seite: Ein Umbruch davor
    # brächte nichts, die Tabelle beginnt weiter auf Seite 1.
    seiten = _seiten(_story(_tabellen(40, 0)))
    assert "Leihbare Buchreihen" in seiten[0]
    assert any(z.startswith("Buch Nummer") for z in seiten[0])
    assert any(z.startswith("Buch Nummer") for z in seiten[1])


def test_eine_leere_iserv_liste_sagt_dass_iserv_keine_buchreihen_fuehrt() -> None:
    """Ein Fach aus „Fach hinzufügen“ mit IServ-Stand (Vorgabe vom 2026-12-05);
    Einzahl wie die Einleitung, wenn das Schuljahr nur eine Bücherliste hat."""
    for anzahl, satz in ((3, "Die IServ-Bücherlisten führen"), (1, "Die IServ-Bücherliste führt")):
        art = L.iserv_fach_liste("Schuljahr 26/27", anzahl)
        story = L.subject_story("Kunst", _tabellen(0, 0), "Schuljahr 26/27", art=art)
        text = " ".join(" ".join(seite) for seite in _seiten(story))
        assert f"{satz} für das Fach Kunst im Schuljahr 26/27 keine Buchreihen." in text
    # Mit Buchreihen bleibt es beim gewohnten Satz.
    art = L.iserv_fach_liste("Schuljahr 26/27", 3)
    story = L.subject_story("Kunst", _tabellen(1, 0), "Schuljahr 26/27", art=art)
    assert "Folgende Buchreihe führen" in " ".join(" ".join(s) for s in _seiten(story))
    # Ohne IServ-Stand: ein eigener Satz aus der Planungsdatei …
    story = L.subject_story("Kunst", _tabellen(0, 0), "Schuljahr 26/27", art=L.FACH_LISTE)
    text = " ".join(" ".join(s) for s in _seiten(story))
    assert "Für das Fach Kunst sind im Schuljahr 26/27 derzeit keine Buchreihen vorgesehen." \
        in text
    assert "Folgende" not in text
    # … und mit Prüfauftrag bleibt es vorerst beim gewohnten Text.
    story = L.subject_story("Kunst", _tabellen(0, 0), "Schuljahr 26/27", art=L.FACH_LISTE,
                            confirmation=True, fkl_map={}, kollegium_map={})
    text = " ".join(" ".join(s) for s in _seiten(story))
    assert "Bitte prüfen Sie als Fachkonferenzleitung Kunst" in text
    assert "keine Buchreihen vorgesehen" not in text


def _luecken(story: list) -> list[float]:
    return [f.hoehe for f in story if isinstance(f, L._Luecke)]


def _fach_story(tabellen: dict, luecke: float) -> list:
    return L._fach_story(
        "Deutsch", tabellen, "2026/2027", confirmation=True, fkl_map={}, kollegium_map={},
        duplex=False, blank_pages=None, confirmation_page_count=None, return_by=None,
        return_to=None, art=L.FACH_LISTE, zusammen=frozenset(), luecke=luecke)


def test_luecke_unter_beiden_tabellen_so_gross_wie_ohne_neue_seite():
    """Vorgabe vom 2026-12-05: gleich viel Platz unter den leihbaren und den selbst
    anzuschaffenden Buchreihen, so viel, wie ohne weitere Seite geht."""
    tabellen = _tabellen(3, 3)
    luecken = _luecken(_story(tabellen))
    # Die zweite Lücke gleicht aus, dass vor dem Bestätigungstext der Abstand vor
    # einer Überschrift fehlt: sichtbar sind beide gleich groß.
    # Was sich nicht gleich teilen lässt, bekommt die zweite dazu.
    leih, kauf = luecken
    assert leih > 30 and leih == int(leih)
    assert 0 <= kauf - L.LUECKE_VOR_BESTAETIGUNG - leih < 2
    tabellen["ausgemustert"] = [_zeile(200)]
    leih, kauf = _luecken(_story(tabellen))
    assert 0 <= kauf - leih <= L.LUECKE_REST_HOECHSTENS
    assert len(_seiten(_story(tabellen))) == 1
    # Ein Punkt mehr, und die Bestätigung rutscht auf eine zweite Seite.
    assert L._seitenzahl(_fach_story(tabellen, leih + 1)) == 2


def test_luecke_bringt_keine_weitere_seite():
    for leih, kauf in ((0, 0), (8, 2), (16, 10), (40, 0), (20, 20)):
        tabellen = _tabellen(leih, kauf)
        ohne = L._seitenzahl(_fach_story(tabellen, 0.0))
        story = _story(tabellen)
        assert len(_seiten(story)) == ohne, (leih, kauf)
        # Keine Lücke endet vorzeitig am Seitenende, sonst wären sie ungleich.
        assert not any(f.gekappt for f in story if isinstance(f, L._Luecke)), (leih, kauf)


def test_ohne_bestaetigung_keine_luecke():
    """Eintragungen gibt es nur bei der Bestätigung (Vorgabe vom 2026-12-05)."""
    assert _luecken(L.subject_story("Deutsch", _tabellen(3, 3), "2026/2027")) == []
