"""``lade_schuljahre`` (app/schuljahr.py): welche Fehler des Clients es auffängt."""
from __future__ import annotations

import pytest
from ausleihe.exceptions import AuthError, TransportError

from app.schuljahr import lade_schuljahre
from conftest import OhneVerwalterrechte, nicht_gefunden


class _Schuljahre:
    def __init__(self, bekannt: set[str], fehler: Exception | None = None) -> None:
        self.bekannt = bekannt
        self.fehler = fehler

    def get_current(self) -> dict:
        return {"id": "2026/2027", "name": "Schuljahr 26/27"}

    def get_by_id(self, schoolyear_id: str) -> dict:
        if schoolyear_id in self.bekannt:
            return {"id": schoolyear_id, "name": schoolyear_id}
        raise self.fehler or nicht_gefunden(schoolyear_id)


class _Client:
    def __init__(self, schoolyears: _Schuljahre, admin: object) -> None:
        self.schoolyears = schoolyears
        self.admin = admin


class _Verwaltung:
    def get_schoolyears(self) -> list[dict]:
        return [{"id": "2025/2026", "name": "Schuljahr 25/26"},
                {"id": "2026/2027", "name": "Schuljahr 26/27"}, {"name": "ohne id"}]


def _kennungen(client: _Client) -> list[str]:
    return [j.kennung for j in lade_schuljahre(client)]  # type: ignore[arg-type]


def test_mit_verwalterrechten_kommt_die_liste_auf_einmal() -> None:
    client = _Client(_Schuljahre(set()), _Verwaltung())

    assert _kennungen(client) == ["2027/2028", "2026/2027", "2025/2026"]


def test_ohne_verwalterrechte_geht_es_rueckwaerts_bis_iserv_eines_nicht_kennt() -> None:
    client = _Client(_Schuljahre({"2025/2026", "2024/2025"}), OhneVerwalterrechte())

    assert _kennungen(client) == ["2027/2028", "2026/2027", "2025/2026", "2024/2025"]


def test_ein_anderer_fehler_des_clients_beendet_den_rueckweg_ebenso() -> None:
    """Welchen Status IServ für ein unbekanntes Schuljahr schickt, ist nicht belegt."""
    client = _Client(_Schuljahre({"2025/2026"}, fehler=TransportError("weg")),
                     OhneVerwalterrechte())

    assert _kennungen(client) == ["2027/2028", "2026/2027", "2025/2026"]


def test_eine_abgelaufene_anmeldung_ist_kein_fehlendes_verwalterrecht() -> None:
    class _Abgelaufen:
        def get_schoolyears(self) -> list[dict]:
            raise AuthError("Session abgelaufen.")

    with pytest.raises(AuthError):
        lade_schuljahre(_Client(_Schuljahre(set()), _Abgelaufen()))  # type: ignore[arg-type]


def test_ein_programmfehler_im_rueckweg_wird_nicht_verschluckt() -> None:
    """Bis 2026-12-10 fing ``except Exception`` auch das - die Liste endete still."""
    client = _Client(_Schuljahre(set(), fehler=KeyError("id")), OhneVerwalterrechte())

    with pytest.raises(KeyError):
        lade_schuljahre(client)  # type: ignore[arg-type]
