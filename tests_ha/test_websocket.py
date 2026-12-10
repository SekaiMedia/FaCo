"""Die Schnittstelle, über die das Panel liest und speichert."""

import pytest

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr

from .conftest import DOMAIN, room


@pytest.fixture
async def ask(hass, hass_ws_client, house):
    """Einen Befehl schicken; gibt das Ergebnis oder den Fehlerschlüssel zurück."""
    client = None

    async def send(kind, **data):
        nonlocal client
        client = client or await hass_ws_client(hass)
        await client.send_json_auto_id({"type": f"{DOMAIN}/{kind}", **data})
        answer = await client.receive_json()
        await house.settle()
        return answer["result"] if answer["success"] else answer["error"]["code"]

    return send


async def test_info(house, ask):
    house.phone("person.anna", "AnnaHandy")
    house.cover("cover.b", 40)
    await house.start(room("Küche", covers=["cover.a", "cover.b"]), room("bad", covers=["cover.weg"]), options={"positions": {"dusk": 30}})
    er.async_get(house.hass).async_update_entity(
        house.id("sensor", "next_move", "küche"), disabled_by=er.RegistryEntryDisabler.USER
    )
    info = await ask("info")
    assert (info["mode"], info["phase"]) == ("auto", "day")
    assert info["mode_entity"] == house.id("select", "mode")
    assert info["positions"]["dusk"] == 30
    assert info["positions"]["gloomy"] is None
    assert info["house"]["rain_min"] == 2.5
    assert info["persons"] == [{"id": "person.anna", "phones": ["mobile_app_annahandy"]}]
    bad, kueche = info["rooms"]  # nach Name, Groß und Klein gleich
    assert (kueche["position"], kueche["target"], kueche["reason"]) == (70, 100, "schedule")
    assert house.id("sensor", "reason", "küche") in kueche["entities"]
    assert house.id("sensor", "next_move", "küche") not in kueche["entities"]  # von Hand deaktiviert
    assert (bad["position"], bad["target"]) == (None, None)  # kein Rollladen erreichbar


async def test_info_nur_fuer_verwalter(hass, house, hass_ws_client, hass_read_only_access_token):
    await house.start(room("Küche"), mode=None)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": f"{DOMAIN}/info"})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    ("kind", "data"),
    [
        ("info", {}),
        ("daylight", {}),
        ("house/update", {"changes": {}}),
        ("leave/test", {"person": "person.anna"}),
        ("aliases", {"entity_id": "cover.x", "aliases": []}),
        ("room/add", {"area": "x"}),
        ("room/update", {"room_id": "x", "changes": {}}),
        ("room/remove", {"room_id": "x"}),
    ],
)
async def test_nicht_geladen(hass, house, ask, kind, data):
    await house.start(room("Küche"), mode=None)
    await hass.config_entries.async_unload(house.entry.entry_id)
    assert await ask(kind, **data) == "not_loaded"


async def test_kurven(house, ask):
    house.set("sensor.lux", 5000)
    house.set("sensor.regen", 1.25)
    await house.start(room("Küche"), options={"lux_sensor": "sensor.lux", "rain_sensor": "sensor.regen"})
    light = await ask("daylight")
    assert [p[1] for p in light["points"]] == [5000]
    assert light["events"][0][1:] == ["day", "start"]
    rain = await ask("daylight", log="rain")
    assert [p[1] for p in rain["points"]] == [1.25]


async def test_haus_speichern(house, ask):
    await house.start(room("Küche"), mode=None, options={"positions": {"dusk": 30}})
    assert await ask("house/update", changes={"rest_minutes": 5, "positions": {"night": 10, "gloomy": None}}) is None
    # nur das Geänderte, der Rest bleibt
    assert house.entry.options == {"rest_minutes": 5, "positions": {"dusk": 30, "night": 10, "gloomy": None}}
    assert house.conductor.house["rest_minutes"] == 5
    # dunkel muss unter hell liegen, auch gegen den Wert, der schon gilt
    assert await ask("house/update", changes={"lux_dark": 4000}) == "invalid_format"
    assert await ask("house/update", changes={"positions": {"dusk": None}}) == "invalid_format"
    assert await ask("house/update", changes={"gibt_es_nicht": 1}) == "invalid_format"
    assert "lux_dark" not in house.entry.options


async def test_testmeldung(house, ask):
    messages = house.phone("person.anna", "AnnaHandy")
    await house.start(room("Küche"), mode=None)
    assert await ask("leave/test", person="person.anna") == {"sent": 1}
    assert "Test message" in messages[0].data["message"]
    assert await ask("leave/test", person="person.unbekannt") == {"sent": 0}


async def test_raum_anlegen_aendern_entfernen(hass, house, ask):
    area = ar.async_get(hass).async_create("Küche")
    entities = er.async_get(hass)
    for domain, name, kind in (("cover", "rollo", None), ("binary_sensor", "fenster", "window")):
        reg = entities.async_get_or_create(domain, "test", name, suggested_object_id=name, original_device_class=kind)
        entities.async_update_entity(reg.entity_id, area_id=area.id)
    await house.start(mode=None)

    assert await ask("room/add", area="gibt_es_nicht") == "not_found"
    room_id = (await ask("room/add", area=area.id))["id"]
    assert house.entry.subentries[room_id].data == {
        "area": area.id, "covers": ["cover.rollo"], "window_sensor": "binary_sensor.fenster", "direction": "none"
    }
    assert await ask("room/add", area=area.id) == "already_configured"

    assert await ask("room/update", room_id=room_id, changes={"direction": "s"}) is None
    assert house.entry.subentries[room_id].data["direction"] == "s"
    assert house.entry.subentries[room_id].data["covers"] == ["cover.rollo"]
    assert await ask("room/update", room_id=room_id, changes={"covers": ["light.x"]}) == "invalid_format"
    assert await ask("room/update", room_id="gibt_es_nicht", changes={}) == "not_found"

    assert await ask("room/remove", room_id="gibt_es_nicht") == "not_found"
    assert await ask("room/remove", room_id=room_id) is None
    assert not house.entry.subentries


async def test_raum_ohne_fenster_anlegen(hass, house, ask):
    area = ar.async_get(hass).async_create("Flur")
    await house.start(mode=None)
    room_id = (await ask("room/add", area=area.id))["id"]
    assert house.entry.subentries[room_id].data["window_sensor"] is None
    info = await ask("info")
    assert info["rooms"][0]["position"] is None


async def test_sprachnamen(hass, house, ask):
    floor = fr.async_get(hass).async_create("Erdgeschoss")
    area = ar.async_get(hass).async_create("Küche", floor_id=floor.floor_id)
    await house.start(room("Küche", area=area.id), mode=None)
    voice = (await ask("info"))["voice"]
    assert [(g["kind"], g["name"]) for g in voice] == [("house", None), ("floor", "Erdgeschoss"), ("room", "Küche")]

    group = voice[1]["entity_id"]
    assert await ask("aliases", entity_id=group, aliases=[" Rollos EG ", "Rollos EG", "", "unten"]) is None
    assert (await ask("info"))["voice"][1]["aliases"] == ["Rollos EG", "unten"]
    assert await ask("aliases", entity_id="cover.fremd", aliases=["x"]) == "not_found"

    # eine gelöschte Etage verliert ihren Namen, reißt die Seite aber nicht mit
    fr.async_get(hass).async_delete(floor.floor_id)
    assert [g["name"] for g in (await ask("info"))["voice"] if g["kind"] == "floor"] in ([], [None])
