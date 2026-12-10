"""Diagnostics : état des appareils et journal des incidents de connexion, sans identifiants."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from . import CozytouchConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: CozytouchConfigEntry) -> dict[str, Any]:
    data = entry.runtime_data
    return {
        "serveur": entry.data.get("server"),
        "derniere_connexion": data.auth.last_login.isoformat() if data.auth.last_login else None,
        "refus_consecutifs": data.auth.tracker.count,
        "premier_refus": data.auth.tracker.first_at.isoformat() if data.auth.tracker.first_at else None,
        "journal_incidents": [asdict(e) for e in data.auth.journal],
        "appareils": {
            f"appareil-{i}": {
                "type": device.controllable_name,
                "disponible": device.available,
                "etats": {name: state.value for name, state in device.states.items() if name != "core:NameState"},
            }
            for i, device in enumerate(data.coordinator.data.values(), 1)
        },
    }
