"""Fach-PDF: Kopf der Bestätigung und Seitenumbruch vor geteilten Tabellen."""

from __future__ import annotations

import io
import math

import pypdf
import pytest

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
        return_to=None, art=L.FACH_LISTE))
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
    """Der Leerraum zum Eintragen unter den leihbaren und den selbst
    anzuschaffenden Buchreihen (zusätzlich zum Abschnittsabstand)."""
    return [f.extra for f in story if isinstance(f, L._Abstand) and f.rolle]


def _zeilen_mit_hoehe(seite: pypdf.PageObject) -> list[tuple[float, float, str]]:
    """(Grundlinie, Schriftgröße, Text) je Textstück der Seite."""
    stuecke: list[tuple[float, float, str]] = []

    def besuch(text: str, cm: list, tm: list, font: object, size: float) -> None:
        if text.strip():
            stuecke.append((tm[4] * cm[1] + tm[5] * cm[3] + cm[5], size * tm[3] * cm[3],
                            text.strip()))

    seite.extract_text(visitor_text=besuch)
    return stuecke


def _sichtbar(story: list, *titel: str) -> list[tuple[int, str, float]]:
    """Je Anfang (``titel``) im PDF: Seite, Anfang und der sichtbare Abstand darüber,
    von der Grundlinie der letzten Zeile darüber bis zur Oberkante der
    Großbuchstaben (Helvetica 718/1000). Oben auf einer Seite: kein Eintrag."""
    puffer = io.BytesIO()
    L.write_pdf(puffer, story, title="t", footer_center="t", blank_pages=set(), quelle=None)
    ergebnis = []
    for nr, seite in enumerate(pypdf.PdfReader(puffer).pages):
        stuecke = _zeilen_mit_hoehe(seite)
        for y, groesse, text in stuecke:
            if text.startswith(titel):
                darueber = [y2 for y2, _, _ in stuecke if y2 > y + 0.5]
                if darueber:
                    ergebnis.append((nr, text, min(darueber) - (y + 0.718 * groesse)))
    return ergebnis


ANFAENGE = ("Leihbare Buchreihen", "Selbst anzuschaffende Buchreihen",
            "Leihbare nach vorigem", "Hiermit erkläre ich")


def _fach_story(tabellen: dict, luecken: tuple[float, float] | None) -> list:
    return L._fach_story(
        "Deutsch", tabellen, "2026/2027", confirmation=True, fkl_map={}, kollegium_map={},
        duplex=False, blank_pages=None, confirmation_page_count=None, return_by=None,
        return_to=None, art=L.FACH_LISTE, luecken=luecken)


def test_luecke_unter_beiden_tabellen_so_gross_wie_ohne_neue_seite():
    """Vorgabe vom 2026-12-05: gleich viel Platz unter den leihbaren und den selbst
    anzuschaffenden Buchreihen, so viel, wie ohne weitere Seite geht."""
    tabellen = _tabellen(3, 3)
    leih, kauf = _luecken(_story(tabellen))
    assert leih > 20
    assert kauf == pytest.approx(leih, abs=0.01)
    # Sichtbar gleich, obwohl nach den selbst anzuschaffenden die Bestätigung
    # statt einer Überschrift folgt (Vorgabe vom 2026-12-10).
    (_, _, ueber_leih), (_, _, unter_leih), (_, _, unter_kauf) = _sichtbar(
        _story(tabellen), *ANFAENGE)
    assert ueber_leih == pytest.approx(L.ABSCHNITT_ABSTAND, abs=0.05)
    assert unter_kauf == pytest.approx(unter_leih, abs=0.05)
    assert unter_leih == pytest.approx(L.ABSCHNITT_ABSTAND + leih, abs=0.05)
    # Mit Ausmusterung: Die selbst anzuschaffenden stehen mittig zwischen den
    # leihbaren und der Ausmusterung, die unten über der Unterschrift hängt.
    tabellen["ausgemustert"] = [_zeile(200)]
    leih, kauf = _luecken(_story(tabellen))
    assert kauf == pytest.approx(leih, abs=0.01)
    assert len(_seiten(_story(tabellen))) == 1
    # Etwas mehr, und die Bestätigung rutscht auf eine zweite Seite.
    assert L._seitenzahl(_fach_story(tabellen, (leih + 1, kauf + 1))) == 2


def test_alle_abschnittsabstaende_sichtbar_gleich():
    """Vorgabe vom 2026-12-10: Ohne Bestätigung steht über jeder Überschrift nach
    der Einleitung oder einer Tabelle derselbe sichtbare Abstand, auch wenn die
    Tabelle mit Erklärzeilen endet oder leer ist."""
    for tabellen in (_tabellen(3, 3), _mit_ausmusterung(3, 3, 2), _tabellen(0, 2)):
        story = L.subject_story("Deutsch", tabellen, "2026/2027")
        for _, titel, abstand in _sichtbar(story, *ANFAENGE):
            assert abstand == pytest.approx(L.ABSCHNITT_ABSTAND, abs=0.05), titel


def test_abschnittsabstaende_werden_nie_enger():
    """Mit Bestätigung steht unter der Einleitung und unter jeder Tabelle
    mindestens ABSCHNITT_ABSTAND (17,07 pt), auch auf knappen Seiten; Leerraum
    zum Eintragen kommt nur dazu."""
    langer_titel = _tabellen(9, 2)
    langer_titel["leih"][0]["titel"] = (
        "Ein sehr langer Buchtitel, der in der Spalte ganz sicher auf zwei Zeilen umbricht")
    for tabellen in (_tabellen(3, 3), langer_titel, _mit_ausmusterung(3, 3, 2),
                     _mit_ausmusterung(16, 10)):
        abstaende = [abstand for _, _, abstand in _sichtbar(_story(tabellen), *ANFAENGE)]
        assert abstaende[0] == pytest.approx(L.ABSCHNITT_ABSTAND, abs=0.05)
        assert min(abstaende) >= L.ABSCHNITT_ABSTAND - 0.05


def _mit_ausmusterung(leih: int, kauf: int, ausgemustert: int = 1) -> dict:
    tabellen = _tabellen(leih, kauf)
    tabellen["ausgemustert"] = [_zeile(200 + i) for i in range(ausgemustert)]
    return tabellen


def _ort(seiten: list[list[str]], titel: str) -> tuple[int, int] | None:
    """(Seite, Zeile) der Überschrift, beide ab 0."""
    for i, seite in enumerate(seiten):
        for j, zeile in enumerate(seite):
            if zeile.startswith(titel):
                return i, j
    return None


def test_ausmusterung_bleibt_oben_wenn_sie_ohnehin_die_dritte_seite_beginnt():
    """Leihbare bis fast ans Ende von Seite 1, selbst anzuschaffende bis Seite 2,
    Ausmusterung und Unterschrift auf Seite 3 (Vorgabe vom 2026-12-05): Keine
    Lücke schiebt etwas weg, jede endet spätestens mit ihrer Seite."""
    tabellen = _mit_ausmusterung(25, 44)
    assert L._seitenzahl(_fach_story(tabellen, None)) == 3
    seiten = _seiten(_story(tabellen))
    assert len(seiten) == 3
    # Wer als Erstes auf einer Seite steht, steht ganz oben (Zeile 0 ist der Seitenkopf
    # nur auf der ersten Seite).
    assert _ort(seiten, "Selbst anzuschaffende Buchreihen") == (1, 0)
    assert _ort(seiten, "Leihbare nach vorigem") == (2, 0)


def test_selbst_anzuschaffende_oben_auf_der_seite_fuellen_den_platz_bis_zur_ausmusterung():
    tabellen = _mit_ausmusterung(16, 10)
    story = _story(tabellen)
    leih, kauf = _luecken(story)
    seiten = _seiten(story)
    assert _ort(seiten, "Selbst anzuschaffende Buchreihen") == (1, 0)
    # Die Lücke unter den leihbaren füllt Seite 1 (sie endet mit ihr), die darunter
    # reicht bis zur Ausmusterung, die unten über der Unterschrift hängt.
    assert leih == L.FRAME_TOP - L.BOTTOM_MARGIN
    assert 200 < kauf < leih
    (_, _, ueber_ausmusterung), (_, _, ueber_unterschrift) = [
        eintrag for eintrag in _sichtbar(_story(tabellen), *ANFAENGE) if eintrag[0] == 1]
    assert ueber_ausmusterung == pytest.approx(L.ABSCHNITT_ABSTAND + kauf, abs=0.05)
    assert ueber_unterschrift >= L.ABSCHNITT_ABSTAND - 0.05


def test_selbst_anzuschaffende_stehen_mittig_zwischen_leihbaren_und_ausmusterung():
    for leih, kauf, ausgemustert in ((28, 8, 1), (28, 8, 8)):
        story = _story(_mit_ausmusterung(leih, kauf, ausgemustert))
        oben, unten = _luecken(story)
        assert unten == pytest.approx(oben, abs=0.01), (leih, kauf, ausgemustert)


def test_weniger_umbrueche_gehen_vor_mittigen_luecken():
    """Vorgabe vom 2026-12-10: erst die Seitenzahl, dann so wenige umgebrochene
    Tabellen wie möglich, erst dann der Leerraum. Früher wurden die Lücken vor dem
    Verschieben verteilt: Die selbst anzuschaffenden begannen unten auf Seite 1 und
    brachen um, obwohl sie ganz auf Seite 2 passen."""
    tabellen = _mit_ausmusterung(20, 19, 8)
    assert L._seitenzahl(_fach_story(tabellen, None)) == 2
    seiten = _seiten(_story(tabellen))
    assert len(seiten) == 2
    assert _ort(seiten, "Selbst anzuschaffende Buchreihen") == (1, 0)
    assert (_ort(seiten, "Leihbare nach vorigem") or (0, 0))[0] == 1
    kauf = {zeile["titel"] for zeile in tabellen["kauf"]}
    assert not kauf & set(seiten[0])


def test_tabelle_wandert_auch_wenn_sie_noch_passt_fuer_mehr_leerraum():
    """Passt die Ausmusterung noch auf Seite 2, die Unterschrift aber nicht mehr,
    beginnt sie oben auf Seite 3: Gleich viele Seiten und Umbrüche, aber die Lücke
    unter den selbst anzuschaffenden bekommt den Rest von Seite 2."""
    tabellen = _mit_ausmusterung(25, 32)
    story = _story(tabellen)
    assert isinstance(story[[getattr(f, "text", "") for f in story].index(
        "Leihbare nach vorigem Schuljahr ausgemusterte Buchreihen") - 1], L._NeueSeite)
    luecken = [f for f in story if isinstance(f, L._Abstand) and f.rolle]
    seiten = _seiten(story)
    assert _ort(seiten, "Leihbare nach vorigem") == (2, 0)
    assert luecken[1].height > 100


def test_leere_tabelle_wandert_zur_unterschrift_statt_seite_ohne_luecke():
    """Passt die Unterschrift nicht mehr auf Seite 1, beginnt auch die leere
    Tabelle zum Eintragen oben auf Seite 2: Der Rest von Seite 1 wird Lücke unter
    den leihbaren, statt dass über der Unterschrift allein eine leere Seite steht
    (Vorgabe vom 2026-12-10)."""
    seiten = _seiten(_story(_tabellen(20, 0)))
    assert len(seiten) == 2
    assert _ort(seiten, "Selbst anzuschaffende Buchreihen") == (1, 0)
    assert "Keine selbst anzuschaffenden Buchreihen in diesem Fach." in seiten[1]


def test_tabelle_bleibt_wenn_unter_ihr_weniger_platz_zum_eintragen_bliebe():
    """A3 (Vorgabe vom 2026-12-10): Die Unterschrift steht allein auf Seite 3, die
    selbst anzuschaffenden passten mit auf diese Seite. Dort bliebe unter ihnen
    aber weniger Platz als jetzt: Sie bleiben auf Seite 2."""
    tabellen = _tabellen(29, 30)
    story = _story(tabellen)
    luecken = [f for f in story if isinstance(f, L._Abstand) and f.rolle]
    seiten = _seiten(story)
    assert len(seiten) == 3
    assert _ort(seiten, "Selbst anzuschaffende Buchreihen") == (1, 19)
    assert (_ort(seiten, "Unterschrift Fachkonferenzleitung") or (0, 0))[0] == 2
    verschoben = _seiten(L._fach_story(
        "Deutsch", tabellen, "2026/2027", confirmation=True, fkl_map={}, kollegium_map={},
        duplex=False, blank_pages=None, confirmation_page_count=None, return_by=None,
        return_to=None, art=L.FACH_LISTE, neue_seite=frozenset({"kauf"})))
    assert len(verschoben) == 3
    assert _ort(verschoben, "Selbst anzuschaffende Buchreihen") == (2, 0)
    assert luecken[1].height > 80


def test_seitenzahl_bleibt_mit_und_ohne_luecken_gleich():
    for leih, kauf, ausgemustert in ((0, 0, 0), (3, 3, 1), (16, 10, 0), (20, 20, 3),
                                     (25, 30, 1), (30, 25, 8), (14, 35, 8), (40, 0, 2)):
        tabellen = _mit_ausmusterung(leih, kauf, ausgemustert) if ausgemustert \
            else _tabellen(leih, kauf)
        ohne = L._seitenzahl(_fach_story(tabellen, None))
        assert len(_seiten(_story(tabellen))) <= ohne, (leih, kauf, ausgemustert)


def test_ohne_bestaetigung_keine_luecke():
    """Eintragungen gibt es nur bei der Bestätigung (Vorgabe vom 2026-12-05)."""
    assert not any(_luecken(L.subject_story("Deutsch", _tabellen(3, 3), "2026/2027")))


def _koepfe(zeilen: list[str]) -> list[int]:
    """Wo der Kopf „Jahrgang | ISBN | Titel“ steht (pypdf: eine Zeile je Zelle)."""
    return [i for i in range(len(zeilen) - 2) if zeilen[i:i + 3] == ["Jahrgang", "ISBN", "Titel"]]


def test_leere_tabelle_mit_bestaetigung_hat_kopf_jahrgang_isbn_titel():
    """Vorgabe vom 2026-12-08: über dem Satz ohne Buchreihe der Kopf zum
    Eintragen von Hand - nur mit Prüfauftrag."""
    zeilen = [z for seite in _seiten(_story(_tabellen(0, 0))) for z in seite]
    leih, kauf = _koepfe(zeilen)
    assert zeilen[leih - 1] == "Leihbare Buchreihen"
    assert zeilen[leih + 3] == "Keine leihbaren Buchreihen in diesem Fach."
    assert zeilen[kauf - 1] == "Selbst anzuschaffende Buchreihen"
    assert zeilen[kauf + 3] == "Keine selbst anzuschaffenden Buchreihen in diesem Fach."
    # Mit Buchreihen bleibt nur die leere Tabelle mit diesem Kopf.
    for tabellen in (_tabellen(2, 0), _tabellen(0, 2)):
        assert len(_koepfe([z for s in _seiten(_story(tabellen)) for z in s])) == 1
    ohne = L.subject_story("Deutsch", _tabellen(0, 0), "2026/2027", art=L.FACH_LISTE)
    zeilen = [z for seite in _seiten(ohne) for z in seite]
    assert not _koepfe(zeilen)
    assert "Keine leihbaren Buchreihen in diesem Fach." in zeilen


def test_leere_tabelle_teilt_die_breite_ein_sechstel_ein_drittel_die_haelfte():
    tabelle = L.leere_tabelle("Keine leihbaren Buchreihen in diesem Fach.")
    breiten = tabelle._colWidths
    assert sum(breiten) == pytest.approx(L.CONTENT_WIDTH)
    inhalt = L.CONTENT_WIDTH - 2 * L.MIN_GAP
    gap = L.MIN_GAP / 2
    assert breiten == pytest.approx([inhalt / 6 + gap, inhalt / 3 + 2 * gap, inhalt / 2 + gap])
    # Schwarze Linie unter dem Kopf, keine graue unter dem Satz.
    linien = [c for c in tabelle._linecmds if c[0] == "LINEBELOW"]
    assert [(c[1], c[2], c[4]) for c in linien] == [((0, 0), (-1, 0), L.RULE_COLOR)]


def test_das_kreuz_fuer_weitere_aenderungen_steht_buendig_unter_dem_text_des_oberen():
    """Drei Kästchen: die beiden äußeren (genehmigt / nicht genehmigt) sind
    Kreise, das mittlere ist ein Quadrat und beginnt, wo der Text des oberen
    beginnt; die Zeilen folgen von oben nach unten. Das Quadrat hat die Fläche
    eines Kreises; jedes Kästchen sitzt auf der optischen Mitte der ersten
    Zeile seines Absatzes, und die Abstände misst der Text."""
    from reportlab.pdfgen.canvas import Canvas

    block = L.ConfirmationBlock("Chemie", "Schuljahr 26/27", 3, 2)
    block.wrap(block.width, 10_000)
    canvas = Canvas(io.BytesIO())
    # (Form, linke Kante, Mitte in der Höhe, Breite) je Kästchen.
    kaesten: list[tuple[str, float, float, float]] = []

    def kreis(x, y, r, *args, **kwargs):
        kaesten.append(("kreis", x - r, y, 2 * r))

    def quadrat(x, y, w, h, *args, **kwargs):
        kaesten.append(("quadrat", x, y + h / 2, w))

    canvas.circle = kreis  # type: ignore[method-assign]
    canvas.rect = quadrat  # type: ignore[method-assign]
    # Unterkante jedes Ankreuz-Absatzes, wie er gezeichnet wird.
    unterkanten: list[float] = []
    for _, _, par in block._checkbox_rows:
        def merke(canv, x, y, _zeichne=par.drawOn):
            unterkanten.append(y)
            return _zeichne(canv, x, y)
        par.drawOn = merke  # type: ignore[method-assign]
    block.canv = canvas
    block.draw()
    # Jedes Kästchen auf der optischen Mitte der ersten Zeile seines Absatzes,
    # zwischen der Mitte der Klein- und der Großbuchstaben; die Abstände
    # zwischen den Absätzen misst der Text, nicht das Kästchen.
    oberkanten = [u + h for u, h in zip(unterkanten, block._checkbox_heights, strict=True)]
    grundlinien = [oben - L.CONFIRM_STYLE.fontSize for oben in oberkanten]
    assert [mitte for _, _, mitte, _ in kaesten] == pytest.approx(
        [g + L.KAESTCHEN_MITTE for g in grundlinien])
    x_mitte = L.CONFIRM_STYLE.fontSize * 0.523 / 2
    assert x_mitte < L.KAESTCHEN_MITTE < L.CONFIRM_CAP_HEIGHT / 2
    assert [unten - oben for unten, oben in zip(unterkanten, oberkanten[1:], strict=False)] \
        == pytest.approx([block.CHECKBOX_ROW_GAP] * 2)
    # Kein Kästchen ragt über seinen Absatz hinaus.
    for (_, _, mitte, _), oben, unten in zip(kaesten, oberkanten, unterkanten, strict=True):
        assert unten < mitte - L.CHECKBOX_SIZE / 2 and mitte + L.CHECKBOX_SIZE / 2 < oben
    einzug = block.TEXT_EINZUG
    assert [(form, links) for form, links, _, _ in kaesten] \
        == [("kreis", 0), ("quadrat", einzug), ("kreis", 0)]
    assert kaesten[0][2] > kaesten[1][2] > kaesten[2][2]
    (_, _, _, kreis_d), (_, _, _, seite), _ = kaesten
    assert kreis_d == L.CHECKBOX_SIZE == kaesten[2][3]
    assert seite == pytest.approx(math.sqrt(math.pi / 4) * kreis_d)
    assert seite < kreis_d
