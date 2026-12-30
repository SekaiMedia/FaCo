"""Der Taktgeber: liest Sensoren, fragt die Entscheidungslogik und fährt gebündelt."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import timedelta
from typing import Any

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    BUNDLE_SECONDS,
    CONF_ADVANCED,
    CONF_ALARM_PANEL,
    CONF_COLD_BELOW,
    CONF_AREA,
    CONF_COOLING_ABOVE,
    CONF_COOLING_OUTSIDE,
    CONF_COOLING_SENSOR,
    CONF_COVER_DIRECTIONS,
    CONF_COVERS,
    CONF_DIRECTION,
    CONF_DOOR,
    CONF_DIRECTION_DEG,
    CONF_HOT_TEMPERATURE,
    CONF_HUMIDITY_SENSOR,
    CONF_INSULATION,
    CONF_LUX_BRIGHT,
    CONF_LUX_DARK,
    CONF_LUX_SENSOR,
    CONF_NIGHT_END,
    CONF_NIGHT_START,
    CONF_OUTDOOR_HUMIDITY,
    CONF_OUTDOOR_TEMP,
    CONF_POSITIONS,
    CONF_RAIN_LEVEL,
    CONF_RAIN_MIN,
    CONF_RAIN_SENSOR,
    CONF_SLAT_TILT,
    CONF_VACATION_AFTER,
    CONF_WIND_DIRECTION,
    CONF_WIND_GUST,
    CONF_WIND_LIMIT,
    CONF_WIND_MIN,
    CONF_WIND_SPEED,
    CONF_REST_MINUTES,
    CONF_SAFETY,
    CONF_SLEEP_PAUSE_END,
    CONF_SLEEP_PAUSE_START,
    CONF_SLEEP_SENSOR,
    CONF_SLEEP_WAKE_MINUTES,
    CONF_SITUATIONS,
    CONF_SLEEP_WATTS,
    CONF_SPEAKER,
    CONF_WAKE_LEAD,
    CONF_WAKE_SENSOR,
    CONF_WAKE_WAIT,
    CONF_WEATHER,
    CONF_WINDOW_MEANS,
    CONF_WALL_SENSOR,
    CONF_WINDOW_SENSOR,
    CONF_WINDOW_TILT,
    DEFAULT_POSITIONS,
    DEFAULTS,
    DEFAULT_COOLING_ABOVE,
    DEFAULT_INSULATION,
    DEFAULT_SLEEP_WATTS,
    EVALUATE_INTERVAL_SECONDS,
    FORECAST_INTERVAL_MINUTES,
    MODE_AUTO,
    MODE_DRY_RUN,
    MODE_OFF,
    DOMAIN,
    SUBENTRY_ROOM,
)
from .engine import (
    DIRECTIONS,
    LOST,
    CommandLog,
    DayLog,
    Decision,
    House,
    LuxFilter,
    Phase,
    Positions,
    Reason,
    RoomConfig,
    RoomState,
    Window,
    away,
    batch,
    blind_tilt,
    curtain_position,
    decide,
    direction_range,
    may_move,
    frost_step,
    contact_step,
    heating_paused,
    gloomy_phase,
    lagged_phase,
    open_since_step,
    mold_risk,
    next_change,
    phase_for,
    rain_at_least,
    rain_in_step,
    rain_in_why,
    rain_min,
    rain_protect,
    raining,
    safety_trigger,
    situation_hold,
    stand_still,
    tilt_due,
    to_metric,
    sleep_on,
    still_asleep,
    wake_phase,
    vacation_offset,
    ventilation,
    absolute_humidity,
    vacation_position,
    wake_until,
    warm_step,
    wet,
    window_hint,
    window_state,
    wind_step,
)
from .leave import LeaveWatcher, owner
from .messages import Messages

_LOGGER = logging.getLogger(__name__)
SUN = "sun.sun"
# Speichern im Panel lädt die Integration neu. Was der Takt sich gemerkt hat, soll das überstehen:
# sonst endet der Handbetrieb, ein gefrorener Rollladen fährt, ein geweckter Raum schließt wieder.
KEEP_HOUSE = ("phase", "shown_phase", "_phase_changed", "frost", "_last_rain", "_last_heavy", "wind", "_last_strong",
              "_away_since", "_log", "_tilt_sent", "_armed", "external_alarm", "daylog", "rainlog", "_safety_trigger",
              "_safety_states", "_high", "_loaded")
KEEP_ROOM = ("manual", "manual_hold", "last_auto_move", "woken_until", "rain_warned", "last_rain_in", "vacation_phase", "warm",
             "last_asleep", "situation", "held", "contacts", "window_since", "heating_pause",
             "hinted", "humid_for", "mold_high", "mold_day")


def daylog_store(hass: HomeAssistant, entry_id: str, kind: str = "daylight") -> Store:
    """Ablage einer Kurve (Tageslicht, Regen und Wind) oder des Merkzustands („state“): übersteht einen
    Neustart, auch wenn der Recorder die Sensoren nicht aufzeichnet.

    Eine Instanz je Eintrag und Kurve über alle Neuladen hinweg: Löschen beim Entfernen erreicht so auch ein
    noch ausstehendes Schreiben, das sonst die Datei gleich wieder anlegte.
    """
    stores = hass.data.setdefault(DOMAIN, {}).setdefault("daylog_stores", {})
    if (entry_id, kind) not in stores:
        stores[(entry_id, kind)] = Store(hass, 1, f"{DOMAIN}.{kind}.{entry_id}")
    return stores[(entry_id, kind)]


HUMID_ABOVE = 65
HUMID_AFTER = 7200
MOLD_AFTER = 6 * 3600


def _wake_end(now: Any) -> float:
    """Bis wann ein geweckter Raum wach bleibt: mittags, am Nachmittag eine Stunde."""
    noon = now.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()
    return noon if now.timestamp() < noon else now.timestamp() + 3600


def _hours(value: str | None) -> float | None:
    if not value:
        return None
    h, m, *_ = (int(x) for x in value.split(":"))
    return h + m / 60


@dataclass
class Room:
    subentry_id: str
    name: str
    area: str | None
    cfg: RoomConfig
    covers: list[str]
    window_sensor: str | None
    window_means: Window
    sleep_sensor: str | None
    tilt_sensor: str | None = None
    humidity_sensor: str | None = None
    wall_sensor: str | None = None
    insulation: float = DEFAULT_INSULATION
    contacts: dict[str, tuple[str | None, float]] = field(default_factory=dict)  # letzter Stand je Kontakt, wann gemeldet
    window_since: float | None = None  # seit wann das Fenster offen ist, für die Hinweise
    heating_pause: bool = False  # Fenster lange genug offen: Heizautomationen fragen das ab
    hinted: set[str] = field(default_factory=set)  # schon gegebene Hinweise, bis das Fenster wieder zu ist
    humid_for: float = 0  # Sekunden über 65 % Feuchte am Stück, Ausfälle des Sensors zählen nicht mit
    mold_high: float = 0  # Sekunden mit hohem Schimmelrisiko heute
    mold_day: Any = None
    climate_at: float | None = None  # letzte vollständige Messung
    advice: str | None = None  # Lüftungsempfehlung
    humidity_after: float | None = None
    absolute: float | None = None
    mold: str | None = None
    humidity_spot: float | None = None
    wake_delay: float = 0
    sleep_watts: float | None = None  # gesetzt, wenn der Schlaf-Geber ein Leistungssensor ist
    last_asleep: float | None = None
    situations: list[dict[str, Any]] = field(default_factory=list)
    situation: str | None = None  # aktive Situation
    held: int | None = None  # Position beim Beginn der Situation
    cooling_sensor: str | None = None
    cooling_above: float = DEFAULT_COOLING_ABOVE
    cooling_outside: bool = False  # nur offen lassen, wenn es draußen kühler ist
    warm: bool = False
    cover_azimuth: dict[str, tuple[float, float]] = field(default_factory=dict)  # Eckzimmer
    facing: float | None = None  # Blickrichtung des Fensters in Grad, für Regen
    rain_warned: bool = False  # Regen auf offene Tür schon gemeldet
    last_rain_in: float | None = None  # zuletzt „Regen weht herein“, für den Nachlauf
    rain_why: dict[str, Any] | None = None  # warum Regenschutz oder nicht, für den Satz im Panel
    door: bool | None = None  # Tür mit Aussperrschutz; None: nach der Geräteklasse des Kontakts
    vacation_phase: Phase | None = None
    wake_sensor: str | None = None
    wake_lead: float = 0
    wake_wait: bool = False  # im Dunkeln erst bei Helligkeit öffnen
    woken_until: float | None = None
    speaker: str | None = None  # Lautsprecher für Durchsagen
    decision: Decision | None = None
    state: RoomState | None = None
    manual: int | None = None
    manual_hold: bool = False  # von Hand bewegt: alles so lassen; über eine Gruppe: hinfahren
    wake_owner: str | None = None  # Person, zu deren Handy der Wecker gehört
    last_auto_move: float | None = None


class Conductor:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        house = {**DEFAULTS, **entry.data, **entry.options}
        self.house = house
        self.mode = MODE_DRY_RUN
        self.phase: Phase | None = None
        self.shown_phase: Phase | None = None  # für die Anzeige: nennt den dunklen Tag beim Namen
        self._defaults = {**DEFAULT_POSITIONS, **house.get(CONF_POSITIONS, {})}
        self._night = (_hours(house[CONF_NIGHT_START]), _hours(house[CONF_NIGHT_END]))
        self._lux = LuxFilter(house[CONF_LUX_DARK], house[CONF_LUX_BRIGHT])
        self.daylog = DayLog()
        self._daylog_store = daylog_store(hass, entry.entry_id)
        # Regen, Wind und geschützte Räume je Minute; Regen in mm/h braucht zwei Nachkommastellen
        self.rainlog = DayLog(digits=2)
        self._rainlog_store = daylog_store(hass, entry.entry_id, "rain")
        self.rain_min = rain_min(house.get(CONF_RAIN_MIN), house[CONF_RAIN_LEVEL])
        self.rain_now: dict[str, float | None] = {}
        self.frost = False
        # shortcut: Regen nur seit dem Start gemerkt; nach einem Neustart greift Frostschutz erst beim nächsten Regen
        self._last_rain: float | None = None
        self._safety_trigger: str | None = None
        self._safety_states: dict[str, str] = {}  # letzter echter Zustand je Auslöser
        self._last_heavy: float | None = None  # letzter Regen ab der gewählten Stufe
        self.wind = False
        self._last_strong: float | None = None
        self._tilt_sent: dict[str, int] = {}
        self.vacation_switch = False
        self.vacation = False
        self._away_since: float | None = None
        self._phase_changed = 0.0
        self._lock = asyncio.Lock()
        self._snapshot: Any = None
        self._high: tuple[Any, str, float] | None = None  # Höchstwert: Tag, Wetter-Entität, °C
        # Handbetrieb und Alarm überstehen einen Neustart von Home Assistant
        self._state_store = daylog_store(hass, entry.entry_id, "state")
        self._saved: dict[str, Any] | None = None
        self._loaded = False
        self._stopped = False
        self._forecast_failed = False  # schon im Protokoll gemeldet
        self._log = CommandLog()
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._pending: CALLBACK_TYPE | None = None
        self.safety = list(house[CONF_SAFETY])
        self.leave = LeaveWatcher(hass, house, lambda: self.mode != MODE_OFF)
        self._armed = False
        self.hub_id: str | None = None  # Geräte-id des Hausgeräts, für via_device_id
        self.external_alarm: int | None = None  # Aktion facade_conductor.alarm
        self.messages = Messages(hass, house, lambda: self.leave.persons, self._resume, self._quiet)
        self.rooms = [
            self._room(sub.subentry_id, sub.title, dict(sub.data))
            for sub in entry.subentries.values()
            if sub.subentry_type == SUBENTRY_ROOM
        ]
        if kept := hass.data.get(DOMAIN, {}).pop("kept", None):
            for name in KEEP_HOUSE:
                setattr(self, name, kept["house"][name])
            for room in self.rooms:
                for name, value in kept["rooms"].get(room.subentry_id, {}).items():
                    setattr(room, name, value)
            self.messages.restore(kept["messages"])
            self.leave.alert = kept["leave"]

    def _room(self, subentry_id: str, name: str, data: dict[str, Any]) -> Room:
        overrides = {k: v for k, v in data.get(CONF_POSITIONS, {}).items() if v is not None}
        pos = {k: None if v is None else int(v) for k, v in {**self._defaults, **overrides}.items()}
        adv = data.get(CONF_ADVANCED, {})
        pause = (_hours(adv.get(CONF_SLEEP_PAUSE_START)), _hours(adv.get(CONF_SLEEP_PAUSE_END)))
        direction = data.get(CONF_DIRECTION, "none")
        cfg = RoomConfig(
            positions=Positions(**pos),
            sun_azimuth=direction_range(data[CONF_DIRECTION_DEG])
            if data.get(CONF_DIRECTION_DEG) is not None
            else None if direction == "none" else direction_range(direction),
            sleep_pause=pause if None not in pause else None,
        )
        return Room(
            subentry_id=subentry_id,
            name=name,
            area=data.get(CONF_AREA),
            cfg=cfg,
            covers=list(data[CONF_COVERS]),
            window_sensor=data.get(CONF_WINDOW_SENSOR),
            tilt_sensor=data.get(CONF_WINDOW_TILT),
            humidity_sensor=data.get(CONF_HUMIDITY_SENSOR),
            wall_sensor=data.get(CONF_WALL_SENSOR),
            insulation=float(data.get(CONF_INSULATION) or DEFAULT_INSULATION),
            window_means=Window.OPEN if data.get(CONF_WINDOW_MEANS) == "open" else Window.TILTED,
            sleep_sensor=data.get(CONF_SLEEP_SENSOR),
            situations=list(data.get(CONF_SITUATIONS) or []),
            cooling_sensor=data.get(CONF_COOLING_SENSOR),
            wake_sensor=data.get(CONF_WAKE_SENSOR),
            wake_lead=float(data.get(CONF_WAKE_LEAD) or 0) * 60,
            wake_wait=bool(data.get(CONF_WAKE_WAIT)),
            cooling_above=float(data.get(CONF_COOLING_ABOVE) or DEFAULT_COOLING_ABOVE),
            cooling_outside=bool(data.get(CONF_COOLING_OUTSIDE)),
            cover_azimuth={c: direction_range(d) for c, d in (data.get(CONF_COVER_DIRECTIONS) or {}).items()},
            facing=float(data[CONF_DIRECTION_DEG])
            if data.get(CONF_DIRECTION_DEG) is not None
            else DIRECTIONS.get(direction),
            speaker=data.get(CONF_SPEAKER),
            door=data.get(CONF_DOOR),
            wake_delay=float(data.get(CONF_SLEEP_WAKE_MINUTES) or 0) * 60,
            sleep_watts=float(data.get(CONF_SLEEP_WATTS) or DEFAULT_SLEEP_WATTS)
            if (data.get(CONF_SLEEP_SENSOR) or "").startswith("sensor.")
            else None,
        )

    # Lebenszyklus

    async def async_start(self) -> None:
        # nur einmal von der Platte: ein Neuladen bringt das Protokoll im Speicher mit, samt diesem Merker.
        # Ein Neuladen noch vor dem Start reicht ein ungeladenes weiter, dann lädt der Nachfolger.
        if not self.daylog.loaded:
            if data := await self._daylog_store.async_load():
                self.daylog.load(data, dt_util.utcnow().timestamp())
            self.daylog.loaded = True
        if not self.rainlog.loaded:
            if data := await self._rainlog_store.async_load():
                self.rainlog.load(data, dt_util.utcnow().timestamp())
            self.rainlog.loaded = True
        if not self._loaded:
            if data := await self._state_store.async_load():
                self._recall(data)
            self._loaded = True
        if self._stopped:  # während des Lesens neu geladen: der Nachfolger übernimmt
            return
        self._log.settled.clear()
        # Personen zählen für „jemand zu Hause“ bei der Sicherheit
        watched = [SUN, *(t["entity"] for t in self.safety), *(self.leave.persons if self.safety else [])]
        weather = (CONF_LUX_SENSOR, CONF_OUTDOOR_TEMP, CONF_RAIN_SENSOR, CONF_WIND_DIRECTION, CONF_WIND_SPEED, CONF_WIND_GUST)
        watched += [e for e in (self.house.get(k) for k in weather) if e]
        for room in self.rooms:
            watched += room.covers
            watched += [
                e
                for e in (room.window_sensor, room.tilt_sensor, room.sleep_sensor, room.cooling_sensor, room.wake_sensor)
                if e
            ]
            watched += [s["entity"] for s in room.situations]
        if alarm := self.house.get(CONF_ALARM_PANEL):
            watched.append(alarm)
        # Messwerte, die sich ständig ändern, liest der Minutentakt; sie lösen keine eigene Rechnung aus
        self._slow = {e for e in (self.house.get(k) for k in weather) if e and e != self.house.get(CONF_RAIN_SENSOR)}
        self._slow |= {e for r in self.rooms for e in (r.cooling_sensor, r.sleep_sensor) if e and e.startswith("sensor.")}
        # Feuchte und Wand ändern sich langsam und lösen nichts aus; der Minutentakt liest sie
        if humidity := self.house.get(CONF_OUTDOOR_HUMIDITY):
            self._slow.add(humidity)
        for room in self.rooms:
            room.wake_owner = owner(self.hass, room.wake_sensor) if room.wake_sensor else None
        self._unsubs.append(async_track_state_change_event(self.hass, watched, self._on_state))
        self._unsubs.append(
            async_track_time_interval(self.hass, self._on_interval, timedelta(seconds=EVALUATE_INTERVAL_SECONDS))
        )
        self._unsubs.append(
            async_track_time_interval(self.hass, self._refresh_forecast, timedelta(minutes=FORECAST_INTERVAL_MINUTES))
        )
        await self.leave.async_start()
        self.messages.async_start()
        await self._refresh_forecast()
        await self.async_evaluate()

    def _recall(self, data: dict[str, Any]) -> None:
        """Stand vor dem Neustart. Die Phase gehört dazu: hat sie inzwischen gewechselt, endet der Handbetrieb.

        shortcut: ein Neustart erst am nächsten Tag in derselben Phase gilt als derselbe Tag.
        """
        self.phase = Phase(data["phase"])
        if self.external_alarm is None:
            self.external_alarm = data["alarm"]
        for room in self.rooms:
            if self.mode == MODE_AUTO and room.manual is None and room.subentry_id in data["manual"]:
                room.manual, room.manual_hold = data["manual"][room.subentry_id]

    def _remember(self) -> None:
        state = {
            "phase": self.phase.value,
            "alarm": self.external_alarm,
            "manual": {r.subentry_id: [r.manual, r.manual_hold] for r in self.rooms if r.manual is not None},
        }
        if state != self._saved:
            self._saved = state
            self._state_store.async_delay_save(lambda: state, 5)

    @callback
    def async_stop(self) -> None:
        self._stopped = True
        self.hass.data.setdefault(DOMAIN, {})["kept"] = {
            "house": {name: getattr(self, name) for name in KEEP_HOUSE},
            "rooms": {r.subentry_id: {name: getattr(r, name) for name in KEEP_ROOM} for r in self.rooms},
            "messages": self.messages.kept(),
            "leave": self.leave.alert,
        }
        self.leave.async_stop()
        self.messages.async_stop()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._pending:
            self._pending()
            self._pending = None

    @callback
    def add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def set_mode(self, mode: str) -> None:
        self.mode = mode
        if mode != MODE_AUTO:
            for room in self.rooms:
                room.manual = None
        self._schedule()

    @callback
    def set_manual(self, room: Room, on: bool) -> None:
        """Handbetrieb von außen: an hält die jetzige Position, aus gibt den Raum der Automatik zurück."""
        if on:
            positions = self._current(room)
            room.manual = round(sum(positions.values()) / len(positions)) if positions else None
            room.manual_hold = True
        else:
            room.manual = None
        self._schedule()

    @callback
    def set_vacation(self, on: bool) -> None:
        self.vacation_switch = on
        self._schedule()

    @callback
    def async_service(self, service: str, data: dict[str, Any]) -> None:
        """Aktionen für andere Automationen; ohne Entitäten gilt eine Aktion für alle Räume."""
        ent_reg = er.async_get(self.hass)
        by_id = {r.subentry_id: r for r in self.rooms}
        chosen = {i: by_id.get(e.config_subentry_id) if (e := ent_reg.async_get(i)) else None for i in data.get("entity_id", [])}
        # vor jeder Änderung: ein Tippfehler darf nicht das ganze Haus treffen
        if unknown := [i for i, room in chosen.items() if room is None]:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_a_room",
                translation_placeholders={"entities": ", ".join(unknown)},
            )
        rooms = [r for r in self.rooms if not chosen or r in chosen.values()]
        if service == "alarm":
            self.external_alarm = data.get("position")
        for room in rooms:
            if service in ("pause", "resume"):
                self.set_manual(room, service == "pause")
            elif service == "wake":
                room.woken_until = _wake_end(dt_util.now())
        if service == "resume" and not chosen:
            self.external_alarm = None
            self._safety_states.clear()  # auch ein ausgefallener Melder hält den Alarm dann nicht mehr
        self._schedule()

    @property
    def safety_active(self) -> str | None:
        """Was gerade die Sicherheit auslöst: der Auslöser, „alarm“ für die Aktion, sonst nichts."""
        return self._safety_trigger or ("alarm" if self.external_alarm is not None else None)

    def next_move(self, room: Room) -> tuple[Any, int]:
        """Nächste feste Fahrt des Raums: Uhrzeit und Ziel."""
        now = dt_util.now().replace(second=0, microsecond=0)
        ahead, phase = next_change(now.hour + now.minute / 60, *self._night)
        position = room.cfg.positions.night if phase is Phase.NIGHT else room.cfg.positions.day
        return now + timedelta(minutes=round(ahead * 60)), position

    @callback
    def _resume(self, subentry_id: str) -> None:
        for room in self.rooms:
            if room.subentry_id == subentry_id:
                self.set_manual(room, False)

    async def async_command(self, rooms: list[Room], position: int) -> None:
        """Fahrbefehl über eine Gruppe. In der Automatik gehen die Räume in Handbetrieb und fahren im Takt,
        sonst fährt der Befehl direkt, weil FaCo dann selbst nichts bewegt."""
        if self.mode == MODE_AUTO:
            for room in rooms:
                room.manual, room.manual_hold = position, False
            self._schedule()
            return
        covers = [c for room in rooms for c in room.covers]
        if covers:
            await self.hass.services.async_call(
                "cover", "set_cover_position", {"position": position}, target={"entity_id": covers}, blocking=False
            )

    # Eingänge

    @callback
    def _on_state(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        if entity_id == self.house.get(CONF_WIND_GUST) and not self.wind:
            # Böen ändern sich ständig; neu gerechnet wird nur, wenn gerade ein Sturm beginnt
            storm, self._last_strong = wind_step(
                self._last_strong, self._value(entity_id), float(self.house[CONF_WIND_LIMIT]), time.monotonic()
            )
            if storm:
                self._schedule()
            return
        if entity_id in self._slow:
            return
        if entity_id.startswith("cover."):
            old, new = event.data["old_state"], event.data["new_state"]
            moved = self._log.is_manual(entity_id, _position(old), _position(new), time.monotonic())
            # Im Probelauf fährt FaCo nie selbst, jede Fahrt käme von alten Automationen und wäre kein Handbetrieb
            if moved and self.mode == MODE_AUTO:
                for room in self.rooms:
                    if entity_id in room.covers:
                        if room.manual is None:
                            self._task(self.messages.async_manual(room))
                        room.manual, room.manual_hold = _position(new), True
        self._schedule()

    @callback
    def _schedule(self) -> None:
        """Ereignisse kurz sammeln, damit gleichzeitige Änderungen eine Entscheidung ergeben."""
        # vor dem Start nicht: dann fehlen beim Hochfahren noch Sensoren, ein offenes Fenster sähe zu aus
        if self._pending is None and self._unsubs:
            self._pending = async_call_later(self.hass, BUNDLE_SECONDS, self._on_tick)

    async def _on_tick(self, _now: Any = None) -> None:
        self._pending = None
        await self.async_evaluate()

    async def _on_interval(self, _now: Any = None) -> None:
        await self.async_evaluate()
        if self._forecast_failed:
            await self._refresh_forecast()

    @property
    def hot(self) -> bool:
        """Heißer Tag? Es zählt die letzte gelesene Vorhersage von heute, auch wenn eine spätere Abfrage scheitert."""
        return (
            self._high is not None
            and self._high[:2] == (dt_util.now().date(), self.house.get(CONF_WEATHER))
            and self._high[2] > float(self.house[CONF_HOT_TEMPERATURE])
        )

    @callback
    def _task(self, coro: Any) -> None:
        """Meldungen im Hintergrund, beim Entladen mit beendet."""
        self.entry.async_create_background_task(self.hass, coro, "facade_conductor_message")

    async def _refresh_forecast(self, _now: Any = None) -> None:
        weather = self.house.get(CONF_WEATHER)
        if not weather:
            return
        try:
            response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"type": "daily"},
                target={"entity_id": weather},
                blocking=True,
                return_response=True,
            )
            high = response[weather]["forecast"][0]["temperature"]
            state = self.hass.states.get(weather)
            unit = state.attributes.get("temperature_unit") if state else None
            self._high = (dt_util.now().date(), weather, float(to_metric(high, unit)))
            if self._forecast_failed:
                self._forecast_failed = False
                _LOGGER.info("Wetterprognose von %s wieder lesbar", weather)
        except Exception:  # noqa: BLE001 - weiterlaufen, der Minutentakt fragt erneut
            if not self._forecast_failed:  # jede Minute dieselbe Zeile hülfe niemandem
                self._forecast_failed = True
                _LOGGER.warning("Wetterprognose von %s nicht lesbar, neuer Versuch jede Minute", weather)

    def _dark(self) -> bool:
        if lux := self.house.get(CONF_LUX_SENSOR):
            state = self.hass.states.get(lux)
            try:
                value = float(state.state)
                dark = self._lux.update(value, time.monotonic())
            except (AttributeError, ValueError):
                pass  # Sensor fehlt: Sonnenstand nehmen
            else:
                self.daylog.add(dt_util.utcnow().timestamp(), value, self._lux.mean)
                self._save_log(self.daylog, self._daylog_store)
                return dark
        sun = self.hass.states.get(SUN)
        return sun is not None and sun.state == "below_horizon"

    def _save_log(self, log: DayLog, store: Store) -> None:
        # höchstens alle 10 Minuten sofort schreiben; ein sauberes Beenden schreibt Home Assistant ohnehin
        if log.loaded and log.save_due(dt_util.utcnow().timestamp()):
            store.async_delay_save(log.dump)

    def _window(self, room: Room, stamp: float) -> Window:
        room.contacts = {
            e: contact_step(self._value(e), room.contacts.get(e), stamp) for e in (room.window_sensor, room.tilt_sensor) if e
        }
        contact, tilt = (room.contacts[e][0] if e else None for e in (room.window_sensor, room.tilt_sensor))
        return window_state(contact, tilt, room.window_means)

    def _number(self, entity_id: str | None) -> float | None:
        try:
            return float(self._value(entity_id))
        except (TypeError, ValueError):
            return None

    def _asleep(self, room: Room) -> bool:
        state = self.hass.states.get(room.sleep_sensor) if room.sleep_sensor else None
        on = sleep_on(state.state if state else None, room.sleep_watts)
        # Aufstehpause selbst mitzählen: ein Leistungssensor ändert seinen Wert ständig,
        # sein last_changed sagt nichts darüber, seit wann niemand mehr schläft
        now = time.monotonic()
        if on:
            room.last_asleep = now
        off_for = None if on or room.last_asleep is None else now - room.last_asleep
        return still_asleep(on, off_for, room.wake_delay)

    def _alarm(self, room: Room) -> float | None:
        """Weckzeit als Zeitstempel: Handy-Sensor mit Datum oder Datum-Zeit-Helfer, auch nur mit Uhrzeit."""
        state = self.hass.states.get(room.wake_sensor) if room.wake_sensor else None
        if state is None:
            return None
        # der Wecker vom Handy einer Person zählt nur, wenn sie zu Hause ist
        if room.wake_owner and away(self._value(room.wake_owner)):
            return None
        value = dt_util.parse_datetime(state.state)
        if value is None and (clock := dt_util.parse_time(state.state)):
            value = dt_util.now().replace(hour=clock.hour, minute=clock.minute, second=clock.second, microsecond=0)
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=dt_util.get_default_time_zone())
        return value.timestamp()

    def _quiet(self) -> bool:
        """Keine Durchsagen nachts und solange in einem Raum jemand schläft."""
        return self.phase is Phase.NIGHT or any(r.state is not None and r.state.asleep for r in self.rooms)

    def _blind(self, entity_id: str) -> bool:
        """Jalousie oder Raffstore: eigene Geräteart oder Lamellen, die sich stellen lassen."""
        state = self.hass.states.get(entity_id)
        if state is None:
            return False
        return state.attributes.get("device_class") == "blind" or bool(
            int(state.attributes.get("supported_features") or 0) & CoverEntityFeature.SET_TILT_POSITION
        )

    def _door(self, room: Room) -> bool:
        if room.door is not None:
            return room.door
        state = self.hass.states.get(room.window_sensor) if room.window_sensor else None
        return state is not None and state.attributes.get("device_class") in ("door", "garage_door")

    def _curtain(self, entity_id: str) -> bool:
        state = self.hass.states.get(entity_id)
        return state is not None and state.attributes.get("device_class") == "curtain"

    def _value(self, entity_id: str | None) -> str | None:
        """Zustand einer Entität, Messwerte in °C, km/h und mm/h."""
        state = self.hass.states.get(entity_id) if entity_id else None
        return to_metric(state.state, state.attributes.get("unit_of_measurement")) if state else None

    def _warm(self, room: Room) -> bool:
        room.warm = warm_step(
            self._value(room.cooling_sensor),
            room.cooling_above,
            room.warm,
            self._value(self.house.get(CONF_OUTDOOR_TEMP)),
            room.cooling_outside,
        )
        return room.warm

    def _current(self, room: Room) -> dict[str, int]:
        return {c: p for c in room.covers if (p := _position(self.hass.states.get(c))) is not None}

    # Entscheidung

    async def async_evaluate(self) -> None:
        # Takt und gebündelte Ereignisse dürfen sich nicht überholen
        async with self._lock:
            # nach dem Neuladen fährt nur noch der Nachfolger, sonst käme die alte Einstellung hinterher
            if not self._stopped:
                await self._evaluate()

    async def _evaluate(self) -> None:
        now = dt_util.now()
        hour = now.hour + now.minute / 60
        dark = self._dark()
        phase = phase_for(hour, *self._night, dark=dark)
        sun = self.hass.states.get(SUN)
        azimuth = sun.attributes.get("azimuth") if sun else None
        elevation = sun.attributes.get("elevation") if sun else None
        shown = gloomy_phase(phase, elevation)
        if shown != self.shown_phase:
            # für die Kurve: am Licht liegt nur, was mit dem Tag zu tun hat; Nacht und Abend kommen nach der Uhr oder Sonne
            pair = (shown, self.shown_phase)
            cause = "start" if self.shown_phase is None else "light" if Phase.DAY in pair and Phase.NIGHT not in pair else "time"
            self.daylog.phase(now.timestamp(), shown.value, cause)
            self._save_log(self.daylog, self._daylog_store)
            self.shown_phase = shown
        if phase != self.phase:
            # neue Tagesphase beendet den Handbetrieb; dunkler Tag und Dämmerung zählen hier als eine
            for room in self.rooms:
                room.manual = None
            self.phase = phase
            self._phase_changed = time.monotonic()
        house = House(phase, hour, hot=self.hot, sun_azimuth=azimuth)

        for trigger in self.safety:
            st = self.hass.states.get(trigger["entity"])
            # Fällt ein Melder aus, etwa im Feuer, gilt sein letzter Zustand weiter. Wer den Ausfall selbst als
            # Auslöser eingetragen hat, bekommt ihn.
            if st and (st.state not in LOST or st.state in trigger["states"]):
                self._safety_states[trigger["entity"]] = st.state
        found = safety_trigger(self.safety, self._safety_states, self.leave.anyone_home())
        safety = found[1] if found else self.external_alarm
        stamp = time.monotonic()
        if found and found[0] != self._safety_trigger and self.mode != MODE_OFF:
            self._task(self.messages.async_safety(*found, moves=self.mode == MODE_AUTO))
        self._safety_trigger = found[0] if found else None
        if raining(self._value(self.house.get(CONF_RAIN_SENSOR))):
            self._last_rain = stamp
        self.frost = frost_step(self.frost, self._value(self.house.get(CONF_OUTDOOR_TEMP)), self._last_rain, stamp)
        if rain_at_least(self._value(self.house.get(CONF_RAIN_SENSOR)), self.rain_min):
            self._last_heavy = stamp
        light_wet, level_wet = wet(self._last_rain, stamp), wet(self._last_heavy, stamp)
        outside_t = self._number(self.house.get(CONF_OUTDOOR_TEMP))
        outside_rh = self._number(self.house.get(CONF_OUTDOOR_HUMIDITY))
        armed = (self._value(self.house.get(CONF_ALARM_PANEL)) or "").startswith("armed")
        armed_now, self._armed = armed and not self._armed, armed
        wind_from = self._value(self.house.get(CONF_WIND_DIRECTION))
        wind_speed = self._value(self.house.get(CONF_WIND_SPEED))
        self.wind, self._last_strong = wind_step(
            self._last_strong, self._value(self.house.get(CONF_WIND_GUST)), float(self.house[CONF_WIND_LIMIT]), stamp
        )
        home = self.leave.anyone_home()
        self._away_since = None if home else (self._away_since or stamp)
        after = float(self.house[CONF_VACATION_AFTER]) * 3600
        self.vacation = self.vacation_switch or bool(after and self._away_since and stamp - self._away_since >= after)
        tilts: dict[str, int] = {}
        retries: dict[str, int] = {}
        targets: dict[str, int] = {}
        current: dict[str, int] = {}
        moving: list[Room] = []
        for room in self.rooms:
            room.woken_until = wake_until(
                self._alarm(room), now.timestamp(), room.woken_until, room.wake_lead, _wake_end(now)
            )
            room.state = RoomState(
                window=self._window(room, stamp),
                door=self._door(room),
                asleep=self._asleep(room) and room.woken_until is None,
                warm=self._warm(room),
                manual=room.manual,
                safety=safety,
                frost=self.frost,
                wind=self.wind and any(self._blind(c) for c in room.covers),
            )
            window = room.state.window
            blowing, why, diff = rain_in_why(room.facing, wind_from, wind_speed, float(self.house[CONF_WIND_MIN]))
            held, room.last_rain_in = rain_in_step(room.last_rain_in, blowing and light_wet, stamp)
            raining_in = rain_protect(window, light_wet, level_wet, blowing or held)
            if window is Window.CLOSED:
                why = "closed"
            elif not light_wet:
                why = "dry"
            elif window is not Window.OPEN and not level_wet:
                why = "below"
            elif held and not blowing:
                why = "hold"
            room.rain_why = {"code": why, "diff": diff, "protect": raining_in}
            if not room.state.door:
                room.state = replace(room.state, rain=raining_in)
            # Türen fahren nicht auf den Regenspalt; ganz offene Fenster und Räume ohne Rollladen melden
            if raining_in and (room.state.door or window is Window.OPEN or not room.covers):
                if not room.rain_warned and self.mode != MODE_OFF:
                    room.rain_warned = True
                    self._task(self.messages.async_rain(room, room.state.door))
            elif not light_wet:
                room.rain_warned = False
            self._hints(room, window, stamp, outside_t, outside_rh)
            room.heating_pause = heating_paused(window, room.window_since, stamp)
            positions = self._current(room)
            if not positions:
                room.decision = None
                continue
            # Vorhänge innen verfälschen die Stellung des Raums nicht, wenn es auch Rollläden gibt
            outside = {c: p for c, p in positions.items() if not self._curtain(c)} or positions
            here = round(sum(outside.values()) / len(outside))
            states = {s["entity"]: (st.state if (st := self.hass.states.get(s["entity"])) else None) for s in room.situations}
            room.situation, room.held, hold = situation_hold(room.situations, states, here, room.situation, room.held)
            room.state = replace(room.state, hold=hold)
            room_house = house
            delta = 0
            if self.vacation:
                # bewohnt wirken: jeder Raum folgt der Tagesphase mit eigenem Versatz
                offset, delta = vacation_offset(f"{room.subentry_id}{now.date()}")
                room.vacation_phase = lagged_phase(room.vacation_phase, phase, self._phase_changed, stamp, offset)
                room_house = replace(house, phase=room.vacation_phase)
            else:
                room.vacation_phase = None
            if room.woken_until is not None:
                room_house = replace(room_house, phase=wake_phase(room_house.phase, dark, room.wake_wait))
            if room.cfg.positions.gloomy is not None:
                # nur mit eigenem Wert, sonst bleibt in diesem Raum alles wie in der Dämmerung, auch Vorhang und Abendkühlung
                room_house = replace(room_house, phase=gloomy_phase(room_house.phase, elevation))
            room.decision = decide(room.cfg, room.state, room_house, here)
            if self.vacation and room.decision.reason is Reason.SCHEDULE and room_house.phase is not Phase.NIGHT:
                room.decision = Decision(vacation_position(room.decision.position, delta), Reason.VACATION)
            current.update(positions)
            situation_moves = any(s["entity"] == room.situation and s.get("position") is not None for s in room.situations)
            if stand_still(room.decision.reason, room.manual_hold, situation_moves):
                continue  # jeder Behang bleibt, wo er ist, statt auf das Mittel des Raums zu fahren
            desired = {c: self._target(room, c, room_house, here) for c in positions}
            if self.mode == MODE_AUTO:
                retries.update(
                    {c: p for c, (p, _) in desired.items() if self._log.target(c) == p and self._log.retry_due(c, positions[c], stamp)}
                )
            closing = room.decision.position < here
            if self.mode == MODE_AUTO and may_move(room.decision, room.last_auto_move, stamp, self._rest(), closing):
                for c, (position, tilt) in desired.items():
                    targets[c] = position
                    if tilt is not None:
                        tilts[c] = tilt
                moving.append(room)

        if armed_now and self.mode != MODE_OFF:
            # beim Scharfschalten: welche Fenster und Türen noch offen sind
            names = [self._name(r.window_sensor) for r in self.rooms if r.state and r.state.window is not Window.CLOSED]
            if names:
                self._task(self.messages.async_alarm(names))
        if rain_sensor := self.house.get(CONF_RAIN_SENSOR):
            # Kurve im Panel: Regen in mm/h (ein Regenschalter hat keinen), Wind in km/h, Räume mit Schutz
            try:
                wind_value = float(wind_speed)
            except (TypeError, ValueError):
                wind_value = None
            protected = [r.subentry_id for r in self.rooms if r.rain_why and r.rain_why["protect"]]
            # die Messwerte zum Satz je Raum im Panel
            self.rain_now = {"rain": self._number(rain_sensor), "wind": wind_value, "from": self._number(self.house.get(CONF_WIND_DIRECTION))}
            self.rainlog.add(now.timestamp(), self._number(rain_sensor), wind_value, protected)
            self._save_log(self.rainlog, self._rainlog_store)
        # ein Befehl kam nach 60 s nicht an: einmal nachsenden
        for position, entity_ids in batch(retries, {}).items():
            await self.hass.services.async_call(
                "cover", "set_cover_position", {"position": position}, target={"entity_id": entity_ids}, blocking=False
            )
        if self.mode == MODE_AUTO and targets:
            targets = {e: p for e, p in targets.items() if e not in retries and not self._log.in_flight(e, p, stamp)}
            plan = batch(targets, current)
            for position, entity_ids in plan.items():
                for entity_id in entity_ids:
                    self._log.sent(entity_id, stamp, position)
                await self.hass.services.async_call(
                    "cover",
                    "set_cover_position",
                    {"position": position},
                    target={"entity_id": entity_ids},
                    blocking=False,
                )
            sent = {e for ids in plan.values() for e in ids}
            await self._send_tilts(tilts)
            for room in moving:
                if sent.intersection(room.covers):
                    room.last_auto_move = stamp

        if self.mode != MODE_OFF:
            self._task(self.messages.async_check(self.rooms, stamp))
        self._remember()
        # Entitäten nur neu schreiben, wenn sich etwas geändert hat
        snapshot = (
            self.mode,
            self.phase,
            self.frost,
            self.wind,
            self.vacation,
            tuple(sorted(current.items())),
            # heating_pause gehört hinein: sie wechselt nach 2 Minuten, ohne dass sich sonst etwas tut
            tuple((r.decision, r.state, r.manual, r.situation, r.heating_pause) for r in self.rooms),
            tuple((r.advice, round(r.humidity_after or 0), r.mold, round(r.humidity_spot or 0)) for r in self.rooms),
        )
        if snapshot == self._snapshot:
            return
        self._snapshot = snapshot
        for update in list(self._listeners):
            update()

    def _target(self, room: Room, cover: str, house: House, here: int) -> tuple[int, int | None]:
        """Position und Lamellenwinkel eines Behangs; der Winkel nur bei Jalousien."""
        if self._curtain(cover):
            return curtain_position(room.decision, house.phase), None
        blind = self._blind(cover)
        decision, state, cfg = room.decision, room.state, room.cfg
        if state.wind and not blind:
            # Sturm hebt nur Jalousien, Rollläden im selben Raum bleiben
            state = replace(state, wind=False)
        if cover in room.cover_azimuth:
            # Eckzimmer: dieser Rollladen sieht die Sonne zu anderen Zeiten als der Raum
            cfg = replace(cfg, sun_azimuth=room.cover_azimuth[cover])
        if state is not room.state or cfg is not room.cfg:
            decision = decide(cfg, state, house, here)
            if decision.reason is Reason.SCHEDULE and room.decision.reason is Reason.VACATION:
                decision = room.decision
        if not blind:
            return decision.position, None
        tilt = blind_tilt(decision.reason, house.phase, int(self.house[CONF_SLAT_TILT]))
        # bei Hitze ganz runter, die schrägen Lamellen lassen Licht herein, aber keine direkte Sonne
        return (0 if decision.reason is Reason.HEAT else decision.position), tilt

    async def _send_tilts(self, tilts: dict[str, int]) -> None:
        for cover, tilt in tilts.items():
            if not tilt_due(tilt, self._tilt_sent.get(cover)):
                continue
            self._tilt_sent[cover] = tilt
            await self.hass.services.async_call(
                "cover", "set_cover_tilt_position", {"tilt_position": tilt}, target={"entity_id": cover}, blocking=False
            )

    def _name(self, entity_id: str | None) -> str:
        state = self.hass.states.get(entity_id) if entity_id else None
        return state.name if state else str(entity_id)

    def _hints(
        self, room: Room, window: Window, stamp: float, outside_t: float | None, outside_rh: float | None
    ) -> None:
        """Hinweise zu offenen Fenstern sowie Lüftungsrechner und Schimmelwarner, je Raum."""
        room.window_since = open_since_step(window, room.window_since, stamp)
        if room.window_since is None:
            room.hinted = {h for h in room.hinted if h in ("humid", "mold")}
        inside_t = self._number(room.cooling_sensor)
        hints = []
        hint = window_hint(window, stamp - (room.window_since or stamp), outside_t, inside_t, float(self.house[CONF_COLD_BELOW]))
        if hint:
            hints.append(hint)
        inside_rh = self._number(room.humidity_sensor)
        # eine Empfehlung aus alten Werten wäre falsch, und die Zeit eines Ausfalls hat niemand gemessen
        room.mold = room.humidity_spot = room.advice = room.humidity_after = room.absolute = None
        if inside_t is None or inside_rh is None or outside_t is None:
            room.climate_at = None
        else:
            elapsed = stamp - (stamp if room.climate_at is None else room.climate_at)
            room.climate_at = stamp
            room.mold, room.humidity_spot = mold_risk(inside_t, inside_rh, outside_t, room.insulation, self._number(room.wall_sensor))
            if outside_rh is not None:
                room.advice, room.humidity_after = ventilation(inside_t, inside_rh, outside_t, outside_rh)
                room.absolute = round(absolute_humidity(inside_t, inside_rh), 1)
                if room.advice == "close" and window is not Window.CLOSED:
                    hints.append("humid_open")
            # drinnen lange feucht und draußen trockener
            room.humid_for = room.humid_for + elapsed if inside_rh > HUMID_ABOVE else 0
            if inside_rh <= HUMID_ABOVE:
                room.hinted.discard("humid")
            elif room.humid_for >= HUMID_AFTER and room.advice == "ventilate":
                hints.append("humid")
            # Schimmel braucht viele Stunden: hohes Risiko je Tag aufsummieren
            today = dt_util.now().date()
            if room.mold_day != today:
                room.mold_day, room.mold_high = today, 0
                room.hinted.discard("mold")
            if room.mold == "high":
                room.mold_high += elapsed
            if room.mold_high >= MOLD_AFTER:
                hints.append("mold")
        for hint in hints:
            if hint not in room.hinted and self.mode != MODE_OFF:
                room.hinted.add(hint)
                self._task(self.messages.async_hint(room, hint, outside=round(outside_t or 0), inside=round(inside_t or 0)))

    def _rest(self) -> float:
        return float(self.house[CONF_REST_MINUTES]) * 60


def _position(state: Any) -> int | None:
    if state is None:
        return None
    value = state.attributes.get("current_position")
    if value is None:
        return {"open": 100, "closed": 0}.get(state.state)
    return int(value)
