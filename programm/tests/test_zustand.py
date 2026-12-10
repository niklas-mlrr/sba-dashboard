"""``app.state`` ist ein :class:`app.zustand.AppZustand` (app/zustand.py)."""
from __future__ import annotations

import pytest
from fastapi import FastAPI

from app.main import create_app
from app.zustand import AppZustand, zustand_von


def test_create_app_setzt_den_typisierten_zustand(einstellungen):
    app = create_app(einstellungen=einstellungen)

    zustand = zustand_von(app)
    assert isinstance(zustand, AppZustand)
    assert zustand.einstellungen is einstellungen
    assert zustand.server is None
    assert zustand.anlegen == {}


def test_ein_vertippter_name_ist_ein_fehler_und_kein_neues_attribut(einstellungen):
    """Starlettes State nähme ``client_fabrik`` still an - der Test, der das
    schreibt, prüfte danach etwas anderes, als er meint."""
    app = create_app(einstellungen=einstellungen)

    with pytest.raises(AttributeError):
        app.state.client_fabrik = object()


def test_jede_anwendung_hat_ihren_eigenen_zustand(einstellungen):
    erste = zustand_von(create_app(einstellungen=einstellungen))
    zweite = zustand_von(create_app(einstellungen=einstellungen))

    assert erste is not zweite
    assert erste.anmeldung is not zweite.anmeldung
    assert erste.schuljahr is not zweite.schuljahr
    assert erste.anlegen is not zweite.anlegen


def test_eine_fremde_anwendung_hat_keinen_zustand():
    with pytest.raises(TypeError, match="create_app"):
        zustand_von(FastAPI())
