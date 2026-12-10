"""Diagnose zum Herunterladen: was eingestellt ist, was gerade gilt und warum. Sie landet oft öffentlich in
einem Issue, deshalb ohne Personen, Handys und Wecker."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import FacadeConfigEntry
from .conductor import Room
from .const import CONF_LEAVE_EXCLUDE_PERSONS, CONF_WAKE_SENSOR

REDACT = {CONF_LEAVE_EXCLUDE_PERSONS, CONF_WAKE_SENSOR}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: FacadeConfigEntry) -> dict[str, Any]:
    conductor = entry.runtime_data
    house = {
        "mode": conductor.mode,
        "phase": conductor.shown_phase.value if conductor.shown_phase else None,
        "hot": conductor._hot,
        "frost": conductor.frost,
        "wind": conductor.wind,
        "vacation": conductor.vacation,
        "rain_now": conductor.rain_now,
        "safety": conductor.safety_active,
        "unreachable": conductor.messages.unreachable,
        "settings": conductor.house,
    }
    rooms = {room.name: _room(hass, entry, room) for room in conductor.rooms}
    return async_redact_data({"house": house, "rooms": rooms}, REDACT)


def _room(hass: HomeAssistant, entry: FacadeConfigEntry, room: Room) -> dict[str, Any]:
    covers = {c: hass.states.get(c) for c in room.covers}
    return {
        "position": room.decision.position if room.decision else None,
        "reason": room.decision.reason.value if room.decision else None,
        "state": {**asdict(room.state), "window": room.state.window.name.lower()} if room.state else None,
        "situation": room.situation,
        "rain_why": room.rain_why,
        "covers": {
            c: {"state": s.state, "position": s.attributes.get("current_position")} if s else None
            for c, s in covers.items()
        },
        "settings": dict(entry.subentries[room.subentry_id].data),
    }
