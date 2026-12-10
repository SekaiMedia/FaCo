"""Jeder Weg durch Einrichtung, Konfigurieren und Räume, auch die Fehlerfälle."""

import pytest

from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import DOMAIN, room


def suggested(result, key):
    return next((m.description or {}).get("suggested_value") for m in result["data_schema"].schema if m == key)


def default(result, key):
    return next(m.default() for m in result["data_schema"].schema if m == key)


# Einrichtung


@pytest.mark.parametrize("answer", [{"weather": "weather.home"}, {}])
async def test_einrichtung(hass, house, answer):
    house.set("weather.home", "sunny")
    house.forecast(20)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "user")
    assert suggested(result, "weather") == "weather.home"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], answer)
    await house.settle()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Facade Conductor"
    # leer gelassen heißt: kein Wetter, auch wenn eines vorgeschlagen war
    assert result["data"] == {"weather": answer.get("weather")}
    house.entry = result["result"]
    assert house.entry.unique_id == DOMAIN


async def test_einrichtung_ohne_wetter_schlaegt_nichts_vor(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert suggested(result, "weather") is None


async def test_nur_einmal(hass, house):
    await house.start(mode=None)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")


# Neu konfigurieren


async def reconfigure_house(hass, entry):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "reconfigure")
    return result


@pytest.mark.parametrize("answer", [{"weather": "weather.neu"}, {}])
async def test_neu_konfigurieren(hass, house, answer):
    # unter Konfigurieren war schon etwas anderes gewählt; das gilt und darf die neue Wahl nicht verdecken
    await house.start(mode=None, data={"weather": "weather.alt"}, options={"weather": "weather.gilt", "rest_minutes": 5})
    result = await reconfigure_house(hass, house.entry)
    assert suggested(result, "weather") == "weather.gilt"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], answer)
    await house.settle()
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    assert house.entry.unique_id == DOMAIN
    assert house.entry.options == {"rest_minutes": 5}
    # neu geladen, die Wahl gilt
    assert house.conductor.house["weather"] == answer.get("weather")


# Konfigurieren


async def option(hass, entry, step):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "init")
    assert set(result["menu_options"]) == {"heat", "daylight", "night", "behavior", "positions"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": step})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, step)
    return result


async def submit(hass, house, result, data):
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    await house.settle()
    return result


@pytest.mark.parametrize(
    ("step", "answer", "saved"),
    [
        ("heat", {"weather": "weather.home", "hot_temperature": 26}, {"weather": "weather.home", "hot_temperature": 26}),
        # geleertes Feld wird wirklich leer, statt den alten Wert zu behalten
        ("heat", {"hot_temperature": 26}, {"weather": None, "hot_temperature": 26}),
        (
            "daylight",
            {"lux_sensor": "sensor.lux", "lux_dark": 1000, "lux_bright": 3000},
            {"lux_sensor": "sensor.lux", "lux_dark": 1000, "lux_bright": 3000},
        ),
        ("daylight", {"lux_dark": 1000, "lux_bright": 3000}, {"lux_sensor": None, "lux_dark": 1000, "lux_bright": 3000}),
        ("night", {"night_start": "22:00:00", "night_end": "06:30:00"}, {"night_start": "22:00:00", "night_end": "06:30:00"}),
        ("behavior", {"rest_minutes": 5}, {"rest_minutes": 5}),
    ],
)
async def test_konfigurieren(hass, house, step, answer, saved):
    await house.start(mode=None, options={"groups": ["house"]}, data={"weather": "weather.old"})
    result = await submit(hass, house, await option(hass, house.entry, step), answer)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    # die anderen Einstellungen bleiben
    assert house.entry.options == {"groups": ["house"], **saved}


async def test_konfigurieren_zeigt_den_gespeicherten_stand(hass, house):
    await house.start(mode=None, options={"hot_temperature": 28}, data={"weather": "weather.home"})
    result = await option(hass, house.entry, "heat")
    assert suggested(result, "weather") == "weather.home"
    assert default(result, "hot_temperature") == 28
    hass.config_entries.options.async_abort(result["flow_id"])


async def test_konfigurieren_helligkeit_falsch_herum(hass, house):
    await house.start(mode=None)
    result = await option(hass, house.entry, "daylight")
    for bad in (3000, 5000):
        result = await submit(hass, house, result, {"lux_dark": bad, "lux_bright": 3000})
        assert (result["type"], result["errors"]) == (FlowResultType.FORM, {"base": "lux_order"})
        assert default(result, "lux_dark") == bad  # die Eingabe bleibt stehen
    result = await submit(hass, house, result, {"lux_dark": 2000, "lux_bright": 3000})
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize("gloomy", [None, 60])
async def test_konfigurieren_positionen(hass, house, gloomy):
    await house.start(mode=None)
    result = await option(hass, house.entry, "positions")
    assert default(result, "dusk") == 25
    assert suggested(result, "gloomy") is None  # der dunkle Tag darf leer bleiben
    answer = {"day": 90, "dusk": 30, "night": 5, "tilted": 20, "open": 80, "shade": 50, "rain": 15}
    if gloomy is not None:
        answer["gloomy"] = gloomy
    result = await submit(hass, house, result, answer)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert house.entry.options["positions"] == answer


# Räume


@pytest.fixture
async def kitchen(hass, house):
    """Bereich mit Rollladen und Fenster, dazu alles, was nicht vorgeschlagen werden darf."""
    area = ar.async_get(hass).async_create("Küche")
    other = ar.async_get(hass).async_create("Bad")
    entities = er.async_get(hass)
    owner = MockConfigEntry(domain="test")
    owner.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=owner.entry_id, identifiers={("test", "1")})
    dr.async_get(hass).async_update_device(device.id, area_id=area.id)

    def make(domain, name, area_id=None, platform="test", **kwargs):
        entry = entities.async_get_or_create(domain, platform, name, suggested_object_id=name, **kwargs)
        return entities.async_update_entity(entry.entity_id, area_id=area_id) if area_id else entry

    make("cover", "direkt", area.id)
    make("cover", "ueber_geraet", device_id=device.id, config_entry=owner)
    make("cover", "gruppe", area.id, platform="group")
    make("cover", "aus", area.id, disabled_by=er.RegistryEntryDisabler.USER)
    make("cover", "woanders", other.id)
    make("cover", "ohne_bereich")
    make("binary_sensor", "fenster", area.id, original_device_class="window")
    make("binary_sensor", "bewegung", area.id, original_device_class="motion")
    await house.start(mode=None)
    return area


async def new_room(hass, entry):
    result = await hass.config_entries.subentries.async_init((entry.entry_id, "room"), context={"source": SOURCE_USER})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "user")
    return result


async def test_raum_anlegen(hass, house, kitchen):
    configure = hass.config_entries.subentries.async_configure
    result = await configure((await new_room(hass, house.entry))["flow_id"], {"area": kitchen.id})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "room")
    assert result["description_placeholders"] == {"area": "Küche"}
    assert default(result, "covers") == ["cover.direkt", "cover.ueber_geraet"]
    assert suggested(result, "window_sensor") == "binary_sensor.fenster"

    # ohne Rollladen geht es hier nicht weiter
    result = await configure(result["flow_id"], {"covers": [], "direction": "s"})
    assert (result["type"], result["errors"]) == (FlowResultType.FORM, {"covers": "no_covers"})
    assert default(result, "direction") == "s"  # die Eingabe bleibt stehen

    result = await configure(result["flow_id"], {"covers": ["cover.direkt"], "direction": "s"})
    await house.settle()
    assert (result["type"], result["title"]) == (FlowResultType.CREATE_ENTRY, "Küche")
    assert result["data"] == {"area": kitchen.id, "covers": ["cover.direkt"], "direction": "s"}

    # jeder Bereich nur einmal
    result = await configure((await new_room(hass, house.entry))["flow_id"], {"area": kitchen.id})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")


async def test_raum_in_geloeschtem_bereich(hass, house, kitchen):
    result = await new_room(hass, house.entry)
    ar.async_get(hass).async_delete(kitchen.id)
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"area": kitchen.id})
    assert result["description_placeholders"] == {"area": kitchen.id}
    assert default(result, "covers") == []


async def reconfigure(hass, entry, step):
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "room"), context={"source": SOURCE_RECONFIGURE, "subentry_id": "küche"}
    )
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "reconfigure")
    assert set(result["menu_options"]) == {"devices", "window", "sun", "sleep", "own_positions"}
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"next_step_id": step})
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, step)
    return result


OLD = {
    "covers": ["cover.a"],
    "window_sensor": "binary_sensor.alt",
    "window_means": "open",
    "direction": "s",
    "direction_deg": 170,
    "sleep_sensor": "binary_sensor.bett",
    "advanced": {"sleep_pause_start": "11:00:00", "sleep_pause_end": "18:00:00"},
    "positions": {"dusk": 40},
}


@pytest.mark.parametrize(
    ("step", "answer", "changed"),
    [
        ("devices", {"covers": ["cover.b"]}, {"covers": ["cover.b"]}),
        (
            "window",
            {"window_sensor": "binary_sensor.neu", "window_means": "tilted"},
            {"window_sensor": "binary_sensor.neu", "window_means": "tilted"},
        ),
        ("window", {"window_means": "open"}, {"window_sensor": None}),
        # die Gradzahl von der Karte hätte sonst Vorrang vor der hier gewählten Richtung
        ("sun", {"direction": "w"}, {"direction": "w", "direction_deg": None}),
        (
            "sleep",
            {"sleep_sensor": "switch.ruhe", "sleep_pause_start": "12:00:00", "sleep_pause_end": "14:00:00"},
            {"sleep_sensor": "switch.ruhe", "advanced": {"sleep_pause_start": "12:00:00", "sleep_pause_end": "14:00:00"}},
        ),
        ("sleep", {}, {"sleep_sensor": None, "advanced": {"sleep_pause_start": None, "sleep_pause_end": None}}),
        ("own_positions", {"night": 10, "gloomy": 50}, {"positions": {"night": 10, "gloomy": 50}}),
        ("own_positions", {}, {"positions": {}}),
    ],
)
async def test_raum_aendern(hass, house, step, answer, changed):
    house.cover("cover.b")
    await house.start(room("Küche", **OLD), mode=None)
    before = dict(house.entry.subentries["küche"].data)
    result = await reconfigure(hass, house.entry, step)
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], answer)
    await house.settle()
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    assert house.entry.subentries["küche"].data == {**before, **changed}


async def test_raum_aendern_zeigt_den_gespeicherten_stand(hass, house):
    await house.start(room("Küche", **OLD), mode=None)
    for step, key, value in (("window", "window_sensor", "binary_sensor.alt"), ("sleep", "sleep_pause_start", "11:00:00"),
                             ("own_positions", "dusk", 40), ("own_positions", "night", None)):
        result = await reconfigure(hass, house.entry, step)
        assert suggested(result, key) == value
        hass.config_entries.subentries.async_abort(result["flow_id"])


async def test_raum_aendern_ohne_rollladen(hass, house):
    await house.start(room("Küche"), mode=None)
    result = await reconfigure(hass, house.entry, "devices")
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"covers": []})
    assert (result["type"], result["errors"]) == (FlowResultType.FORM, {"covers": "no_covers"})
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"covers": ["cover.b"]})
    await house.settle()
    assert house.entry.subentries["küche"].data["covers"] == ["cover.b"]
