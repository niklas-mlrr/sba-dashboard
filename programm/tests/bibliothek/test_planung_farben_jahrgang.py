"""farben.jahrgangszeile: eine Buchreihe in der Bücherliste eines Jahrgangs.

Eine Zeile je Buchreihe mit allen ihren Fächern (die anderer Jahrgänge grau),
Teilzeilen nur bei „leihbar“, wenn es über die Jahre wechselt. Die Schrift der
Zeile sagt, ob das Buch in die Bücherliste kommt oder sie verlässt, der
Hintergrund gilt der ganzen Buchreihe. An der Zeilenmarkierung zählen die
Striche oben (Buchreihe) und unten (Bücherliste) zusammen, jedes Fach trägt
nur seine eigene, und ist nur
„leihbar“ umzustellen, ist das Häkchen gelb markiert. Was dieses Schuljahr
nicht gilt, ist grau, Abgelehntes dazu durchgestrichen.
"""
from __future__ import annotations

import pytest

from buecherlisten.planung import Abweichung, Antragsentscheidung, Buch, Buchplanung, Planungszeile
from buecherlisten.planung.farben import (
    AUSMUSTERUNG,
    EINFUEHRUNG,
    GRAU,
    SPAETER,
    STEHT_NOCH,
    Jahrgangszeile,
    jahrgangszeile,
)
from buecherlisten.planung.vergleich import BEIDE, NUR_EXCEL, NUR_ISERV

ISBN = "9783060000005"
GENEHMIGT = Antragsentscheidung(ergebnis="genehmigt")
ABGELEHNT = Antragsentscheidung(ergebnis="abgelehnt")


def _zeile(jahrgang: int, ab: str = "", nach: str = "", leihbar: bool = True,
           fach: str = "Deutsch", **angaben: object) -> Planungszeile:
    return Planungszeile(isbn=ISBN, fach=fach, jahrgang=jahrgang, eingefuehrt_ab=ab,
                         ausgemustert_nach=nach, leihbar=leihbar, **angaben)  # type: ignore[arg-type]


def _jahrgang(*zeilen: Planungszeile, abweichung: Abweichung | None = None,
              jahrgang: int = 5) -> Jahrgangszeile:
    stand = Buchplanung(schuljahr="2026/2027", vorjahr="2025/2026",
                        buecher=(Buch(isbn=ISBN, titel="Deutschbuch", verlag="Cornelsen"),),
                        planung=zeilen)
    return jahrgangszeile(stand, stand.buecher[0], abweichung, jahrgang=jahrgang)


def _iserv(*eintraege: tuple[str, int, bool], art: str = BEIDE, **angaben: object) -> Abweichung:
    """Was IServ führt: die Einträge (Fach, Jahrgang, leihbar) aus den Bücherlisten."""
    return Abweichung(ISBN, art, iserv_eintraege=frozenset(eintraege),  # type: ignore[arg-type]
                      iserv_jahrgaenge=frozenset((jg, lb) for _, jg, lb in eintraege), **angaben)


def _zusatz(gruppen) -> list[tuple[str, list[tuple[str, bool]]]]:
    return [(g.fach, [(z.zeile.text, z.gilt) for z in g.zeilen]) for g in gruppen]


def test_alle_faecher_der_buchreihe_die_anderer_jahrgaenge_grau() -> None:
    m = _jahrgang(_zeile(5), _zeile(7, fach="Politik"))
    assert [w.text for w in m.faecher] == ["Deutsch", "Politik"]
    assert m.anderswo == {"Politik"}
    politik = m.faecher[1]
    # Grau, aber keine Planung: nicht durchgestrichen, kein Strich vorn.
    assert politik.schrift_klassen == ("fach-anderswo",) and politik.lesefarben == ()
    assert politik.hinweis == "Fach Politik führt die Buchreihe in Jahrgang 7"
    # Ohne Ereignis: keine Schrift an der Zeile und kein Strich vorn.
    assert m.zeilenschrift == () and m.strich_planung == ()
    assert len(m.leihbarteile) == 1 and m.teilzeilen == ()


def test_nach_dem_vorjahr_ausgemustert_ist_die_zeile_rot_durchgestrichen_und_zu_entfernen() -> None:
    m = _jahrgang(_zeile(5, nach="2025/2026", antrag_ausmusterung=GENEHMIGT),
                  abweichung=_iserv(("Deutsch", 5, True), eintraege_nur_iserv=(("Deutsch", 5, True),)))
    assert m.zeilenschrift == ("schrift-ausmusterung", "durch")
    assert m.aufgabe == AUSMUSTERUNG and m.leihbar_auf is None
    assert m.ganz == AUSMUSTERUNG
    # Sie läuft nirgends mehr: unten aus der Liste, oben geht die Buchreihe ganz.
    assert (m.markiert, m.markiert_striche) == (AUSMUSTERUNG, "oben-unten")
    assert m.markiert_hinweis == "Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen"
    assert m.entfernen == "Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen"
    deutsch = m.faecher[0]
    # IServ nennt das Fach und die Datei führt nichts mehr: am Fach nichts zu tun.
    assert deutsch.markierung == ""


def test_eine_einfuehrung_zu_diesem_schuljahr_ist_blau_und_hinzuzufuegen() -> None:
    m = _jahrgang(_zeile(5, ab="2026/2027", antrag_einfuehrung=GENEHMIGT),
                  abweichung=_iserv(eintraege_fehlen=(("Deutsch", 5, True),)))
    assert m.aufgabe == EINFUEHRUNG
    assert m.zeilenschrift == ("schrift-einfuehrung",) and m.ganz == EINFUEHRUNG
    # Der Buchreihe fehlt der Jahrgang nicht: nur der Strich unten.
    assert (m.markiert, m.markiert_striche) == (EINFUEHRUNG, "")
    assert m.markiert_hinweis == "Buchreihe ist Bücherliste für Jahrgang 5 hinzuzufügen"
    # Eine genehmigte Einführung zu diesem Schuljahr hat keine Jahreszahl
    # (``zusatz``); ist sie offen, steht sie hinter dem Titel und gilt.
    assert m.zusaetze == ()
    m = _jahrgang(_zeile(5, ab="2026/2027"))
    assert _zusatz(m.zusaetze) == [("", [("ab 2026/2027", True)])]


def test_hinterlegt_ist_nur_was_dieses_schuljahr_gilt_spaeteres_ist_grau() -> None:
    m = _jahrgang(_zeile(5, ab="2027/2028", antrag_einfuehrung=GENEHMIGT), abweichung=_iserv())
    assert m.aufgabe == "" and m.leihbar_auf is None and m.markiert == ""
    assert m.zeilenschrift == ("schrift-einfuehrung-spaeter",)
    assert m.ganz == EINFUEHRUNG + SPAETER
    assert _zusatz(m.zusaetze) == [("", [("ab 2027/2028", False)])]
    assert not m.leihbarteile[0].gilt


def test_ist_nur_leihbar_umzustellen_ist_nur_das_haekchen_gelb() -> None:
    m = _jahrgang(_zeile(5, leihbar=False), abweichung=_iserv(("Deutsch", 5, True)))
    assert m.aufgabe == "" and m.markiert == ""
    assert m.leihbar_auf is False
    assert m.leihbar_hinweis == ("Buchreihe ist in Bücherliste für Jahrgang 5 auf nicht leihbar "
                                 "zu setzen\nIn IServ: leihbar")
    assert [(t.leihbar, t.gilt, t.gelb) for t in m.leihbarteile] == [(False, True, True)]
    # Das Häkchen ist ein abweichendes Feld: der gelbe Strich vorn steht da.
    assert "strich-gelb" in m.strich_klassen
    # Das Fach sagt dazu nichts mehr.
    assert "leihbar" not in m.faecher[0].hinweis
    assert m.leihbar_sortwert == 1


def test_wechselt_leihbar_ueber_die_jahre_hat_nur_das_haekchen_teilzeilen() -> None:
    m = _jahrgang(_zeile(5, nach="2026/2027", antrag_ausmusterung=GENEHMIGT),
                  _zeile(5, ab="2027/2028", leihbar=False, antrag_einfuehrung=GENEHMIGT),
                  abweichung=_iserv(("Deutsch", 5, True)))
    # Zwei Häkchen in der Zeitfolge, jedes mit seinen Jahreszahlen; das spätere
    # gilt dieses Schuljahr nicht und ist grau. Hinter dem Titel steht nichts.
    assert [(t.leihbar, t.gilt, _zusatz(t.zusaetze)) for t in m.leihbarteile] == [
        (True, True, [("", [("bis 2026/2027", True)])]),
        (False, False, [("", [("ab 2027/2028", False)])]),
    ]
    assert m.zusaetze == ()
    assert m.leihbar_sortwert == 0
    assert not m.hat_antrag and not any(t.hat_antrag for t in m.leihbarteile)
    # Ist der Wechsel beantragt, hängt an beiden Häkchen ein Antragskasten.
    offen = _jahrgang(_zeile(5, nach="2026/2027"), _zeile(5, ab="2027/2028", leihbar=False))
    assert [t.hat_antrag for t in offen.leihbarteile] == [True, True]
    # Das Fach wird nicht ausgemustert: es wechselt nur „leihbar“ - die Zeile
    # ist nicht hinterlegt, die Häkchen wie die Teilzeilen der Fach-Ansicht.
    assert m.faecher[0].plan == "" and m.zeilenschrift == () and m.ganz == ""
    assert [t.ganz for t in m.leihbarteile] == [AUSMUSTERUNG + SPAETER, EINFUEHRUNG + SPAETER]
    assert m.aufgabe == "" and m.leihbar_auf is None


def test_verschiedene_jahreszahlen_stehen_je_fach_gleiche_einmal() -> None:
    m = _jahrgang(_zeile(5), _zeile(5, fach="Politik", ab="2027/2028"))
    assert _zusatz(m.zusaetze) == [("Politik", [("ab 2027/2028", False)])]
    m = _jahrgang(_zeile(5, ab="2027/2028"), _zeile(5, fach="Politik", ab="2027/2028"))
    assert _zusatz(m.zusaetze) == [("", [("ab 2027/2028", False)])]


def test_eine_abgelehnte_einfuehrung_ist_grau_und_durchgestrichen() -> None:
    m = _jahrgang(_zeile(5, ab="2026/2027", antrag_einfuehrung=ABGELEHNT))
    assert m.faecher[0].schrift_klassen == ("schrift-grau", "durch")
    assert m.zeilenschrift == ("schrift-grau", "durch")
    teil = m.leihbarteile[0]
    assert (teil.gilt, teil.abgelehnt) == (False, True)
    assert m.strich_planung == (GRAU,)
    assert [(z.gilt, [t.antrag for t in z.zeile.teile]) for g in m.zusaetze for z in g.zeilen] \
        == [(False, ["", "abgelehnt"])]


def test_faecher_sind_markiert_wie_in_der_verlags_ansicht() -> None:
    # IServ nennt der Buchreihe Kunst, die Datei führt sie dort nicht mehr.
    m = _jahrgang(_zeile(5), abweichung=_iserv(("Deutsch", 5, True), ("Kunst", 5, True)))
    kunst = next(w for w in m.faecher if w.text == "Kunst")
    assert (kunst.markierung, kunst.striche) == (AUSMUSTERUNG, "oben")
    assert "Fach Kunst ist aus der Buchreihe zu entfernen" in kunst.hinweis
    assert m.faecher[0].markierung == ""
    assert kunst.iserv == STEHT_NOCH


def test_steht_die_buchreihe_in_keiner_liste_ist_das_fach_wie_beim_verlag_markiert() -> None:
    m = _jahrgang(_zeile(5), abweichung=_iserv(eintraege_fehlen=(("Deutsch", 5, True),)))
    assert m.aufgabe == EINFUEHRUNG
    assert [(w.markierung, w.striche) for w in m.faecher] == [(EINFUEHRUNG, "oben")]


def test_eine_buchreihe_die_anzulegen_ist_hat_oben_und_unten() -> None:
    # Anzulegen (Strich oben) und in die Bücherliste einzutragen (unten).
    m = _jahrgang(_zeile(5, ab="2026/2027", antrag_einfuehrung=GENEHMIGT),
                  abweichung=Abweichung(ISBN, NUR_EXCEL, eintraege_fehlen=(("Deutsch", 5, True),),
                                        buchreihe_fehlt=(5,)))
    assert (m.markiert, m.markiert_striche) == (EINFUEHRUNG, "oben-unten")
    assert m.markiert_hinweis.splitlines() == [
        "Buchreihe muss in IServ angelegt werden", "Jahrgang 5 ist der Buchreihe hinzuzufügen",
        "Buchreihe ist Bücherliste für Jahrgang 5 hinzuzufügen"]
    assert (m.faecher[0].markierung, m.faecher[0].striche) == (EINFUEHRUNG, "oben")


def test_fehlt_der_jahrgang_auch_an_der_buchreihe_hat_die_zeile_beide_striche() -> None:
    m = _jahrgang(_zeile(5, ab="2026/2027", antrag_einfuehrung=GENEHMIGT), _zeile(7),
                  abweichung=_iserv(("Deutsch", 7, True), eintraege_fehlen=(("Deutsch", 5, True),),
                                    buchreihe_fehlt=(5,)))
    assert (m.markiert, m.markiert_striche) == (EINFUEHRUNG, "oben-unten")


def test_nur_in_iserv_hat_die_zeile_nur_den_strich_oben() -> None:
    stand = Buchplanung(schuljahr="2026/2027", vorjahr="2025/2026", buecher=(), planung=())
    buch = Buch(isbn=ISBN, titel="Deutschbuch", verlag="Cornelsen")
    m = jahrgangszeile(stand, buch, _iserv(("Deutsch", 5, True), art=NUR_ISERV,
                                           eintraege_nur_iserv=(("Deutsch", 5, True),)),
                       jahrgang=5)
    assert (m.markiert, m.markiert_striche) == (AUSMUSTERUNG, "oben")
    assert m.markiert_hinweis.splitlines()[0] == "Buchreihe existiert nur in IServ"


def test_jedes_fach_traegt_nur_seine_eigene_markierung() -> None:
    # Die Zeile ist der Liste hinzuzufügen. IServ nennt der Buchreihe Physik
    # nicht (blau) und nennt Kunst, das die Datei nicht mehr führt (rot).
    m = _jahrgang(_zeile(5, ab="2026/2027", antrag_einfuehrung=GENEHMIGT),
                  _zeile(5, fach="Physik", ab="2026/2027", antrag_einfuehrung=GENEHMIGT),
                  _zeile(7),
                  abweichung=_iserv(("Deutsch", 7, True), ("Kunst", 7, True),
                                    eintraege_fehlen=(("Deutsch", 5, True), ("Physik", 5, True))))
    assert {w.text: (w.markierung, w.striche) for w in m.faecher} == {
        "Deutsch": ("", ""),
        "Kunst": (AUSMUSTERUNG, "oben"),
        "Physik": (EINFUEHRUNG, "oben"),
    }
    kunst = next(w for w in m.faecher if w.text == "Kunst")
    assert kunst.hinweis.splitlines() == ["Fach Kunst ist aus der Buchreihe zu entfernen"]


def test_die_zeile_ist_nur_rot_wenn_kein_fach_das_buch_in_der_liste_behaelt() -> None:
    weg = _zeile(5, nach="2026/2027")
    assert _jahrgang(weg, _zeile(5, fach="Physik")).zeilenschrift == ()
    assert _jahrgang(weg, _zeile(5, fach="Physik", nach="2027/2028")).zeilenschrift \
        == ("schrift-ausmusterung-spaeter",)
    # Ein anderes Fach übernimmt lückenlos: das Buch bleibt in der Liste.
    assert _jahrgang(weg, _zeile(5, fach="Physik", ab="2027/2028")).zeilenschrift == ()


def test_die_zeile_ist_nur_blau_wenn_das_buch_neu_in_die_liste_kommt() -> None:
    neu = _zeile(5, fach="Physik", ab="2027/2028")
    assert _jahrgang(_zeile(5), neu).zeilenschrift == ()
    assert _jahrgang(neu).zeilenschrift == ("schrift-einfuehrung-spaeter",)
    # Das Fach selbst bleibt blau.
    assert _jahrgang(_zeile(5), neu).faecher[1].schrift_klassen \
        == ("schrift-einfuehrung-spaeter",)


def test_der_hintergrund_der_jahrgangsliste_gilt_der_ganzen_buchreihe() -> None:
    neu_in_5 = _zeile(5, ab="2026/2027")
    assert _jahrgang(neu_in_5).ganz == EINFUEHRUNG
    assert _jahrgang(neu_in_5, _zeile(7)).ganz == ""


@pytest.mark.parametrize(("antrag", "striche"), [
    # Keine Einführung zurück in diese Liste: oben und unten, auch wenn die
    # Buchreihe in Jahrgang 7 bleibt.
    (None, "oben-unten"),
    # Genehmigt zurück: vorübergehend, nur unten.
    (GENEHMIGT, ""),
    # Nur beantragt zählt nicht.
    (Antragsentscheidung(), "oben-unten"),
])
def test_voruebergehend_ist_nur_was_genehmigt_in_die_liste_zurueckkommt(antrag, striche) -> None:
    zeilen = [_zeile(5, nach="2025/2026", antrag_ausmusterung=GENEHMIGT), _zeile(7)]
    if antrag is not None:
        zeilen.append(_zeile(5, ab="2028/2029", antrag_einfuehrung=antrag))
    m = _jahrgang(*zeilen, abweichung=_iserv(("Deutsch", 5, True), ("Deutsch", 7, True),
                                             eintraege_nur_iserv=(("Deutsch", 5, True),)))
    assert (m.markiert, m.markiert_striche) == (AUSMUSTERUNG, striche)
    assert m.markiert_hinweis.endswith("(vorübergehend)") == (striche == "")
