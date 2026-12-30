"""Meldungen: Push, Durchsage, Reparaturen und die Warnung beim Verlassen."""

import pytest

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from .conftest import DOMAIN, room

DOOR = "binary_sensor.tuer"
WINDOW = "binary_sensor.fenster"


def texts(calls):
    return [c.data["message"] for c in calls]


def actions(call):
    return [a["action"] for a in call.data["data"].get("actions", [])]


async def press(house, action):
    """Knopf in der Meldung auf dem Handy."""
    house.hass.bus.async_fire("mobile_app_notification_action", {"action": action} if action else {})
    await house.tick()


# Rollladen nicht erreichbar


async def test_nicht_erreichbar(hass, house):
    messages = house.phone("person.anna", "AnnaHandy")
    house.cover(position=0)
    await house.start(room("Küche"))
    house.cover(position=100)
    await house.tick(130)
    house.set("cover.a", "unavailable", friendly_name="Rollo")
    await house.tick()
    await house.tick(850)
    assert messages == []
    await house.tick(60)
    assert texts(messages) == ["Küche: Rollo has been unreachable for 15 minutes."]
    assert actions(messages[0]) == ["FACO_MUTE_faco_cover.a"]
    assert ir.async_get(hass).async_get_issue(DOMAIN, "unreachable_cover.a")
    assert house.conductor.messages.unreachable == ["cover.a"]

    house.cover()
    await house.tick(60)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "unreachable_cover.a") is None
    assert house.conductor.messages.unreachable == []


async def test_heute_nicht_mehr_melden(house):
    messages = house.phone("person.anna", "AnnaHandy")
    await house.start(room("Küche", covers=["cover.weg"]))
    await press(house, "FACO_MUTE_faco_cover.weg")
    await house.tick(901)
    assert messages == []
    assert house.conductor.messages.unreachable == ["cover.weg"]  # bei den Reparaturen steht er trotzdem


async def test_alte_reparatur_verschwindet_beim_start(hass, house):
    for issue in ("unreachable_cover.alt", "anderes"):
        ir.async_create_issue(hass, DOMAIN, issue, is_fixable=False, severity=ir.IssueSeverity.WARNING, translation_key="unreachable")
    await house.start(room("Küche"), mode=None)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "unreachable_cover.alt") is None
    assert ir.async_get(hass).async_get_issue(DOMAIN, "anderes")


async def test_kaputtes_handy_haelt_nichts_auf(hass, house, caplog):
    house.phone("person.anna", "AnnaHandy")
    second = house.phone("person.bert", "BertHandy")

    async def broken(call):
        raise OSError

    hass.services.async_register("notify", "mobile_app_annahandy", broken)
    await house.start(room("Küche", covers=["cover.weg"]), mode="dry_run")
    await house.tick(901)
    assert len(second) == 1
    assert "Meldung an mobile_app_annahandy fehlgeschlagen" in caplog.text


# Handbetrieb


async def test_handbetrieb_mit_knopf(house):
    messages = house.phone("person.anna", "AnnaHandy")
    await house.start(room("Küche"), options={"notify_manual": True})
    house.cover(position=40)
    await house.tick()
    assert texts(messages) == ["Küche: manual mode until the next phase of the day."]
    await press(house, None)
    await press(house, "FACO_RESUME_anderer_raum")
    assert house.room("küche").manual == 40
    await press(house, actions(messages[0])[0])
    assert house.room("küche").manual is None


# Durchsagen


async def test_durchsage(hass, house):
    said = async_mock_service(hass, "notify", "send_message")
    hass.config.language = "de"
    await house.start(
        room("Küche"), room("Bad", covers=["cover.b"], speaker="notify.bad"), options={"announce_manual": True, "speaker": "notify.haus"}
    )
    house.cover("cover.b", 100)
    await house.tick()
    house.cover("cover.a", 40)
    house.cover("cover.b", 40)
    await house.tick()
    assert sorted((c.data["entity_id"], c.data["message"]) for c in said) == [
        ("notify.bad", "Bad: Handbetrieb bis zur nächsten Tagesphase."),
        ("notify.haus", "Küche: Handbetrieb bis zur nächsten Tagesphase."),
    ]


async def test_durchsage_schweigt_nachts_ausser_bei_sicherheit(hass, house):
    house.clock("23:30")
    house.cover(position=0)
    said = async_mock_service(hass, "notify", "send_message")
    push = house.phone("person.anna", "AnnaHandy")
    smoke = {"entity": "binary_sensor.rauch", "states": ["on"], "home": 100, "away": 100}
    await house.start(
        room("Küche"),
        options={"announce_manual": True, "announce_safety": True, "notify_safety": True, "speaker": "notify.haus", "safety": [smoke]},
    )
    house.cover(position=40)
    await house.tick()
    assert house.decision("küche") == (40, "manual")
    assert said == []
    house.set("binary_sensor.rauch", "on", friendly_name="Rauch")
    await house.tick()
    assert texts(said) == texts(push) == ["Safety: Rauch. The shutters move to 100 percent."]
    # dringend, und ohne „Heute nicht mehr melden“
    assert push[0].data["data"]["priority"] == "high"
    assert actions(push[0]) == []


async def test_stummer_lautsprecher(hass, house, caplog):
    async def broken(call):
        raise OSError

    hass.services.async_register("notify", "send_message", broken)
    await house.start(room("Küche"), options={"announce_manual": True, "speaker": "notify.haus"})
    house.cover(position=40)
    await house.tick()
    assert "Durchsage an notify.haus fehlgeschlagen" in caplog.text
    assert house.decision("küche") == (40, "manual")


async def test_durchsage_ohne_lautsprecher(hass, house):
    said = async_mock_service(hass, "notify", "send_message")
    await house.start(room("Küche"), options={"announce_manual": True})
    house.cover(position=40)
    await house.tick()
    assert said == []


# Wetter, Fenster, Alarm


async def test_regen_auf_offene_tuer(house):
    messages = house.phone("person.anna", "AnnaHandy")
    house.set("sensor.regen", 5)
    house.set(DOOR, "on", device_class="door")
    await house.start(room("Küche", window_sensor=DOOR), options={"rain_sensor": "sensor.regen", "notify_rain": True, "wind_min": 0})
    assert texts(messages) == ["Küche: rain on the open door."]
    assert house.decision("küche") == (100, "schedule")  # kein Regenspalt vor einer Tür
    await house.tick(60)
    assert len(messages) == 1
    house.set("sensor.regen", 0)
    await house.tick(901)
    house.set("sensor.regen", 5)
    await house.tick()
    assert len(messages) == 2  # neuer Regen, neue Meldung


@pytest.mark.parametrize(
    ("means", "outside", "inside", "after", "text"),
    [
        ("tilted", 3, 20, 905, "tilted for 15 minutes"),
        ("open", 3, 20, 605, "3 °C outside"),
        ("open", 33, 24, 5, "33 °C outside, 24 °C inside"),
        ("tilted", 15, 20, 3000, None),
    ],
)
async def test_hinweis_fenster(house, means, outside, inside, after, text):
    messages = house.phone("person.anna", "AnnaHandy")
    house.set(WINDOW, "on")
    house.set("sensor.aussen", outside)
    house.set("sensor.innen", inside)
    await house.start(
        room("Küche", window_sensor=WINDOW, window_means=means, cooling_sensor="sensor.innen"),
        options={"outdoor_temp": "sensor.aussen", "notify_window": True},
    )
    await house.tick(after)
    await house.tick(60)
    assert len(messages) == (1 if text else 0)
    if text:
        assert text in messages[0].data["message"]
        # nach dem Schließen zählt ein neues Öffnen neu
        house.set(WINDOW, "off")
        await house.tick()
        house.set(WINDOW, "on")
        await house.tick()
        await house.tick(after)
        assert len(messages) == 2


async def climate(house, inside, humidity, outside, outside_humidity, **data):
    for name, value in (("innen", inside), ("feuchte", humidity), ("aussen", outside), ("aussenfeuchte", outside_humidity)):
        house.set(f"sensor.{name}", value)
    await house.start(
        room("Bad", cooling_sensor="sensor.innen", humidity_sensor="sensor.feuchte", **data),
        options={"outdoor_temp": "sensor.aussen", "outdoor_humidity": "sensor.aussenfeuchte", "notify_climate": True},
    )


async def test_hinweis_feucht_und_schimmel(house):
    messages = house.phone("person.anna", "AnnaHandy")
    await climate(house, 20, 75, 0, 60)
    await house.tick(7205)
    assert [t for t in texts(messages) if "humidity for 2 hours" in t] and len(messages) == 1
    await house.tick(7200)
    await house.tick(7300)
    assert len(messages) == 2
    assert "risk of mould" in texts(messages)[1]
    # trocken geworden, am nächsten Tag beginnt alles neu
    house.set("sensor.feuchte", 40)
    await house.tick(60)
    house.clock("16 12:00")
    await house.tick()
    assert house.room("bad").hinted == set()
    assert house.room("bad").mold_high == 0


async def test_sensorausfall_ist_keine_schimmelzeit(house):
    messages = house.phone("person.anna", "AnnaHandy")
    await climate(house, 20, 75, 0, 60)
    await house.tick(60)
    house.set("sensor.feuchte", "unavailable")
    await house.tick(60)
    # keine Empfehlung aus alten Werten
    assert house.state("sensor", "mold", "bad").state == "unavailable"
    assert house.state("sensor", "ventilation", "bad").state == "unavailable"
    await house.tick(7 * 3600)
    house.set("sensor.feuchte", 75)
    await house.tick(60)
    assert messages == []
    assert house.state("sensor", "mold", "bad").state == "high"
    assert house.room("bad").mold_high < 200
    await house.tick(7205)  # gemessene Zeit zählt weiter
    assert ["humidity for 2 hours" in t for t in texts(messages)] == [True]


async def test_hinweis_schwuel(house):
    messages = house.phone("person.anna", "AnnaHandy")
    house.set(WINDOW, "on")
    await climate(house, 22, 60, 24, 90, window_sensor=WINDOW)
    assert texts(messages) == ["Bad: window open, but it is humid outside. Close the window."]


async def test_sicherheit_meldet_nach_speichern_nicht_erneut(hass, house):
    messages = house.phone("person.anna", "AnnaHandy")
    house.set("binary_sensor.rauch", "on")
    smoke = {"entity": "binary_sensor.rauch", "states": ["on"], "home": 100, "away": None}
    await house.start(room("Küche"), options={"safety": [smoke], "notify_safety": True})
    assert len(messages) == 1
    hass.config_entries.async_update_entry(house.entry, options={**house.entry.options, "rest_minutes": 5})
    await house.settle()
    await house.tick(60)
    assert len(messages) == 1


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("auto", ["Safety: Rauch. The shutters move to 0 percent."]),
        ("dry_run", ["Safety: Rauch. Dry run, the shutters do not move."]),
        ("off", []),
    ],
)
async def test_sicherheit_meldet_nur_fahrten_die_es_gibt(house, mode, expected):
    messages = house.phone("person.anna", "AnnaHandy")
    house.cover()
    smoke = {"entity": "binary_sensor.rauch", "states": ["on"], "home": 0, "away": 0}
    await house.start(room("Küche"), mode=mode, options={"safety": [smoke], "notify_safety": True})
    house.sent()
    house.set("binary_sensor.rauch", "on", friendly_name="Rauch")
    await house.tick()
    assert texts(messages) == expected
    assert bool(house.sent()) == (mode == "auto")


async def test_alarm_scharf_mit_offenem_fenster(house):
    messages = house.phone("person.anna", "AnnaHandy")
    house.set("alarm_control_panel.a", "disarmed")
    house.set(WINDOW, "on", friendly_name="Badfenster")
    await house.start(
        room("Bad", window_sensor=WINDOW), room("Küche"), options={"alarm_panel": "alarm_control_panel.a", "notify_alarm": True}
    )
    house.set("alarm_control_panel.a", "armed_away")
    await house.tick()
    assert texts(messages) == ["Alarm armed, still open: Badfenster."]
    await house.tick(60)
    assert len(messages) == 1
    house.set(WINDOW, "off")
    house.set("alarm_control_panel.a", "disarmed")
    await house.tick()
    house.set("alarm_control_panel.a", "armed_home")
    await house.tick()
    assert len(messages) == 1  # alles zu


# Beim Verlassen


@pytest.fixture
async def leaving(house):
    """Zwei Personen, eine offene Tür und ein offenes Fenster; Bert ist schon weg."""
    anna, bert = house.phone("person.anna", "AnnaHandy"), house.phone("person.bert", "BertHandy", "not_home")
    house.set(DOOR, "on", device_class="door", friendly_name="Haustür")
    house.set(WINDOW, "on", device_class="window", friendly_name="Fenster")
    await house.start(room("Küche"), mode="dry_run", options={"leave_contacts": [DOOR, WINDOW], "notify_unreachable": False})
    person = house.hass.states.get("person.anna")
    house.leave = lambda: house.set("person.anna", "not_home", **person.attributes)
    house.back = lambda: house.set("person.anna", "home", **person.attributes)
    return anna, bert


async def test_verlassen(house, leaving):
    anna, bert = leaving
    house.leave()
    await house.tick(100)
    assert anna == []  # vielleicht nur springendes GPS
    await house.tick(31)
    assert texts(anna) == ["Still open: Haustür, Fenster."]
    assert actions(anna[0]) == ["FACO_LEAVE_RETURN", "FACO_LEAVE_OK"]
    assert bert == []
    # ohne Antwort bekommen es die anderen, dann nur noch mit den Türen
    await house.tick(301)
    assert texts(bert) == ["Nobody is home and AnnaHandy did not respond. Haustür is still open."]
    # alles zu: die Meldungen verschwinden von den Handys
    house.set(DOOR, "off")
    house.set(WINDOW, "off")
    await house.tick(31)
    assert texts(anna)[-1] == texts(bert)[-1] == "clear_notification"
    assert house.conductor.leave.alert is None


@pytest.mark.parametrize("action", ["FACO_LEAVE_RETURN", "FACO_LEAVE_OK"])
async def test_verlassen_beantwortet(house, leaving, action):
    anna, bert = leaving
    house.leave()
    await house.tick(131)
    await press(house, "etwas_anderes")
    assert house.conductor.leave.alert
    await press(house, action)
    await house.tick(600)
    assert bert == []
    assert texts(anna)[-1] == "clear_notification"


async def test_verlassen_und_zurueck(house, leaving):
    anna, _ = leaving
    house.leave()
    await house.tick(60)
    house.back()
    await house.tick(200)
    assert anna == []


async def test_verlassen_wenn_noch_jemand_da_ist(house, leaving):
    anna, _ = leaving
    house.set("person.bert", "home")
    house.leave()
    await house.tick(300)
    assert anna == []


async def test_verlassen_uebersteht_speichern(hass, house, leaving):
    """Speichern lädt neu; die laufende Warnung darf dabei nicht verloren gehen."""
    anna, _ = leaving
    house.leave()
    await house.tick(60)
    hass.config_entries.async_update_entry(house.entry, options={**house.entry.options, "rest_minutes": 5})
    await house.settle()
    await house.tick(100)
    assert texts(anna) == ["Still open: Haustür, Fenster."]


async def test_verlassen_nicht_bei_verlorenem_ort(house, leaving):
    anna, _ = leaving
    attributes = house.hass.states.get("person.anna").attributes
    house.set("person.anna", "unknown", **attributes)
    await house.tick(300)
    assert anna == []  # das Handy meldet nichts, weg ist deshalb niemand
    house.leave()
    await house.tick(131)
    assert len(anna) == 1  # aber jetzt


async def test_verlassen_abgeschaltet(hass, house):
    anna = house.phone("person.anna", "AnnaHandy")
    house.set(DOOR, "on", device_class="door")
    await house.start(room("Küche"), options={"leave_contacts": [DOOR], "leave_enabled": False})
    house.set("person.anna", "not_home", **hass.states.get("person.anna").attributes)
    await house.tick(300)
    assert anna == []


async def test_handys_finden(hass, house):
    """Nur Handys der App, deren Meldedienst es gibt."""
    house.phone("person.anna", "AnnaHandy")
    entities, devices = er.async_get(hass), dr.async_get(hass)
    other = MockConfigEntry(domain="test")
    other.add_to_hass(hass)
    nameless = devices.async_get_or_create(config_entry_id=other.entry_id, identifiers={("test", "x")})
    silent = devices.async_get_or_create(config_entry_id=other.entry_id, identifiers={("test", "y")}, name="Ohne Dienst")
    trackers = ["device_tracker.annahandy", "device_tracker.gibt_es_nicht"]
    for name, platform, device in (("router", "unifi", silent), ("ohne", "mobile_app", None), ("namenlos", "mobile_app", nameless),
                                   ("stumm", "mobile_app", silent)):
        trackers.append(entities.async_get_or_create("device_tracker", platform, name, device_id=device and device.id).entity_id)
    house.set("person.anna", "home", device_trackers=trackers)
    await house.start(room("Küche"), mode=None)
    assert await house.conductor.leave.async_test("person.anna") == 1
