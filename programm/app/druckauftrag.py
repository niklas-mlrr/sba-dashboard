"""Was ein Druck aus dem Druckmenü der Bücherlisten verlangt, und welche Gruppen er bekommt.

Die PDF-Routen in ``app/api/buecherliste.py`` laden Daten und liefern das PDF;
die Regeln dazwischen stehen hier, ohne Request und ohne IServ:

* :class:`Druckauftrag` liest die Angaben aus der URL (alle Angaben stehen in
  der URL, siehe ``pdf_gruppen``) und leitet ab, was daraus folgt - etwa dass
  der IServ-Stand nur bei Fach und Verlag gilt und dann ohne Bestätigung druckt.
* :func:`waehle_druckgruppen` bestimmt aus den gewünschten Gruppen die
  gedruckten: ohne Fächer mit offenen Anträgen bei einer Bestätigung, ohne
  Fächer, die die gedruckte Quelle nicht kennt, und mit einer gültigen
  Reihenfolge.

Was nicht geht, kommt als :class:`Hinweis` zurück; die Route macht daraus die
HTML-Seite mit Statuscode.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import cast

from buecherlisten.core.daten import Ansicht, Buecherdaten, waehle_gruppen
from buecherlisten.core.erzeugen import Modus
from buecherlisten.planung import lies_datum

from .planungsdruck import Antragsdetails

# Wie die Auswahl einer Ansicht im Druckmenü und damit in der PDF-URL heißt.
AUSWAHLFELD: dict[str, str] = {"fach": "faecher", "verlag": "verlage", "jahrgang": "jahrgaenge"}

_MODI: frozenset[str] = frozenset({"alphabet", "aufgabenfeld", "split"})

# Die Ansichten mit „IServ-Stand benutzen“: ohne drucken sie die Planungsdatei.
_MIT_STAND: frozenset[str] = frozenset({"fach", "verlag"})


@dataclass(frozen=True)
class Hinweis:
    """Statt des PDFs: Überschrift, Satz und HTTP-Status der Hinweisseite."""

    titel: str
    text: str
    status: int


@dataclass(frozen=True)
class Druckauftrag:
    """Die Angaben eines PDF-Aufrufs, einmal gelesen.

    ``iserv_stand`` (Fach und Verlag; beim Verlag seit 2026-12-12) druckt
    IServ, wie es ist: ohne die Korrekturen der Buchplanung und ohne
    Bestätigung. Ohne drucken beide nur die Planungsdatei
    (:attr:`aus_planung`), immer samt Jahreszahlen und Anträgen
    (ein Häkchen „Jahreszahlen“ gibt es seit 2026-12-11 nicht mehr; alte
    Links mit ``antragsinfo`` drucken einfach so), mit ``details`` die
    Anmerkungen zu entschiedenen Anträgen.

    ``einzeln``: die Seite einer einzelnen Gruppe, nicht die Übersicht - dort
    gibt es kein "Doppelseitig". "Falls nötig" gibt es im Menü nicht mehr
    (Vorgabe vom 2026-12-11); alte Links mit ``falls_noetig`` drucken
    einfach doppelseitig.

    ``gesendet`` (im Menü „Status“; nur Fach, ohne IServ-Stand und nur mit
    Genehmigungsaufforderung) setzt die gedruckten Fächer danach auf „Warten
    auf Rücklauf“, mit dem Abgabedatum, falls angegeben; siehe
    :meth:`pruefe_gesendet`.
    """

    ansicht: Ansicht
    einzeln: bool
    iserv_stand: bool
    bestaetigung: bool
    bis_text: str
    abgabe: date | None
    rueckgabe_an: str
    gesendet: bool
    details: Antragsdetails
    schuelerliste: bool
    doppelseitig: bool
    individuell: bool

    @classmethod
    def aus_abfrage(cls, abfrage: Mapping[str, str], ansicht: Ansicht, *,
                    einzeln: bool = False) -> Druckauftrag:
        """Liest die Angaben aus der URL. Gesperrte Felder schickt der Browser
        nicht - fehlt ``bestaetigung``, fehlen also auch die Rückgabe-Angaben."""

        def eins(name: str) -> str:
            return (abfrage.get(name) or "").strip()

        def an(name: str) -> bool:
            return bool(eins(name))

        fach = ansicht == "fach"
        iserv_stand = ansicht in _MIT_STAND and an("iserv_stand")
        aus_planung = fach and not iserv_stand
        bis_text = eins("rueckgabe_bis")
        return cls(
            ansicht=ansicht,
            einzeln=einzeln,
            iserv_stand=iserv_stand,
            bestaetigung=an("bestaetigung"),
            bis_text=bis_text,
            # Das Abgabedatum kommt als yyyy-mm-dd aus dem Datumsfeld.
            abgabe=lies_datum(bis_text) if bis_text else None,
            rueckgabe_an=eins("rueckgabe_an"),
            gesendet=aus_planung and an("bestaetigung") and an("gesendet"),
            details=Antragsdetails(datum=an("antrag_datum"),
                                   bearbeiter=an("antrag_bearbeiter"),
                                   begruendung=an("antrag_begruendung")),
            schuelerliste=ansicht == "jahrgang" and an("schuelerliste"),
            doppelseitig=not einzeln and an("doppelseitig"),
            individuell=abfrage.get(f"{AUSWAHLFELD[ansicht]}_auswahl") == "individuell",
        )

    @property
    def aus_planung(self) -> bool:
        """Fach oder Verlag druckt die Planungsdatei, nicht IServ."""
        return self.ansicht in _MIT_STAND and not self.iserv_stand

    @property
    def rueckgabe_bis(self) -> str:
        """Das Abgabedatum, wie es im PDF steht: dd.mm.yyyy; ein alter Link mit
        freiem Text bleibt, wie er ist."""
        return self.abgabe.strftime("%d.%m.%Y") if self.abgabe else self.bis_text

    @property
    def bestaetigung_im_pdf(self) -> bool:
        """Den Bestätigungsblock gibt es nur beim Fach aus der Planungsdatei."""
        return self.ansicht == "fach" and self.aus_planung and self.bestaetigung

    @property
    def angaben(self) -> tuple[str, ...]:
        """Die Antragsangaben im PDF; nur die Planungsdatei kennt Anträge."""
        return self.details.angaben if self.aus_planung else ()

    def pruefe_gesendet(self, herkunft: str) -> Hinweis | None:
        """Ob „gesendet“ hier gesetzt werden darf.

        Das ist ein GET mit Schreibwirkung, also nur auf eine Anfrage der Seite
        selbst: ``herkunft`` ist ``Sec-Fetch-Site`` und muss ``same-origin``
        oder ``none`` sein; fehlt der Header, gibt die Route ``same-origin``
        vor (ein leerer Header ist dagegen fremd). Das Abgabedatum muss
        lesbar sein, sonst stünde ein falsches im Stand.
        """
        if not self.gesendet:
            return None
        if herkunft not in {"same-origin", "none"}:
            return Hinweis("Nicht gesendet",
                           "Der Stand „Warten auf Rücklauf“ lässt sich nur aus dem "
                           "Druckmenü dieser Seite setzen.", 403)
        if self.bis_text and self.abgabe is None:
            return Hinweis("Abgabedatum nicht lesbar",
                           f"„{self.bis_text}“ ist kein Datum. Bitte das Abgabedatum im "
                           "Druckmenü mit dem Datumsfeld wählen.", 400)
        return None


def waehle_druckgruppen(auftrag: Druckauftrag, daten: Buecherdaten, gewuenscht: list[str],
                        modus: str, gesperrt: Mapping[str, int], *,
                        wort: str) -> tuple[list[str], Modus] | Hinweis:
    """Die Gruppen, die gedruckt werden, und die Reihenfolge.

    ``gesperrt`` sind die Fächer mit offenen Anträgen, wenn eine Bestätigung
    gedruckt wird: bei "Alle" fallen sie weg, wählt jemand eines von ihnen
    ausdrücklich, gibt es einen Hinweis statt des PDFs. ``wort`` nennt die
    Ansicht in der Meldung zu unbekannten Namen.
    """
    ansicht = auftrag.ansicht
    if gesperrt:
        if not auftrag.einzeln and not auftrag.individuell:
            gewuenscht = [fach for fach in gewuenscht if fach not in gesperrt]
            if not gewuenscht:
                return Hinweis("Keine Genehmigungsaufforderung",
                               "Alle Fächer haben noch offene Anträge für dieses Schuljahr; "
                               "die Genehmigungsaufforderung gibt es erst, wenn sie "
                               "entschieden sind.", 409)
        elif (blockiert := [fach for fach in gewuenscht if fach in gesperrt]):
            return Hinweis("Keine Genehmigungsaufforderung",
                           "Für diese Fächer sind noch Anträge für dieses Schuljahr offen: "
                           + ", ".join(blockiert) + ". Die Genehmigungsaufforderung gibt es "
                           "erst, wenn sie entschieden sind.", 409)
    if ansicht in _MIT_STAND:
        # Ein Fach oder Verlag nur in IServ (bzw. nur in der Datei) braucht
        # keine Liste.
        vorhanden = {fach.casefold() for fach in daten.gruppen(ansicht)}
        ohne_liste = bool(gewuenscht)
        gewuenscht = [fach for fach in gewuenscht if fach.casefold() in vorhanden]
        if ohne_liste and not gewuenscht:
            return Hinweis("Keine Bücherliste",
                           "Für die ausgewählten "
                           + ("Fächer" if ansicht == "fach" else "Verlage") + " gibt es "
                           + ("in IServ" if auftrag.iserv_stand else "in der Planungsdatei")
                           + " keine Bücherliste.", 400)
    if modus not in _MODI or (ansicht != "fach" and modus == "aufgabenfeld"):
        modus = "alphabet"
    gruppen, unbekannt = waehle_gruppen(daten, ansicht, gewuenscht)
    if unbekannt:
        return Hinweis("Keine gültige Auswahl",
                       f"Das kommt in keiner Bücherliste vor ({wort}): " + ", ".join(unbekannt),
                       400)
    if not gruppen:
        return Hinweis("Keine gültige Auswahl", "Es ist nichts ausgewählt.", 400)
    return gruppen, cast(Modus, modus)
