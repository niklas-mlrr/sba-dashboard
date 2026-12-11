"""Ein Buch, dessen Zeilen auf „Fächer & Jahrgang“ gelöscht wurden, ist weg."""
from __future__ import annotations

from dataclasses import replace

from buecherlisten.planung import (
    Buchreiheneingabe,
    Jahrgangseingabe,
    fuege_buch_hinzu,
    lies_mappe,
    neue_mappe,
    schreibe_mappe,
)
from buecherlisten.planung.mappe import BLATT_FACH_JAHRGANG
from buecherlisten.planung.modelle import Buchbemerkung, Buchplanung, Ruecklage

BLEIBT = "9783161484100"
GEHT = "9780306406157"


def _stand() -> Buchplanung:
    stand = Buchplanung(schuljahr="2026/2027", vorjahr="2025/2026")
    for isbn, titel in ((BLEIBT, "Bleibt"), (GEHT, "Geht")):
        stand = fuege_buch_hinzu(
            stand, isbn=isbn, fach="Mathe", buchreihe=Buchreiheneingabe(titel=titel, verlag="V"),
            zeilen=[Jahrgangseingabe(jahrgang=7, eingefuehrt_ab="2027/2028")])
    return replace(
        stand, bemerkungen=(Buchbemerkung(isbn=GEHT, bemerkung="nur ein Gedanke"),),
        ruecklagen=(Ruecklage(isbn=GEHT, fach="Mathe", anzahl=3),))


def test_loescht_man_die_zeilen_in_excel_verschwindet_das_buch():
    wb = neue_mappe()
    schreibe_mappe(wb, _stand())
    blatt = wb[BLATT_FACH_JAHRGANG]
    kopf = [zelle.value for zelle in blatt[1]]
    isbn_spalte = kopf.index("ISBN") + 1
    for nummer in range(blatt.max_row, 1, -1):
        if blatt.cell(nummer, isbn_spalte).value == GEHT:
            blatt.delete_rows(nummer)

    gelesen = lies_mappe(wb)

    assert [b.isbn for b in gelesen.buecher] == [BLEIBT]
    assert not gelesen.bemerkungen
    assert not gelesen.ruecklagen

    schreibe_mappe(wb, gelesen)
    assert [b.isbn for b in lies_mappe(wb).buecher] == [BLEIBT]
