"""Entscheidungslogik von Facade Conductor, ohne Abhängigkeit von Home Assistant.

Je Raum wird aus den Eingängen eine Zielposition mit Grund berechnet. Die
Rangfolge wird von unten nach oben angewendet: Jede höhere Stufe überschreibt
oder begrenzt das Ergebnis der niedrigeren. Eine begrenzende Stufe (Schlafen,
Lüften) erscheint nur dann als Grund, wenn sie die Position wirklich ändert.

Positionen wie in Home Assistant: 0 = zu, 100 = offen.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Any


class Phase(str, Enum):
    DAY = "day"
    DUSK = "dusk"
    GLOOMY = "gloomy"  # trüber Tag: dunkel, obwohl die Sonne hoch genug steht
    NIGHT = "night"


class Window(IntEnum):
    CLOSED = 0
    TILTED = 1
    OPEN = 2


class Reason(str, Enum):
    SCHEDULE = "schedule"
    VACATION = "vacation"
    EVENING_COOLING = "evening_cooling"
    HEAT = "heat_protection"
    SLEEP = "sleep"
    SITUATION = "situation"
    WINDOW_TILTED = "window_tilted"
    WINDOW_OPEN = "window_open"
    RAIN = "rain_protection"
    MANUAL = "manual"
    DOOR = "lockout_protection"
    WIND = "wind_protection"
    FROST = "frost"
    SAFETY = "safety"


LEVEL = {
    Reason.SAFETY: 1,
    Reason.FROST: 1,
    Reason.WIND: 1,
    Reason.RAIN: 3,
    Reason.VACATION: 7,
    Reason.MANUAL: 2,
    Reason.DOOR: 2,
    Reason.WINDOW_TILTED: 3,
    Reason.WINDOW_OPEN: 3,
    Reason.SITUATION: 4,
    Reason.SLEEP: 5,
    Reason.HEAT: 6,
    Reason.SCHEDULE: 7,
    Reason.EVENING_COOLING: 7,
}


@dataclass(frozen=True)
class Positions:
    day: int = 100
    dusk: int = 25
    night: int = 0
    tilted: int = 25
    open: int = 100
    shade: int = 70
    rain: int = 10
    gloomy: int | None = None  # None: wie Dämmerung


@dataclass(frozen=True)
class RoomConfig:
    positions: Positions = field(default_factory=Positions)
    # Sonnenwinkel (Azimut), in dem die Sonne auf das Fenster scheint
    sun_azimuth: tuple[float, float] | None = None
    # Stunden, in denen Schlafen hier nicht gilt, etwa (11, 18) im Raumverbund
    sleep_pause: tuple[float, float] | None = None
    sleep_cap: int = 25
    # Ganz offen nachts und beim Schlafen nur auf den Spalt wie gekippt
    open_at_night_is_gap: bool = True


@dataclass(frozen=True)
class RoomState:
    window: Window = Window.CLOSED
    asleep: bool = False
    warm: bool = False  # Abendkühlung: Raum über der Schwelle
    hold: int | None = None  # aktive Situation „nicht verändern“
    manual: int | None = None  # Handbetrieb
    safety: int | None = None  # Sicherheit: Alarm, Rauch, Stromausfall
    frost: bool = False  # Frostschutz: nicht fahren, damit nichts festfriert
    rain: bool = False  # Regen weht ins offene Fenster
    wind: bool = False  # Sturm: Jalousien hoch, sonst nehmen sie Schaden
    door: bool = False  # der Kontakt gehört zu einer Tür: Aussperrschutz


@dataclass(frozen=True)
class House:
    phase: Phase
    hour: float
    hot: bool = False
    sun_azimuth: float | None = None


@dataclass(frozen=True)
class Decision:
    position: int
    reason: Reason

    @property
    def level(self) -> int:
        return LEVEL[self.reason]


def in_range(value: float, start: float, end: float) -> bool:
    """Bereich mit Überlauf, etwa 300 bis 30 Grad oder 22 bis 6 Uhr."""
    if start <= end:
        return start <= value <= end
    return value >= start or value <= end


def situation_active(hour: float, start: float | None, end: float | None) -> bool:
    if start is None or end is None:
        return True
    return start <= hour < end if start <= end else hour >= start or hour < end


def decide(cfg: RoomConfig, room: RoomState, house: House, current: int) -> Decision:
    """Zielposition für einen Raum. current = Position, auf der er gerade steht."""
    p = cfg.positions
    night = house.phase is Phase.NIGHT

    gloomy = p.dusk if p.gloomy is None else p.gloomy
    pos = {Phase.DAY: p.day, Phase.GLOOMY: gloomy, Phase.DUSK: p.dusk, Phase.NIGHT: p.night}[house.phase]
    reason = Reason.SCHEDULE

    if room.warm and house.phase is Phase.DUSK:
        pos, reason = p.day, Reason.EVENING_COOLING

    if (
        house.hot
        and house.phase is Phase.DAY
        and cfg.sun_azimuth is not None
        and house.sun_azimuth is not None
        and in_range(house.sun_azimuth, *cfg.sun_azimuth)
    ):
        pos, reason = p.shade, Reason.HEAT

    paused = cfg.sleep_pause is not None and situation_active(house.hour, *cfg.sleep_pause)
    asleep = room.asleep and not paused
    if asleep:
        # abdunkeln, aber nie weiter öffnen als jetzt
        cap = min(cfg.sleep_cap, current)
        if pos > cap:
            pos, reason = cap, Reason.SLEEP

    # Situation hält oder fährt, aber nachts gilt die Nachtschließung, und Hitze oder Schlafen dunkeln weiter ab
    if room.hold is not None and not night and (room.hold < pos or reason not in (Reason.HEAT, Reason.SLEEP)):
        pos, reason = room.hold, Reason.SITUATION

    if room.window is Window.TILTED and pos < p.tilted:
        pos, reason = p.tilted, Reason.WINDOW_TILTED
    if room.window is Window.OPEN:
        floor = p.tilted if cfg.open_at_night_is_gap and (night or asleep) else p.open
        if pos < floor:
            pos, reason = floor, Reason.WINDOW_OPEN

    # Regen weht hinein: nur der Regenspalt, auch wenn der Raum sonst offen wäre
    if room.rain and room.window is not Window.CLOSED:
        pos, reason = p.rain, Reason.RAIN

    if room.manual is not None:
        pos, reason = room.manual, Reason.MANUAL

    # Aussperrschutz: vor einer offenen Tür nie unter die Durchgangshöhe, auch nachts, beim Schlafen
    # und bei „Alle runter“ über eine Gruppe, sonst sperrt man jemanden auf der Terrasse aus
    if room.door and room.window is not Window.CLOSED and pos < p.open:
        pos, reason = p.open, Reason.DOOR

    if room.wind:
        pos, reason = 100, Reason.WIND

    # schützt das Gerät, deshalb über dem Handbetrieb, aber unter der Sicherheit der Menschen
    if room.frost:
        pos, reason = current, Reason.FROST

    if room.safety is not None:
        pos, reason = room.safety, Reason.SAFETY

    return Decision(pos, reason)


def sleep_on(state: str | None, watts: float | None) -> bool:
    """Zeigt der Schlaf-Geber Schlafen an? Schalter und Sensoren mit „on“, Leistung über der Schwelle."""
    return state == "on" if watts is None else at_least(state, watts)


def warm_step(
    inside: str | None, threshold: float, was_warm: bool, outside: str | None = None, need_cooler: bool = False
) -> bool:
    """Abendkühlung: warm ab der Schwelle, wieder kühl erst 0,5 °C darunter, damit die Grenze nicht flattert.

    Auf Wunsch nur, wenn es draußen kühler ist als drinnen; ohne Außenwert dann nicht.
    """
    try:
        t = float(inside)
    except (TypeError, ValueError):
        return False
    warm = t >= threshold or (was_warm and t >= threshold - 0.5)
    if warm and need_cooler:
        try:
            return float(outside) < t
        except (TypeError, ValueError):
            return False
    return warm


FROST_RAIN_WITHIN = 12 * 3600
RAIN_LEVELS = {"light": 0.01, "moderate": 2.5, "heavy": 10}  # mm pro Stunde, Stufen des Wetterdienstes
RAIN_DRY_AFTER = 900
WIND_CALM = 5  # km/h, darunter fällt Regen senkrecht; Vorgabe für „Regen weht herein ab“
WIND_CALM_AFTER = 600
RAIN_IN_CONE = 45  # Grad neben der Fensterrichtung, aus denen Regen noch hereinweht
RAIN_IN_HOLD = 300  # „weht herein“ gilt noch 5 Minuten nach dem letzten Mal, sonst flattert der Schutz


def rain_min(stored: float | None, level: str) -> float:
    """Schwelle in mm/h: eigener Wert, sonst die alte Stufe."""
    return float(stored) if stored is not None else RAIN_LEVELS[level]


def rain_at_least(state: str | None, minimum: float) -> bool:
    """Regnet es mindestens so stark? Ein Regenschalter zählt für jede Schwelle."""
    return state == "on" or at_least(state, minimum)


def wet(last_rain: float | None, now: float) -> bool:
    """Regen zählt sofort, trocken erst 15 Minuten nach dem letzten Tropfen."""
    return last_rain is not None and now - last_rain < RAIN_DRY_AFTER


def rain_in_why(
    facing: float | None, wind_from: str | None, speed: str | None, wind_min: float = WIND_CALM
) -> tuple[bool, str, float | None]:
    """Weht der Regen ins Fenster, und warum? Gibt (ja/nein, Grund, Abweichung in Grad) zurück.

    Gründe: „always“ Schwelle 0, der Wind zählt nicht; „calm“ Wind unter der Schwelle; „nodata“ Richtung
    oder Messung fehlt (im Zweifel ja); „direction“ Wind von der Seite oder von hinten; „blowing“ weht herein.
    """
    if wind_min <= 0:
        return True, "always", None
    try:
        if float(speed) < wind_min:
            return False, "calm", None
        diff = abs((float(wind_from) - facing + 180) % 360 - 180)
    except (TypeError, ValueError):
        return True, "nodata", None
    return diff <= RAIN_IN_CONE, "blowing" if diff <= RAIN_IN_CONE else "direction", round(diff)


def rain_in_step(last_in: float | None, blowing: bool, now: float) -> tuple[bool, float | None]:
    """Sofort an, aus erst 5 Minuten nach dem letzten „weht herein“. Gibt (weht herein, letztes Mal) zurück."""
    if blowing:
        last_in = now
    return last_in is not None and now - last_in < RAIN_IN_HOLD, last_in


def wind_step(last_strong: float | None, gust: str | None, limit: float, now: float) -> tuple[bool, float | None]:
    """Sturm ab der Grenze, vorbei erst nach 10 Minuten darunter. Gibt (Sturm, letzte starke Böe) zurück."""
    if at_least(gust, limit):
        last_strong = now
    return last_strong is not None and now - last_strong < WIND_CALM_AFTER, last_strong


def tilt_due(target: int | None, last_sent: int | None) -> bool:
    """Lamellen nur stellen, wenn sich das Ziel ändert. Wer sie danach von Hand verstellt, behält seinen Winkel."""
    return target is not None and target != last_sent


# Einheit: (Versatz, Faktor) nach km/h, °C oder mm/h; darin sind alle Schwellen angegeben
UNITS = {
    "m/s": (0, 3.6), "mph": (0, 1.609), "kn": (0, 1.852), "ft/s": (0, 1.097),
    "°F": (-32, 5 / 9), "K": (-273.15, 1),
    "in/h": (0, 25.4), "in/d": (0, 25.4 / 24), "mm/d": (0, 1 / 24),
}


def to_metric(value: Any, unit: str | None) -> Any:
    """Messwert in km/h, °C oder mm/h, egal in welcher Einheit er kommt; alles andere bleibt, wie es ist."""
    if unit not in UNITS:
        return value
    offset, factor = UNITS[unit]
    try:
        return str(round((float(value) + offset) * factor, 3))
    except (TypeError, ValueError):
        return value


def stand_still(reason: Reason, manual_hold: bool, situation_moves: bool) -> bool:
    """Gründe, bei denen jeder Behang bleibt, wo er steht, statt dem Mittel des Raums zu folgen.

    Frost: nichts bewegen. Handbetrieb von Hand: so lassen. Situation ohne eigene Position: halten.
    """
    return (
        reason is Reason.FROST
        or (reason is Reason.MANUAL and manual_hold)
        or (reason is Reason.SITUATION and not situation_moves)
    )


def blind_tilt(reason: Reason, phase: Phase, sun_tilt: int) -> int | None:
    """Lamellen der Jalousie: bei Hitzeschutz schräg gegen direkte Sonne, tagsüber offen, sonst zu.

    Bei Hand, Wind, Frost und Sicherheit bleiben sie, wie sie sind.
    """
    if reason is Reason.HEAT:
        return sun_tilt
    if reason in (Reason.MANUAL, Reason.WIND, Reason.FROST, Reason.SAFETY):
        return None
    return 100 if phase in (Phase.DAY, Phase.GLOOMY) else 0


def vacation_offset(seed: str) -> tuple[int, int]:
    """Urlaub: je Raum und Tag ein fester Versatz, bis 20 Minuten später und bis 10 % anders."""
    h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    return h % 1201, (h // 1201) % 21 - 10


def lagged_phase(room_phase: Phase | None, house_phase: Phase, changed_at: float, now: float, offset: float) -> Phase:
    """Der Raum folgt einem Wechsel der Tagesphase erst nach seinem Versatz."""
    if room_phase is None or room_phase is house_phase or now - changed_at >= offset:
        return house_phase
    return room_phase


def vacation_position(position: int, delta: int) -> int:
    return max(0, min(100, position + delta))


def raining(state: str | None) -> bool:
    """Regensensor: ein Schalter mit „on“ oder eine Regenmenge über 0."""
    return state == "on" or at_least(state, 0.01)


def frost_step(active: bool, temperature: str | None, last_rain: float | None, now: float) -> bool:
    """Frostschutz: nach Regen bei 0 °C oder kälter nicht fahren, damit nichts festfriert und reißt.

    Gilt, wenn es in den letzten 12 Stunden geregnet hat, und hält, bis es über 1 °C warm ist. Ohne Messwert
    bleibt es dabei, aber nur diese 12 Stunden, sonst stünde bei einem toten Sensor alles für immer.
    """
    wet_lately = last_rain is not None and now - last_rain <= FROST_RAIN_WITHIN
    try:
        t = float(temperature)
    except (TypeError, ValueError):
        return active and wet_lately
    if active:
        return t <= 1
    return t <= 0 and wet_lately


def at_least(state: str | None, threshold: float) -> bool:
    """Messwert mindestens so hoch wie die Schwelle; nicht verfügbar zählt als nein."""
    try:
        return float(state) >= threshold
    except (TypeError, ValueError):
        return False


def away(person_state: str | None) -> bool:
    """Ist die Person sicher unterwegs? Unbekannt zählt als zu Hause, damit kein Wecker verloren geht."""
    return person_state not in (None, "home", "unknown", "unavailable")


ANNOUNCE_REPEAT = 1800


def may_announce(key: str, now: float, last: dict[str, float], quiet: bool) -> bool:
    """Durchsage nicht nachts und nicht, solange jemand schläft; dieselbe höchstens alle 30 Minuten."""
    if quiet or now - last.get(key, float("-inf")) < ANNOUNCE_REPEAT:
        return False
    last[key] = now
    return True


def wake_until(alarm: float | None, now: float, until: float | None, lead: float, end: float) -> float | None:
    """Wecker: ab Weckzeit minus Vorlauf gilt der Raum als wach, und zwar bis `end`.

    Das Ende wird gemerkt, weil das Handy nach dem Klingeln schon die nächste Weckzeit meldet.
    Eine Stunde nach der Weckzeit greift er nicht mehr neu, etwa nach einem Neustart.
    """
    if until is not None and now < until:
        return until
    if alarm is not None and alarm - lead <= now < alarm + 3600:
        return end
    return None


def wake_phase(phase: Phase, dark: bool, wait_for_light: bool) -> Phase:
    """Phase eines geweckten Raums: die Nacht endet, im Dunkeln mit Spalt oder erst bei Helligkeit."""
    if phase is not Phase.NIGHT:
        return phase
    if dark:
        return Phase.NIGHT if wait_for_light else Phase.DUSK
    return Phase.DAY


def safety_trigger(triggers: list[dict], states: dict[str, str | None], anyone_home: bool) -> tuple[str, int] | None:
    """Erster aktiver Sicherheits-Auslöser mit einer Position für „jemand zu Hause“ oder „Haus leer“.

    Eine leere Position heißt: dieser Auslöser tut in dieser Lage nichts.
    """
    for trigger in triggers:
        if states.get(trigger["entity"]) in trigger["states"]:
            position = trigger.get("home" if anyone_home else "away")
            if position is not None:
                return trigger["entity"], position
    return None


def situation_hold(
    situations: list[dict], states: dict[str, str | None], current: int, active_before: str | None, held_before: int | None
) -> tuple[str | None, int | None, int | None]:
    """Erste aktive Situation eines Raums: (Entität, gemerkte Position, Halteposition).

    Ohne feste Position hält die Situation die Stellung, die der Raum bei ihrem Beginn hatte.
    """
    active = next((s for s in situations if states.get(s["entity"]) in s["states"]), None)
    if active is None:
        return None, None, None
    entity = active["entity"]
    held = held_before if entity == active_before else current
    position = active.get("position")
    return entity, held, held if position is None else position


def still_asleep(on: bool, off_for: float | None, delay: float) -> bool:
    """Kurz aufstehen weckt den Raum nicht: aus zählt erst nach der Verzögerung als wach."""
    return on or (off_for is not None and off_for < delay)


# Beim Verlassen: erst warten, ob die Person wirklich weg ist (springendes GPS), dann melden
LEAVE_WARN_AFTER = 120
LEAVE_FORWARD_AFTER = 420
LEAVE_WAITING, LEAVE_WARNED, LEAVE_FORWARDED, LEAVE_DONE = range(4)


def leave_step(
    stage: int, since: float, now: float, anyone_home: bool, doors_open: bool, windows_open: bool
) -> tuple[int, str | None]:
    """Nächster Schritt der Warnung beim Verlassen: neue Stufe und was zu tun ist.

    Erledigt, sobald jemand heimkommt oder alles zu ist. Nach 2 Minuten bekommt die gehende Person
    eine Meldung, nach 7 Minuten ohne Antwort die anderen, aber nur bei offenen Türen.
    """
    if stage == LEAVE_DONE or anyone_home or not (doors_open or windows_open):
        return LEAVE_DONE, None
    elapsed = now - since
    if stage == LEAVE_WAITING and elapsed >= LEAVE_WARN_AFTER:
        return LEAVE_WARNED, "warn_person"
    if stage == LEAVE_WARNED and elapsed >= LEAVE_FORWARD_AFTER and doors_open:
        return LEAVE_FORWARDED, "warn_others"
    return stage, None


UNREACHABLE_AFTER = 900


def due_unreachable(down_since: dict[str, float], sent: set[str], unavailable: set[str], now: float) -> list[str]:
    """Rollläden, die gerade 15 Minuten nicht erreichbar sind und noch nicht gemeldet wurden.

    Merkt sich Beginn und Meldung je Rollladen; kommt er zurück, wird beides vergessen.
    """
    for cover in list(down_since):
        if cover not in unavailable:
            down_since.pop(cover)
            sent.discard(cover)
    due = []
    for cover in unavailable:
        since = down_since.setdefault(cover, now)
        if now - since >= UNREACHABLE_AFTER and cover not in sent:
            sent.add(cover)
            due.append(cover)
    return due


LOST = ("unavailable", "unknown")  # Zustände einer Entität, die gerade nichts meldet
TILTED_STATES = {"tilted", "tilt", "gekippt", "kipp"}
OPEN_STATES = {"open", "opened", "offen", "geöffnet"}


def window_state(contact: str | None, tilt: str | None, means: Window) -> Window:
    """Fenster aus Kontakt und optionalem Kippsensor, oder aus einem Sensor mit drei Zuständen.

    Ein einfacher Kontakt kennt nur offen und zu; was „offen“ heißt, legt means fest. Mit Kippsensor
    heißt ein offener Kontakt ohne Kippen ganz offen.
    """
    state = (contact or "").lower()
    if tilt == "on" or state in TILTED_STATES:
        return Window.TILTED
    if state in OPEN_STATES:
        return Window.OPEN
    if state == "on":
        return Window.OPEN if tilt == "off" else means
    return Window.CLOSED


def rain_protect(window: Window, light_wet: bool, level_wet: bool, blowing_in: bool) -> bool:
    """Regenschutz: gekippt erst ab der gewählten Stufe, ganz offen schon bei leichtem Regen."""
    if window is Window.CLOSED or not blowing_in:
        return False
    return light_wet if window is Window.OPEN else level_wet


def next_change(hour: float, night_start: float, night_end: float) -> tuple[float, Phase]:
    """Nächster fester Wechsel in Stunden: Nachtbeginn oder Nachtende.

    shortcut: die Dämmerung hängt vom Licht ab und wird nicht vorhergesagt; reicht als Hinweis im Dashboard.
    """
    def ahead(t: float) -> float:
        return (t - hour) % 24 or 24

    return min((ahead(night_start), Phase.NIGHT), (ahead(night_end), Phase.DAY))


COLD_TILTED_AFTER = 900
COLD_OPEN_AFTER = 600


def window_hint(
    window: Window, open_for: float, outside: float | None, inside: float | None, cold_below: float
) -> str | None:
    """Hinweis zu einem offenen Fenster: Dauerkippen bei Kälte, Stoßlüften reicht, oder draußen zu heiß."""
    if window is Window.CLOSED or outside is None:
        return None
    if outside < cold_below:
        if window is Window.TILTED and open_for >= COLD_TILTED_AFTER:
            return "tilted_cold"
        if window is Window.OPEN and open_for >= COLD_OPEN_AFTER:
            return "open_cold"
    if inside is not None and outside >= 25 and outside > inside + 2:
        return "heat"
    return None


def absolute_humidity(temperature: float, humidity: float) -> float:
    """Wasser in der Luft in g/m³ nach der Magnus-Formel."""
    saturation = 6.112 * math.exp(17.62 * temperature / (243.12 + temperature))
    return 216.7 * (humidity / 100 * saturation) / (273.15 + temperature)


def humidity_at(absolute: float, temperature: float) -> float:
    """Relative Feuchte, die Luft mit dieser Wassermenge bei dieser Temperatur hätte."""
    saturation = 6.112 * math.exp(17.62 * temperature / (243.12 + temperature))
    return absolute * (273.15 + temperature) / (216.7 * saturation) * 100


def ventilation(t_in: float, rh_in: float, t_out: float, rh_out: float) -> tuple[str, float]:
    """Lüftungsempfehlung: Entscheidend ist das Wasser in der Luft, nicht die Prozentzahl.

    Gibt (Empfehlung, Feuchte der Außenluft nach dem Erwärmen auf Raumtemperatur) zurück.
    """
    inside, outside = absolute_humidity(t_in, rh_in), absolute_humidity(t_out, rh_out)
    after = humidity_at(outside, t_in)
    if after > 70:
        return "close", after
    if rh_in - after >= 5:
        return "ventilate", after
    if t_out <= t_in - 2 and outside <= inside:
        return "cool", after
    return "neutral", after


def mold_risk(t_in: float, rh_in: float, t_out: float, factor: float = 0.7, wall: float | None = None) -> tuple[str, float]:
    """Schimmelrisiko an der kältesten Stelle der Wand, geschätzt nach DIN 4108-2 mit 70 % oder gemessen.

    Gibt (niedrig, mittel oder hoch, Feuchte an dieser Stelle) zurück.
    """
    spot = wall if wall is not None else t_out + factor * (t_in - t_out)
    rh = min(100.0, humidity_at(absolute_humidity(t_in, rh_in), spot))
    return ("high" if rh > 80 else "medium" if rh >= 70 else "low"), rh


def curtain_position(decision: Decision, phase: Phase) -> int:
    """Vorhang innen: tagsüber offen, sonst zu als Sichtschutz, beim Schlafen dunkel.

    Hand, Sicherheit und Situationen gelten wie beim Rollladen. Hitzeschutz wirkt innen kaum,
    und ein offenes Fenster braucht keinen Spalt im Vorhang.
    """
    if decision.reason in (Reason.MANUAL, Reason.SAFETY, Reason.SITUATION):
        return decision.position
    if decision.reason is Reason.SLEEP:
        return 0
    return 100 if phase in (Phase.DAY, Phase.GLOOMY) else 0


def may_move(
    decision: Decision, last_auto_move: float | None, now: float, rest: float = 1200, closing: bool = False
) -> bool:
    """Ruhe nach einer automatischen Fahrt. Sicherheit, Hand und Fenster wirken sofort.

    Hitzeschutz schattet sofort ab, öffnet aber erst nach der Ruhe: Hitze kommt schneller, als sie geht.
    """
    if decision.level <= 3 or last_auto_move is None or (decision.reason is Reason.HEAT and closing):
        return True
    return now - last_auto_move >= rest


def batch(targets: dict[str, int], current: dict[str, int], tolerance: int = 2) -> dict[int, list[str]]:
    """Gleichlauf: nur was sich ändert, gebündelt je Zielposition."""
    out: dict[int, list[str]] = {}
    for entity_id, pos in targets.items():
        now = current.get(entity_id)
        if now is None or abs(now - pos) > tolerance:
            out.setdefault(pos, []).append(entity_id)
    return out


DIRECTIONS = {"n": 0, "ne": 45, "e": 90, "se": 135, "s": 180, "sw": 225, "w": 270, "nw": 315}


def direction_range(direction: str | float, width: float = 45) -> tuple[float, float]:
    """Sonnenwinkel, in dem die Sonne auf ein Fenster dieser Richtung scheint: Name oder Gradzahl."""
    center = DIRECTIONS[direction] if isinstance(direction, str) else float(direction)
    return ((center - width) % 360, (center + width) % 360)


HEATING_PAUSE_AFTER = 120  # Sekunden; kurzes Aufmachen hält keine Heizung an
WINDOW_DROPOUT = 600  # so lange gilt ein Kontakt ohne Meldung als unverändert, danach als zu


def contact_step(value: str | None, last: tuple[str | None, float] | None, now: float) -> tuple[str | None, float]:
    """Was ein Kontakt gerade gilt und wann er das zuletzt gemeldet hat.

    Meldet er nichts (Funk-Aussetzer), zählt bis 10 Minuten der letzte Stand: sonst schlösse der Rollladen vor
    einer offenen Tür. Länger nicht, sonst bliebe die Heizung bei leerer Batterie für immer pausiert.
    """
    if value in LOST and last and now - last[1] < WINDOW_DROPOUT:
        return last
    return value, now


def open_since_step(window: Window, since: float | None, now: float) -> float | None:
    """Seit wann Fenster oder Tür offen sind."""
    if window is Window.CLOSED:
        return None
    return now if since is None else since


def heating_paused(window: Window, open_since: float | None, now: float, after: float = HEATING_PAUSE_AFTER) -> bool:
    """Für Heizautomationen: Fenster oder Tür seit mindestens 2 Minuten nicht zu. Nach dem Schließen sofort
    wieder aus. Schimmel ist bewusst kein Grund: weniger Heizen macht die kalte Wand feuchter."""
    return window is not Window.CLOSED and open_since is not None and now - open_since >= after


def phase_for(hour: float, night_start: float, night_end: float, dark: bool) -> Phase:
    """Nachtschließung nach Uhrzeit. Außerhalb davon heißt dunkel Dämmerung, morgens wie abends."""
    if situation_active(hour, night_start, night_end):
        return Phase.NIGHT
    if dark:
        return Phase.DUSK
    return Phase.DAY


# Sonnenhöhe in Grad, ab der Dunkelheit am Wetter liegt. Gesetzt, nicht gemessen: im Dezember in
# Deutschland grob 9 bis 15 Uhr, im Sommer fast den ganzen Tag.
GLOOMY_ELEVATION = 5


def gloomy_phase(phase: Phase, elevation: Any) -> Phase:
    """Trüber Tag statt Dämmerung; ohne Sonnenhöhe bleibt es Dämmerung."""
    if phase is Phase.DUSK and isinstance(elevation, int | float) and elevation >= GLOOMY_ELEVATION:
        return Phase.GLOOMY
    return phase


RETRY_AFTER = 60


class CommandLog:
    """Merkt sich eigene Befehle, damit fremde Bewegungen als Handbetrieb erkannt werden."""

    def __init__(self, grace: float = 120) -> None:
        self.grace = grace
        self._sent: dict[str, float] = {}
        self._target: dict[str, int] = {}
        self._retried: set[str] = set()
        self.settled: dict[str, int] = {}  # Position, ab der eine fremde Bewegung zählt

    def sent(self, entity_id: str, now: float, target: int | None = None) -> None:
        self._sent[entity_id] = now
        if target is not None:
            if target != self._target.get(entity_id):
                self._retried.discard(entity_id)
            self._target[entity_id] = target

    def target(self, entity_id: str) -> int | None:
        return self._target.get(entity_id)

    def retry_due(self, entity_id: str, current: int | None, now: float, tolerance: int = 2) -> bool:
        """Kam ein Befehl nach 60 s nicht an, einmal nachsenden; danach meldet „nicht erreichbar“."""
        sent, target = self._sent.get(entity_id), self._target.get(entity_id)
        if sent is None or target is None or entity_id in self._retried or now - sent < RETRY_AFTER:
            return False
        if current is not None and abs(current - target) <= tolerance:
            return False
        self._retried.add(entity_id)
        self._sent[entity_id] = now
        return True

    def in_flight(self, entity_id: str, target: int, now: float) -> bool:
        """Dasselbe Ziel wurde gerade geschickt, der Rollladen fährt noch: nicht erneut senden."""
        last = self._sent.get(entity_id)
        return last is not None and now - last < self.grace and self._target.get(entity_id) == target

    def is_manual(self, entity_id: str, old: int | None, new: int | None, now: float) -> bool:
        """Fremde Bewegung? Gemessen ab der letzten ruhenden Position, nicht ab der letzten Meldung: manche
        Rollläden melden unterwegs in Schritten von 1 bis 2 %, und jeder für sich sähe wie Messrauschen aus."""
        if new is None:
            return False
        last = self._sent.get(entity_id)
        if old is None or (last is not None and now - last < self.grace):
            self.settled[entity_id] = new
            return False
        if abs(new - self.settled.setdefault(entity_id, old)) <= 2:
            return False
        self.settled[entity_id] = new
        return True


class LuxFilter:
    """Helligkeit wie ein Mensch sie sieht: Mittel über 10 Minuten statt Momentwert, zwei Schwellen, und ein
    Wechsel muss einige Minuten gelten. Schwankt das Licht stark, wie bei Aprilwetter, doppelt so lange.
    """

    def __init__(self, low: float, high: float, window: float = 600, hold: float = 300) -> None:
        self.low, self.high, self.window, self.hold = low, high, window, hold
        self.dark: bool | None = None
        self.mean: float | None = None  # zuletzt gerechnetes Mittel, für die Kurve im Panel
        self._samples: list[tuple[float, float]] = []
        self._since: float | None = None

    def update(self, value: float, now: float) -> bool:
        self._samples = [(t, v) for t, v in self._samples if now - t < self.window] + [(now, value)]
        values = [v for _, v in self._samples]
        mean = self.mean = sum(values) / len(values)
        if self.dark is None:
            # nach dem Start gleich richtig liegen, nicht erst nach der Wartezeit
            self.dark = value < (self.low + self.high) / 2
            return self.dark
        wants = mean <= self.high if self.dark else mean < self.low
        if wants == self.dark:
            self._since = None
            return self.dark
        if self._since is None:
            self._since = now
        hold = self.hold * (2 if max(values) - min(values) > mean else 1)
        if now - self._since >= hold:
            self.dark, self._since = wants, None
        return self.dark


class DayLog:
    """Tageslicht der letzten 24 Stunden für die Kurve im Panel: ein Punkt je Minute und jeder Phasenwechsel.

    Zeiten in Sekunden seit 1970, damit sie einen Neustart überstehen. Vom ältesten Wechsel vor dem
    Fenster bleibt einer, sonst wüsste die Kurve nicht, in welcher Phase sie beginnt.
    """

    def __init__(self, keep: float = 86400, step: float = 60, save_every: float = 600, digits: int = 1) -> None:
        self.keep, self.step, self.save_every, self.digits = keep, step, save_every, digits
        self.points: list[list[Any]] = []  # [Minute, Werte …]; Tageslicht: Messwert, Mittel
        self.events: list[list[Any]] = []  # [Zeit, Phase, Ursache: „light“, „time“ oder „start“]
        self.loaded = False  # von der Platte geholt; ein Neuladen gibt das weiter
        self._saved: float | None = None

    def save_due(self, now: float) -> bool:
        """Höchstens alle 10 Minuten speichern. Gedrosselt, nicht verschoben: ein Speichern, das bei jedem
        neuen Punkt wieder nach hinten rückt, käme bei einem Sensor im Minutentakt nie."""
        if self._saved is not None and now - self._saved < self.save_every:
            return False
        self._saved = now
        return True

    def add(self, now: float, *values: Any) -> bool:
        """Werte ablegen, je Minute zählt der letzte. True, wenn eine neue Minute begann."""
        slot = now - now % self.step
        new = not self.points or self.points[-1][0] != slot
        point = [slot, *(round(v, self.digits) if isinstance(v, float | int) and not isinstance(v, bool) else v for v in values)]
        if new:
            self.points.append(point)
        else:
            self.points[-1] = point
        self._prune(now)
        return new

    def phase(self, now: float, phase: str, cause: str) -> None:
        if self.events and self.events[-1][1] == phase:
            return
        self.events.append([now, phase, cause])
        self._prune(now)

    def _prune(self, now: float) -> None:
        cut = now - self.keep
        while self.points and self.points[0][0] < cut:
            self.points.pop(0)
        while len(self.events) > 1 and self.events[1][0] < cut:
            self.events.pop(0)

    def dump(self, now: float | None = None) -> dict[str, Any]:
        """Mit now erst Veraltetes abschneiden: meldet der Sensor nicht mehr, kommt kein add, das es täte."""
        if now is not None:
            self._prune(now)
        return {"points": self.points, "events": self.events}

    def load(self, data: dict[str, Any], now: float) -> None:
        self.points = [list(p) for p in data.get("points", [])]
        self.events = [list(e) for e in data.get("events", [])]
        self._prune(now)
