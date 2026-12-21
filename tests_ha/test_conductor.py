"""Der Taktgeber im Ganzen: Zustände in Home Assistant hinein, Fahrbefehle und Entitäten heraus."""

import asyncio

import pytest

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import floor_registry as fr

from custom_components.facade_conductor.conductor import Conductor

from .conftest import DOMAIN, room

SET_TILT = 128  # CoverEntityFeature.SET_TILT_POSITION


# Betriebsart und Takt


async def test_probelauf_rechnet_und_faehrt_nicht(house):
    house.cover(position=0)
    await house.start(room("Küche"), mode=None)
    await house.tick(60)
    assert house.decision("küche") == (100, "schedule")
    assert house.sent() == []


async def test_automatik_faehrt_und_sendet_einmal_nach(house):
    house.cover(position=0)
    await house.start(room("Küche"))
    assert house.sent() == [(100, ["cover.a"])]
    await house.tick(30)
    assert house.sent() == []  # unterwegs
    await house.tick(60)
    assert house.sent() == [(100, ["cover.a"])]  # kam nicht an
    await house.tick(60)
    assert house.sent() == []  # aber nur einmal


async def test_gleichlauf(house):
    house.cover("cover.a", 0)
    house.cover("cover.b", 0)
    house.cover("cover.c", 0)
    await house.start(room("Küche"), room("Bad", covers=["cover.b"]), room("Büro", covers=["cover.c"], positions={"day": 60}))
    assert sorted(house.sent()) == [(60, ["cover.c"]), (100, ["cover.a", "cover.b"])]


async def test_aus_heisst_aus(house):
    house.cover(position=0)
    await house.start(room("Küche", window_sensor="binary_sensor.f", sleep_sensor="binary_sensor.s"), mode="off")
    house.set("binary_sensor.f", "on")
    await house.tick(60)
    assert house.sent() == []
    for domain, key in (("sensor", "reason"), ("sensor", "window"), ("binary_sensor", "asleep"), ("switch", "manual")):
        assert house.state(domain, key, "küche").state == "unavailable"


async def test_ohne_erreichbaren_rollladen(house):
    await house.start(room("Küche", covers=["cover.weg"]))
    assert house.state("sensor", "reason", "küche").state == "unavailable"
    house.set("cover.weg", "open")  # ohne Positionsangabe
    await house.tick()
    assert house.decision("küche") == (100, "schedule")


async def test_mindestabstand(house):
    house.set("sensor.lux", 9000)
    await house.start(room("Küche", positions={"gloomy": 50}), options={"lux_sensor": "sensor.lux"})
    house.sent()
    for _ in range(25):
        house.set("sensor.lux", 100)
        await house.tick(60)
    assert house.sent() == [(50, ["cover.a"]), (50, ["cover.a"])]  # einmal, dazu das Nachsenden
    house.cover(position=50)
    for _ in range(12):
        house.set("sensor.lux", 90000)
        await house.tick(60)
    assert house.conductor.phase.value == "day"
    assert house.sent() == [(100, ["cover.a"]), (100, ["cover.a"])]


async def test_start_mit_alarmanlage_ohne_raum(house):
    await house.start(mode=None, options={"alarm_panel": "alarm_control_panel.a"})
    assert house.state("select", "mode").state == "dry_run"


# Tagesablauf, Licht, Hitze


@pytest.mark.parametrize(
    ("clock", "elevation", "expected"),
    [("12:00", 40, (100, "schedule")), ("22:00", -5, (25, "schedule")), ("23:30", -15, (0, "schedule")), ("05:00", 5, (0, "schedule"))],
)
async def test_tagesablauf(house, clock, elevation, expected):
    house.clock(clock)
    house.sun(elevation)
    await house.start(room("Küche"))
    assert house.decision("küche") == expected


async def test_naechste_fahrt(house):
    await house.start(room("Küche"))
    state = house.state("sensor", "next_move", "küche")
    assert state.state == "2026-06-15T21:00:00+00:00"  # 23 Uhr in Berlin
    assert state.attributes["position"] == 0
    house.clock("23:30")
    await house.tick()
    state = house.state("sensor", "next_move", "küche")
    assert (state.state, state.attributes["position"]) == ("2026-06-16T05:00:00+00:00", 100)


async def test_dunkler_tag_je_raum(house):
    house.set("sensor.lux", 100)
    house.cover("cover.b")
    await house.start(room("Küche"), room("Bad", covers=["cover.b"], positions={"gloomy": 60}), options={"lux_sensor": "sensor.lux"})
    assert house.conductor.shown_phase.value == "gloomy"
    assert house.conductor.phase.value == "dusk"
    assert house.decision("küche") == (25, "schedule")  # ohne eigenen Wert wie Dämmerung
    assert house.decision("bad") == (60, "schedule")
    # meldet der Sensor nichts, zählt der Sonnenstand
    house.set("sensor.lux", "unavailable")
    await house.tick(60)
    assert house.decision("küche") == (100, "schedule")


async def test_kurve_uebersteht_neustart(hass, house, hass_storage):
    house.set("sensor.lux", 5000)
    entry = house.add(room("Küche"), options={"lux_sensor": "sensor.lux", "rain_sensor": "sensor.r"})
    now = house.freezer().timestamp()
    for kind, value in (("daylight", 777), ("rain", 3)):
        key = f"{DOMAIN}.{kind}.{entry.entry_id}"
        points = [[now - 90000, 1], [now - now % 60 - 600, value]]
        hass_storage[key] = {"version": 1, "key": key, "data": {"points": points, "events": []}}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await house.settle()
    assert [p[1] for p in house.conductor.daylog.points] == [777, 5000]  # älter als 24 Stunden fällt weg
    assert house.conductor.rainlog.points[0][1] == 3
    await house.tick(700)
    await house.tick(5)
    saved = hass_storage[f"{DOMAIN}.daylight.{entry.entry_id}"]["data"]["points"]
    assert saved[0][1] == 777 and len(saved) >= 2


@pytest.mark.parametrize(
    ("high", "azimuth", "expected"),
    [(30, 180, (70, "heat_protection")), (20, 180, (100, "schedule")), (30, 300, (100, "schedule")), (OSError(), 180, (100, "schedule"))],
)
async def test_hitzeschutz(house, high, azimuth, expected):
    house.forecast(high)
    house.sun(azimuth=azimuth)
    await house.start(room("Küche", direction="s"), data={"weather": "weather.home"})
    assert house.decision("küche") == expected


async def test_wetterfehler_einmal_im_protokoll(house, caplog):
    house.forecast(OSError())
    await house.start(room("Küche"), data={"weather": "weather.home"})
    await house.tick(1801)
    house.forecast(30)
    await house.tick(1801)
    assert caplog.text.count("nicht lesbar, neuer Versuch jede Minute") == 1
    assert caplog.text.count("wieder lesbar") == 1


async def test_vorhersage_kommt_nach_ausfall_schnell(house):
    house.forecast(OSError())
    await house.start(room("Küche", direction="s"), data={"weather": "weather.home"})
    assert house.decision("küche") == (100, "schedule")
    house.forecast(30)
    await house.tick(60)
    await house.tick(60)
    assert house.decision("küche") == (70, "heat_protection")
    # ein späterer Ausfall ändert am selben Tag nichts, am nächsten zählt der alte Wert nicht mehr
    house.forecast(OSError())
    await house.tick(1801)
    assert house.decision("küche") == (70, "heat_protection")
    house.clock("16 12:00")
    await house.tick(60)
    assert not house.conductor.hot


async def test_us_einheiten(house):
    """Gleiches Wetter wie in °C: 30 °F sind -1 °C, 50 °F sind 10 °C, 0,2 in/h sind 5 mm/h."""
    fahrenheit = {"unit_of_measurement": "°F", "device_class": "temperature"}
    house.set("sensor.aussen", 30, **fahrenheit)
    house.set("sensor.innen", 68, **fahrenheit)
    house.set("sensor.feuchte", 50)
    house.set("sensor.regen", 0.2, unit_of_measurement="in/h")
    house.set("weather.home", "rainy", temperature_unit="°F")
    house.set("binary_sensor.f", "on")
    house.forecast(50)
    house.cover(position=30)
    await house.start(
        room("Küche", direction="s", cooling_sensor="sensor.innen", humidity_sensor="sensor.feuchte", window_sensor="binary_sensor.f"),
        data={"weather": "weather.home"},
        options={"outdoor_temp": "sensor.aussen", "rain_sensor": "sensor.regen"},
    )
    assert house.decision("küche") == (30, "frost")
    assert not house.conductor.hot
    assert not house.room("küche").warm
    assert house.room("küche").mold == "medium"
    assert house.room("küche").rain_why["protect"]


async def test_nach_speichern_faehrt_nur_die_neue_einstellung(hass, house):
    """Das Wetter antwortet langsam, dazwischen wird noch einmal gespeichert."""
    gate, asked = asyncio.Event(), []

    async def answer(call):
        asked.append(call)
        if len(asked) == 2:
            await gate.wait()
        return {"weather.home": {"forecast": [{"temperature": 10}]}}

    hass.services.async_register("weather", "get_forecasts", answer, supports_response="only")
    await house.start(room("Küche"), data={"weather": "weather.home"})
    for day in (80, 60):
        hass.config_entries.async_update_entry(house.entry, options={"positions": {"day": day}})
        for _ in range(60):
            await asyncio.sleep(0)
    assert len(asked) == 3
    gate.set()
    await house.settle()
    await house.tick()
    assert house.sent() == [(60, ["cover.a"])]


async def test_eckzimmer(house):
    house.forecast(30)
    house.cover("cover.b")
    await house.start(
        room("Büro", covers=["cover.a", "cover.b"], direction_deg=180, cover_directions={"cover.b": 270}),
        data={"weather": "weather.home"},
    )
    assert house.sent() == [(70, ["cover.a"])]  # nur die Südseite


# Fenster und Türen


@pytest.mark.parametrize(
    ("means", "kind", "state", "expected"),
    [
        ("tilted", "window", "on", (25, "window_tilted")),
        ("open", "window", "on", (25, "window_open")),  # nachts nur der Spalt
        ("open", "door", "on", (100, "lockout_protection")),
        ("open", "garage_door", "on", (100, "lockout_protection")),
        ("open", "door", "off", (0, "schedule")),
    ],
)
async def test_fenster_nachts(house, means, kind, state, expected):
    house.clock("23:30")
    house.cover(position=0)
    house.set("binary_sensor.f", state, device_class=kind)
    await house.start(room("Küche", window_sensor="binary_sensor.f", window_means=means))
    assert house.decision("küche") == expected


async def test_kontakt_faellt_aus(house):
    """Ein Funkaussetzer schließt den Rollladen nicht vor der offenen Tür."""
    house.clock("23:30")
    house.set("binary_sensor.f", "on", device_class="door")
    await house.start(room("Küche", window_sensor="binary_sensor.f", window_means="open"))
    house.set("binary_sensor.f", "unavailable", device_class="door")
    await house.tick(60)
    assert house.decision("küche") == (100, "lockout_protection")
    assert house.sent() == []
    # wirklich zu gilt sofort
    house.set("binary_sensor.f", "off", device_class="door")
    await house.tick()
    assert house.decision("küche") == (0, "schedule")
    # nach 10 Minuten ohne Meldung gilt sie als zu
    house.set("binary_sensor.f", "on", device_class="door")
    await house.tick()
    house.set("binary_sensor.f", "unknown", device_class="door")
    await house.tick()
    await house.tick(601)
    assert house.decision("küche") == (0, "schedule")


async def test_kippsensor_faellt_aus(house):
    """Fenster gekippt, der Kontakt daneben meldet weiter „zu“."""
    house.set("binary_sensor.f", "off")
    house.set("binary_sensor.k", "on")
    house.clock("23:30")
    await house.start(room("Küche", window_sensor="binary_sensor.f", window_tilt_sensor="binary_sensor.k"))
    assert house.decision("küche") == (25, "window_tilted")
    house.set("binary_sensor.k", "unavailable")
    await house.tick(60)
    assert house.decision("küche") == (25, "window_tilted")
    await house.tick(601)
    assert house.decision("küche") == (0, "schedule")


async def test_tuer_ausdruecklich_abgewaehlt(house):
    house.clock("23:30")
    house.set("binary_sensor.f", "on", device_class="door")
    await house.start(room("Küche", window_sensor="binary_sensor.f", door=False))
    assert house.decision("küche") == (25, "window_tilted")


async def test_kippsensor(house):
    house.set("binary_sensor.f", "on")
    house.set("binary_sensor.kipp", "on")
    await house.start(room("Küche", window_sensor="binary_sensor.f", window_tilt_sensor="binary_sensor.kipp"))
    assert house.state("sensor", "window", "küche").state == "tilted"
    house.set("binary_sensor.kipp", "off")
    await house.tick()
    assert house.state("sensor", "window", "küche").state == "open"


async def test_heizpause(house):
    house.set("binary_sensor.f", "off")
    await house.start(room("Küche", window_sensor="binary_sensor.f"), mode=None)
    pause = lambda: house.state("binary_sensor", "heating_pause", "küche").state  # noqa: E731
    house.set("binary_sensor.f", "on")
    await house.tick()
    assert pause() == "off"
    await house.tick(125)
    assert pause() == "on"
    assert house.state("binary_sensor", "heating_pause", "küche").attributes["window"] == "tilted"
    # ein Funkaussetzer ist kein Schließen
    house.set("binary_sensor.f", "unavailable")
    await house.tick(60)
    assert pause() == "on"
    house.set("binary_sensor.f", "off")
    await house.tick()
    assert pause() == "off"


# Schlafen und Wecker


async def test_schlafen_mit_steckdose(house):
    house.cover(position=20)
    house.set("sensor.tv", 80)
    await house.start(room("Schlafen", sleep_sensor="sensor.tv", sleep_watts=50, sleep_wake_minutes=10))
    assert house.decision("schlafen")[1] == "sleep"
    assert house.state("binary_sensor", "asleep", "schlafen").state == "on"
    assert house.sent() == []
    # kurz aufstehen weckt nicht
    house.set("sensor.tv", 1)
    await house.tick(300)
    assert house.state("binary_sensor", "asleep", "schlafen").state == "on"
    await house.tick(400)
    assert house.decision("schlafen") == (100, "schedule")


async def test_schlafpause(house):
    house.set("binary_sensor.bett", "on")
    await house.start(
        room("Wohnen", sleep_sensor="binary_sensor.bett", advanced={"sleep_pause_start": "11:00", "sleep_pause_end": "18:00"})
    )
    assert house.decision("wohnen") == (100, "schedule")
    house.clock("18:01")
    await house.tick()
    assert house.decision("wohnen")[1] == "sleep"


@pytest.mark.parametrize(
    ("alarm", "expected"),
    [
        ("2026-06-15T04:30:00+00:00", 25),  # 6:30 in Berlin, es ist 6:20 mit 15 Minuten Vorlauf
        ("2026-06-15 06:30:00", 25),
        ("06:30:00", 25),
        ("08:00:00", 0),
        ("unavailable", 0),
        (None, 0),
    ],
)
async def test_wecker(house, alarm, expected):
    house.clock("06:20")
    house.sun(-3)
    if alarm:
        house.set("sensor.wecker", alarm)
    await house.start(room("Schlafen", wake_sensor="sensor.wecker", wake_lead=15))
    assert house.decision("schlafen") == (expected, "schedule")


async def test_wecker_wartet_auf_licht(house):
    house.clock("06:20")
    house.sun(-3)
    house.set("sensor.wecker", "06:15:00")
    await house.start(room("Schlafen", wake_sensor="sensor.wecker", wake_wait=True))
    assert house.decision("schlafen") == (0, "schedule")
    house.sun(8)
    await house.tick(60)
    assert house.decision("schlafen") == (100, "schedule")


@pytest.mark.parametrize(("where", "expected"), [("home", 25), ("not_home", 0)])
async def test_wecker_vom_handy_nur_zu_hause(hass, house, where, expected):
    house.clock("06:20")
    house.sun(-3)
    house.phone("person.anna", "AnnaHandy", where)
    entities = er.async_get(hass)
    tracker = entities.async_get("device_tracker.annahandy")
    alarm = entities.async_get_or_create("sensor", "mobile_app", "wecker", device_id=tracker.device_id,
                                         config_entry=hass.config_entries.async_get_entry("app_annahandy"))
    house.set(alarm.entity_id, "06:15:00")
    await house.start(room("Schlafen", wake_sensor=alarm.entity_id))
    assert house.decision("schlafen") == (expected, "schedule")


async def test_wecker_ohne_besitzer(hass, house):
    house.clock("06:20")
    house.sun(-3)
    house.set("person.gast", "not_home")
    reg = er.async_get(hass).async_get_or_create("sensor", "test", "wecker")
    house.set(reg.entity_id, "06:15:00")
    await house.start(room("Schlafen", wake_sensor=reg.entity_id))
    assert house.decision("schlafen") == (25, "schedule")
    # ein Gerät, das zu keinem Handy gehört
    device = dr.async_get(hass).async_get_or_create(config_entry_id=house.entry.entry_id, identifiers={("x", "y")})
    er.async_get(hass).async_update_entity(reg.entity_id, device_id=device.id)
    await hass.config_entries.async_reload(house.entry.entry_id)
    await house.settle()
    assert house.room("schlafen").wake_owner is None


async def test_abendkuehlung(house):
    house.clock("21:50")
    house.sun(-2)
    house.set("sensor.innen", 26)
    house.set("sensor.aussen", 20)
    await house.start(
        room("Wohnen", cooling_sensor="sensor.innen", cooling_outside=True), options={"outdoor_temp": "sensor.aussen"}
    )
    assert house.decision("wohnen") == (100, "evening_cooling")
    house.set("sensor.aussen", 28)
    await house.tick(60)
    assert house.decision("wohnen") == (25, "schedule")


# Handbetrieb und Gruppen


async def test_handbetrieb_bis_zur_naechsten_phase(house):
    await house.start(room("Küche"))
    house.cover(position=40)
    await house.tick()
    assert house.decision("küche") == (40, "manual")
    assert house.state("switch", "manual", "küche").state == "on"
    assert house.sent() == []
    house.clock("23:01")
    await house.tick()
    assert house.state("switch", "manual", "küche").state == "off"
    assert house.sent() == [(0, ["cover.a"])]


async def test_handfahrt_in_kleinen_schritten(house):
    await house.start(room("Küche"))
    await house.tick(1300)
    for position in range(98, 38, -2):
        house.cover(position=position)
        await house.tick(1)
    await house.tick()
    assert house.decision("küche") == (40, "manual")
    assert house.sent() == []


async def test_nach_dem_probelauf_zaehlt_die_neue_stellung(house):
    house.cover(position=20)
    await house.start(room("Küche", positions={"day": 20}))
    house.cover(position=95)
    await house.mode("dry_run")
    house.cover(position=20)
    await house.mode("auto")
    house.cover(position=21)
    await house.tick()
    assert house.sent() == []
    assert house.room("küche").manual is None  # 1 % ist Messrauschen


async def test_fahrt_bei_abgeschalteter_integration_zaehlt_nicht(hass, house):
    house.cover(position=20)
    await house.start(room("Küche", positions={"day": 20}), mode="dry_run")
    house.cover(position=95)
    await house.tick()
    await hass.config_entries.async_unload(house.entry.entry_id)
    house.cover(position=20)
    await hass.config_entries.async_setup(house.entry.entry_id)
    await house.settle()
    await house.mode("auto")
    house.cover(position=21)
    await house.tick()
    assert house.room("küche").manual is None


async def test_beim_starten_schon_abgeloest(hass, house):
    """Wird während des Lesens der Ablage neu geladen, horcht der alte Taktgeber nicht weiter."""
    await house.start(room("Küche"))
    late = Conductor(hass, house.entry)
    late.async_stop()
    await late.async_start()
    assert late._unsubs == []


async def restart(hass, house):
    """Neustart von Home Assistant: der Speicher ist leer, nur die Ablage bleibt."""
    await house.tick(6)
    await hass.config_entries.async_unload(house.entry.entry_id)
    hass.data[DOMAIN].pop("kept")
    await hass.config_entries.async_setup(house.entry.entry_id)
    await house.settle()
    await house.tick()


async def test_neustart_behaelt_handbetrieb(hass, house):
    await house.start(room("Küche"), room("Bad", covers=["cover.b"]))
    house.cover(position=40)
    await house.tick()
    await restart(hass, house)
    assert house.decision("küche") == (40, "manual")
    assert house.room("bad").manual is None
    assert house.sent() == []
    # hat die Tagesphase inzwischen gewechselt, ist er vorbei
    house.clock("23:30")
    await restart(hass, house)
    assert house.decision("küche") == (0, "schedule")


async def test_neustart_behaelt_alarm(hass, house):
    house.clock("23:30")
    await house.start(room("Küche"))
    await house.call(DOMAIN, "alarm", position=100)
    await restart(hass, house)
    assert house.decision("küche") == (100, "safety")
    await house.call(DOMAIN, "resume")
    await restart(hass, house)
    assert house.decision("küche") == (0, "schedule")


async def test_handbetrieb_beenden(house):
    await house.start(room("Küche"))
    house.cover(position=40)
    await house.tick()
    await house.call("switch", "turn_off", house.id("switch", "manual", "küche"))
    await house.tick()
    assert house.sent() == [(100, ["cover.a"])]


async def test_handbetrieb_endet_mit_der_automatik(house):
    await house.start(room("Küche"))
    house.cover(position=40)
    await house.tick()
    await house.mode("dry_run")
    assert house.room("küche").manual is None


@pytest.fixture
async def floors(hass, house):
    floor = fr.async_get(hass).async_create("Erdgeschoss")
    areas = ar.async_get(hass)
    house.cover("cover.b", 50)
    house.cover("cover.c", 0)
    return [
        room("Küche", area=areas.async_create("Küche", floor_id=floor.floor_id).id),
        room("Bad", covers=["cover.b"], area=areas.async_create("Bad", floor_id=floor.floor_id).id),
        room("Dach", covers=["cover.c"], area=areas.async_create("Dach").id),
    ]


async def test_gruppen_anlegen(hass, house, floors):
    await house.start(*floors, mode=None)
    assert house.state("cover", "all_covers").attributes["current_position"] == 50
    floor = house.state("cover", "floor_erdgeschoss")
    assert floor.attributes["current_position"] == 75
    assert "Erdgeschoss" in floor.name
    assert house.state("cover", "room_covers", "dach").state == "closed"
    # die Raumgruppe gehört in ihren Bereich, damit Assist sie ohne Zusatz versteht
    reg = er.async_get(hass).async_get(house.id("cover", "room_covers", "küche"))
    assert reg.area_id == floors[0]["data"]["area"]


async def test_gruppen_abwaehlen(hass, house, floors):
    await house.start(*floors, mode=None)
    hass.config_entries.async_update_entry(house.entry, options={"groups": ["room"]})
    await house.settle()
    assert house.id("cover", "all_covers") is None
    assert house.id("cover", "floor_erdgeschoss") is None
    assert house.id("cover", "room_covers", "küche")


@pytest.mark.parametrize(
    ("service", "data", "position"),
    [("open_cover", {}, 100), ("close_cover", {}, 0), ("set_cover_position", {"position": 33}, 33)],
)
async def test_gruppe_fahren(house, floors, service, data, position):
    await house.start(*floors)
    await house.call("cover", service, house.id("cover", "floor_erdgeschoss"), **data)
    await house.tick()
    assert house.decision("küche") == (position, "manual")
    assert house.decision("dach") == (100, "schedule")  # andere Etage
    assert house.decision("bad") == (position, "manual")
    last = {c: p for p, ids in house.sent() for c in ids}  # letzter Befehl je Rollladen
    assert last["cover.b"] == position
    assert last["cover.c"] == 100


async def test_gruppe_faehrt_im_probelauf_direkt(house, floors):
    await house.start(*floors, mode=None)
    await house.call("cover", "close_cover", house.id("cover", "all_covers"))
    assert house.sent() == [(0, ["cover.a", "cover.b", "cover.c"])]


async def test_gruppe_ohne_rollladen(house):
    await house.start(mode=None)
    await house.call("cover", "close_cover", house.id("cover", "all_covers"))
    assert house.sent() == []
    assert house.state("cover", "all_covers").state == "unknown"


@pytest.mark.parametrize("options", [{}, {"alarm_panel": "alarm_control_panel.a"}])
async def test_situation_wirkt_sofort(house, options):
    """In jedem Raum, nicht nur im letzten, und unabhängig von der Alarmanlage."""
    cinema = {"entity": "binary_sensor.kino", "states": ["on"], "position": 5}
    await house.start(room("Wohnen", situations=[cinema]), room("Bad", covers=["cover.b"]), options=options)
    house.set("binary_sensor.kino", "on")
    await house.tick()
    assert house.decision("wohnen") == (5, "situation")


# Sicherheit, Wetter, Urlaub


@pytest.mark.parametrize(("where", "expected"), [("home", (100, "safety")), ("not_home", (0, "schedule"))])
async def test_sicherheit(house, where, expected):
    house.clock("23:30")
    house.cover(position=0)
    house.set("person.anna", where)
    house.set("binary_sensor.rauch", "off")
    smoke = {"entity": "binary_sensor.rauch", "states": ["on"], "home": 100, "away": None}
    await house.start(room("Küche"), options={"safety": [smoke]})
    house.set("binary_sensor.rauch", "on")
    await house.tick()
    assert house.decision("küche") == expected
    assert house.conductor.safety_active == ("binary_sensor.rauch" if where == "home" else None)


SMOKE = {"entity": "binary_sensor.rauch", "states": ["on"], "home": 100, "away": None}


async def test_melder_faellt_im_alarm_aus(house):
    house.clock("23:30")
    house.set("person.anna", "home")
    house.set("binary_sensor.rauch", "on")
    await house.start(room("Küche"), options={"safety": [SMOKE]})
    house.set("binary_sensor.rauch", "unavailable")
    await house.tick(1300)
    assert house.decision("küche") == (100, "safety")
    # Ende durch den Melder selbst oder von Hand
    house.set("binary_sensor.rauch", "off")
    await house.tick()
    assert house.decision("küche") == (0, "schedule")
    house.set("binary_sensor.rauch", "on")
    await house.tick()
    house.set("binary_sensor.rauch", "unavailable")
    await house.tick()
    await house.call(DOMAIN, "resume")
    await house.tick()
    assert house.decision("küche") == (0, "schedule")


async def test_ausfall_selbst_als_ausloeser(house):
    house.clock("23:30")
    house.set("sensor.netz", "on")
    power = {"entity": "sensor.netz", "states": ["unavailable"], "home": 100, "away": 100}
    await house.start(room("Küche"), options={"safety": [power]})
    assert house.decision("küche") == (0, "schedule")
    house.set("sensor.netz", "unavailable")
    await house.tick()
    assert house.decision("küche") == (100, "safety")


@pytest.mark.parametrize(
    ("persons", "expected"),
    [
        ({}, 100),  # keine Personen angelegt
        ({"anna": ("unknown", ["device_tracker.a"])}, 100),
        ({"anna": ("unavailable", [])}, 100),
        ({"anna": ("not_home", ["device_tracker.a"]), "bert": ("unknown", ["device_tracker.b"])}, 100),
        ({"anna": ("not_home", ["device_tracker.a"]), "kind": ("unknown", [])}, 0),  # ohne Gerät: sagt nichts
    ],
)
async def test_wer_als_zu_hause_zaehlt(house, persons, expected):
    house.clock("23:30")
    for name, (state, trackers) in persons.items():
        house.set(f"person.{name}", state, device_trackers=trackers)
    house.set("binary_sensor.rauch", "on")
    await house.start(room("Küche"), options={"safety": [SMOKE], "vacation_after": 1})
    assert house.decision("küche")[0] == expected
    await house.tick(3700)
    assert house.conductor.vacation is (expected == 0)


async def test_frostschutz_ohne_temperatur(house):
    house.set("sensor.aussen", -5)
    house.set("binary_sensor.regen", "on")
    house.cover(position=30)
    await house.start(room("Küche"), options={"outdoor_temp": "sensor.aussen", "rain_sensor": "binary_sensor.regen"})
    house.set("binary_sensor.regen", "off")
    house.set("sensor.aussen", "unavailable")
    await house.tick(60)
    assert house.decision("küche") == (30, "frost")
    assert house.sent() == []


async def test_frostschutz(house):
    house.set("sensor.aussen", -1)
    house.set("binary_sensor.regen", "on")
    house.cover(position=30)
    await house.start(room("Küche"), options={"outdoor_temp": "sensor.aussen", "rain_sensor": "binary_sensor.regen"})
    assert house.decision("küche") == (30, "frost")
    assert house.sent() == []
    house.set("sensor.aussen", 2)
    await house.tick(60)
    assert house.sent() == [(100, ["cover.a"])]


WEATHER = {"rain_sensor": "sensor.regen", "wind_direction": "sensor.richtung", "wind_speed": "sensor.wind"}


@pytest.mark.parametrize(
    ("rain", "wind", "direction", "means", "expected", "why"),
    [
        (5, 20, 180, "tilted", (10, "rain_protection"), "blowing"),
        (1, 20, 180, "tilted", (100, "schedule"), "below"),  # gekippt erst ab mäßigem Regen
        (1, 20, 180, "open", (10, "rain_protection"), "blowing"),
        (5, 2, 180, "tilted", (100, "schedule"), "calm"),
        (5, 20, 0, "tilted", (100, "schedule"), "direction"),
        (0, 20, 180, "tilted", (100, "schedule"), "dry"),
        (5, "unavailable", 180, "tilted", (10, "rain_protection"), "nodata"),
    ],
)
async def test_regenschutz(house, rain, wind, direction, means, expected, why):
    house.set("sensor.regen", rain)
    house.set("sensor.wind", wind)
    house.set("sensor.richtung", direction)
    house.set("binary_sensor.f", "on")
    await house.start(room("Küche", direction="s", window_sensor="binary_sensor.f", window_means=means), options=WEATHER)
    assert house.decision("küche") == expected
    assert house.room("küche").rain_why["code"] == why


async def test_regenschutz_laeuft_nach(house):
    house.set("sensor.regen", 5)
    house.set("sensor.wind", 20)
    house.set("sensor.richtung", 180)
    house.set("binary_sensor.f", "on")
    await house.start(room("Küche", direction="s", window_sensor="binary_sensor.f"), options=WEATHER)
    house.set("sensor.richtung", 0)  # ein Ausreißer der Windfahne
    await house.tick(60)
    assert (house.decision("küche")[1], house.room("küche").rain_why["code"]) == ("rain_protection", "hold")
    await house.tick(301)
    assert house.decision("küche")[1] == "schedule"
    house.set("binary_sensor.f", "off")
    await house.tick()
    assert house.room("küche").rain_why["code"] == "closed"


async def test_sturm_hebt_nur_jalousien(house):
    house.clock("23:30")
    house.cover("cover.a", 0, device_class="blind")
    house.cover("cover.b", 0)
    house.set("sensor.boe", 10, unit_of_measurement="m/s")
    await house.start(room("Küche", covers=["cover.a", "cover.b"]), options={"wind_gust": "sensor.boe"})
    assert house.sent() == []
    house.set("sensor.boe", 9, unit_of_measurement="m/s")
    await house.tick()
    assert house.sent() == []
    house.set("sensor.boe", 20, unit_of_measurement="m/s")  # 72 km/h
    await house.tick()
    assert house.decision("küche") == (100, "wind_protection")
    assert house.sent() == [(100, ["cover.a"])]
    house.cover("cover.a", 100, device_class="blind")
    house.set("sensor.boe", 0, unit_of_measurement="m/s")
    await house.tick(601)
    assert house.decision("küche") == (0, "schedule")


async def test_lamellen_bei_hitze(house):
    house.forecast(30)
    house.cover("cover.a", 100, supported_features=SET_TILT)
    await house.start(room("Küche", direction="s"), data={"weather": "weather.home"}, options={"slat_tilt": 40})
    # die Jalousie fährt ganz runter und stellt die Lamellen schräg
    assert house.sent() == [(0, ["cover.a"])]
    assert house.sent("set_cover_tilt_position") == [(40, ["cover.a"])]
    house.cover("cover.a", 0, supported_features=SET_TILT)
    await house.tick(1300)
    assert house.sent("set_cover_tilt_position") == []  # unverändert, also nicht noch einmal


async def test_jalousie_folgt_dem_tagesablauf(house):
    house.cover("cover.a", 0, device_class="blind")
    await house.start(room("Küche"))
    assert house.sent("set_cover_tilt_position") == [(100, ["cover.a"])]


async def test_vorhang(house):
    house.clock("22:00")
    house.sun(-5)
    house.cover("cover.a", 100)
    house.cover("cover.b", 100, device_class="curtain")
    await house.start(room("Wohnen", covers=["cover.a", "cover.b"]))
    assert sorted(house.sent()) == [(0, ["cover.b"]), (25, ["cover.a"])]


async def test_urlaub_per_schalter(house):
    await house.start(room("Küche"))
    await house.call("switch", "turn_on", house.id("switch", "vacation"))
    await house.tick()
    position, reason = house.decision("küche")
    assert reason == "vacation"
    assert 90 <= position <= 100
    await house.call("switch", "turn_off", house.id("switch", "vacation"))
    await house.tick()
    assert house.decision("küche") == (100, "schedule")


async def test_urlaub_von_selbst(house):
    house.set("person.anna", "not_home")
    await house.start(room("Küche"), options={"vacation_after": 2})
    await house.tick(7100)
    assert not house.conductor.vacation
    await house.tick(200)
    assert house.conductor.vacation
    house.set("person.anna", "home")
    await house.tick(60)
    assert not house.conductor.vacation


async def test_urlaub_in_eckzimmer(house):
    """Der Rollladen mit eigener Richtung folgt dem Urlaubsversatz des Raums."""
    await house.start(room("Küche", cover_directions={"cover.a": 180}, positions={"day": 50}))
    await house.call("switch", "turn_on", house.id("switch", "vacation"))
    await house.tick(1300)
    position, reason = house.decision("küche")
    assert (reason, position == 50) == ("vacation", False)
    assert house.sent()[-1] == (position, ["cover.a"])


async def test_urlaub_uebersteht_neustart(hass, house):
    await house.start(room("Küche"))
    await house.call("switch", "turn_on", house.id("switch", "vacation"))
    await hass.config_entries.async_reload(house.entry.entry_id)
    await house.settle()
    assert house.state("switch", "vacation").state == "on"
    assert house.conductor.vacation_switch


async def test_situationen(house):
    house.set("media_player.tv", "on")
    house.set("binary_sensor.kino", "off")
    house.cover(position=60)
    tv = {"entity": "media_player.tv", "states": ["on"], "position": None}
    cinema = {"entity": "binary_sensor.kino", "states": ["on"], "position": 5}
    await house.start(room("Wohnen", situations=[cinema, tv]))
    assert house.decision("wohnen") == (60, "situation")  # halten
    assert house.state("sensor", "reason", "wohnen").attributes["situation"] == "media_player.tv"
    assert house.sent() == []
    house.set("binary_sensor.kino", "on")
    await house.tick(60)
    assert house.decision("wohnen") == (5, "situation")  # die erste gewinnt


@pytest.mark.parametrize(
    ("humidity", "expected"), [(75, ("high", "ventilate")), (50, ("medium", "ventilate")), (25, ("low", "ventilate"))]
)
async def test_raumklima(house, humidity, expected):
    house.set("sensor.innen", 20)
    house.set("sensor.feuchte", humidity)
    house.set("sensor.aussen", 0)
    house.set("sensor.aussenfeuchte", 60)
    await house.start(
        room("Bad", cooling_sensor="sensor.innen", humidity_sensor="sensor.feuchte"),
        options={"outdoor_temp": "sensor.aussen", "outdoor_humidity": "sensor.aussenfeuchte"},
    )
    mold, advice = house.state("sensor", "mold", "bad"), house.state("sensor", "ventilation", "bad")
    assert (mold.state, advice.state) == expected
    assert mold.attributes["humidity_cold_spot"] > 0
    assert advice.attributes["absolute_humidity"] > 0


async def test_raumklima_ohne_aussenwerte(house):
    house.set("sensor.innen", 20)
    house.set("sensor.feuchte", 75)
    await house.start(room("Bad", cooling_sensor="sensor.innen", humidity_sensor="sensor.feuchte"))
    assert house.state("sensor", "mold", "bad").state == "unavailable"
    assert house.state("sensor", "ventilation", "bad").state == "unavailable"
