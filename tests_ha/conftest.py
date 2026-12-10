"""Grundlage der Tests mit echtem Home Assistant: ein Haus mit Uhr, Sonne und Rollläden."""

# zuerst, sonst gilt der leere Ordner custom_components des Testpakets
import custom_components.facade_conductor  # noqa: F401, I001

import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

DOMAIN = "facade_conductor"


def room(name, covers=("cover.a",), **data):
    """Ein Raum, wie er gespeichert wird; seine Kennung ist der Name in Kleinbuchstaben."""
    return {
        "subentry_id": name.lower(),
        "subentry_type": "room",
        "title": name,
        "unique_id": None,
        "data": {"area": None, "covers": list(covers), "direction": "none", **data},
    }


class House:
    def __init__(self, hass, freezer):
        self.hass, self.freezer = hass, freezer
        self.entry = None
        self._calls = async_capture_events(hass, "call_service")

    # Welt

    def set(self, entity_id, state, **attrs):
        self.hass.states.async_set(entity_id, str(state), attrs)

    def cover(self, entity_id="cover.a", position=100, **attrs):
        self.set(entity_id, "open" if position else "closed", current_position=position, **attrs)

    def sun(self, elevation=40, azimuth=180):
        self.set("sun.sun", "above_horizon" if elevation > 0 else "below_horizon", elevation=elevation, azimuth=azimuth)

    def clock(self, local):
        """Uhrzeit in Berlin, etwa „23:30“, am Tag der Tests oder später."""
        self.freezer.move_to(f"2026-06-{'15 ' if len(local) == 5 else ''}{local}:00+02:00")

    async def tick(self, seconds=3):
        self.freezer.tick(seconds)
        async_fire_time_changed(self.hass)
        await self.settle()

    async def settle(self):
        await self.hass.async_block_till_done(wait_background_tasks=True)

    def phone(self, person, name, state="home"):
        """Person mit Handy; gibt die Meldungen zurück, die dort ankommen."""
        slug = name.lower()
        app = MockConfigEntry(domain="mobile_app", entry_id=f"app_{slug}")
        app.add_to_hass(self.hass)
        device = dr.async_get(self.hass).async_get_or_create(
            config_entry_id=app.entry_id, identifiers={("mobile_app", slug)}, name=name
        )
        tracker = er.async_get(self.hass).async_get_or_create(
            "device_tracker", "mobile_app", slug, config_entry=app, device_id=device.id, suggested_object_id=slug
        )
        self.set(person, state, device_trackers=[tracker.entity_id], friendly_name=name)
        return async_mock_service(self.hass, "notify", f"mobile_app_{slug}")

    def forecast(self, temperature):
        """Wetterdienst mit Höchstwert für heute; eine Ausnahme steht für einen Ausfall."""

        async def answer(call):
            if isinstance(temperature, Exception):
                raise temperature
            return {"weather.home": {"forecast": [{"temperature": temperature}]}}

        self.hass.services.async_register("weather", "get_forecasts", answer, supports_response="only")

    # Facade Conductor

    def add(self, *rooms, options=None, data=None):
        self.entry = MockConfigEntry(
            domain=DOMAIN,
            title="Facade Conductor",
            unique_id=DOMAIN,
            data=data or {"weather": None},
            options=options or {},
            subentries_data=rooms,
        )
        self.entry.add_to_hass(self.hass)
        return self.entry

    async def start(self, *rooms, mode="auto", options=None, data=None):
        self.add(*rooms, options=options, data=data)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.settle()
        if mode:
            await self.mode(mode)

    async def mode(self, mode):
        await self.call("select", "select_option", self.id("select", "mode"), option=mode)
        await self.tick()

    async def call(self, domain, service, entity_id=None, **data):
        target = {"entity_id": entity_id} if entity_id else None
        await self.hass.services.async_call(domain, service, data, target=target, blocking=True)
        await self.settle()

    def id(self, domain, key, room_id=None):
        return er.async_get(self.hass).async_get_entity_id(domain, DOMAIN, f"{room_id or self.entry.entry_id}_{key}")

    def state(self, domain, key, room_id=None):
        return self.hass.states.get(self.id(domain, key, room_id))

    @property
    def conductor(self):
        return self.entry.runtime_data

    def room(self, room_id):
        return next(r for r in self.conductor.rooms if r.subentry_id == room_id)

    def decision(self, room_id):
        """Position und Grund, wie sie an den Entitäten des Raums stehen."""
        return int(self.state("sensor", "target_position", room_id).state), self.state("sensor", "reason", room_id).state

    def sent(self, service="set_cover_position"):
        """Befehle an fremde Rollläden seit dem letzten Abruf."""
        own = {e.entity_id for e in er.async_entries_for_config_entry(er.async_get(self.hass), self.entry.entry_id)}
        found = []
        for event in list(self._calls):
            data = event.data["service_data"]
            ids = data.get("entity_id", [])
            ids = {ids} if isinstance(ids, str) else set(ids)
            if event.data["domain"] == "cover" and event.data["service"] == service and not ids & own:
                found.append((data.get("position", data.get("tilt_position")), sorted(ids)))
                self._calls.remove(event)
        return found


@pytest.fixture(autouse=True)
async def _prepare(hass, enable_custom_integrations, hass_storage, freezer):
    freezer.move_to("2026-06-15 12:00:00+02:00")
    await hass.config.async_set_time_zone("Europe/Berlin")
    # beide bringen viel mit, was hier nicht geprüft wird; die Sonne stellen die Tests selbst
    hass.config.components |= {"frontend", "sun"}


@pytest.fixture
async def house(hass, freezer):
    house = House(hass, freezer)
    house.sun()
    house.cover()
    yield house
    if house.entry and house.entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(house.entry.entry_id)
        await hass.async_block_till_done()
