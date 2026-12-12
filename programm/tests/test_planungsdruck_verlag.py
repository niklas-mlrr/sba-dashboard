"""app/planungsdruck.py, ``verlag_tabellen``: die Verlagsliste aus der Planungsdatei.

Vorgabe vom 2026-12-12: eine Tabelle je Verlag, eine Zeile je Buchreihe, darin
je Fach und „leihbar“ eine Teilzeile - das Fach steht einmal und reicht über
seine Teilzeilen, wie auf der Verlags-Seite. Gedruckt wird alles, was dieses
Schuljahr oder später gilt, mit Jahreszahlen.
"""
from __future__ import annotations

import io

from pypdf import PdfReader

from app.planungsdruck import Antragsdetails, verlag_tabellen
from buecherlisten.core.daten import Buecherdaten
from buecherlisten.core.erzeugen import Zuordnungen, erzeuge_buecherlisten_pdfs
from buecherlisten.core.layout import EINZUG, ZEILENUMBRUCH
from buecherlisten.planung import Antragsentscheidung, Buch, Buchplanung, Planungszeile

SJ = "2026/2027"
GENEHMIGT = Antragsentscheidung("genehmigt", signatur="MÜ")
# Gültige ISBNs, sonst meldet isbnlib beim Formatieren jede als Fehler.
LAMBACHER, TERRA, DUDEN = "9783060000005", "9783121000562", "9783140000000"


def _planung() -> Buchplanung:
    """Lambacher: Mathe leihbar 5, 6 und Kaufbuch 11, Physik leihbar 7 ab
    2027/2028 (beantragt); Terra: Erdkunde leihbar 5, 6; der Duden bei Cornelsen."""
    def zeile(isbn: str, fach: str, jahrgang: int, **werte) -> Planungszeile:
        return Planungszeile(isbn=isbn, fach=fach, jahrgang=jahrgang,
                             leihbar=werte.pop("leihbar", True), **werte)

    return Buchplanung(
        schuljahr=SJ,
        buecher=(
            Buch(isbn=LAMBACHER, titel="Lambacher 5/6", verlag="Klett", neupreis=25.0,
                 leihgebuehr=6.0),
            Buch(isbn=TERRA, titel="Terra 5/6", verlag="Klett", neupreis=20.0, leihgebuehr=5.0),
            Buch(isbn=DUDEN, titel="Duden", verlag="Cornelsen", neupreis=15.0),
        ),
        planung=(
            zeile(LAMBACHER, "Mathe", 5), zeile(LAMBACHER, "Mathe", 6),
            zeile(LAMBACHER, "Mathe", 11, leihbar=False),
            zeile(LAMBACHER, "Physik", 7, eingefuehrt_ab="2027/2028"),
            zeile(TERRA, "Erdkunde", 5), zeile(TERRA, "Erdkunde", 6),
            zeile(DUDEN, "Deutsch", 7, leihbar=False, eingefuehrt_ab=SJ,
                  antrag_einfuehrung=GENEHMIGT),
        ),
    )


def _teile(zeile: dict) -> list[tuple]:
    return [(t["fach"], t["leihbar"], t["klasse"], t["stil"]) for t in zeile["teile"]]


def test_eine_tabelle_je_verlag_eine_zeile_je_buchreihe():
    tabellen = verlag_tabellen(_planung())
    assert list(tabellen) == ["Cornelsen", "Klett"]
    assert all(tabelle["kauf"] == [] for tabelle in tabellen.values())
    # Wie die Verlags-Seite zu Beginn: nach den Fächern (Erdkunde vor Mathe).
    terra, lambacher = tabellen["Klett"]["leih"]
    assert (terra["titel"], lambacher["titel"]) == ("Terra 5/6", "Lambacher 5/6")
    assert _teile(terra) == [("Erdkunde", "ja", "5, 6", "")]


def test_das_fach_steht_einmal_ueber_seinen_teilzeilen():
    lambacher = verlag_tabellen(_planung())["Klett"]["leih"][1]
    assert _teile(lambacher) == [
        ("Mathe", "ja", "5, 6", ""),
        (None, "nein", "11", ""),
        ("Physik", "ja", f"7\xa0({EINZUG}ab\xa02027/2028)", "grau"),
    ]
    # Physik ist nur beantragt: das Fach grau, die Buchreihe nicht ganz.
    assert [t["fach_stil"] for t in lambacher["teile"]] == ["", "", "grau"]
    assert lambacher["stil"] == ""
    assert (lambacher["isbn"], lambacher["neupreis"], lambacher["leihgebuehr"]) == (
        "978-3-06-000000-5", "25,00 €", "6,00 €")
    assert "ruecklage" not in lambacher


def test_anmerkungen_nennen_ihr_fach():
    """Eine Buchreihe kann mehrere Fächer haben: jede Anmerkung trägt ihres vorneweg."""
    (duden,) = verlag_tabellen(_planung(), details=Antragsdetails(bearbeiter=True))[
        "Cornelsen"]["leih"]
    assert duden["anmerkungen"] == (
        ("Deutsch", "Jahrgang", "7", "Einführung", SJ, "genehmigt", "durch MÜ"),)
    ohne = verlag_tabellen(_planung())["Cornelsen"]["leih"][0]
    assert "anmerkungen" not in ohne


def test_im_pdf_stehen_fach_leihbar_und_jahrgang_hinter_den_preisen():
    daten = Buecherdaten(schuljahr_id=SJ, schuljahr_name="Schuljahr 2026/2027", je_fach={},
                         je_verlag=verlag_tabellen(_planung()), schule_name="Schule",
                         schule_ort="Ort")
    (pdf,) = erzeuge_buecherlisten_pdfs(
        daten, ansicht="verlag", faecher=["Klett"], antraege=True,
        zuordnungen=Zuordnungen(fkl={}, kollegium={}, aufgabenfeld={}))
    text = " ".join("".join(seite.extract_text() for seite in
                            PdfReader(io.BytesIO(pdf.inhalt)).pages).split())
    assert "Folgende Buchreihen des Verlags Klett sind derzeit im Schuljahr 2026/2027 " \
           "vorgesehen." in text
    assert "Titel ISBN Neupreis Leihgeb" in text and "Fach Leihbar J" in text
    assert "Selbst anzuschaffende" not in text and "Rückl" not in text
    # Erst die Buchreihe, dann ihre Teilzeilen: Mathe ja 5, 6 / nein 11 / Physik ja 7 (…).
    assert text.index("Lambacher 5/6") < text.index("Mathe") < text.index("11") \
        < text.index("Physik") < text.index("2027/2028")
    assert ZEILENUMBRUCH not in text


def test_linien_zwischen_teilzeilen_nur_in_den_geteilten_spalten():
    """Vorgabe vom 2026-12-12: zwischen den Teilzeilen einer Buchreihe eine
    dünnere, hellere Linie - nur in den Spalten, die sich dort teilen."""
    from buecherlisten.core.layout import VERLAG_LISTE
    from buecherlisten.core.pdf.tabelle import _teilzeilen

    lambacher = verlag_tabellen(_planung())["Klett"]["leih"][1]
    spalten = VERLAG_LISTE.spalten
    index = {sp.key: i for i, sp in enumerate(spalten)}
    _, bereiche, spannen, linien = _teilzeilen([lambacher], spalten)
    assert bereiche == [(0, 2)]
    # Titel, ISBN, Preise über alle drei Teilzeilen, Mathe über seine zwei.
    assert sorted(spannen) == sorted([(index[k], 0, 2) for k in
                                      ("titel", "isbn", "neupreis", "leihgebuehr")]
                                     + [(index["fach"], 0, 1)])
    # Unter „Mathe ja“ nur Leihbar und Jahrgang, gestrichelt (dasselbe Fach);
    # unter „nein 11“ auch das Fach, durchgezogen (Physik beginnt).
    assert sorted(linien) == sorted([(index["leihbar"], 0, False), (index["klasse"], 0, False),
                                     (index["fach"], 1, True), (index["leihbar"], 1, True),
                                     (index["klasse"], 1, True)])
