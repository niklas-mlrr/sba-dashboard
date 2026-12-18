"""Den Stand aus IServ mit dem zusammenführen, was von Hand eingetragen wurde -
und die einzelnen Eintragungen vornehmen.

Der Abgleich ist die Stelle, an der die beiden Wahrheiten aufeinandertreffen:

* **Die Datei** ist das Soll: welche Bücher es gibt, in welchen Fächern und
  Jahrgängen, zu welchem Preis, und was bemerkt, bestätigt, geplant und
  zurückgelegt wurde. Das überlebt jeden Abgleich.
* **IServ** liefert beim Abgleich nur, was die Datei noch nicht kennt: neue
  Bücher. Was IServ anders sagt als die Datei, markieren die
  Bücherlisten-Seiten farbig - live, bei jedem Öffnen.

Alle Funktionen hier geben einen **neuen**
:class:`~buecherlisten.planung.modelle.Buchplanung`-Wert zurück; nichts wird an
Ort und Stelle verändert. Das Speichern (Schloss, ``mtime``, Sicherung) steht im
Dashboard.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from itertools import pairwise
from math import isfinite
from typing import Any, TypeVar

import isbnlib

from ..core.daten import PLATZHALTER_ISBN, format_isbn, ist_platzhalter_isbn
from .faecher import (
    Buecher,
    Fachangabe,
    Wahlregel,
    benenne_isbn_um,
    benenne_kuerzel_um,
    fehlende_pflichtangaben,
    fehler,
    isbn_schluessel,
)
from .laden import Schnappschuss
from .modelle import (
    ANTRAG_ERGEBNISSE,
    ART_AUSMUSTERUNG,
    ART_EINFUEHRUNG,
    FACH_AUSSTEHEND,
    FACH_BESTAETIGT,
    FACH_OFFEN,
    FACH_WARTEN,
    OHNE_FACH,
    RUECKLAGE_GEWUENSCHT,
    RUECKLAGE_STATUS,
    Antragsentscheidung,
    Buch,
    Buchbemerkung,
    Buchplanung,
    Fachzeile,
    Planungszeile,
    Ruecklage,
    UngueltigesSchuljahr,
    ausmusterung_vergangen,
    blockierende_antraege,
    fach_bestaetigung,
    fach_status,
    fach_wartemarke,
    ist_eingefuehrt,
    ist_wartemarke,
    kennung_von,
    schuljahr_aus_eingabe,
    schuljahr_zahl,
    verfallsgruende,
    wartemarke,
    wirkt_im_schuljahr,
    zeilen_des_fachs,
    zeitfolge,
)

# Ein Jahrgang, den es an einer Schule geben kann. Die Grenzen sind bewusst
# weit: geprüft wird nur gegen Tippfehler wie "20" oder "0".
_JAHRGANG_VON = 1
_JAHRGANG_BIS = 13


class UnbekanntesBuch(ValueError):
    """Zu dieser ISBN steht in der Datei kein Buch."""


class UngueltigeEingabe(ValueError):
    """Der eingetragene Wert passt nicht zu dem, was die Spalte trägt."""


# ── Zusammenführen ───────────────────────────────────────────────────────────


def zusammenfuehren(vorher: Buchplanung | None, schnappschuss: Schnappschuss) -> Buchplanung:
    """Nimmt neue Bücher aus IServ auf und lässt alles, was schon in der Datei steht.

    Die Datei ist das **Soll** (Entscheidung 2026-09-25): was sie zu einem Buch
    sagt - Titel, Verlag, Preise, Fächer und Jahrgänge, leihbar je Zeile -, bleibt beim
    Abgleich stehen. Weicht IServ davon ab, zeigen das die Bücherlisten-Seiten
    (``buecherlisten/planung/vergleich.py``) bei jedem Öffnen; die Datei selbst
    nennt den IServ-Wert nicht. Bis dahin zog der Abgleich die Datei auf IServ
    nach; danach war jede Abweichung verschwunden, bevor sie jemand gesehen
    hatte.

    Aus IServ übernommen wird deshalb nur, was die Datei noch nicht kennt: ein
    neues Buch, samt der Paare, in denen es im Vorjahr stand und heuer nicht
    mehr (Ausmusterung nach dem Vorjahr). Verschwindet ein Buch aus IServ,
    bleibt es in der Datei - das ist gerade eine Abweichung, kein Aufräumen.

    Ein Buch, das nicht in IServ steht, bleibt, solange es einen Jahrgang hat.
    Taucht die ISBN eines im Menü angelegten Buchs in IServ auf, bleiben seine
    Werte und seine Planung trotzdem die der Datei.
    """
    alt = vorher or Buchplanung()
    aus_iserv = {buch.isbn: buch for buch in schnappschuss.buecher}

    buecher = [altes for altes in alt.buecher
               if altes.isbn in aus_iserv or alt.zeilen_des_buchs(altes)]
    bekannt = {buch.isbn for buch in buecher}
    neue = [buch for buch in schnappschuss.buecher if buch.isbn not in bekannt]
    buecher.extend(neue)

    # Ein neues Buch bekommt je Paar eine Zeile, leihbar wie in IServ. Was im
    # Vorjahr in einer Liste stand und heuer nicht mehr, ist nach dem Vorjahr
    # ausgemustert. Ein von Hand eingetragener Wert bleibt.
    planung = list(alt.planung)
    for buch in neue:
        leihbar = set(buch.leihbar_paare)
        for fach, jahrgang in buch.kombinationen:
            nach = schnappschuss.vorjahr if (fach, jahrgang) in buch.ausgemustert else ""
            bisher = next((i for i, z in enumerate(planung)
                           if (z.isbn, z.fach, z.jahrgang) == (buch.isbn, fach, jahrgang)
                           and not z.eingefuehrt_ab), None)
            if bisher is None:
                planung.append(Planungszeile(isbn=buch.isbn, fach=fach, jahrgang=jahrgang,
                                             leihbar=(fach, jahrgang) in leihbar,
                                             ausgemustert_nach=nach))
            elif nach and not planung[bisher].ausgemustert_nach:
                planung[bisher] = replace(planung[bisher], ausgemustert_nach=nach)

    return Buchplanung(
        schuljahr=schnappschuss.schuljahr,
        vorjahr=schnappschuss.vorjahr,
        stand=schnappschuss.stand,
        buecher=tuple(buecher),
        bemerkungen=alt.bemerkungen,
        planung=tuple(planung),
        ruecklagen=alt.ruecklagen,
        warnungen=tuple(schnappschuss.warnungen),
        leere_faecher=alt.leere_faecher,
        verfuegbarkeiten=alt.verfuegbarkeiten,
        fachangaben=alt.fachangaben,
        wahlregeln=alt.wahlregeln,
        jahrgangsspalten=alt.jahrgangsspalten,
    )


# ── Einzelne Eintragungen ────────────────────────────────────────────────────


_Eintrag = TypeVar("_Eintrag")


def _ersetze(
    eintraege: tuple[_Eintrag, ...],
    passt: Callable[[_Eintrag], bool],
    neuer: _Eintrag | None,
) -> tuple[_Eintrag, ...]:
    """Tauscht den passenden Eintrag aus, hängt an oder entfernt ihn (``None``)."""
    ohne = tuple(eintrag for eintrag in eintraege if not passt(eintrag))
    return ohne if neuer is None else ohne + (neuer,)


def _geprueftes_buch(stand: Buchplanung, isbn: str) -> Buch:
    buch = stand.buch(isbn)
    if buch is None:
        raise UnbekanntesBuch(
            f"Zu der ISBN {isbn} steht in dieser Datei kein Buch. Bitte zuerst "
            "die Planungsdatei anlegen."
        )
    return buch


def _geprueftes_fach(stand: Buchplanung, buch: Buch, fach: str) -> None:
    """Gehört das Buch zu diesem Fach - heute oder laut Planung oder Rücklage?"""
    erlaubt = set(buch.faecher or (OHNE_FACH,))
    erlaubt |= {zeile.fach for zeile in stand.planung if zeile.isbn == buch.isbn}
    erlaubt |= {eintrag.fach for eintrag in stand.ruecklagen if eintrag.isbn == buch.isbn}
    if fach not in erlaubt:
        raise UngueltigeEingabe(
            f"„{buch.titel}“ gehört nicht zum Fach „{fach}“. Möglich sind: "
            + ", ".join(sorted(erlaubt)) + "."
        )


def setze_planung(
    stand: Buchplanung, *, isbn: str, fach: str, jahrgang: int, eingefuehrt_ab: str = "",
    ausgemustert_nach: str = "", kuerzel: str = "", datum: date | None = None,
    bemerkung_einfuehrung: str = "", bemerkung_ausmusterung: str = "",
    antrag_einfuehrung: Antragsentscheidung | None = None,
    antrag_ausmusterung: Antragsentscheidung | None = None,
    leihbar: bool | None = None, bisher_ab: str | None = None,
) -> Buchplanung:
    """Trägt für **ein** Buch in **einem** Fach und Jahrgang die Zeile ein.

    Der Jahrgang muss nicht der eines heutigen Vorkommens sein: "wird ab
    2028/29 auch in Jahrgang 9 eingeführt" ist genau der Fall, für den es
    diese Zeile gibt. Ist alles leer, verschwindet die Zeile wieder - außer
    sie ist die eingeführte Zeile des Paars: die trägt ``leihbar``.

    Welche Zeile des Paars gemeint ist, sagt ``bisher_ab`` (ihre Einführung
    vor dieser Eintragung); fehlt es, die mit derselben Einführung, sonst die
    einzige Zeile des Paars (:func:`_finde_bisher`). ``leihbar`` ``None``
    lässt den Wert der Zeile stehen.

    Einführung und Ausmusterung gelten für **jedes** Buch, auch für ein
    Kaufbuch: ausgemustert wird eine **Bücherliste**, nicht ein Bestand. Auch ein Buch,
    das die Familien selbst kaufen, steht bis zu einem Schuljahr auf der Liste
    und danach nicht mehr - und genau das hält diese Spalte fest. Was sich
    wirklich auf den Bestand der Schule bezieht, ist die Rücklage
    (:func:`setze_ruecklage`); dort gilt die Einschränkung weiter.
    """
    buch = _geprueftes_buch(stand, isbn)
    _geprueftes_fach(stand, buch, fach)
    return _setze_zeile(stand, isbn=isbn, fach=fach, jahrgang=jahrgang,
                        eingefuehrt_ab=eingefuehrt_ab, ausgemustert_nach=ausgemustert_nach,
                        kuerzel=kuerzel, datum=datum,
                        bemerkung_einfuehrung=bemerkung_einfuehrung,
                        bemerkung_ausmusterung=bemerkung_ausmusterung,
                        antrag_einfuehrung=antrag_einfuehrung,
                        antrag_ausmusterung=antrag_ausmusterung,
                        leihbar=leihbar, bisher_ab=bisher_ab)


def _gleiches_schuljahr(eins: str, anderes: str) -> bool:
    """"2027/2028" und "2027/28" sind dasselbe Schuljahr; sonst zählt der Text."""
    try:
        return schuljahr_zahl(eins) == schuljahr_zahl(anderes)
    except UngueltigesSchuljahr:
        return eins.strip() == anderes.strip()


def _finde_bisher(
    stand: Buchplanung, isbn: str, fach: str, jahrgang: int, eingefuehrt_ab: str,
    bisher_ab: str | None, vergeben: set[tuple[str, str, int, object]] | None = None,
) -> Planungszeile | None:
    """Die Zeile, die eine Eintragung ändert - oder ``None`` für eine neue.

    ``bisher_ab`` ist die Einführung, mit der die Zeile im Menü stand; mit ihm
    ist die Zeile eindeutig. Ohne gilt die Zeile mit derselben Einführung und,
    gibt es keine, die einzige noch nicht ``vergeben``e Zeile des Paars - so
    ändert eine Eintragung ohne ``bisher_ab`` die Einführung einer Zeile, wie
    vor 2026-10-10, als ein Paar nur eine Zeile hatte.
    """
    if bisher_ab is not None:
        return stand.planungszeile(isbn, fach, jahrgang, bisher_ab)
    gleich = stand.planungszeile(isbn, fach, jahrgang, eingefuehrt_ab)
    if gleich is not None:
        return gleich
    frei = [z for z in stand.zeilen_des_paars(isbn, fach, jahrgang)
            if z.schluessel not in (vergeben or set())]
    return frei[0] if len(frei) == 1 else None


def _neue_zeile(
    bisher: Planungszeile | None, *, schuljahr: str, isbn: str, fach: str, jahrgang: int,
    eingefuehrt_ab: str = "", ausgemustert_nach: str = "", kuerzel: str = "",
    datum: date | None = None, bemerkung_einfuehrung: str = "",
    bemerkung_ausmusterung: str = "",
    antrag_einfuehrung: Antragsentscheidung | None = None,
    antrag_ausmusterung: Antragsentscheidung | None = None,
    leihbar: bool | None = None,
) -> Planungszeile:
    """Die Zeile nach einer Eintragung - geprüft, mit dem, was von ``bisher`` bleibt.

    Die Entscheidungen über die Anträge und ``leihbar`` kommen,
    wenn sie nicht mitgegeben werden (``None``), aus der bisherigen Zeile - so
    behält jede Eintragung sie, ohne sie zu kennen: das Planungsmenü, „Liste
    bestätigen“, der Abgleich. Eine Entscheidung gilt aber nur dem, worüber
    entschieden wurde: ändert sich ihr Schuljahr oder „leihbar“, fällt sie weg
    (Entscheidung 2026-10-30) - über das neue hat niemand entschieden. Ein
    anderer Jahrgang ist ohnehin eine andere Zeile (:func:`_finde_bisher`).
    Eine Bemerkung lässt sie stehen. Die Begründungen der Anträge bleiben
    immer stehen; sie ändert nur :func:`entscheide_antrag`.

    Was ``schuljahr`` (das der Datei) zulässt, prüfen
    :func:`_gepruefte_einfuehrung` und :func:`_gepruefte_ausmusterung`.
    """
    if not _JAHRGANG_VON <= jahrgang <= _JAHRGANG_BIS:
        raise UngueltigeEingabe(
            f"„{jahrgang}“ ist kein Jahrgang. Erwartet wird eine Zahl zwischen "
            f"{_JAHRGANG_VON} und {_JAHRGANG_BIS}."
        )
    ab, bemerkung_einfuehrung = _gepruefte_einfuehrung(
        bisher, eingefuehrt_ab, bemerkung_einfuehrung, schuljahr=schuljahr, jahrgang=jahrgang)
    nach, bemerkung_ausmusterung = _gepruefte_ausmusterung(
        bisher, ausgemustert_nach, bemerkung_ausmusterung, schuljahr=schuljahr,
        jahrgang=jahrgang)
    if ab and nach and schuljahr_zahl(nach) < schuljahr_zahl(ab):
        raise UngueltigeEingabe(
            f"Das Buch kann nicht nach {nach} ausgemustert werden, wenn es erst "
            f"ab {ab} eingeführt wird."
        )

    def behalten(art: str, neues_schuljahr: str) -> Antragsentscheidung:
        if bisher is None or not _gleiches_schuljahr(
                bisher.schuljahr_des_antrags(art), neues_schuljahr):
            return Antragsentscheidung()
        if leihbar is not None and leihbar != bisher.leihbar:
            return Antragsentscheidung()
        return bisher.antrag(art)

    return Planungszeile(
        isbn=isbn, fach=fach, jahrgang=jahrgang, eingefuehrt_ab=ab,
        ausgemustert_nach=nach, kuerzel=kuerzel.strip(), datum=datum,
        bemerkung_einfuehrung=bemerkung_einfuehrung,
        bemerkung_ausmusterung=bemerkung_ausmusterung,
        leihbar=(bisher.leihbar if bisher else False) if leihbar is None else leihbar,
        antrag_einfuehrung=behalten(ART_EINFUEHRUNG, ab)
        if antrag_einfuehrung is None else antrag_einfuehrung,
        antrag_ausmusterung=behalten(ART_AUSMUSTERUNG, nach)
        if antrag_ausmusterung is None else antrag_ausmusterung,
        begruendung_einfuehrung=bisher.begruendung_einfuehrung if bisher else "",
        begruendung_ausmusterung=bisher.begruendung_ausmusterung if bisher else "",
    )


def _gleicher_text(eins: str, anderes: str) -> bool:
    """Gleich bis auf Leerraum: ein Zeilenumbruch kommt aus dem Browser als
    ``\\n`` zurück, auch wenn Excel ``\\r\\n`` gespeichert hat."""
    return eins.split() == anderes.split()


def _schuljahr_aus_feld(feld: str, wert: str) -> str:
    try:
        return schuljahr_aus_eingabe(wert)
    except UngueltigesSchuljahr as exc:
        raise UngueltigeEingabe(f"Feld „{feld}“: {exc}") from exc


def _gepruefte_einfuehrung(
    bisher: Planungszeile | None, eingefuehrt_ab: str, bemerkung: str, *,
    schuljahr: str, jahrgang: int,
) -> tuple[str, str]:
    """Einführung und ihre Bemerkung, wie sie gespeichert werden.

    Eine vergangene Einführung (:func:`ist_eingefuehrt`) ist vollzogen: an ihr
    und ihrer Bemerkung ändert sich nichts mehr, das Menü zeigt beide nur zum
    Lesen. Eine neue oder geplante beginnt frühestens mit dem Schuljahr der
    Datei - eine frühere stünde ohne Antrag als „im Einsatz“ da, an der
    Änderungsliste vorbei. Gespeichert wird sie als „2026/2027“.
    """
    if bisher is not None and ist_eingefuehrt(bisher, schuljahr):
        if not (_gleiches_schuljahr(eingefuehrt_ab, bisher.eingefuehrt_ab)
                and _gleicher_text(bemerkung, bisher.bemerkung_einfuehrung)):
            seit = f"seit {bisher.eingefuehrt_ab}" if bisher.eingefuehrt_ab else "schon"
            raise UngueltigeEingabe(
                f"Jahrgang {jahrgang} ist {seit} eingeführt. Die Einführung und ihre "
                "Bemerkung lassen sich nicht mehr ändern."
            )
        return bisher.eingefuehrt_ab, bisher.bemerkung_einfuehrung
    bemerkung = bemerkung.strip()
    if not eingefuehrt_ab.strip():
        return "", bemerkung
    ab = _schuljahr_aus_feld("Einführung", eingefuehrt_ab)
    jetzt = _jahr_des_schuljahrs(schuljahr)
    if jetzt is not None and schuljahr_zahl(ab) < jetzt:
        raise UngueltigeEingabe(
            f"Jahrgang {jahrgang}: eingeführt werden kann frühestens zum Schuljahr "
            f"{kennung_von(jetzt)}, nicht zu {ab}."
        )
    return ab, bemerkung


def _gepruefte_ausmusterung(
    bisher: Planungszeile | None, ausgemustert_nach: str, bemerkung: str, *,
    schuljahr: str, jahrgang: int,
) -> tuple[str, str]:
    """Ausmusterung und ihre Bemerkung, wie sie gespeichert werden.

    Wie bei der Einführung: eine Ausmusterung vor dem Vorjahr
    (:func:`ausmusterung_vergangen`) bleibt, wie sie ist, samt Bemerkung. Neu
    eingetragen wird frühestens „nach dem Vorjahr“ - das ist die früheste, über
    die die Änderungsliste noch entscheidet, und das, was „Leihbar“
    umschalten einträgt.
    """
    if bisher is not None and ausmusterung_vergangen(bisher, schuljahr):
        if not (_gleiches_schuljahr(ausgemustert_nach, bisher.ausgemustert_nach)
                and _gleicher_text(bemerkung, bisher.bemerkung_ausmusterung)):
            raise UngueltigeEingabe(
                f"Jahrgang {jahrgang} ist nach {bisher.ausgemustert_nach} ausgemustert. Die "
                "Ausmusterung und ihre Bemerkung lassen sich nicht mehr ändern."
            )
        return bisher.ausgemustert_nach, bisher.bemerkung_ausmusterung
    bemerkung = bemerkung.strip()
    if not ausgemustert_nach.strip():
        return "", bemerkung
    nach = _schuljahr_aus_feld("Ausmusterung nach Schuljahr", ausgemustert_nach)
    jetzt = _jahr_des_schuljahrs(schuljahr)
    if jetzt is not None and schuljahr_zahl(nach) < jetzt - 1:
        raise UngueltigeEingabe(
            f"Jahrgang {jahrgang}: ausgemustert werden kann frühestens nach dem Schuljahr "
            f"{kennung_von(jetzt - 1)}, nicht nach {nach}."
        )
    return nach, bemerkung


def _jahr_des_schuljahrs(schuljahr: str) -> int | None:
    try:
        return schuljahr_zahl(schuljahr)
    except UngueltigesSchuljahr:
        return None


def _mit_planung(stand: Buchplanung, isbn: str,
                 planung: Sequence[Planungszeile]) -> Buchplanung:
    """Der Stand mit neuen Planungszeilen - und den eingeführten Paaren des Buchs dazu.

    Eingeführt ist ein Paar, wenn es eine Zeile ohne Einführung hat. Bekommt
    die eingeführte Zeile eine Einführung oder verschwindet sie, ist das Paar
    nicht mehr eingeführt; ohne diesen Abgleich käme sie als leere Zeile zurück
    (``Buchplanung.__post_init__``).
    """
    paare = tuple(sorted({(z.fach, z.jahrgang) for z in planung
                          if z.isbn == isbn and not z.eingefuehrt_ab},
                         key=lambda paar: (paar[0].casefold(), paar[1])))
    return _ersetzt(
        stand, planung=tuple(planung),
        buecher=tuple(replace(b, kombinationen=paare) if b.isbn == isbn else b
                      for b in stand.buecher),
    )


def _pruefe_zeitraeume(zeilen: Sequence[Planungszeile]) -> None:
    """Je Jahrgang höchstens eine Zeile je Einführung, und keine zwei zur selben Zeit.

    So wechselt ``leihbar``: die alte Zeile endet mit dem Vorjahr, die neue
    beginnt mit dem Schuljahr. Eine Zeile ohne Einführung gilt seit jeher,
    eine ohne Ausmusterung für immer.
    """
    je_jahrgang: dict[int, list[Planungszeile]] = {}
    for zeile in zeilen:
        je_jahrgang.setdefault(zeile.jahrgang, []).append(zeile)
    for jahrgang, eigene in je_jahrgang.items():
        schluessel = [z.schluessel for z in eigene]
        if len(set(schluessel)) < len(schluessel):
            raise UngueltigeEingabe(
                f"Jahrgang {jahrgang} steht zweimal in der Liste. Jeder Jahrgang darf "
                "nur einmal vorkommen - außer nacheinander, mit Ausmusterung und Einführung."
            )
        eigene.sort(key=zeitfolge)
        for frueher, spaeter in pairwise(eigene):
            ende, beginn = frueher.ende, spaeter.beginn
            if ende is None or beginn is None or ende >= beginn:
                raise UngueltigeEingabe(
                    f"Die Zeilen von Jahrgang {jahrgang} überschneiden sich "
                    f"({frueher.eingefuehrt_ab or 'eingeführt'} und ab "
                    f"{spaeter.eingefuehrt_ab}). Bitte bei der früheren die Ausmusterung "
                    "vor der Einführung der späteren eintragen."
                )


def _setze_zeile(
    stand: Buchplanung, *, isbn: str, fach: str, jahrgang: int, eingefuehrt_ab: str = "",
    ausgemustert_nach: str = "", kuerzel: str = "", datum: date | None = None,
    bemerkung_einfuehrung: str = "", bemerkung_ausmusterung: str = "",
    antrag_einfuehrung: Antragsentscheidung | None = None,
    antrag_ausmusterung: Antragsentscheidung | None = None,
    leihbar: bool | None = None, bisher_ab: str | None = None,
) -> Buchplanung:
    """:func:`setze_planung` ohne die Frage, ob das Buch zum Fach gehört.

    Die stellt :func:`fuege_buch_hinzu` gerade andersherum: dort kommt das Buch
    mit dieser Zeile überhaupt erst in das Fach.
    """
    bisher = _finde_bisher(stand, isbn, fach, jahrgang, eingefuehrt_ab.strip(), bisher_ab)
    zeile = _neue_zeile(
        bisher, schuljahr=stand.schuljahr, isbn=isbn, fach=fach, jahrgang=jahrgang,
        eingefuehrt_ab=eingefuehrt_ab,
        ausgemustert_nach=ausgemustert_nach, kuerzel=kuerzel, datum=datum,
        bemerkung_einfuehrung=bemerkung_einfuehrung,
        bemerkung_ausmusterung=bemerkung_ausmusterung, antrag_einfuehrung=antrag_einfuehrung,
        antrag_ausmusterung=antrag_ausmusterung, leihbar=leihbar,
    )
    andere = tuple(z for z in stand.planung if z is not bisher)
    if any(z.schluessel == zeile.schluessel for z in andere):
        raise UngueltigeEingabe(
            f"Für Jahrgang {jahrgang} gibt es schon eine Zeile mit dieser Einführung."
        )
    buch = stand.buch(isbn)
    # Die eingeführte Zeile bleibt, auch leer: sie trägt ``leihbar``.
    eingefuehrt = (not zeile.eingefuehrt_ab and buch is not None
                   and (fach, jahrgang) in buch.kombinationen)
    if zeile.leer and not eingefuehrt:
        return _mit_planung(stand, isbn, andere)
    _pruefe_zeitraeume([z for z in andere if (z.isbn, z.fach) == (isbn, fach)] + [zeile])
    return _mit_planung(stand, isbn, andere + (zeile,))


@dataclass(frozen=True)
class Jahrgangseingabe:
    """Eine Zeile des Planungsmenüs: ein Jahrgang mit seinen beiden Schuljahren.

    Ohne ``kuerzel`` und ``datum``: bestätigt wird nicht je Zeile, sondern die
    Liste als Ganzes über :func:`bestaetige_fach` (der Knopf „Liste bestätigen“
    oben auf der Fach-Seite).

    ``bisher_ab`` ist die Einführung, mit der die Zeile im Menü stand, ``neu``
    sagt, dass es sie noch nicht gab: ein Jahrgang kann mehrere Zeilen haben,
    und erst damit ist klar, welche geändert wird. Ohne beides gilt
    :func:`_finde_bisher`. ``leihbar`` ``None`` lässt den Wert der Zeile
    stehen (eine neue ist dann nicht leihbar).
    """

    jahrgang: int
    eingefuehrt_ab: str = ""
    ausgemustert_nach: str = ""
    bemerkung_einfuehrung: str = ""
    bemerkung_ausmusterung: str = ""
    leihbar: bool | None = None
    bisher_ab: str | None = None
    neu: bool = False


@dataclass(frozen=True)
class Ruecklageneingabe:
    """Der Rücklage-Block desselben Menüs: wie viele Exemplare, und wozu.

    Ohne ``status``: die Fachschaft äußert einen Wunsch, sie sagt ihn sich
    nicht selbst zu. Der Stand einer Rücklage (``gewünscht`` → ``zugesagt`` →
    ``zurückgelegt``) gehört dem, der die Bücher tatsächlich zurücklegt, und
    wird in der Datei geführt, nicht im Menü gesetzt. Ein schon eingetragener
    Stand bleibt beim Speichern deshalb stehen.
    """

    anzahl: int | None = None
    bemerkung: str = ""


def setze_buchplanung(
    stand: Buchplanung, *, isbn: str, fach: str,
    zeilen: Sequence[Jahrgangseingabe], ruecklage: Ruecklageneingabe | None = None,
) -> Buchplanung:
    """Alles, was das Planungsmenü eines Buchs in einem Fach einträgt - in einem Zug.

    Das Menü speichert auf einen Knopfdruck: mehrere Jahrgänge und die
    Rücklage. Nacheinander abgeschickte Einzelanfragen würden am
    ``mtime``-Vergleich scheitern (``app/buchplanung.py``), denn schon die
    erste schreibt die Datei neu. Deshalb eine Funktion, die alle Zeilen dieses
    (ISBN, Fach) auf den übergebenen Stand bringt - **auch durch Entfernen**:
    was nicht mitgeschickt wird, hat der Benutzer im Menü gelöscht. Eine
    eingeführte Zeile lässt sich nicht löschen; fehlt sie, steht sie danach
    leer da (``leihbar`` bleibt).

    Ein Jahrgang kann mehrere Zeilen haben - so wechselt ``leihbar`` (das Menü
    teilt die Zeile beim Umschalten, ``static/buchplanung.js``). Ihre
    Zeiträume dürfen sich nicht überschneiden (:func:`_pruefe_zeitraeume`).

    ``kuerzel`` und ``datum`` der Fachkonferenzleitung kommen nicht aus dem
    Menü; eine Zeile behält ihre. Ob die Bestätigung des Fachs die Änderung
    übersteht, entscheidet danach :func:`halte_bestaetigung` - für das ganze
    Fach, nicht für die einzelne Zeile.
    """
    buch = _geprueftes_buch(stand, isbn)
    _geprueftes_fach(stand, buch, fach)

    vergeben: set[tuple[str, str, int, object]] = set()
    neue: list[Planungszeile] = []
    for eingabe in zeilen:
        ab = eingabe.eingefuehrt_ab.strip()
        bisher = None if eingabe.neu else _finde_bisher(
            stand, isbn, fach, eingabe.jahrgang, ab, eingabe.bisher_ab, vergeben)
        if bisher is not None:
            if bisher.schluessel in vergeben:
                raise UngueltigeEingabe(
                    f"Jahrgang {eingabe.jahrgang} steht zweimal in der Liste. Jeder "
                    "Jahrgang darf nur einmal vorkommen."
                )
            vergeben.add(bisher.schluessel)
        # Ein Jahrgang ohne Einführung gilt als schon eingeführt. Ein geplanter
        # würde durch ein geleertes Feld also still zu einem eingeführten.
        if not ab and (fach, eingabe.jahrgang) not in buch.kombinationen:
            raise UngueltigeEingabe(
                f"Bitte für Jahrgang {eingabe.jahrgang} das Schuljahr der Einführung "
                "eintragen."
            )
        zeile = _neue_zeile(
            bisher, schuljahr=stand.schuljahr, isbn=isbn, fach=fach,
            jahrgang=eingabe.jahrgang, eingefuehrt_ab=ab,
            ausgemustert_nach=eingabe.ausgemustert_nach,
            kuerzel=bisher.kuerzel if bisher else "", datum=bisher.datum if bisher else None,
            bemerkung_einfuehrung=eingabe.bemerkung_einfuehrung,
            bemerkung_ausmusterung=eingabe.bemerkung_ausmusterung, leihbar=eingabe.leihbar,
        )
        neue.append(zeile)

    for alte in stand.planung:
        if (alte.isbn, alte.fach) != (isbn, fach) or alte.schluessel in vergeben:
            continue
        if not alte.eingefuehrt_ab and (fach, alte.jahrgang) in buch.kombinationen:
            # Eingeführt und nicht mitgeschickt: leer, aber mit ``leihbar``.
            neue.append(Planungszeile(isbn=isbn, fach=fach, jahrgang=alte.jahrgang,
                                      leihbar=alte.leihbar))
        elif alte.eingefuehrt_ab and ist_eingefuehrt(alte, stand.schuljahr):
            # Eingeführt ins Vorjahr oder früher (Vorgabe vom 2026-12-04): das
            # Menü lässt sie nicht entfernen; fehlt sie, bleibt sie, wie sie war.
            neue.append(alte)
    _pruefe_zeitraeume(neue)

    neu = _mit_planung(stand, isbn, tuple(
        z for z in stand.planung if (z.isbn, z.fach) != (isbn, fach)) + tuple(neue))

    if ruecklage is not None:
        vorher_r = stand.ruecklage(isbn, fach)
        neu = setze_ruecklage(
            neu, isbn=isbn, fach=fach, anzahl=ruecklage.anzahl,
            status=vorher_r.status if vorher_r else "",
            kuerzel=vorher_r.kuerzel if vorher_r else "",
            datum=vorher_r.datum if vorher_r else None,
            bemerkung=ruecklage.bemerkung,
        )
    return _ohne_verwaiste(neu, isbn)


def verbinde_fortlaufende(stand: Buchplanung) -> Buchplanung:
    """Zwei Zeilen eines Jahrgangs, die lückenlos aneinander anschließen und
    gleich leihbar sind, werden eine - vor jedem Speichern.

    „Ausgemustert nach 2025/2026“ und „eingeführt ab 2026/2027“ mit demselben
    Häkchen sind kein Wechsel, sondern ein Buch, das durchgehend im Regal
    steht. Das entsteht etwa, wenn „leihbar“ erst umgeschaltet und dann an der
    neuen Zeile von Hand zurückgestellt wird, oder durch Eintragungen in
    Excel. Gespeichert wird es als **eine** fortlaufende Zeile: Einführung der
    früheren, Ausmusterung der späteren. Ketten aus mehr als zwei Zeilen
    werden ganz verbunden.

    Von den Anträgen bleibt der Einführungsantrag der früheren und der
    Ausmusterungsantrag der späteren Zeile, jeder mit seiner Begründung - die
    beiden dazwischen betrafen den Wechsel, den es nun nicht mehr gibt. Von
    den Bemerkungen geht keine verloren: die zur Einführung bleibt die der
    früheren Zeile, die beiden zum Wechsel stehen vor der zur Ausmusterung der
    späteren. Kürzel und Datum der Bestätigung kommen von der
    späteren Zeile, wenn sie eins trägt.
    """
    je_paar: dict[tuple[str, str, int], list[Planungszeile]] = {}
    for zeile in stand.planung:
        je_paar.setdefault((zeile.isbn, zeile.fach, zeile.jahrgang), []).append(zeile)
    planung: list[Planungszeile] = []
    verbunden_irgendwo = False
    for zeilen in je_paar.values():
        zeilen.sort(key=zeitfolge)
        verbunden = [zeilen[0]]
        for spaeter in zeilen[1:]:
            frueher = verbunden[-1]
            if (frueher.leihbar == spaeter.leihbar and frueher.ende is not None
                    and spaeter.beginn is not None and frueher.ende + 1 == spaeter.beginn):
                verbunden[-1] = _verbinde(frueher, spaeter)
                verbunden_irgendwo = True
            else:
                verbunden.append(spaeter)
        planung.extend(verbunden)
    return _ersetzt(stand, planung=tuple(planung)) if verbunden_irgendwo else stand


def _verbinde(frueher: Planungszeile, spaeter: Planungszeile) -> Planungszeile:
    def beide(*texte: str) -> str:
        return " / ".join(dict.fromkeys(text for text in texte if text))

    bestaetigung = spaeter if spaeter.bestaetigt else frueher
    return replace(
        frueher,
        ausgemustert_nach=spaeter.ausgemustert_nach,
        antrag_ausmusterung=spaeter.antrag_ausmusterung,
        begruendung_ausmusterung=spaeter.begruendung_ausmusterung,
        kuerzel=bestaetigung.kuerzel, datum=bestaetigung.datum,
        # Die Bemerkungen zum Wechsel (Ausmusterung der früheren, Einführung
        # der späteren Zeile) gehen nicht verloren: sie stehen in zeitlicher
        # Folge vor der Bemerkung zur Ausmusterung der späteren.
        bemerkung_ausmusterung=beide(frueher.bemerkung_ausmusterung,
                                     spaeter.bemerkung_einfuehrung,
                                     spaeter.bemerkung_ausmusterung),
    )


def _ohne_verwaiste(stand: Buchplanung, isbn: str) -> Buchplanung:
    """Ein Buch ohne jeden Jahrgang fällt aus der Datei.

    Es gehört zu keinem Fach mehr und wäre nur noch eine Zeile, die niemand
    mehr öffnen kann. Das trifft praktisch nur ein von Hand angelegtes Buch:
    die eingeführten Jahrgänge eines Buchs aus IServ lassen sich im Menü nicht
    entfernen. Der Abgleich verwirft ein solches Buch aus demselben Grund
    (:func:`zusammenfuehren`).
    """
    buch = stand.buch(isbn)
    if buch is None or stand.zeilen_des_buchs(buch):
        return stand
    return _ersetzt(
        stand,
        buecher=tuple(b for b in stand.buecher if b.isbn != isbn),
        bemerkungen=tuple(b for b in stand.bemerkungen if b.isbn != isbn),
        ruecklagen=tuple(r for r in stand.ruecklagen if r.isbn != isbn),
        verfuegbarkeiten=tuple(v for v in stand.verfuegbarkeiten if v.isbn != isbn),
    )


@dataclass(frozen=True)
class Buchreiheneingabe:
    """Der Block „Buchreihe“ des Planungsmenüs - die änderbaren Felder.

    Die ISBN ist der Schlüssel des Buchs; geändert wird sie getrennt und
    zuletzt (:func:`ersetze_isbn`). Ein leerer Preis ist leer. „Leihbar“ steht nicht hier, sondern je
    Jahrgang (:class:`Jahrgangseingabe`).
    """

    titel: str
    verlag: str
    neupreis: float | None = None
    leihgebuehr: float | None = None
    # Die Spalte ``Bemerkung`` auf ``Buchreihen`` - eine je Buch, für alle
    # Fächer. ``None`` heißt: bleibt, wie es dasteht.
    bemerkung: str | None = None
    # Die ISBN, wie sie im Menü steht - nachgetragen bei einem Platzhalter,
    # sonst vielleicht korrigiert (:func:`ersetze_isbn`). Leer oder ``None``: bleibt.
    isbn: str | None = None


# Ein Preis, den es für ein Schulbuch geben kann. Geprüft wird wie beim
# Jahrgang nur gegen Tippfehler.
_PREIS_BIS = 10_000.0


def _gepruefte_buchreihe(eingabe: Buchreiheneingabe) -> tuple[str, str]:
    """Titel und Verlag, beschnitten - nach den Pflichtfeldern des IServ-Dialogs."""
    titel, verlag = eingabe.titel.strip(), eingabe.verlag.strip()
    if not titel:
        raise UngueltigeEingabe("Bitte einen Titel eintragen.")
    if not verlag:
        raise UngueltigeEingabe("Bitte einen Verlag eintragen.")
    for name, betrag in (("Neupreis", eingabe.neupreis), ("Leihgebühr", eingabe.leihgebuehr)):
        if betrag is not None and not (isfinite(betrag) and 0 <= betrag <= _PREIS_BIS):
            raise UngueltigeEingabe(
                f"„{betrag}“ ist kein gültiger {name}. Erwartet wird ein Betrag "
                f"zwischen 0 und {_PREIS_BIS:.0f} €."
            )
    return titel, verlag


def _cent(betrag: float | None) -> float | None:
    return None if betrag is None else round(betrag, 2)


def _mit_bemerkung(stand: Buchplanung, isbn: str, bemerkung: str | None) -> Buchplanung:
    """Setzt die Bemerkung eines Buchs; eine leere fällt aus der Liste."""
    if bemerkung is None:
        return stand
    andere = tuple(b for b in stand.bemerkungen if b.isbn != isbn)
    text = bemerkung.strip()
    return _ersetzt(
        stand, bemerkungen=andere + ((Buchbemerkung(isbn=isbn, bemerkung=text),) if text else ()),
    )


def setze_buchreihe(stand: Buchplanung, *, isbn: str, eingabe: Buchreiheneingabe) -> Buchplanung:
    """Ändert Titel, Verlag, Preise und Bemerkung eines Buchs - in der Datei, nicht in IServ.

    Die Datei ist das Soll: die Eingabe gilt, wie sie ist, und ein leerer Preis
    ist leer. Was IServ davon abweichend nennt, zeigt der Vergleich auf den
    Seiten.
    """
    buch = _geprueftes_buch(stand, isbn)
    titel, verlag = _gepruefte_buchreihe(eingabe)
    neues_buch = replace(
        buch, titel=titel, verlag=verlag,
        neupreis=_cent(eingabe.neupreis), leihgebuehr=_cent(eingabe.leihgebuehr),
    )
    neu = _ersetzt(
        stand, buecher=tuple(neues_buch if b.isbn == isbn else b for b in stand.buecher),
    )
    return _mit_bemerkung(neu, isbn, eingabe.bemerkung)


def _gepruefte_isbn(stand: Buchplanung, eingabe: str) -> str:
    """Die ISBN, so wie die Datei sie führt - oder als ISBN-13, wenn sie neu ist.

    Verglichen wird ohne Bindestriche und Leerzeichen: „978-3-06-000000-5“ ist
    dasselbe Buch wie „9783060000005“. Eine neue ISBN muss eine gültige sein -
    ein Zahlendreher ergäbe sonst ein zweites Buch neben dem richtigen.
    """
    if not (eingabe or "").strip():
        raise UngueltigeEingabe("Bitte die ISBN eintragen.")
    # Nicht isbnlib.canonical: das gibt bei einer zu kurzen Eingabe "" zurück,
    # und der Satz hieße dann „bitte eintragen“ statt „ungültig“.
    roh = re.sub(r"[^0-9X]", "", eingabe.upper())
    for buch in stand.buecher:
        if re.sub(r"[^0-9X]", "", buch.isbn.upper()) in (roh, isbnlib.to_isbn13(roh) or roh):
            return buch.isbn
    if isbnlib.is_isbn10(roh):
        return isbnlib.to_isbn13(roh)
    if isbnlib.is_isbn13(roh):
        return roh
    raise UngueltigeEingabe(
        f"„{eingabe.strip()}“ ist keine gültige ISBN. Bitte die 13 (oder 10) Ziffern "
        "vom Buchrücken prüfen."
    )


def _naechster_platzhalter(stand: Buchplanung) -> str:
    """``OHNE-ISBN-1``, ``-2``, … - der erste, den die Datei noch nicht vergeben hat."""
    vergeben = {
        int(nummer) for buch in stand.buecher if ist_platzhalter_isbn(buch.isbn)
        for nummer in (buch.isbn[len(PLATZHALTER_ISBN):],) if nummer.isdigit()
    }
    return f"{PLATZHALTER_ISBN}{max(vergeben, default=0) + 1}"


def ersetze_isbn(stand: Buchplanung, *, alt: str, neu: str) -> Buchplanung:
    """Trägt die ISBN eines Buchs nach oder korrigiert sie.

    Nachgetragen wird bei einem Buch unter einem Platzhalter („ISBN folgt“),
    korrigiert bei einem Tippfehler - wie IServ die ISBN einer Buchreihe auch
    ändern lässt (Entscheidung 2026-11-12, vorher war sie gesperrt). Dieselbe
    ISBN, nur anders geschrieben, ändert nichts. Die neue muss gültig sein und
    darf noch zu keinem anderen Buch der Datei gehören - zwei Einträge für ein
    Buch würden sonst still zusammenlaufen. Mit dem Buch ziehen seine
    Jahrgänge, Rücklagen und die Bemerkung um; Anträge und Bestätigungen
    hängen an den Jahrgängen.

    In IServ ändert sich nichts. Steht das Buch dort noch unter der alten
    ISBN, zeigt der Vergleich auf den Seiten es als „nur in IServ“, bis es
    auch dort korrigiert ist.
    """
    buch = _geprueftes_buch(stand, alt)
    isbn = _gepruefte_isbn(stand, neu)
    if isbn == alt:
        return stand
    vorhanden = stand.buch(isbn)
    if vorhanden is not None:
        raise UngueltigeEingabe(
            f"Die ISBN {format_isbn(isbn)} gehört schon zu „{vorhanden.titel}“. Bitte "
            "die ISBN prüfen - oder dort weiterplanen und diesen Eintrag entfernen."
        )
    return _ersetzt(
        stand,
        buecher=tuple(replace(b, isbn=isbn) if b is buch else b for b in stand.buecher),
        planung=tuple(replace(z, isbn=isbn) if z.isbn == alt else z for z in stand.planung),
        ruecklagen=tuple(replace(r, isbn=isbn) if r.isbn == alt else r for r in stand.ruecklagen),
        bemerkungen=tuple(replace(b, isbn=isbn) if b.isbn == alt else b
                          for b in stand.bemerkungen),
        verfuegbarkeiten=tuple(replace(v, isbn=isbn) if v.isbn == alt else v
                               for v in stand.verfuegbarkeiten),
        # Eine Wahlregel, die das Buch nennt, nennt es danach unter der neuen.
        wahlregeln=tuple(replace(r, optionen=benenne_isbn_um(r.optionen, alt, isbn))
                         for r in stand.wahlregeln),
    )


def fuege_buch_hinzu(
    stand: Buchplanung, *, isbn: str, fach: str, buchreihe: Buchreiheneingabe,
    zeilen: Sequence[Jahrgangseingabe],
) -> Buchplanung:
    """Nimmt ein Buch in die Bücherliste eines Fachs auf, in dem es noch nicht steht.

    Zwei Fälle, ein Menü:

    * Die ISBN steht schon in der Datei - das Buch gehört zu einem anderen Fach
      oder stand im Vorjahr auf einer Liste. Titel, Verlag und Preise sind dann
      die bekannten; was davon abweicht, gilt wie im Bearbeiten-Menü
      (:func:`setze_buchreihe`).
    * Die ISBN ist neu. Das Buch steht dann nur in der Datei und bleibt beim
      Abgleich, solange es einen Jahrgang hat.
    * Die ISBN ist leer: das Buch kommt erst kurz vor den Ferien, und noch
      kennt sie niemand. Es bekommt einen Platzhalter (``OHNE-ISBN-1``, …),
      angezeigt als „ISBN folgt“; nachgetragen wird sie im Buchmenü
      (:func:`ersetze_isbn`).

    In das Fach kommt es über seine Jahrgänge. Jeder braucht deshalb ein
    Schuljahr der Einführung: eine Zeile, auf der nichts eingetragen ist,
    verschwindet in :func:`setze_planung` - und mit ihr das Buch aus dem Fach.
    """
    isbn = (isbn or "").strip()
    if not isbn:
        isbn = _naechster_platzhalter(stand)
    elif not (ist_platzhalter_isbn(isbn) and stand.buch(isbn) is not None):
        isbn = _gepruefte_isbn(stand, isbn)
    titel, verlag = _gepruefte_buchreihe(buchreihe)
    if not zeilen:
        raise UngueltigeEingabe(
            "Bitte mindestens einen Jahrgang eintragen, in dem das Buch eingeführt wird."
        )
    neue: list[Planungszeile] = []
    for eingabe in zeilen:
        if not eingabe.eingefuehrt_ab.strip():
            raise UngueltigeEingabe(
                f"Bitte für Jahrgang {eingabe.jahrgang} das Schuljahr der Einführung "
                "eintragen."
            )
        neue.append(_neue_zeile(
            None, schuljahr=stand.schuljahr, isbn=isbn, fach=fach, jahrgang=eingabe.jahrgang,
            eingefuehrt_ab=eingabe.eingefuehrt_ab, ausgemustert_nach=eingabe.ausgemustert_nach,
            bemerkung_einfuehrung=eingabe.bemerkung_einfuehrung,
            bemerkung_ausmusterung=eingabe.bemerkung_ausmusterung, leihbar=bool(eingabe.leihbar),
        ))
    _pruefe_zeitraeume(neue)

    buch = stand.buch(isbn)
    if buch is None:
        neu = _ersetzt(stand, buecher=stand.buecher + (Buch(
            isbn=isbn, titel=titel, verlag=verlag,
            neupreis=_cent(buchreihe.neupreis), leihgebuehr=_cent(buchreihe.leihgebuehr),
        ),))
        neu = _mit_bemerkung(neu, isbn, buchreihe.bemerkung)
    else:
        if fach in buch.faecher or any(
                z.isbn == isbn and z.fach == fach for z in stand.planung):
            raise UngueltigeEingabe(
                f"„{buch.titel}“ gehört schon zum Fach {fach} - in der Bücherliste oder "
                "unter den Ausmusterungen. Bitte dort in seiner Zeile bearbeiten."
            )
        neu = setze_buchreihe(stand, isbn=isbn, eingabe=buchreihe)

    return _mit_planung(neu, isbn, neu.planung + tuple(neue))


def fuege_fach_hinzu(
    stand: Buchplanung, *, fach: str, vorhandene: Iterable[str] = (),
) -> Buchplanung:
    """Legt ein Fach ohne Buchreihe an - „Fach hinzufügen“ (Vorgabe vom 2026-12-05).

    Es steht danach auf ``Fächer``
    (:class:`~buecherlisten.planung.modelle.Fachzeile`) und bekommt seine
    Buchreihen wie jedes andere Fach über „Buchreihe hinzufügen“.

    Abgelehnt wird ein leerer Name, „(ohne Fach)“ und ein Fach, das es schon
    gibt - in der Datei oder unter ``vorhandene`` (die Fächer aus IServ).
    Groß- und Kleinschreibung zählt dabei nicht: „deutsch“ neben „Deutsch“
    wären zwei Listen für dieselbe Fachschaft.
    """
    name = " ".join((fach or "").split())
    if not name:
        raise UngueltigeEingabe("Bitte den Namen des Fachs eintragen.")
    if name.casefold() == OHNE_FACH.casefold():
        raise UngueltigeEingabe(f"„{OHNE_FACH}“ ist kein Name für ein Fach.")
    gleich = next((f for f in (*stand.faecher, *vorhandene) if f.casefold() == name.casefold()),
                  None)
    if gleich is not None:
        raise UngueltigeEingabe(f"Das Fach {gleich} gibt es schon.")
    return _ersetzt(stand, leere_faecher=stand.leere_faecher + (Fachzeile(fach=name),))


def _saubere_angabe(angabe: Fachangabe, fach: str | None = None) -> Fachangabe:
    """Ohne Leerzeichen am Rand; der Name mit einfachen Abständen."""
    return Fachangabe(
        fach=" ".join((fach if fach is not None else angabe.fach).split()),
        kuerzel=angabe.kuerzel.strip(), aufgabenfeld=angabe.aufgabenfeld.strip(),
        fkl_kuerzel=angabe.fkl_kuerzel.strip(),
        status=angabe.status, bemerkung=angabe.bemerkung.strip(),
    )


def _saubere_regel(regel: Wahlregel) -> Wahlregel:
    return replace(regel, name=" ".join(regel.name.split()), jahrgaenge=regel.jahrgaenge.strip(),
                   optionen=regel.optionen.strip(), bemerkung=regel.bemerkung.strip())


def _umbenannte_kuerzel(alt: Iterable[Fachangabe], neu: Iterable[Fachangabe]) -> dict[str, str]:
    """Altes Kürzel (klein) → neues, je Fach, dessen Kürzel sich geändert hat.

    Ein altes Kürzel, das ein anderes Fach jetzt trägt, wird nicht umbenannt:
    dann sind zwei Kürzel getauscht, und welche Regel welches meint, wüsste
    niemand.
    """
    vorher = {a.fach.casefold(): a.kuerzel for a in alt if a.kuerzel}
    jetzt = {a.kuerzel.casefold() for a in neu if a.kuerzel}
    return {
        vorher[a.fach.casefold()].casefold(): a.kuerzel
        for a in neu
        if a.kuerzel and a.fach.casefold() in vorher
        and vorher[a.fach.casefold()].casefold() != a.kuerzel.casefold()
        and vorher[a.fach.casefold()].casefold() not in jetzt
    }


def buecher_der_regeln(stand: Buchplanung) -> Buecher:
    """Je Buch (ISBN normiert) die (Fach, Jahrgang)-Paare, in denen es dieses
    Schuljahr steht - so prüft ``faecher.py`` eine Regel über ISBNs."""
    heraus: dict[str, set[tuple[str, int]]] = {}
    for zeile in stand.planung:
        if wirkt_im_schuljahr(zeile, stand.schuljahr):
            heraus.setdefault(isbn_schluessel(zeile.isbn) or zeile.isbn, set()).add(
                (zeile.fach, zeile.jahrgang))
    for buch in stand.buecher:
        heraus.setdefault(isbn_schluessel(buch.isbn) or buch.isbn, set())
    return {isbn: frozenset(paare) for isbn, paare in heraus.items()}


def regeln_des_fachs(stand: Buchplanung, fach: str,
                     regeln: Sequence[Wahlregel] | None = None) -> list[Wahlregel]:
    """Die Regeln, die das Fach nennen: über sein Kürzel oder eines seiner Bücher."""
    angabe = stand.fachangabe(fach)
    kuerzel = angabe.kuerzel if angabe else ""
    isbns = [b.isbn for b in stand.buecher_je_fach(fach)]
    return [r for r in (stand.wahlregeln if regeln is None else regeln)
            if r.nennt(kuerzel) or any(r.nennt_isbn(isbn) for isbn in isbns)]


def _pruefe_faecher(stand: Buchplanung, angaben: Sequence[Fachangabe],
                    regeln: Sequence[Wahlregel], jahrgaenge: Sequence[int],
                    zeigt: Callable[[tuple[str, str]], bool] = lambda _: True) -> None:
    """Wirft :class:`UngueltigeEingabe` mit allen Fehlern an dem, was ``zeigt``."""
    texte = list(dict.fromkeys(
        text for bezug, text in fehler(angaben, regeln, buecher_der_regeln(stand), jahrgaenge)
        if zeigt(bezug)))
    if texte:
        raise UngueltigeEingabe(" ".join(texte))


def _umbenennungen(stand: Buchplanung, umbenannt: Iterable[tuple[str, str]],
                   vorhandene: Iterable[str]) -> dict[str, str]:
    """Alter Name (wie in der Datei) → neuer, je umbenanntes Fach.

    Umbenennen lässt sich nur ein Fach ohne Bücher: keine Zeile auf ``Fächer &
    Jahrgang``, keine Rücklage (also ein :class:`Fachzeile`-Fach) und kein
    Fach aus IServ (``vorhandene``). Der neue Name darf kein anderes Fach der
    Datei sein. Ein leerer neuer Name bleibt :func:`fehler` überlassen
    („Ein Fach hat keinen Namen“).
    """
    iserv = {f.casefold() for f in vorhandene}
    heraus: dict[str, str] = {}
    for alt, neu in umbenannt:
        alt, neu = " ".join(alt.split()), " ".join(neu.split())
        if not neu or alt == neu:
            continue
        name = next((f for f in stand.faecher if f.casefold() == alt.casefold()), None)
        if name is None:
            raise UngueltigeEingabe(f"„{alt}“ kommt in dieser Datei als Fach nicht vor.")
        if stand.leeres_fach(name) is None or name.casefold() in iserv:
            raise UngueltigeEingabe(
                f"Das Fach {name} hat Bücher in der Planungsdatei oder in IServ und lässt "
                "sich nicht umbenennen.")
        heraus[name] = neu
    weg = {alt.casefold() for alt in heraus}
    uebrige = {f.casefold(): f for f in stand.faecher if f.casefold() not in weg}
    for neu in heraus.values():
        if neu.casefold() in uebrige:
            raise UngueltigeEingabe(f"Das Fach {uebrige[neu.casefold()]} gibt es schon.")
    return heraus


def _pruefe_geloeschte(leere: Iterable[Fachzeile], bleiben: set[str],
                       vorhandene: Iterable[str]) -> None:
    """Ein Fach aus IServ lässt sich nicht löschen, auch wenn die Datei keine Bücher führt."""
    iserv = {f.casefold() for f in vorhandene}
    for zeile in leere:
        if zeile.fach.casefold() in iserv and zeile.fach.casefold() not in bleiben:
            raise UngueltigeEingabe(
                f"Das Fach {zeile.fach} hat Bücher in IServ und lässt sich nicht löschen.")


def setze_faecher(
    stand: Buchplanung, *, angaben: Sequence[Fachangabe], regeln: Sequence[Wahlregel],
    vorhandene: Iterable[str] = (), jahrgaenge: Sequence[int] | None = None,
    umbenannt: Iterable[tuple[str, str]] = (), pflicht: Iterable[str] = (),
) -> Buchplanung:
    """„Fächer bearbeiten“: die Blätter ``Fächer`` und ``Wahlregeln`` als Ganzes.

    ``pflicht`` sind Fächer, die danach Kürzel und Kürzel der
    Fachkonferenzleitung haben müssen - vor dem Drucken die, die gedruckt
    werden. Sonst darf beides fehlen, bis etwas mit dem Fach geschieht.

    Ein Fach mit Buchreihe bleibt ein Fach, auch wenn seine Zeile fehlt oder
    leer ist; dann steht es nur nicht auf ``Fächer``. Ein Fach ohne Buchreihe
    gibt es nur über seine Zeile: fehlt sie, ist es weg, samt der Bestätigung
    seiner leeren Liste. Ein neues Fach wird abgelehnt, wenn es ein anderes
    nur anders geschrieben ist - in der Datei oder unter ``vorhandene`` (die
    Fächer aus IServ). Ändert sich ein Kürzel, ändert es sich in den Regeln mit.

    Gesperrt ist ein Fach mit Büchern - mit einer Zeile auf ``Fächer &
    Jahrgang`` oder einer Rücklage, egal ob abgelehnt oder nicht - und jedes
    aus ``vorhandene``: es lässt sich weder umbenennen noch löschen.
    ``umbenannt`` sind (alter Name, neuer Name) aus dem Menü
    (:func:`_umbenennungen`); die Bestätigung der leeren Liste zieht mit um.

    ``jahrgaenge`` sind die Spalten des Blatts, wie das Menü sie zeigt
    (``None``: unverändert). Der Status eines Jahrgangs, den es nicht mehr
    gibt, fällt weg.
    """
    vorhandene = tuple(vorhandene)
    spalten = tuple(stand.jahrgangsspalten if jahrgaenge is None else jahrgaenge)
    angaben = [_saubere_angabe(a).nur_in(spalten) for a in angaben]
    fehlt = fehlende_pflichtangaben(angaben, pflicht)
    if fehlt:
        raise UngueltigeEingabe(" ".join(fehlt))
    namen = _umbenennungen(stand, umbenannt, vorhandene)
    weg = {alt.casefold() for alt in namen}
    bekannt = {f.casefold(): f for f in (*stand.faecher, *vorhandene) if f.casefold() not in weg}
    for angabe in angaben:
        gleich = bekannt.get(angabe.fach.casefold())
        if gleich is not None and gleich != angabe.fach:
            raise UngueltigeEingabe(f"Das Fach {gleich} gibt es schon - bitte so schreiben.")
        if angabe.fach.casefold() == OHNE_FACH.casefold():
            raise UngueltigeEingabe(f"„{OHNE_FACH}“ ist kein Name für ein Fach.")
    # Die Kürzel vergleicht es Fach für Fach - ein umbenanntes unter seinem neuen Namen.
    vorher = [replace(a, fach=namen.get(a.fach, a.fach)) for a in stand.fachangaben]
    kuerzel = _umbenannte_kuerzel(vorher, angaben)
    regeln = [replace(r, optionen=benenne_kuerzel_um(r.optionen, kuerzel))
              for r in map(_saubere_regel, regeln)]
    _pruefe_faecher(stand, angaben, regeln, spalten)
    mit_buch = {f.casefold() for f in stand.faecher} - {
        z.fach.casefold() for z in stand.leere_faecher}
    bleiben = {a.fach.casefold() for a in angaben}
    leere = tuple(replace(z, fach=namen.get(z.fach, z.fach)) for z in stand.leere_faecher)
    _pruefe_geloeschte(leere, bleiben, vorhandene)
    iserv = {f.casefold() for f in vorhandene}
    return _ersetzt(
        stand,
        # Eine leere Zeile eines Fachs mit Buchreihe (hier oder in IServ) sagt nichts.
        fachangaben=tuple(a for a in angaben if not (
            a.leer and (a.fach.casefold() in mit_buch or a.fach.casefold() in iserv))),
        wahlregeln=tuple(regeln),
        leere_faecher=tuple(z for z in leere if z.fach.casefold() in bleiben),
        jahrgangsspalten=tuple(sorted(spalten)),
    )


def setze_fachangabe(
    stand: Buchplanung, *, fach: str, angabe: Fachangabe, regeln: Sequence[Wahlregel],
    vorhandene: Iterable[str] = (),
) -> Buchplanung:
    """„Fach bearbeiten“: die Zeile eines Fachs und die Regeln, die es nennen.

    ``regeln`` treten an die Stelle der Regeln, die das bisherige Kürzel des
    Fachs nennen; die übrigen bleiben. Geprüft wird nur, was das Menü zeigt:
    ein Fehler an einer anderen Regel hält dieses Fach nicht auf.

    Das Fach steht in der Datei oder unter ``vorhandene`` (den Fächern aus
    IServ): ein Fach, das IServ erst nach dem Anlegen bekommen hat, kommt so
    auf ``Fächer``. Kürzel und Kürzel der Fachkonferenzleitung sind Pflicht -
    ohne sie geschieht mit dem Fach nichts (``ohne_pflichtangaben``).
    """
    bekannt = {f.casefold() for f in (*stand.faecher, *vorhandene)}
    if fach.casefold() not in bekannt:
        raise UngueltigeEingabe(f"„{fach}“ kommt in dieser Datei als Fach nicht vor.")
    fehlt = fehlende_pflichtangaben([replace(angabe, fach=fach)])
    if fehlt:
        raise UngueltigeEingabe(" ".join(fehlt))
    alt = stand.fachangabe(fach)
    neu = _saubere_angabe(angabe, fach=fach).nur_in(stand.jahrgangsspalten)
    umbenannt = _umbenannte_kuerzel(stand.fachangaben, [neu])
    betroffen = regeln_des_fachs(stand, fach)
    eigene = [replace(r, optionen=benenne_kuerzel_um(r.optionen, umbenannt))
              for r in map(_saubere_regel, regeln)]
    stelle = stand.wahlregeln.index(betroffen[0]) if betroffen else len(stand.wahlregeln)
    uebrige = [r for r in stand.wahlregeln if r not in betroffen]
    stelle -= sum(1 for r in stand.wahlregeln[:stelle] if r in betroffen)
    alle_regeln = uebrige[:stelle] + eigene + uebrige[stelle:]
    angaben = [neu if a.fach.casefold() == fach.casefold() else a for a in stand.fachangaben]
    if alt is None:
        angaben.append(neu)
    namen = {r.name.casefold() for r in eigene}
    _pruefe_faecher(stand, angaben, alle_regeln, stand.jahrgangsspalten, lambda bezug: (
        bezug[1].casefold() == fach.casefold() if bezug[0] == "fach"
        else bezug[1].casefold() in namen))
    leer_mit_buch = neu.leer and stand.leeres_fach(fach) is None
    return _ersetzt(
        stand,
        fachangaben=tuple(a for a in angaben if not (leer_mit_buch and a is neu)),
        wahlregeln=tuple(alle_regeln),
    )


def bestaetige_fach(
    stand: Buchplanung, *, fach: str, kuerzel: str, datum: date | None,
) -> tuple[Buchplanung, int]:
    """Setzt Kürzel und Datum in **alle** Zeilen eines Fachs.

    Die Fachkonferenzleitung gibt ihre Liste als Ganzes frei; gespeichert wird
    die Freigabe je Zeile. Ein leeres Kürzel nimmt die Bestätigung des ganzen
    Fachs zurück. Wer bestätigt, braucht ein Datum (Entscheidung 2026-10-10)
    und eine Liste ohne offenen Antrag, der sie in diesem Schuljahr ändert
    (:func:`~buecherlisten.planung.modelle.blockierende_antraege`).
    """
    if fach not in stand.faecher:
        raise UngueltigeEingabe(f"„{fach}“ kommt in dieser Datei als Fach nicht vor.")
    if kuerzel.strip():
        if ist_wartemarke(kuerzel):
            # Sonst gälte die Liste danach als „Warten auf Rücklauf“ statt als bestätigt.
            raise UngueltigeEingabe(
                "Das ist kein Kürzel: ein Datum und der Text „Warten auf Rücklauf“ "
                "stehen für den Stand „Warten auf Rücklauf“. Bitte das Kürzel der "
                "Fachkonferenzleitung eintragen."
            )
        if datum is None:
            raise UngueltigeEingabe("Bitte das Datum der Bestätigung eintragen.")
        ausstehend = fach_status(stand, fach)
        if ausstehend.status == FACH_AUSSTEHEND:
            raise UngueltigeEingabe(
                f"Die Liste lässt sich noch nicht bestätigen: {ausstehend.text}. Erst wenn "
                "über alle Einführungen zu diesem und Ausmusterungen nach dem vorigen "
                "Schuljahr entschieden ist, geht es."
            )
    return _mit_bestaetigung(stand, fach, kuerzel.strip(), datum)


def _mit_bestaetigung(stand: Buchplanung, fach: str, kuerzel: str,
                      datum: date | None) -> tuple[Buchplanung, int]:
    """Kürzel und Datum in jede Zeile des Fachs - leer nimmt die Bestätigung zurück.

    Ein Fach ohne Buchreihe trägt sie in seiner einen Zeile (:class:`Fachzeile`).
    """
    betroffen = {z.schluessel for z in zeilen_des_fachs(stand, fach)}
    if not betroffen and stand.leeres_fach(fach) is not None:
        leere = tuple(replace(z, kuerzel=kuerzel, datum=datum) if z.fach == fach else z
                      for z in stand.leere_faecher)
        return _ersetzt(stand, leere_faecher=leere), 1
    planung = tuple(replace(z, kuerzel=kuerzel, datum=datum) if z.schluessel in betroffen else z
                    for z in stand.planung)
    return _ersetzt(stand, planung=planung), len(betroffen)


def halte_bestaetigung(vorher: Buchplanung, nachher: Buchplanung) -> Buchplanung:
    """Sorgt nach jeder Eintragung dafür, dass jede Fachliste ganz oder gar nicht bestätigt ist.

    Für jedes Fach, das ``vorher`` bestätigt war oder auf Rückmeldung wartete
    (Vorgabe vom 2026-12-02):

    * Ändert die Eintragung die Liste dieses Schuljahrs
      (:func:`~buecherlisten.planung.modelle.verfallsgruende`) oder steht danach
      ein Antrag aus, der das Bestätigen aufhält, verfällt der Stand -
      in **allen** Zeilen des Fachs. Was nur spätere Schuljahre betrifft, auch
      ein neuer Antrag dafür, ändert daran nichts.
    * Sonst übernimmt jede Zeile, die es vorher nicht gab (ein Jahrgang ab
      2028/2029, ein Buch für später), Kürzel und Datum des Fachs. Eine Zeile,
      die es gab und deren Kürzel gelöscht wurde, bleibt leer: das ist das
      Zurückziehen.

    Ein Fach, das vorher weder bestätigt war noch wartete, bleibt, wie die
    Eintragung es hinterlässt. Das Warten verfällt ohne Rückfrage; nur vor dem
    Verfall einer Bestätigung fragt die Seite nach
    (``app/buchplanung.py::_aendere``).
    """
    for fach in nachher.faecher:
        status = fach_status(vorher, fach).status
        if status not in (FACH_BESTAETIGT, FACH_WARTEN):
            continue
        if verfallsgruende(vorher, nachher, fach) or blockierende_antraege(nachher, fach):
            nachher, _ = _mit_bestaetigung(nachher, fach, "", None)
            continue
        if status == FACH_BESTAETIGT:
            kuerzel, datum = fach_bestaetigung(vorher, fach)
        else:
            kuerzel, datum = fach_wartemarke(vorher, fach)
        bekannt = {z.schluessel for z in zeilen_des_fachs(vorher, fach)}
        neu = {z.schluessel for z in zeilen_des_fachs(nachher, fach)
               if z.schluessel not in bekannt and not z.kuerzel}
        if neu and kuerzel:
            nachher = _ersetzt(nachher, planung=tuple(
                replace(z, kuerzel=kuerzel, datum=datum) if z.schluessel in neu else z
                for z in nachher.planung))
    return nachher


def sende_faecher(
    stand: Buchplanung, *, faecher: Sequence[str], abgabe: date | None, heute: date,
) -> tuple[Buchplanung, list[str], dict[str, str]]:
    """Setzt Fächer auf „Warten auf Rücklauf“ - ihre Listen sind gedruckt (Vorgabe vom 2026-12-02).

    Gespeichert wie eine Bestätigung, in allen Zeilen des Fachs: im Datum der
    Tag des Drucks (``heute``), im Kürzel das Abgabedatum oder, ohne eines,
    „Warten auf Rücklauf“. Ein Fach, das schon wartet, bekommt die neuen
    Werte.

    Unverändert bleibt ein Fach, das bestätigt ist (der Druck soll keine
    Bestätigung überschreiben), eines mit offenem Antrag (seine Liste ändert
    sich noch) und eines, das die Datei nicht kennt. Zurück kommen der neue
    Stand, die gesetzten Fächer und je übersprungenem Fach der Grund.
    """
    gesetzt: list[str] = []
    uebersprungen: dict[str, str] = {}
    for fach in dict.fromkeys(faecher):
        if fach not in stand.faecher:
            uebersprungen[fach] = "kommt in der Planungsdatei nicht vor"
            continue
        status = fach_status(stand, fach)
        if status.status == FACH_BESTAETIGT:
            uebersprungen[fach] = "ist bestätigt"
        elif status.status == FACH_AUSSTEHEND:
            uebersprungen[fach] = status.text
        elif status.status in (FACH_OFFEN, FACH_WARTEN):
            stand, _ = _mit_bestaetigung(stand, fach, wartemarke(abgabe), heute)
            gesetzt.append(fach)
    return stand, gesetzt, uebersprungen


def entscheide_antrag(
    stand: Buchplanung, *, isbn: str, fach: str, jahrgang: int, art: str,
    ergebnis: str | None, signatur: str = "", datum: date | None = None,
    begruendung: str | None = None, heute: date | None = None,
    eingefuehrt_ab: str | None = None,
) -> Buchplanung:
    """Genehmigt oder lehnt den Antrag auf Einführung oder Ausmusterung einer Zeile ab.

    ``eingefuehrt_ab`` wählt die Zeile, wenn der Jahrgang mehrere hat (nach
    einem Wechsel von „leihbar“); ohne gilt die erste mit einem Antrag dieser Art.

    ``ergebnis`` ist ``genehmigt``, ``abgelehnt`` oder leer - leer setzt den
    Antrag zurück auf offen. ``None`` lässt die Entscheidung stehen; so
    speichert die Änderungsliste auch nur die Begründung. ``begruendung``
    ``None`` lässt sie ebenso stehen.

    Entschieden wird mit Signatur (dem IServ-Namen); ein fehlendes Datum ist heute. Alles andere an
    der Zeile - Schuljahre, Bestätigung der Fachkonferenzleitung, Bemerkung -
    bleibt, wie es ist.
    """
    if art not in (ART_EINFUEHRUNG, ART_AUSMUSTERUNG):
        raise UngueltigeEingabe(
            f"„{art}“ ist keine Art von Antrag. Möglich sind: Einführung, Ausmusterung."
        )
    buch = _geprueftes_buch(stand, isbn)
    if eingefuehrt_ab is not None:
        zeile = stand.planungszeile(isbn, fach, jahrgang, eingefuehrt_ab)
    else:
        zeile = next((z for z in stand.zeilen_des_paars(isbn, fach, jahrgang)
                      if z.schuljahr_des_antrags(art)), None)
    wort = "Einführung" if art == ART_EINFUEHRUNG else "Ausmusterung"
    if zeile is None or not zeile.schuljahr_des_antrags(art):
        raise UngueltigeEingabe(
            f"Für „{buch.titel}“ ist in {fach}, Jahrgang {jahrgang} keine {wort} "
            "eingetragen. Bitte die Seite neu laden."
        )

    entscheidung = zeile.antrag(art)
    if ergebnis is not None:
        ergebnis = ergebnis.strip().casefold()
        if not ergebnis:
            entscheidung = Antragsentscheidung()
        elif ergebnis not in ANTRAG_ERGEBNISSE:
            raise UngueltigeEingabe(
                f"„{ergebnis}“ ist keine Entscheidung. Möglich sind: "
                + ", ".join(ANTRAG_ERGEBNISSE) + "."
            )
        elif not signatur.strip():
            raise UngueltigeEingabe(
                "Ohne Anmeldung lässt sich nicht entscheiden: es fehlt die Signatur."
            )
        else:
            entscheidung = Antragsentscheidung(
                ergebnis=ergebnis, signatur=signatur.strip(),
                datum=datum or heute or date.today(),
            )

    neue_zeile = replace(
        zeile,
        antrag_einfuehrung=entscheidung if art == ART_EINFUEHRUNG else zeile.antrag_einfuehrung,
        antrag_ausmusterung=entscheidung if art == ART_AUSMUSTERUNG
        else zeile.antrag_ausmusterung,
    )
    if begruendung is not None and art == ART_EINFUEHRUNG:
        neue_zeile = replace(neue_zeile, begruendung_einfuehrung=begruendung.strip())
    elif begruendung is not None:
        neue_zeile = replace(neue_zeile, begruendung_ausmusterung=begruendung.strip())
    return _ersetzt(stand, planung=tuple(
        neue_zeile if z is zeile else z for z in stand.planung))


def setze_ruecklage(
    stand: Buchplanung, *, isbn: str, fach: str, anzahl: int | None, status: str = "",
    kuerzel: str = "", datum: date | None = None, bemerkung: str = "",
) -> Buchplanung:
    """Hält fest, wie viele Exemplare eine Fachschaft behalten möchte.

    Nur für Bücher, die die Schule verleiht oder im Vorjahr verliehen hat
    (irgendeine Zeile des Buchs ist leihbar - auch eine ausgemusterte,
    :meth:`Buchplanung.leihbar`). Ein Kaufbuch liegt in
    keinem Regal der Schule; Exemplare davon zurückzulegen ist nichts, was die
    Schule entscheiden könnte.

    Eine **leere** Eintragung bleibt für jedes Buch erlaubt: sonst ließe sich
    ein Wunsch, der vor dieser Regel eingetragen wurde, nie wieder löschen.
    """
    buch = _geprueftes_buch(stand, isbn)
    _geprueftes_fach(stand, buch, fach)
    if not stand.leihbar(isbn) and (anzahl or status.strip() or bemerkung.strip()):
        raise UngueltigeEingabe(
            f"Für „{buch.titel}“ lässt sich nichts zurücklegen: die Schule verleiht "
            "das Buch nicht und hat auch im Vorjahr keine Exemplare davon verliehen."
        )
    if anzahl is not None and not 0 <= anzahl <= 2000:
        raise UngueltigeEingabe(
            f"„{anzahl}“ ist keine sinnvolle Anzahl. Erwartet wird 0 bis 2000."
        )
    if status and status not in RUECKLAGE_STATUS:
        raise UngueltigeEingabe(
            f"„{status}“ ist kein Rücklage-Status. Möglich sind: "
            + ", ".join(RUECKLAGE_STATUS) + "."
        )
    if anzahl is not None and anzahl > 0 and not status:
        status = RUECKLAGE_GEWUENSCHT

    eintrag = Ruecklage(isbn=isbn, fach=fach, anzahl=anzahl, status=status,
                        kuerzel=kuerzel.strip(), datum=datum, bemerkung=bemerkung.strip())
    neuer = None if eintrag.leer else eintrag
    return _ersetzt(
        stand,
        ruecklagen=_ersetze(stand.ruecklagen,
                            lambda e: e.isbn == isbn and e.fach == fach, neuer),
    )


def _ersetzt(stand: Buchplanung, **felder: Any) -> Buchplanung:
    """Eine Kopie des Stands mit geänderten Feldern - Dataclasses sind eingefroren."""
    return replace(stand, **felder)
