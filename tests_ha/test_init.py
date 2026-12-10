"""Einrichten, Neuladen, Entfernen und die Aktionen."""

import pytest
import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .conftest import DOMAIN, room


async def test_einrichten_und_entladen(hass, house):
    await house.start(room("Küche", window_sensor="binary_sensor.f", sleep_sensor="binary_sensor.s"), mode=None)
    assert house.entry.state is ConfigEntryState.LOADED
    assert "facade-conductor" in hass.data["frontend_panels"]
    # neu eingerichtet wird nichts gefahren
    assert house.state("select", "mode").state == "dry_run"
    # das Raumgerät hängt am Hausgerät
    devices = {d.name: d for d in dr.async_entries_for_config_entry(dr.async_get(hass), house.entry.entry_id)}
    assert devices["Küche"].via_device_id == devices["Facade Conductor"].id

    assert await hass.config_entries.async_unload(house.entry.entry_id)
    assert house.entry.state is ConfigEntryState.NOT_LOADED
    # die Seite bleibt beim Entladen stehen, sonst springt der Browser beim Speichern weg
    assert "facade-conductor" in hass.data["frontend_panels"]


async def test_entfernen_raeumt_auf(hass, house, hass_storage):
    entry = house.add(room("Küche"))
    key = f"{DOMAIN}.daylight.{entry.entry_id}"
    hass_storage[key] = {"version": 1, "data": {"points": [], "events": []}}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await house.settle()
    await hass.config_entries.async_remove(entry.entry_id)
    await house.settle()
    assert "facade-conductor" not in hass.data["frontend_panels"]
    assert key not in hass_storage
    assert not er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    # ein neuer Eintrag erbt nichts
    assert "kept" not in hass.data[DOMAIN]


async def test_neuladen_behaelt_handbetrieb(hass, house):
    await house.start(room("Küche"))
    await house.call("switch", "turn_on", house.id("switch", "manual", "küche"))
    assert house.room("küche").manual == 100
    # Optionen speichern lädt neu
    hass.config_entries.async_update_entry(house.entry, options={"rest_minutes": 5})
    await house.settle()
    assert house.conductor.house["rest_minutes"] == 5
    assert house.room("küche").manual == 100
    assert house.state("select", "mode").state == "auto"


async def test_verwaiste_entitaeten_verschwinden(hass, house):
    await house.start(room("Küche", window_sensor="binary_sensor.f"), mode=None)
    assert house.id("sensor", "window", "küche")
    sub = house.entry.subentries["küche"]
    hass.config_entries.async_update_subentry(house.entry, sub, data={**sub.data, "window_sensor": None})
    await house.settle()
    assert house.id("sensor", "window", "küche") is None
    assert house.id("sensor", "reason", "küche")


# Aktionen


async def test_aktionen_pause_und_fortsetzen(hass, house):
    house.cover("cover.b", 60)
    await house.start(room("Küche"), room("Bad", covers=["cover.b"]))
    kueche = house.id("switch", "manual", "küche")
    await house.call(DOMAIN, "pause", [kueche])
    assert (house.room("küche").manual, house.room("bad").manual) == (100, None)
    await house.call(DOMAIN, "pause")
    assert house.room("bad").manual == 60
    await house.call(DOMAIN, "alarm", position=30)
    await house.tick()
    assert house.decision("küche") == (30, "safety")
    assert house.conductor.safety_active == "alarm"
    # mit Raum endet nur dessen Handbetrieb, der Alarm bleibt
    await house.call(DOMAIN, "resume", [kueche])
    assert house.conductor.external_alarm == 30
    await house.call(DOMAIN, "resume")
    assert house.conductor.external_alarm is None
    assert house.room("bad").manual is None


@pytest.mark.parametrize(("clock", "hour"), [("06:00", 12), ("14:00", 15)])
async def test_aktion_wecken(house, clock, hour):
    house.clock(clock)
    await house.start(room("Küche"))
    await house.call(DOMAIN, "wake")
    house.clock(f"{hour - 1}:59")
    await house.tick()
    assert house.room("küche").woken_until is not None
    house.clock(f"{hour}:01")
    await house.tick(60)
    assert house.room("küche").woken_until is None


@pytest.mark.parametrize("bad", ["switch.gibt_es_nicht", "vacation"])
async def test_aktion_fremde_entitaet(hass, house, bad):
    await house.start(room("Küche"))
    if bad == "vacation":
        bad = house.id("switch", "vacation")  # gehört zum Haus, nicht zu einem Raum
    with pytest.raises(ServiceValidationError) as caught:
        await house.call(DOMAIN, "pause", [house.id("switch", "manual", "küche"), bad])
    assert caught.value.translation_key == "not_a_room"
    assert caught.value.translation_placeholders == {"entities": bad}
    assert house.room("küche").manual is None


async def test_aktion_ohne_geladenen_eintrag(hass, house):
    await house.start(room("Küche"))
    await hass.config_entries.async_unload(house.entry.entry_id)
    with pytest.raises(ServiceValidationError) as caught:
        await hass.services.async_call(DOMAIN, "wake", blocking=True)
    assert caught.value.translation_key == "not_loaded"


async def test_aktion_prueft_position(hass, house):
    await house.start(room("Küche"))
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "alarm", {"position": 101}, blocking=True)
