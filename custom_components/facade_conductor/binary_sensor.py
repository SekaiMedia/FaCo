"""Je Raum: ob FaCo ihn gerade als schlafend behandelt, und ob eine Heizung wegen offenem Fenster pausieren soll."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FacadeConfigEntry
from .conductor import Conductor, Room
from .const import MODE_OFF
from .entity import RoomEntity, remove_stale

# keine Grenze: gerechnet und gebündelt wird im Taktgeber
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: FacadeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    conductor = entry.runtime_data
    sensors: list[BinarySensorEntity] = [AsleepSensor(conductor, room) for room in conductor.rooms if room.sleep_sensor]
    sensors += [HeatingPauseSensor(conductor, room) for room in conductor.rooms if room.window_sensor]
    remove_stale(hass, entry.entry_id, "binary_sensor", sensors)
    for sensor in sensors:
        async_add_entities([sensor], config_subentry_id=sensor._room.subentry_id)


class AsleepSensor(RoomEntity, BinarySensorEntity):
    def __init__(self, conductor: Conductor, room: Room) -> None:
        super().__init__(conductor, room, "asleep")

    @property
    def available(self) -> bool:
        return self._conductor.mode != MODE_OFF and self._room.state is not None

    @property
    def is_on(self) -> bool | None:
        return self._room.state.asleep if self._room.state else None


class HeatingPauseSensor(RoomEntity, BinarySensorEntity):
    """An, wenn Fenster oder Tür seit 2 Minuten offen sind; zum Abfragen in einer Heizautomation.

    Gilt auch im Probelauf und bei ausgeschalteter Betriebsart: es fährt dabei nichts, und eine Heizung
    hängt nicht davon ab, ob FaCo die Rollläden steuert.
    """

    _attr_icon = "mdi:radiator-off"

    def __init__(self, conductor: Conductor, room: Room) -> None:
        super().__init__(conductor, room, "heating_pause")

    @property
    def available(self) -> bool:
        return self._room.state is not None

    @property
    def is_on(self) -> bool | None:
        return self._room.heating_pause if self._room.state else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        window = self._room.state.window.name.lower() if self._room.state else None
        return {"window": window}
