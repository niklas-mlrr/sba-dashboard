"""buecherlisten/planung/farben.py: wie ein Buch in einer Bücherliste aussieht.

Die Regeln (Entscheidung 2026-10-31) an je einem kleinen Stand: die Schrift
zeigt die Planung je Jahrgang (blau Einführung, rot Ausmusterung,
durchgestrichen nach dem Vorjahr weg), die Markierung den Vergleich mit IServ
(fehlt dort, steht dort noch), der Hintergrund nur, was ganz neu oder ganz weg
ist. „Leihbar“ hängt am Jahrgang: ein Wechsel ist Ausmusterung und Einführung.
"""
from __future__ import annotations

from dataclasses import replace

import pytest

from buecherlisten.planung import Abweichung, Buch, Buchplanung, Planungszeile
from buecherlisten.planung.farben import (
    AUSMUSTERUNG,
    EINFUEHRUNG,
    FACH,
    FEHLT,
    ISERV,
    SPAETER,
    STEHT_NOCH,
    Wert,
    entschiedener_stand,
    im_fach,
    markierung,
)
from buecherlisten.planung.vergleich import BEIDE, NUR_EXCEL, NUR_ISERV, aktive_eintraege

ISBN = "9783060000005"


def _stand(*zeilen: Planungszeile) -> Buchplanung:
    return Buchplanung(
        schuljahr="2026/2027", vorjahr="2025/2026",
        buecher=(Buch(isbn=ISBN, titel="Deutschbuch", verlag="Cornelsen"),),
        planung=zeilen,
    )


def _zeile(jahrgang: int, ab: str = "", nach: str = "", leihbar: bool = True,
           fach: str = "Deutsch") -> Planungszeile:
    return Planungszeile(isbn=ISBN, fach=fach, jahrgang=jahrgang, eingefuehrt_ab=ab,
                         ausgemustert_nach=nach, leihbar=leihbar)


def _mit_iserv(stand: Buchplanung, abweichung: Abweichung | None) -> Abweichung | None:
    """Die Abweichung mit dem, was IServ je Jahrgang führt - aus der Hand
    geschrieben ohne ``iserv_jahrgaenge``, hier abgeleitet wie ``vergleiche``
    es täte: was die Datei (entschieden) führt, ohne das Fehlende, mit dem,
    was nur IServ führt."""
    if abweichung is None or abweichung.iserv_jahrgaenge or abweichung.art == NUR_EXCEL:
        return abweichung
    soll = aktive_eintraege(entschiedener_stand(stand), stand.buecher[0])
    ist = (soll - set(abweichung.eintraege_fehlen)) | set(abweichung.eintraege_nur_iserv)
    return replace(abweichung, iserv_jahrgaenge=frozenset((jg, leihbar) for _, jg, leihbar in ist))


def _markierung(*zeilen: Planungszeile, fach: str = "Deutsch",
                abweichung: Abweichung | None = None):
    stand = _stand(*zeilen)
    return markierung(stand, stand.buecher[0], _mit_iserv(stand, abweichung), im=im_fach(fach))


def _werte(m) -> list[tuple[str, str, str, bool, str]]:
    """(Text, Zusatz, Planfarbe, durchgestrichen, IServ) je Wert, über alle Teilzeilen."""
    return [(w.text, w.zusatz, w.plan, w.durch, w.iserv) for w in m.werte]


def test_ohne_planung_ist_nichts_farbig():
    m = _markierung(_zeile(5), _zeile(6))
    assert _werte(m) == [("5", "", "", False, ""), ("6", "", "", False, "")]
    assert m.ganz == "" and m.strich() == () and m.strich_klassen == ()
    assert m.strich_stil() == "" and m.zeile == ""
    assert m.jahrgaenge == (5, 6) and m.leihbar and not m.leihbar_teilweise


def test_eine_einfuehrung_ist_blau_geschrieben_auch_eine_kuenftige():
    m = _markierung(_zeile(5), _zeile(6, ab="2026/2027"), _zeile(7, ab="2027/2028"))
    assert m.ganz == ""
    assert _werte(m) == [("5", "", "", False, ""),
                         ("6", "ab 2026/2027", EINFUEHRUNG, False, ""),
                         ("7", "ab 2027/2028", EINFUEHRUNG, False, "")]
    # Ein Abschnitt je vorkommender Farbe; was erst später kommt, ist eine eigene.
    assert m.strich() == (EINFUEHRUNG, EINFUEHRUNG + SPAETER)
    assert m.strich_klassen == ("strich",)
    assert [w.schrift_klassen for w in m.werte] == [
        (), ("schrift-einfuehrung",), ("schrift-einfuehrung-spaeter",)]
    assert m.werte[1].hinweis == "Einführung der Buchreihe in Jahrgang 6 beantragt"
    assert m.werte[2].hinweis == "Einführung der Buchreihe in Jahrgang 7 für 2027/2028 beantragt"


def test_ein_ganz_neues_buch_hinterlegt_die_zeile():
    m = _markierung(_zeile(7, ab="2027/2028"), _zeile(8, ab="2028/2029"))
    assert m.ganz == EINFUEHRUNG + SPAETER
    # Läuft es in einem anderen Fach schon, ist es nicht ganz neu.
    assert _markierung(_zeile(7, ab="2027/2028"), _zeile(5, fach="Latein")).ganz == ""


def test_eine_ausmusterung_nach_dem_vorjahr_ist_rot_und_durchgestrichen():
    m = _markierung(_zeile(5, nach="2025/2026"), _zeile(6))
    # Der Antrag ist noch offen: das Jahr steht da, mit Kasten.
    assert _werte(m) == [("5", "bis 2025/2026", AUSMUSTERUNG, False, ""),
                         ("6", "", "", False, "")]
    assert m.werte[0].hinweis == "Ausmusterung der Buchreihe in Jahrgang 5 beantragt"
    # Was früher endete, steht nicht mehr in der Spalte.
    m = _markierung(_zeile(5, nach="2024/2025"), _zeile(6))
    assert _werte(m) == [("6", "", "", False, "")] and m.strich() == ()


def test_ein_auslaufender_jahrgang_ist_rot_aber_nicht_durchgestrichen():
    m = _markierung(_zeile(5), _zeile(6, nach="2026/2027"))
    assert _werte(m)[1] == ("6", "bis 2026/2027", AUSMUSTERUNG, False, "")
    assert m.werte[1].hinweis == "Ausmusterung der Buchreihe in Jahrgang 6 nach 2026/2027 beantragt"


def test_ein_buch_das_danach_nirgends_mehr_steht_hinterlegt_die_zeile_rot():
    assert _markierung(_zeile(5, nach="2027/2028"), _zeile(6, nach="2028/2029")).ganz \
        == AUSMUSTERUNG + SPAETER
    assert _markierung(_zeile(5, nach="2027/2028"), _zeile(5, fach="Latein")).ganz == ""


def test_ein_wechsel_von_leihbar_ist_ausmusterung_und_einfuehrung_in_zwei_teilzeilen():
    m = _markierung(_zeile(5), _zeile(6),
                    _zeile(7, nach="2025/2026", leihbar=True),
                    _zeile(7, ab="2026/2027", leihbar=False))
    leihbar, kauf = m.teilzeilen
    assert (leihbar.leihbar, kauf.leihbar) == (True, False)
    assert [(w.text, w.plan, w.durch) for w in leihbar.werte] == [
        ("5", "", False), ("6", "", False), ("7", AUSMUSTERUNG, False)]
    assert [(w.text, w.plan, w.durch) for w in kauf.werte] == [("7", EINFUEHRUNG, False)]
    assert m.leihbar_teilweise and m.jahrgaenge == (5, 6, 7)
    # Das Buch ist zum ersten Mal Kaufbuch: die Teilzeile ist ganz neu.
    assert (leihbar.ganz, kauf.ganz) == ("", EINFUEHRUNG)
    # Rot kommt beim Lesen zuerst, blau danach: zwei gleich hohe Abschnitte.
    assert m.strich() == (AUSMUSTERUNG, EINFUEHRUNG)
    assert m.strich_stil() == (
        "linear-gradient(var(--ausmusterung-strich) 0% 50%, "
        "var(--einfuehrung-strich) 50% 100%)")


def test_wird_das_ganze_buch_kaufbuch_ist_die_eine_teilzeile_weg_die_andere_neu():
    m = _markierung(_zeile(5, nach="2025/2026"), _zeile(6, nach="2025/2026"),
                    _zeile(5, ab="2026/2027", leihbar=False),
                    _zeile(6, ab="2026/2027", leihbar=False))
    leihbar, kauf = m.teilzeilen
    # Das Leihbuch geht ganz (rot), das Kaufbuch ist ganz neu (blau); die ganze
    # Buchreihe kommt als Kaufbuch wieder - die Zeile ist nicht hinterlegt.
    assert (m.ganz, leihbar.ganz, kauf.ganz) == ("", AUSMUSTERUNG, EINFUEHRUNG)


def test_iserv_fehlt_und_steht_noch_je_eintrag():
    """Führt IServ Jg. 7 noch als leihbar, steht er dort noch, und als Kaufbuch fehlt er."""
    abweichung = Abweichung(
        ISBN, BEIDE,
        eintraege_fehlen=(("Deutsch", 7, False), ("Deutsch", 8, True)),
        eintraege_nur_iserv=(("Deutsch", 7, True), ("Deutsch", 10, True), ("Latein", 5, True)))
    # Markiert wird nur, was genehmigt ist (Entscheidung 2026-11-04).
    m = _markierung(_entschieden(_zeile(7, nach="2025/2026", leihbar=True),
                                 ausmusterung="genehmigt"),
                    _entschieden(_zeile(7, ab="2026/2027", leihbar=False), einfuehrung="genehmigt"),
                    _entschieden(_zeile(8, ab="2026/2027"), einfuehrung="genehmigt"),
                    abweichung=abweichung)
    # Die Teilzeile mit den kleineren Jahrgängen steht oben: das Kaufbuch (Jg. 7)
    # vor dem Leihbuch (Jg. 7, 8, 10).
    kauf, leihbar = m.teilzeilen
    # Jg. 10 kennt die Datei nicht: er steht nur da, weil IServ ihn führt -
    # rot markiert, ohne Planfarbe, nicht durchgestrichen. Latein gehört
    # nicht in diese Zeile.
    assert [(w.text, w.plan, w.durch, w.iserv) for w in leihbar.werte] == [
        ("7", AUSMUSTERUNG, False, STEHT_NOCH),
        ("8", EINFUEHRUNG, False, FEHLT),
        ("10", "", False, STEHT_NOCH)]
    assert [(w.text, w.iserv, w.markierung) for w in kauf.werte] == [("7", FEHLT, EINFUEHRUNG)]
    assert leihbar.werte[2].hinweis == \
        "Buchreihe ist aus Bücherliste für Jahrgang 10 zu entfernen"
    # Jg. 7 ist leihbar rot und als Kaufbuch blau markiert: in IServ ist nur
    # „leihbar“ umzustellen, in beiden Teilzeilen (Entscheidung 2026-11-04).
    assert kauf.werte[0].hinweis == (
        "Einführung der Buchreihe in Jahrgang 7\n"
        "Buchreihe ist in Bücherliste für Jahrgang 7 auf nicht leihbar zu setzen")
    assert leihbar.werte[0].hinweis == (
        "Ausmusterung der Buchreihe in Jahrgang 7\n"
        "Buchreihe ist in Bücherliste für Jahrgang 7 auf nicht leihbar zu setzen")
    assert leihbar.werte[1].hinweis == (
        "Einführung der Buchreihe in Jahrgang 8\n"
        "Buchreihe ist Bücherliste für Jahrgang 8 hinzuzufügen")
    # Der Strich der Fach-Ansicht zeigt nur die Planung (je vorkommender Farbe
    # ein Abschnitt, in Lesefolge: erst das Kaufbuch, blau), der einer
    # IServ-Ansicht nur IServ.
    assert m.strich() == (EINFUEHRUNG, AUSMUSTERUNG)
    assert m.strich_stil() == (
        "linear-gradient(var(--einfuehrung-strich) 0% 50%, "
        "var(--ausmusterung-strich) 50% 100%)")
    assert m.strich(ISERV) == (AUSMUSTERUNG, EINFUEHRUNG)
    gelb = _markierung(_zeile(5), abweichung=Abweichung(ISBN, BEIDE, felder=(("neupreis", 20.0),)))
    assert gelb.strich() == () and gelb.strich_klassen == ("strich-gelb",)


def test_der_entschiedene_stand():
    """Entscheidung 2026-11-05: eine nicht genehmigte Ausmusterung nach dem
    Vorjahr läuft noch, eine nicht genehmigte Einführung zu diesem Schuljahr
    ist noch nicht eingeführt, eine abgelehnte Einführung gilt nie. Anträge zu
    anderen Schuljahren ändern nichts."""
    from buecherlisten.planung.farben import entschiedener_stand

    stand = _stand(_zeile(5), _zeile(6, nach="2025/2026"), _zeile(7, ab="2026/2027"),
                   _zeile(8, ab="2027/2028"), _zeile(9, nach="2024/2025"),
                   _zeile(10, nach="2026/2027"),
                   _abgelehnt(_zeile(11, ab="2027/2028"), einfuehrung=True))
    assert [(z.jahrgang, z.eingefuehrt_ab, z.ausgemustert_nach)
            for z in entschiedener_stand(stand).planung] == [
        (5, "", ""), (6, "", ""), (8, "2027/2028", ""), (9, "", "2024/2025"),
        (10, "", "2026/2027")]
    # Genehmigt bleibt alles, wie es ist.
    genehmigt = _stand(_entschieden(_zeile(6, nach="2025/2026"), ausmusterung="genehmigt"),
                       _entschieden(_zeile(7, ab="2026/2027"), einfuehrung="genehmigt"))
    assert entschiedener_stand(genehmigt) is genehmigt


def test_markiert_wird_gegen_den_entschiedenen_stand():
    """Entscheidung 2026-11-05 (ersetzt die vom 2026-11-04, nach der ein
    offener Antrag gar nicht markiert wurde): solange die Ausmusterung nicht
    genehmigt ist, läuft das Buch noch; solange die Einführung nicht genehmigt
    ist, ist es noch nicht eingeführt. Die Abweichung ist gegen diesen Stand
    gerechnet. Schrift und Zusatz zeigen weiter die Planung."""
    zeilen = (_zeile(5), _zeile(7, nach="2025/2026", leihbar=True),
              _zeile(7, ab="2026/2027", leihbar=False))
    # IServ ist schon vorgeprescht: Jg. 7 steht dort als Kaufbuch, Jg. 5 fehlt
    # in Bücherliste und Buchreihe.
    m = _markierung(*zeilen, abweichung=Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 5, True), ("Deutsch", 7, True)),
        eintraege_nur_iserv=(("Deutsch", 7, False),), buchreihe_fehlt=(5,)))
    leihbar, kauf = m.teilzeilen
    # Jg. 7 als Leihbuch läuft noch (blau markiert), als Kaufbuch ist er noch
    # nicht eingeführt (rot markiert): IServ muss „leihbar“ zurückstellen.
    assert [(w.text, w.plan, w.durch, w.markierung, w.striche) for w in leihbar.werte] == [
        ("5", "", False, EINFUEHRUNG, "oben-unten"), ("7", AUSMUSTERUNG, False, EINFUEHRUNG, "")]
    assert [(w.text, w.plan, w.markierung) for w in kauf.werte] == [
        ("7", EINFUEHRUNG, AUSMUSTERUNG)]
    assert leihbar.werte[1].hinweis == (
        "Ausmusterung der Buchreihe in Jahrgang 7 beantragt\n"
        "Buchreihe ist in Bücherliste für Jahrgang 7 auf leihbar zu setzen")
    assert kauf.werte[0].hinweis == (
        "Einführung der Buchreihe in Jahrgang 7 beantragt\n"
        "Buchreihe ist in Bücherliste für Jahrgang 7 auf leihbar zu setzen")
    # Führt IServ, was entschieden ist (Jg. 7 noch als Leihbuch), ist nichts markiert.
    m = _markierung(*zeilen, abweichung=Abweichung(ISBN, BEIDE))
    assert [(w.text, w.plan, w.markierung) for w in m.werte] == [
        ("5", "", ""), ("7", AUSMUSTERUNG, ""), ("7", EINFUEHRUNG, "")]
    assert m.werte[1].hinweis == "Ausmusterung der Buchreihe in Jahrgang 7 beantragt"
    # Abgelehnt gilt der Antrag nicht: die Ausmusterung von Jg. 7 ist
    # abgelehnt, er bleibt - fehlt er in IServ, ist er blau markiert.
    from buecherlisten.planung.farben import ohne_abgelehnte_ausmusterungen

    original = _stand(_zeile(5), _entschieden(_zeile(7, nach="2025/2026"),
                                              ausmusterung="abgelehnt"))
    wirksam = ohne_abgelehnte_ausmusterungen(original)
    m = markierung(wirksam, original.buecher[0], _mit_iserv(wirksam, Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 7, True),))), im=im_fach("Deutsch"),
        original=original)
    assert [(w.text, w.markierung) for w in m.werte] == [("5", ""), ("7", EINFUEHRUNG)]
    # Ein Antrag für später ändert dieses Schuljahr nicht: der Jahrgang läuft und
    # fehlt in IServ - blau, auch wenn die Ausmusterung nach 2028/2029 offen ist.
    m = _markierung(_zeile(5, nach="2028/2029"), abweichung=Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 5, True),)))
    assert m.werte[0].markierung == EINFUEHRUNG


def test_fuehrt_iserv_eine_buchreihe_vor_genehmigter_einfuehrung_ist_die_zeile_rot():
    """Plant die Datei das Buch nur mit einer offenen Einführung zu diesem
    Schuljahr und IServ führt es schon, ist die ganze Zeile rot - mit eigenem
    Tooltip (``einfuehrung_offen``, Entscheidung 2026-11-05)."""
    zeile = _zeile(5, ab="2026/2027")
    m = _markierung(zeile, abweichung=Abweichung(
        ISBN, NUR_ISERV, eintraege_nur_iserv=(("Deutsch", 5, True),)))
    assert m.zeile == AUSMUSTERUNG and m.einfuehrung_offen
    assert [(w.text, w.plan, w.markierung) for w in m.werte] == [("5", EINFUEHRUNG, AUSMUSTERUNG)]
    assert m.werte[0].hinweis == (
        "Einführung der Buchreihe in Jahrgang 5 beantragt\n"
        "Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen")
    # Genehmigt und in IServ noch nicht angelegt: ganz blau.
    m = _markierung(_entschieden(zeile, einfuehrung="genehmigt"), abweichung=Abweichung(
        ISBN, NUR_EXCEL, eintraege_fehlen=(("Deutsch", 5, True),),
        buchreihe_angelegt=False, buchreihe_fehlt=(5,)))
    assert m.zeile == EINFUEHRUNG and not m.einfuehrung_offen
    assert m.werte[0].striche == "oben-unten"
    # Nur in IServ, weil das Buch nach dem Vorjahr ausgemustert ist: kein eigener Tooltip.
    m = _markierung(_entschieden(_zeile(5, nach="2025/2026"), ausmusterung="genehmigt"),
                    abweichung=Abweichung(ISBN, NUR_ISERV,
                                          eintraege_nur_iserv=(("Deutsch", 5, True),)))
    assert m.zeile == AUSMUSTERUNG and not m.einfuehrung_offen


def test_ein_buch_das_in_iserv_fehlt_und_andere_felder():
    abweichung = Abweichung(ISBN, NUR_EXCEL, eintraege_fehlen=(("Deutsch", 5, True),))
    m = _markierung(_entschieden(_zeile(5, ab="2026/2027"), einfuehrung="genehmigt"),
                    abweichung=abweichung)
    assert m.iserv == FEHLT and m.strich(ISERV) == (EINFUEHRUNG,)
    m = _markierung(_zeile(5), abweichung=Abweichung(ISBN, BEIDE, felder=(("titel", "X"),)))
    assert m.felder_anders and m.strich(ISERV) == ("aenderung",)


def test_nach_fach_fuer_eine_jahrgangsansicht():
    """Vorbereitet für Verlag und Jahrgang: andere Auswahl, andere Wertspalte."""
    stand = _stand(_zeile(7), _zeile(7, fach="Latein", ab="2026/2027"), _zeile(8))
    m = markierung(stand, stand.buecher[0], None, im=lambda e: e[1] == 7, nach=FACH)
    assert [(w.text, w.plan) for w in m.werte] == [("Deutsch", ""), ("Latein", EINFUEHRUNG)]
    # Ohne Auswahl und nach Jahrgang (Verlag): Jg. 7 aus zwei Fächern ist ein Wert.
    m = markierung(stand, stand.buecher[0], None, im=lambda e: True)
    assert [(w.text, w.plan) for w in m.werte] == [("7", EINFUEHRUNG), ("8", "")]


def test_durchgestrichen_ist_nur_abgelehntes():
    assert Wert("5", grau=True).durch
    assert not Wert("5", weg=True).durch
    assert not Wert("5", iserv=STEHT_NOCH).durch
    assert not Wert("5", plan=AUSMUSTERUNG).durch


def test_leihbuch_nach_dem_vorjahr_weg_kaufbuch_laeuft_weiter_zwei_teilzeilen():
    """Ausgemustert nach dem Vorjahr und das laufende Kaufbuch: nichts durchgestrichen."""
    stand = _stand(_zeile(7, nach="2025/2026"), _zeile(8, leihbar=False))
    m = markierung(stand, stand.buecher[0], im=im_fach("Deutsch"))
    assert [[(w.text, w.durch) for w in t.werte] for t in m.teilzeilen] == [
        [("7", False)], [("8", False)]]


def test_ein_buch_das_ueberall_gleich_leihbar_ist_hat_eine_teilzeile():
    assert len(_markierung(_zeile(5), _zeile(6)).teilzeilen) == 1


def test_der_strich_hat_je_farbe_einen_abschnitt_in_der_reihenfolge_des_lesens():
    # Gelesen wird Teilzeile für Teilzeile (leihbar zuerst), Jahrgang für Jahrgang.
    m = _markierung(_zeile(5, ab="2026/2027"), _zeile(6, nach="2026/2027"),
                    _zeile(7, ab="2026/2027"), _zeile(7, nach="2025/2026", leihbar=False))
    assert m.strich() == (EINFUEHRUNG, AUSMUSTERUNG + SPAETER, AUSMUSTERUNG)
    assert m.strich_stil() == (
        "linear-gradient(var(--einfuehrung-strich) 0% 33.333%, "
        "var(--ausmusterung-spaeter-strich) 33.333% 66.667%, "
        "var(--ausmusterung-strich) 66.667% 100%)")
    m = _markierung(_zeile(5, nach="2026/2027"), _zeile(6, ab="2026/2027"),
                    _zeile(7, nach="2026/2027"))
    assert m.strich() == (AUSMUSTERUNG + SPAETER, EINFUEHRUNG)


def test_hat_nur_eine_farbe_ist_der_strich_ganz_in_ihr():
    m = _markierung(_zeile(5), _zeile(6, ab="2026/2027", leihbar=False))
    assert m.strich_stil() == "var(--einfuehrung-strich)"


def test_der_hintergrund_zaehlt_nur_was_die_liste_zeigt():
    # Jg. 5 ist seit Jahren weg und steht nicht mehr da: alles Gezeigte ist neu.
    assert _markierung(_zeile(5, nach="2022/2023"), _zeile(6, ab="2026/2027")).ganz == EINFUEHRUNG
    # Gemischt: kein Hintergrund.
    assert _markierung(_zeile(5, nach="2026/2027"), _zeile(6, ab="2026/2027")).ganz == ""


def test_fehlt_der_jahrgang_an_der_buchreihe_ist_er_blau_markiert():
    abweichung = Abweichung(ISBN, BEIDE, buchreihe_fehlt=(6, 7, 8))
    m = _markierung(_zeile(5), _zeile(6), _zeile(7, ab="2027/2028"),
                    _entschieden(_zeile(8, nach="2025/2026"), ausmusterung="genehmigt"),
                    abweichung=abweichung)
    # Führt die Bücherliste ihn schon, ist nichts markiert: der Strich oben
    # kommt nur zusammen mit dem unten (Entscheidung 2026-11-06).
    assert [(w.text, w.iserv) for w in m.werte] == [("5", ""), ("6", ""), ("7", ""), ("8", "")]
    assert (m.werte[1].reihe_fehlt, m.werte[1].striche, m.werte[1].hinweis) == (False, "", "")
    # Fehlt er auch in der Bücherliste, nennt der Tooltip beides, und es gibt
    # beide Striche.
    m = _markierung(_zeile(6), abweichung=Abweichung(
        ISBN, BEIDE, buchreihe_fehlt=(6,), eintraege_fehlen=(("Deutsch", 6, True),)))
    assert m.werte[0].hinweis == ("Jahrgang 6 ist der Buchreihe hinzuzufügen\n"
                                  "Buchreihe ist Bücherliste für Jahrgang 6 hinzuzufügen")
    assert m.werte[0].striche == "oben-unten"
    # Nur in der Bücherliste: der gewöhnliche Strich unten.
    m = _markierung(_zeile(6), abweichung=Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 6, True),)))
    assert (m.werte[0].markierung, m.werte[0].striche) == (EINFUEHRUNG, "")


def test_steht_die_isbn_nur_auf_einer_seite_ist_die_ganze_zeile_markiert():
    assert _markierung(_zeile(5), abweichung=Abweichung(ISBN, NUR_EXCEL)).zeile == EINFUEHRUNG
    assert _markierung(_zeile(5), abweichung=Abweichung(ISBN, NUR_ISERV)).zeile == AUSMUSTERUNG
    assert _markierung(_zeile(5), abweichung=Abweichung(ISBN, BEIDE)).zeile == ""


def test_ganz_blau_nur_wenn_die_buchreihe_im_inventar_fehlt():
    """Entscheidung 2026-11-04 (Variante B): fehlt die Buchreihe im Inventar,
    ist die Zeile ganz blau und jeder Jahrgang hat beide Striche; gibt es sie,
    markieren nur die Jahrgänge, was in IServ fehlt. Die Felder der Zeile
    haben nur den Strich oben: anzulegen ist die Buchreihe, und oben
    betrifft immer sie."""
    fehlen = (("Deutsch", 5, True), ("Deutsch", 6, True))
    m = _markierung(_zeile(5), _zeile(6), abweichung=Abweichung(
        ISBN, NUR_EXCEL, eintraege_fehlen=fehlen, buchreihe_fehlt=(5, 6),
        buchreihe_angelegt=False))
    assert (m.zeile, m.zeile_striche) == (EINFUEHRUNG, "oben")
    assert [w.striche for w in m.werte] == ["oben-unten", "oben-unten"]
    assert m.werte[0].hinweis == ("Buchreihe muss in IServ angelegt werden\n"
                                  "Jahrgang 5 ist der Buchreihe hinzuzufügen\n"
                                  "Buchreihe ist Bücherliste für Jahrgang 5 hinzuzufügen")
    # Die Buchreihe gibt es schon, Jg. 6 ist ihr zugewiesen.
    m = _markierung(_zeile(5), _zeile(6), abweichung=Abweichung(
        ISBN, NUR_EXCEL, eintraege_fehlen=fehlen, buchreihe_fehlt=(5,),
        buchreihe_angelegt=True))
    assert m.zeile == ""
    assert [(w.markierung, w.striche) for w in m.werte] == [
        (EINFUEHRUNG, "oben-unten"), (EINFUEHRUNG, "")]
    assert m.werte[1].hinweis == "Buchreihe ist Bücherliste für Jahrgang 6 hinzuzufügen"


def test_einfuehrung_mit_ausmusterung_ist_blau_bis_iserv_den_jahrgang_fuehrt():
    """Entscheidung 2026-10-31: erst blau (noch einzutragen), dann rot (läuft aus)."""
    zeile = _entschieden(_zeile(6, ab="2026/2027", nach="2029/2030"), einfuehrung="genehmigt")
    # In IServ fehlt Jg. 6 noch in der Bücherliste …
    m = _markierung(zeile, abweichung=Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 6, True),)))
    assert (m.werte[0].plan, m.werte[0].jahr) == (EINFUEHRUNG, 2026)
    assert m.werte[0].hinweis == (
        "Einführung der Buchreihe in Jahrgang 6\n"
        "Buchreihe ist Bücherliste für Jahrgang 6 hinzuzufügen")
    # … oder an der Buchreihe: blau.
    m = _markierung(zeile, abweichung=Abweichung(ISBN, BEIDE, buchreihe_fehlt=(6,)))
    assert m.werte[0].plan == EINFUEHRUNG
    # Führt IServ ihn, ist er rot. Hinterlegt bleibt blau: im Vorjahr gab es sie nicht.
    m = _markierung(zeile, abweichung=Abweichung(ISBN, BEIDE))
    assert (m.werte[0].plan, m.werte[0].jahr, m.ganz) == (AUSMUSTERUNG, 2029, EINFUEHRUNG)
    # Einjährig im laufenden Schuljahr: genauso.
    m = _markierung(_entschieden(_zeile(6, ab="2026/2027", nach="2026/2027"),
                                 einfuehrung="genehmigt"), abweichung=Abweichung(ISBN, BEIDE))
    assert m.werte[0].plan == AUSMUSTERUNG


def test_eine_spaetere_einfuehrung_mit_ausmusterung_bleibt_blau():
    """Sie wird noch nicht mit IServ verglichen."""
    m = _markierung(_zeile(5), _zeile(7, ab="2027/2028", nach="2027/2028"),
                    _zeile(8, ab="2027/2028", nach="2030/2031"), abweichung=Abweichung(ISBN, BEIDE))
    assert [(w.text, w.plan, w.iserv) for w in m.werte] == [
        ("5", "", ""), ("7", EINFUEHRUNG, ""), ("8", EINFUEHRUNG, "")]
    assert m.werte[1].hinweis == "Einführung der Buchreihe in Jahrgang 7 für 2027/2028 beantragt"
    assert m.werte[2].hinweis == "Einführung der Buchreihe in Jahrgang 8 für 2027/2028 beantragt"


# ── Wiedereinführung, abgelehnte Anträge, Grau (Entscheidung 2026-10-31) ─────


def test_nach_dem_vorjahr_ausgemustert_und_spaeter_wieder_eingefuehrt():
    """Rot und durchgestrichen, solange IServ den Jahrgang noch führt; danach blau."""
    genehmigt = (_entschieden(_zeile(5, nach="2025/2026"), ausmusterung="genehmigt"),
                 _zeile(5, ab="2028/2029"), _zeile(6))
    noch = Abweichung(ISBN, BEIDE, eintraege_nur_iserv=(("Deutsch", 5, True),))
    m = _markierung(*genehmigt, abweichung=noch)
    assert [(w.text, w.plan, w.durch) for w in m.werte] == [
        ("5", AUSMUSTERUNG, False), ("6", "", False)]
    assert m.werte[0].iserv == STEHT_NOCH
    # In IServ ist er weg: die Wiedereinführung ist das Nächste, blau, nicht durchgestrichen.
    m = _markierung(*genehmigt, abweichung=Abweichung(ISBN, BEIDE))
    assert [(w.text, w.plan, w.durch, w.iserv) for w in m.werte] == [
        ("5", EINFUEHRUNG, False, ""), ("6", "", False, "")]
    # Ist die Ausmusterung noch offen, läuft Jg. 5 noch (Entscheidung 2026-11-05):
    # führt IServ ihn, ist er nicht markiert, hat IServ ihn schon entfernt, blau.
    offen = (_zeile(5, nach="2025/2026"), *genehmigt[1:])
    m = _markierung(*offen, abweichung=Abweichung(ISBN, BEIDE))
    assert [(w.text, w.plan, w.durch, w.iserv) for w in m.werte] == [
        ("5", AUSMUSTERUNG, False, ""), ("6", "", False, "")]
    assert m.werte[0].zusatz == "bis 2025/2026, ab 2028/2029"
    m = _markierung(*offen, abweichung=Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 5, True),)))
    assert [(w.text, w.plan, w.durch, w.iserv) for w in m.werte] == [
        ("5", EINFUEHRUNG, False, FEHLT), ("6", "", False, "")]
    # Ohne Wiedereinführung bleibt er rot und durchgestrichen, auch ohne IServ.
    m = _markierung(_zeile(5, nach="2025/2026"), _zeile(6), abweichung=Abweichung(ISBN, BEIDE))
    assert [(w.text, w.plan, w.durch) for w in m.werte] == [
        ("5", AUSMUSTERUNG, False), ("6", "", False)]


def test_mehrere_zeilen_im_eintrag_haben_je_ein_ergebnis_im_zusatz():
    m = _markierung(_zeile(5, ab="2020/2021", nach="2026/2027"), _zeile(5, ab="2029/2030"))
    assert m.werte[0].zusatz == "bis 2026/2027, ab 2029/2030"
    # Das nächste Ereignis ist die Ausmusterung: rot.
    assert m.werte[0].plan == AUSMUSTERUNG
    # Im Folgejahr endete die erste Zeile mit dem Vorjahr; IServ führt den Jahrgang nicht mehr.
    stand = _stand(_zeile(5, ab="2020/2021", nach="2026/2027"), _zeile(5, ab="2029/2030"))
    from dataclasses import replace
    spaeter = replace(stand, schuljahr="2027/2028", vorjahr="2026/2027")
    # (Die Ausmusterung ist noch offen, Jg. 5 läuft also noch: IServ fehlt er.)
    m = markierung(spaeter, spaeter.buecher[0], _mit_iserv(spaeter, Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 5, True),))), im=im_fach("Deutsch"))
    assert m.werte[0].zusatz == "bis 2026/2027, ab 2029/2030" and m.werte[0].plan == EINFUEHRUNG


def _abgelehnt(zeile: Planungszeile, *, einfuehrung: bool = False, ausmusterung: bool = False,
               ) -> Planungszeile:
    from dataclasses import replace

    from buecherlisten.planung import Antragsentscheidung
    abgelehnt = Antragsentscheidung(ergebnis="abgelehnt")
    return replace(zeile,
                   antrag_einfuehrung=abgelehnt if einfuehrung else zeile.antrag_einfuehrung,
                   antrag_ausmusterung=abgelehnt if ausmusterung else zeile.antrag_ausmusterung)


def test_eine_abgelehnte_einfuehrung_zaehlt_nicht_die_jahreszahl_bleibt_grau():
    m = _markierung(_zeile(5), _zeile(6),
                    _abgelehnt(_zeile(7, ab="2027/2028"), einfuehrung=True))
    wert = m.werte[2]
    # Keine Farbe, nicht verglichen, der Zusatz bleibt (mit dem Kasten „abgelehnt“).
    assert (wert.plan, wert.iserv, wert.grau, wert.zusatz) == ("", "", True, "ab 2027/2028")
    assert wert.zusaetze[0].teile[1].antrag == "abgelehnt"
    assert wert.lesefarben == ("grau",)
    # Grau und durchgestrichen, wie in jeder Bücherliste.
    assert wert.durch and wert.schrift_klassen == ("schrift-grau", "durch")
    # Der Strich zeigt das Grau, an Stelle des Vorkommens in Lesefolge.
    assert m.strich() == ("grau",)
    assert m.strich_stil() == "var(--grau-strich)"


def test_hinge_das_buch_nur_an_abgelehnten_einfuehrungen_ist_die_zeile_grau():
    m = _markierung(_abgelehnt(_zeile(7, ab="2027/2028"), einfuehrung=True),
                    _abgelehnt(_zeile(8, ab="2027/2028"), einfuehrung=True))
    assert [w.grau for w in m.werte] == [True, True] and m.ganz == "grau"
    assert m.werte[0].hinweis.startswith("Einführung der Buchreihe in Jahrgang 7 für 2027/2028 abgelehnt")
    # Läuft es anderswo oder in einem anderen Jahrgang, gibt es das Buch: nicht grau.
    m = _markierung(_abgelehnt(_zeile(7, ab="2027/2028"), einfuehrung=True), _zeile(5))
    assert m.ganz == ""
    # Eine abgelehnte Einführung zum laufenden Schuljahr: nicht in IServ erwartet (keine
    # blaue Markierung), und steht der Jahrgang dort schon, ist er rot markiert.
    alt = _abgelehnt(_zeile(7, ab="2026/2027"), einfuehrung=True)
    assert _markierung(alt, abweichung=Abweichung(ISBN, BEIDE)).werte[0].iserv == ""
    steht = Abweichung(ISBN, BEIDE, eintraege_nur_iserv=(("Deutsch", 7, True),))
    assert _markierung(alt, abweichung=steht).werte[0].iserv == STEHT_NOCH


def test_eine_abgelehnte_ausmusterung_laesst_das_buch_bleiben_ohne_grauen_hintergrund():
    from buecherlisten.planung.farben import ohne_abgelehnte_ausmusterungen
    stand = _stand(_abgelehnt(_zeile(5, nach="2025/2026"), ausmusterung=True), _zeile(6))
    wirksam = ohne_abgelehnte_ausmusterungen(stand)
    assert [z.ausgemustert_nach for z in wirksam.planung] == ["", ""]
    assert [z.ausgemustert_nach for z in stand.planung] == ["2025/2026", ""]
    m = markierung(wirksam, wirksam.buecher[0], _mit_iserv(wirksam, Abweichung(ISBN, BEIDE)),
                   im=im_fach("Deutsch"), original=stand)
    # Jahrgang 5 gilt weiter; der Zusatz zeigt die abgelehnte Ausmusterung nicht (keine Regel).
    assert [(w.text, w.plan, w.durch, w.grau) for w in m.werte] == [
        ("5", "", False, False), ("6", "", False, False)]
    assert m.ganz == ""
    # Ohne Ablehnung bleibt der Stand derselbe Objekt.
    assert ohne_abgelehnte_ausmusterungen(_stand(_zeile(5))) is not None


def test_die_teilzeilen_stehen_geordnet_nach_ihren_jahrgaengen():
    """Wie die Fach-Ansicht beim Laden sortiert ist: der kleinste Jahrgang zuerst,
    bei Gleichstand der zweitkleinste, ohne zweiten vor einem zweiten; bei völliger
    Gleichheit leihbar vor Kaufbuch."""
    # Das Kaufbuch hat den kleineren Jahrgang: es steht oben.
    m = _markierung(_zeile(7), _zeile(8), _zeile(5, leihbar=False))
    assert [(t.leihbar, t.jahrgaenge) for t in m.teilzeilen] == [(False, (5,)), (True, (7, 8))]
    # Gleicher kleinster Jahrgang: wer keinen zweiten hat, steht davor.
    m = _markierung(_zeile(5), _zeile(6), _zeile(5, leihbar=False))
    assert [(t.leihbar, t.jahrgaenge) for t in m.teilzeilen] == [(False, (5,)), (True, (5, 6))]
    # Gleich: leihbar zuerst.
    m = _markierung(_zeile(5), _zeile(5, leihbar=False))
    assert [t.leihbar for t in m.teilzeilen] == [True, False]
    # Der Strich folgt der Reihenfolge, in der gelesen wird.
    m = _markierung(_zeile(7, nach="2026/2027"), _zeile(5, ab="2027/2028", leihbar=False))
    assert m.strich() == (EINFUEHRUNG + SPAETER, AUSMUSTERUNG + SPAETER)


# ── Tooltips am Jahrgang (Entscheidung 2026-11-04) ───────────────────────────


def _entschieden(zeile: Planungszeile, *, einfuehrung: str = "", ausmusterung: str = "",
                 ) -> Planungszeile:
    from dataclasses import replace
    from datetime import date

    from buecherlisten.planung import Antragsentscheidung

    def antrag(ergebnis: str) -> Antragsentscheidung:
        return Antragsentscheidung(ergebnis, "b.lehrer", date(2026, 10, 12)) if ergebnis \
            else Antragsentscheidung()
    return replace(zeile, antrag_einfuehrung=antrag(einfuehrung),
                   antrag_ausmusterung=antrag(ausmusterung))


def test_ein_genehmigter_antrag_steht_ohne_beantragt_im_tooltip():
    m = _markierung(_entschieden(_zeile(5, nach="2025/2026"), ausmusterung="genehmigt"),
                    _entschieden(_zeile(6, ab="2026/2027"), einfuehrung="genehmigt"),
                    _entschieden(_zeile(7, ab="2027/2028"), einfuehrung="genehmigt"),
                    _entschieden(_zeile(8, nach="2027/2028"), ausmusterung="genehmigt"))
    assert [w.hinweis for w in m.werte] == [
        "Ausmusterung der Buchreihe in Jahrgang 5",
        "Einführung der Buchreihe in Jahrgang 6",
        "Einführung der Buchreihe in Jahrgang 7 für 2027/2028",
        "Ausmusterung der Buchreihe in Jahrgang 8 nach 2027/2028"]


def test_grau_nennt_die_abgelehnte_einfuehrung_mit_datum_und_signatur():
    """„für ESJ“ nur, wenn die Einführung nach dem ausgewählten Schuljahr liegt."""
    m = _markierung(_entschieden(_zeile(7, ab="2027/2028"), einfuehrung="abgelehnt"),
                    _entschieden(_zeile(8, ab="2026/2027"), einfuehrung="abgelehnt"))
    assert [w.grau for w in m.werte] == [True, True]
    assert [w.hinweis for w in m.werte] == [
        "Einführung der Buchreihe in Jahrgang 7 für 2027/2028 abgelehnt\n"
        "am 12.10.2026\ndurch b.lehrer",
        "Einführung der Buchreihe in Jahrgang 8 abgelehnt\nam 12.10.2026\ndurch b.lehrer"]
    # Lag die abgelehnte Einführung vor dem ausgewählten Schuljahr, steht
    # „für ESJ“ auch da (Entscheidung 2026-11-06: immer, wenn nicht dieses Jahr).
    m = _markierung(_entschieden(_zeile(7, ab="2025/2026"), einfuehrung="abgelehnt"))
    assert m.werte[0].hinweis.startswith(
        "Einführung der Buchreihe in Jahrgang 7 für 2025/2026 abgelehnt")


def test_jahrgaenge_im_tooltip_zusammengefasst():
    """<JG> ist „Jahrgang 5“ oder „Jahrgänge 5, 7-9“ (Entscheidung 2026-11-06)."""
    from buecherlisten.planung.farben import entfernen_hinweis, jahrgaenge_text

    assert jahrgaenge_text([5]) == "Jahrgang 5"
    assert jahrgaenge_text([9, 5, 7, 8]) == "Jahrgänge 5, 7-9"
    assert jahrgaenge_text([7, 8]) == "Jahrgänge 7-8"
    assert entfernen_hinweis([5]) == "Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen"
    assert entfernen_hinweis([5, 6]) == (
        "Buchreihe ist aus Bücherlisten für Jahrgänge 5-6 zu entfernen")
    assert entfernen_hinweis([]) == ""


def test_lehnt_ein_wechsel_die_einfuehrung_ab_ist_das_buch_im_jahrgang_weg():
    """Die Ausmusterung ist ein eigener Antrag: genehmigt, gilt sie."""
    leihbuch = _entschieden(_zeile(7, nach="2025/2026", leihbar=True), ausmusterung="genehmigt")
    kauf = _entschieden(_zeile(7, ab="2026/2027", leihbar=False), einfuehrung="abgelehnt")
    m = _markierung(leihbuch, kauf, _zeile(5))
    leihbar, kaufbuch = m.teilzeilen
    assert [(w.text, w.plan, w.durch) for w in leihbar.werte] == [
        ("5", "", False), ("7", AUSMUSTERUNG, False)]
    assert [(w.text, w.grau) for w in kaufbuch.werte] == [("7", True)]


def test_eine_spaetere_wiedereinfuehrung_faerbt_erst_nach_der_ausmusterung():
    """Entscheidung 2026-11-05: es färbt das nächste Ereignis, bis IServ es
    umgesetzt hat. Jg. 7 läuft bis 2027/2028 und kommt 2029/2030 wieder; fehlt er
    in IServ, ist er trotzdem rot - die Ausmusterung kommt zuerst."""
    zeilen = (_zeile(7, nach="2027/2028"), _zeile(7, ab="2029/2030"))
    m = _markierung(*zeilen, abweichung=Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 7, True),)))
    assert (m.werte[0].plan, m.werte[0].jahr, m.werte[0].markierung) == (
        AUSMUSTERUNG, 2027, EINFUEHRUNG)
    # Eine Einführung zu diesem Schuljahr, die IServ noch nicht führt, bleibt blau.
    m = _markierung(_entschieden(_zeile(6, ab="2026/2027", nach="2029/2030"),
                                 einfuehrung="genehmigt"),
                    abweichung=Abweichung(ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 6, True),)))
    assert m.werte[0].plan == EINFUEHRUNG




def test_geht_die_buchreihe_ganz_hat_rot_auch_den_strich_oben():
    """Entscheidung 2026-11-05: unten immer, oben nur, wenn kein Fach die
    Buchreihe dieses Schuljahr führt und keine genehmigte Einführung kommt
    (2026-11-06; bis dahin hielt auch eine offene den Strich oben auf)."""
    weg = (_entschieden(_zeile(5, nach="2025/2026"), ausmusterung="genehmigt"),
           _entschieden(_zeile(6, nach="2025/2026"), ausmusterung="genehmigt"))
    steht = Abweichung(ISBN, BEIDE, eintraege_nur_iserv=(("Deutsch", 5, True), ("Deutsch", 6, True)))
    m = _markierung(*weg, abweichung=steht)
    assert [(w.text, w.markierung, w.striche) for w in m.werte] == [
        ("5", AUSMUSTERUNG, "oben-unten"), ("6", AUSMUSTERUNG, "oben-unten")]
    # Der Strich oben hat am Jahrgang keine eigene Zeile mehr (2026-11-06).
    assert m.werte[0].hinweis == (
        "Ausmusterung der Buchreihe in Jahrgang 5\n"
        "Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen")
    # Läuft sie in einem anderen Fach weiter: nur unten.
    m = _markierung(*weg, _zeile(7, fach="Latein"), abweichung=steht)
    assert [w.striche for w in m.werte] == ["", ""]
    # Eine genehmigte Einführung, auch eine spätere: nur unten.
    m = _markierung(*weg, _entschieden(_zeile(9, ab="2028/2029"), einfuehrung="genehmigt"),
                    abweichung=steht)
    assert [w.striche for w in m.werte if w.markierung] == ["", ""]
    # Eine offene nicht mehr.
    m = _markierung(*weg, _zeile(9, ab="2028/2029"), abweichung=steht)
    assert [w.striche for w in m.werte if w.markierung] == ["oben-unten", "oben-unten"]
    # Eine abgelehnte nicht.
    m = _markierung(*weg, _abgelehnt(_zeile(9, ab="2028/2029"), einfuehrung=True),
                    abweichung=steht)
    assert [w.striche for w in m.werte if w.markierung] == ["oben-unten", "oben-unten"]


def test_eine_ganz_rote_zeile_hat_den_strich_oben_nur_wenn_die_buchreihe_ganz_geht():
    """Wie die Jahrgänge: jedes Feld der rot markierten Zeile hat oben einen
    Strich, wenn die Buchreihe ganz geht - sonst nur unten (vorübergehend).
    Das ist die einzige Stelle, an der ein Feld der Buchreihe ohne den Strich
    oben markiert ist: an ihr selbst ist dann nichts zu tun."""
    weg = (_entschieden(_zeile(5, nach="2025/2026"), ausmusterung="genehmigt"),)
    steht = Abweichung(ISBN, NUR_ISERV, eintraege_nur_iserv=(("Deutsch", 5, True),))
    m = _markierung(*weg, abweichung=steht)
    assert (m.zeile, m.reihe_weg, m.zeile_striche) == (AUSMUSTERUNG, True, "oben-unten")
    assert m.entfernen == "Buchreihe ist aus Bücherliste für Jahrgang 5 zu entfernen"
    m = _markierung(*weg, _entschieden(_zeile(5, ab="2028/2029"), einfuehrung="genehmigt"),
                    abweichung=steht)
    assert (m.zeile, m.reihe_weg, m.zeile_striche) == (AUSMUSTERUNG, False, "")
    # Eine offene Einführung hält den Strich oben nicht mehr auf (2026-11-06).
    m = _markierung(*weg, _zeile(5, ab="2028/2029"), abweichung=steht)
    assert (m.zeile, m.reihe_weg, m.zeile_striche) == (AUSMUSTERUNG, True, "oben-unten")
    # Ohne rote Zeile keine Striche, auch wenn die Buchreihe geht.
    m = _markierung(*weg, abweichung=Abweichung(
        ISBN, BEIDE, eintraege_nur_iserv=(("Deutsch", 5, True),)))
    assert (m.zeile, m.zeile_striche) == ("", "")


def test_beim_wechsel_in_iserv_nur_leihbar_umstellen():
    """Rot in der einen, blau in der anderen Teilzeile: nur „auf … zu setzen“,
    auch wenn der Buchreihe der Jahrgang fehlt."""
    zeilen = (_entschieden(_zeile(7, nach="2025/2026", leihbar=True), ausmusterung="genehmigt"),
              _entschieden(_zeile(7, ab="2026/2027", leihbar=False), einfuehrung="genehmigt"))
    m = _markierung(*zeilen, abweichung=Abweichung(
        ISBN, BEIDE, eintraege_fehlen=(("Deutsch", 7, False),),
        eintraege_nur_iserv=(("Deutsch", 7, True),), buchreihe_fehlt=(7,)))
    leihbar, kauf = m.teilzeilen
    assert kauf.werte[0].hinweis == (
        "Einführung der Buchreihe in Jahrgang 7\n"
        "Buchreihe ist in Bücherliste für Jahrgang 7 auf nicht leihbar zu setzen")


def test_nach_einer_abgelehnten_ausmusterung_darf_unlogisch_gefaerbt_werden():
    """Entscheidung 2026-11-05: Gefärbt wird, was nicht abgelehnt ist - auch
    wenn es nach einer Ablehnung keinen Sinn mehr ergibt. Das richtet später
    das Mit-Ablehnen zusammengehöriger Anträge (docs/roadmap.md)."""
    from buecherlisten.planung.farben import ohne_abgelehnte_ausmusterungen

    def wie_die_app(*zeilen: Planungszeile):
        original = _stand(*zeilen)
        return markierung(ohne_abgelehnte_ausmusterungen(original), original.buecher[0],
                          im=im_fach("Deutsch"), original=original)

    weiter = _abgelehnt(_zeile(7, nach="2027/2028"), ausmusterung=True)
    # Jg. 7 läuft weiter, die Wiedereinführung 2029/2030 färbt trotzdem blau.
    m = wie_die_app(weiter, _zeile(7, ab="2029/2030"))
    assert (m.werte[0].plan, m.werte[0].jahr) == (EINFUEHRUNG, 2029)
    # Beim Wechsel zählt die Einführung als Kaufbuch, obwohl das Leihbuch bleibt.
    m = wie_die_app(_abgelehnt(_zeile(7, nach="2025/2026", leihbar=True), ausmusterung=True),
                    _zeile(7, ab="2026/2027", leihbar=False))
    leihbar, kauf = m.teilzeilen
    assert [(w.text, w.plan) for w in leihbar.werte] == [("7", "")]
    assert [(w.text, w.plan) for w in kauf.werte] == [("7", EINFUEHRUNG)]


def test_rot_hinterlegt_nur_wenn_keine_spaetere_einfuehrung_kommt():
    """Weg ist die Buchreihe am Ende nur, wenn sie in keinem Fach wiederkommt
    (offen oder genehmigt)."""
    weg = _entschieden(_zeile(5, nach="2025/2026"), ausmusterung="genehmigt")
    steht = Abweichung(ISBN, BEIDE, eintraege_nur_iserv=(("Deutsch", 5, True),))
    assert _markierung(weg, abweichung=steht).ganz == AUSMUSTERUNG
    # Mit späterer Wiedereinführung nicht, auch wenn die Zahl (noch) rot ist.
    m = _markierung(weg, _zeile(5, ab="2028/2029"), abweichung=steht)
    assert (m.werte[0].plan, m.ganz) == (AUSMUSTERUNG, "")
    # Ebenso, wenn sie in einem anderen Fach wiederkommt.
    assert _markierung(weg, _zeile(5, ab="2028/2029", fach="Latein"),
                       abweichung=steht).ganz == ""
    # Eine abgelehnte Wiedereinführung hält Rot nicht auf.
    assert _markierung(weg, _abgelehnt(_zeile(5, ab="2028/2029"), einfuehrung=True),
                       abweichung=steht).ganz == AUSMUSTERUNG


def test_nach_einer_abgelehnten_einfuehrung_faerbt_ihre_ausmusterung_trotzdem():
    """Entscheidung 2026-11-05: auch Unlogisches darf färben. Jg. 8 wird
    2027/2028 eingeführt (abgelehnt) und nach 2028/2029 ausgemustert, ab
    2029/2030 wieder eingeführt (genehmigt): das Nächste, was zählt, ist die
    Ausmusterung nach 2028/2029 - rot, obwohl das Buch dort nie lief."""
    m = _markierung(_entschieden(_zeile(8, ab="2027/2028", nach="2028/2029"),
                                 einfuehrung="abgelehnt"),
                    _entschieden(_zeile(8, ab="2029/2030"), einfuehrung="genehmigt"))
    wert = m.werte[0]
    assert (wert.plan, wert.jahr, wert.durch, wert.grau) == (AUSMUSTERUNG, 2028, False, False)
    assert wert.hinweis == "Ausmusterung der Buchreihe in Jahrgang 8 nach 2028/2029 beantragt"
    # Ohne Ausmusterung bleibt eine abgelehnte Einführung grau.
    m = _markierung(_abgelehnt(_zeile(8, ab="2027/2028"), einfuehrung=True))
    assert (m.werte[0].plan, m.werte[0].grau) == ("", True)


def test_der_hintergrund_je_leihbar():
    """Beim Wechsel läuft die Buchreihe ohne Lücke weiter; ihre Teilzeilen
    richten sich je nach ihrem eigenen Vorjahr und Endstand."""
    leihbuch = _entschieden(_zeile(7, nach="2025/2026", leihbar=True), ausmusterung="genehmigt")
    kauf = _entschieden(_zeile(7, ab="2026/2027", nach="2028/2029", leihbar=False),
                        einfuehrung="genehmigt")
    # IServ führt Jg. 7 noch als Leihbuch und schon als Kaufbuch: beide Zahlen rot.
    m = _markierung(leihbuch, kauf, abweichung=Abweichung(
        ISBN, BEIDE, eintraege_nur_iserv=(("Deutsch", 7, True),)))
    assert [(w.text, w.plan) for w in m.werte] == [("7", AUSMUSTERUNG), ("7", AUSMUSTERUNG)]
    # Am Ende ist auch das Kaufbuch weg: die Zeile ist graurot.
    leihbar, kaufbuch = m.teilzeilen
    assert (m.ganz, leihbar.ganz, kaufbuch.ganz) == (AUSMUSTERUNG + SPAETER, "", "")
    # Kommt danach wieder das Leihbuch, bleibt die Buchreihe: nur die Teilzeilen.
    m = _markierung(leihbuch, kauf, _zeile(7, ab="2029/2030", leihbar=True),
                    abweichung=Abweichung(ISBN, BEIDE, eintraege_nur_iserv=(("Deutsch", 7, True),)))
    leihbar, kaufbuch = m.teilzeilen
    assert (m.ganz, leihbar.ganz, kaufbuch.ganz) == (
        "", "", EINFUEHRUNG)
    # Eingeführt zu diesem Schuljahr, später ausgemustert: im Vorjahr nicht da, blau.
    m = _markierung(_entschieden(_zeile(6, ab="2026/2027", nach="2028/2029"),
                                 einfuehrung="genehmigt"), abweichung=Abweichung(ISBN, BEIDE))
    assert (m.werte[0].plan, m.ganz) == (AUSMUSTERUNG, EINFUEHRUNG)
    # Läuft er schon länger und wird ausgemustert, ist er rot hinterlegt.
    m = _markierung(_entschieden(_zeile(6, nach="2028/2029"), ausmusterung="genehmigt"),
                    abweichung=Abweichung(ISBN, BEIDE))
    assert (m.werte[0].plan, m.ganz) == (AUSMUSTERUNG, AUSMUSTERUNG + SPAETER)


@pytest.mark.parametrize(("zeilen", "ganz"), [
    # Die erste Einführung zählt: zu diesem Schuljahr gilt sie schon.
    ((_zeile(5, ab="2026/2027"), _zeile(6, ab="2028/2029")), EINFUEHRUNG),
    ((_zeile(5, ab="2027/2028"), _zeile(6, ab="2028/2029")), EINFUEHRUNG + SPAETER),
    # Die letzte Ausmusterung zählt: nach dem Vorjahr gilt sie, ab diesem Schuljahr später.
    ((_zeile(5, nach="2025/2026"), _zeile(6, nach="2025/2026")), AUSMUSTERUNG),
    ((_zeile(5, nach="2025/2026"), _zeile(6, nach="2026/2027")), AUSMUSTERUNG + SPAETER),
])
def test_der_hintergrund_ist_mit_grau_gemischt_wenn_er_erst_spaeter_wirkt(zeilen, ganz):
    assert _markierung(*zeilen).ganz == ganz


def test_der_hintergrund_uebergeht_eine_abgelehnte_einfuehrung_neben_anderen():
    abgelehnt = _abgelehnt(_zeile(6, ab="2026/2027"), einfuehrung=True)
    assert _markierung(_zeile(5, ab="2026/2027"), abgelehnt).ganz == EINFUEHRUNG


def test_aktuell_sind_nur_einfuehrung_zum_schuljahr_und_ausmusterung_nach_dem_vorjahr():
    m = _markierung(_zeile(5, nach="2025/2026"), _zeile(6, nach="2026/2027"),
                    _zeile(7, ab="2026/2027"), _zeile(8, ab="2027/2028"))
    assert [w.farbe for w in m.werte] == [
        AUSMUSTERUNG, AUSMUSTERUNG + SPAETER, EINFUEHRUNG, EINFUEHRUNG + SPAETER]


@pytest.mark.parametrize(("zeilen", "schrift"), [
    # Jeder Jahrgang neu: die erste Einführung zählt.
    ((_zeile(5, ab="2026/2027"), _zeile(6, ab="2028/2029")), EINFUEHRUNG),
    ((_zeile(5, ab="2027/2028"), _zeile(6, ab="2028/2029")), EINFUEHRUNG + SPAETER),
    # Jeder geht: die letzte Ausmusterung zählt.
    ((_zeile(5, nach="2025/2026"), _zeile(6, nach="2025/2026")), AUSMUSTERUNG),
    ((_zeile(5, nach="2025/2026"), _zeile(6, nach="2026/2027")), AUSMUSTERUNG + SPAETER),
    # Auch wenn einer davor erst kommt.
    ((_zeile(5, ab="2026/2027", nach="2028/2029"), _zeile(6, nach="2026/2027")),
     AUSMUSTERUNG + SPAETER),
    # Für einen ist keine geplant: ungefärbt.
    ((_zeile(5, nach="2025/2026"), _zeile(6)), ""),
    ((_zeile(5, nach="2025/2026"), _zeile(6, ab="2027/2028")), ""),
])
def test_die_schrift_der_zeile_ist_die_des_fachs(zeilen, schrift):
    klassen = ("schrift-" + schrift,) if schrift else ()
    assert _markierung(*zeilen).zeilenschrift == klassen
    # Ein anderes Fach ändert die Schrift dieses Fachs nicht.
    assert _markierung(*zeilen, _zeile(9, fach="Physik")).zeilenschrift == klassen


@pytest.mark.parametrize(("zeilen", "ganz"), [
    # Im Vorjahr noch nicht da: blau ab der ersten Einführung …
    ((_zeile(5, ab="2026/2027"), _zeile(6, ab="2028/2029")), EINFUEHRUNG),
    ((_zeile(5, ab="2027/2028"),), EINFUEHRUNG + SPAETER),
    # … auch wenn sie später wieder geht oder früher schon einmal da war.
    ((_zeile(5, ab="2026/2027", nach="2028/2029"),), EINFUEHRUNG),
    ((_zeile(5, ab="2027/2028", nach="2028/2029"),), EINFUEHRUNG + SPAETER),
    ((_zeile(5, nach="2023/2024"), _zeile(5, ab="2027/2028")), EINFUEHRUNG + SPAETER),
    # Im Vorjahr da und am Ende da: leer, auch nach einer Lücke.
    ((_zeile(5, nach="2026/2027"), _zeile(6)), ""),
    ((_zeile(5, nach="2025/2026"), _zeile(6, ab="2026/2027", fach="Physik")), ""),
    ((_zeile(5, nach="2025/2026"), _zeile(5, ab="2028/2029")), ""),
    # Im Vorjahr da und am Ende weg: rot, die letzte Ausmusterung zählt.
    ((_zeile(5, nach="2025/2026"),), AUSMUSTERUNG),
    ((_zeile(5, nach="2025/2026"), _zeile(6, nach="2026/2027")), AUSMUSTERUNG + SPAETER),
    ((_zeile(5, nach="2025/2026"), _zeile(5, ab="2028/2029", nach="2029/2030")),
     AUSMUSTERUNG + SPAETER),
])
def test_der_hintergrund_fragt_erst_nach_dem_vorjahr_dann_nach_dem_endstand(zeilen, ganz):
    assert _markierung(*zeilen).ganz == ganz
