"""Fälle aus der Konzeptvorschau, gerechnet an einem Beispielhaus.

Positionen stammen aus einer bestehenden Rollladen-Automation, die
Sonnenwinkel gelten für Norddeutschland Mitte Juli.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

# engine.py direkt laden: das Paket selbst braucht Home Assistant, die Logik nicht
_path = Path(__file__).parents[1] / "custom_components" / "facade_conductor" / "engine.py"
_spec = importlib.util.spec_from_file_location("facade_engine", _path)
_engine = importlib.util.module_from_spec(_spec)
sys.modules["facade_engine"] = _engine
_spec.loader.exec_module(_engine)

from facade_engine import (  # noqa: E402
    CommandLog,
    DayLog,
    Decision,
    direction_range,
    gloomy_phase,
    phase_for,
    House,
    LuxFilter,
    absolute_humidity,
    blind_tilt,
    humidity_at,
    mold_risk,
    next_change,
    rain_protect,
    ventilation,
    window_hint,
    window_state,
    heating_paused,
    open_since_step,
    stand_still,
    tilt_due,
    to_metric,
    contact_step,
    lagged_phase,
    rain_at_least,
    rain_in_step,
    rain_in_why,
    rain_min,
    vacation_offset,
    vacation_position,
    wet,
    wind_step,
    frost_step,
    raining,
    safety_trigger,
    warm_step,
    Phase,
    Positions,
    Reason as R,
    RoomConfig,
    RoomState,
    Window,
    batch,
    decide,
    LEAVE_DONE,
    LEAVE_FORWARDED,
    LEAVE_WAITING,
    LEAVE_WARNED,
    at_least,
    curtain_position,
    away,
    due_unreachable,
    may_announce,
    in_range,
    leave_step,
    may_move,
    situation_active,
    wake_phase,
    wake_until,
    situation_hold,
    sleep_on,
    still_asleep,
)

BUERO = RoomConfig(positions=Positions(shade=75), sun_azimuth=(120, 210))
KUECHE = RoomConfig(positions=Positions(dusk=40, night=25, tilted=45))
SCHLAF = RoomConfig(sun_azimuth=(60, 130))
WOHN = RoomConfig(sun_azimuth=(60, 130), sleep_pause=(11, 18))

MORGEN = House(Phase.DAY, 7.5, hot=True, sun_azimuth=77)
MITTAG = House(Phase.DAY, 13, hot=True, sun_azimuth=167)
DAEMMERUNG = House(Phase.DUSK, 21.25)
NACHT = House(Phase.NIGHT, 23.5)


def d(cfg, house, current, **state):
    return decide(cfg, RoomState(**state), house, current)


class Rangfolge(unittest.TestCase):
    def assertD(self, got: Decision, pos: int, reason: R):
        self.assertEqual((got.position, got.reason), (pos, reason))

    def test_a_morgen_heiss(self):
        self.assertD(d(BUERO, MORGEN, 0), 100, R.SCHEDULE)
        self.assertD(d(KUECHE, MORGEN, 25), 100, R.SCHEDULE)
        self.assertD(d(SCHLAF, MORGEN, 0), 70, R.HEAT)
        self.assertD(d(WOHN, MORGEN, 0), 70, R.HEAT)

    def test_b_mittag_heiss(self):
        self.assertD(d(BUERO, MITTAG, 100), 75, R.HEAT)
        self.assertD(d(KUECHE, MITTAG, 100), 100, R.SCHEDULE)
        self.assertD(d(SCHLAF, MITTAG, 70), 100, R.SCHEDULE)
        self.assertD(d(WOHN, MITTAG, 70), 100, R.SCHEDULE)

    def test_c_daemmerung(self):
        for cfg, pos in ((BUERO, 25), (KUECHE, 40), (SCHLAF, 25), (WOHN, 25)):
            self.assertD(d(cfg, DAEMMERUNG, 100), pos, R.SCHEDULE)

    def test_c1_dunkler_tag(self):
        eigen = RoomConfig(positions=Positions(dusk=75, gloomy=90))
        trueb = House(Phase.GLOOMY, 12)
        self.assertD(d(eigen, trueb, 75), 90, R.SCHEDULE)
        self.assertD(d(eigen, House(Phase.DUSK, 17), 90), 75, R.SCHEDULE)  # abends weiter die Dämmerung
        self.assertD(d(RoomConfig(positions=Positions(dusk=75, gloomy=0)), trueb, 75), 0, R.SCHEDULE)  # 0 ist nicht leer
        self.assertD(d(KUECHE, trueb, 100), 40, R.SCHEDULE)  # leer: wie Dämmerung
        # die Abendkühlung ist für den Abend: mittags gilt der eigene Wert
        self.assertD(d(eigen, trueb, 75, warm=True), 90, R.SCHEDULE)
        self.assertD(d(eigen, House(Phase.DUSK, 20), 75, warm=True), 100, R.EVENING_COOLING)

    def test_c2_hitzeschutz_nur_tagsueber(self):
        west = RoomConfig(sun_azimuth=(240, 300))
        heisser_abend = House(Phase.DUSK, 21, hot=True, sun_azimuth=290)
        self.assertD(d(west, heisser_abend, 100), 25, R.SCHEDULE)
        self.assertD(d(west, House(Phase.DAY, 19, hot=True, sun_azimuth=270), 100), 70, R.HEAT)

    def test_d_nacht(self):
        for cfg, pos in ((BUERO, 0), (KUECHE, 25), (SCHLAF, 0), (WOHN, 0)):
            self.assertD(d(cfg, NACHT, 25), pos, R.SCHEDULE)

    def test_e_nacht_gekippt(self):
        self.assertD(d(BUERO, NACHT, 25, window=Window.TILTED), 25, R.WINDOW_TILTED)
        self.assertD(d(KUECHE, NACHT, 40, window=Window.TILTED), 45, R.WINDOW_TILTED)
        self.assertD(d(SCHLAF, NACHT, 25, window=Window.TILTED), 25, R.WINDOW_TILTED)

    def test_f_g_morgen_schlafend_bleibt_zu(self):
        self.assertD(d(SCHLAF, MORGEN, 0, asleep=True), 0, R.SLEEP)
        self.assertD(d(WOHN, MORGEN, 0, asleep=True), 0, R.SLEEP)
        self.assertD(d(SCHLAF, MORGEN, 0, asleep=True, window=Window.TILTED), 25, R.WINDOW_TILTED)

    def test_h_n_mittagsschlaf_und_verbund_pause(self):
        self.assertD(d(SCHLAF, MITTAG, 100, asleep=True), 25, R.SLEEP)
        self.assertD(d(SCHLAF, MITTAG, 0, asleep=True), 0, R.SLEEP)
        self.assertD(d(WOHN, MITTAG, 0, asleep=True), 100, R.SCHEDULE)

    def test_i_situation_haelt_und_sicherheit_geht_vor(self):
        self.assertD(d(WOHN, MITTAG, 70, hold=70), 70, R.SITUATION)
        self.assertD(d(WOHN, MITTAG, 70, hold=70, safety=100), 100, R.SAFETY)
        self.assertD(d(WOHN, MITTAG, 100, hold=70), 70, R.SITUATION)
        self.assertFalse(situation_active(23.5, 7, 23))
        self.assertD(d(WOHN, NACHT, 70), 0, R.SCHEDULE)

    def test_situation_fernseher_und_kino(self):
        self.assertD(d(WOHN, DAEMMERUNG, 100, hold=100), 100, R.SITUATION)  # Fernseher hält abends offen
        self.assertD(d(WOHN, NACHT, 25, hold=25), 0, R.SCHEDULE)  # Nachtschließung gilt trotzdem
        self.assertD(d(WOHN, MORGEN, 100, hold=100), 70, R.HEAT)  # Hitzeschutz dunkelt weiter ab
        self.assertD(d(WOHN, MORGEN, 100, hold=0), 0, R.SITUATION)  # Kinomodus ist dunkler als Hitzeschutz
        self.assertD(d(SCHLAF, MITTAG, 25, hold=100, asleep=True), 25, R.SLEEP)  # Schlafen bleibt dunkel
        self.assertD(d(KUECHE, DAEMMERUNG, 100, hold=60, window=Window.TILTED), 60, R.SITUATION)

    def test_j_hand_schlaegt_lueften(self):
        self.assertD(d(BUERO, NACHT, 25, window=Window.TILTED, manual=50), 50, R.MANUAL)

    def test_k_sicherheit(self):
        for cfg in (BUERO, KUECHE, SCHLAF, WOHN):
            self.assertD(d(cfg, NACHT, 0, safety=100, manual=50), 100, R.SAFETY)

    def test_m_abendkuehlung(self):
        self.assertD(d(SCHLAF, DAEMMERUNG, 100, warm=True), 100, R.EVENING_COOLING)
        self.assertD(d(SCHLAF, NACHT, 100, warm=True), 0, R.SCHEDULE)
        self.assertD(d(SCHLAF, DAEMMERUNG, 100, warm=True, asleep=True), 25, R.SLEEP)
        self.assertD(d(SCHLAF, MITTAG, 100, warm=True), 100, R.SCHEDULE)

    def test_o_q_drei_fensterzustaende(self):
        self.assertD(d(SCHLAF, NACHT, 0, window=Window.TILTED), 25, R.WINDOW_TILTED)
        self.assertD(d(SCHLAF, NACHT, 25, window=Window.OPEN), 25, R.WINDOW_OPEN)
        self.assertD(d(SCHLAF, NACHT, 25), 0, R.SCHEDULE)
        self.assertD(d(SCHLAF, DAEMMERUNG, 25, window=Window.OPEN), 100, R.WINDOW_OPEN)
        # Dämmerung steht schon auf 25 %, Schlafen und Spalt ändern nichts, also bleibt der Grund
        self.assertD(d(SCHLAF, DAEMMERUNG, 100, window=Window.OPEN, asleep=True), 25, R.SCHEDULE)
        tagsueber_offen = RoomConfig(open_at_night_is_gap=False)
        self.assertD(d(tagsueber_offen, NACHT, 0, window=Window.OPEN), 100, R.WINDOW_OPEN)


class Werkzeuge(unittest.TestCase):
    def test_gleichlauf_buendelt_nur_aenderungen(self):
        targets = {"buero": 25, "kueche": 40, "schlaf": 25, "wohn_r": 25, "wohn_l": 25, "flur": 100}
        current = {"buero": 100, "kueche": 100, "schlaf": 70, "wohn_r": 70, "wohn_l": 70, "flur": 99}
        self.assertEqual(
            batch(targets, current),
            {25: ["buero", "schlaf", "wohn_r", "wohn_l"], 40: ["kueche"]},
        )

    def test_ruhe_nach_fahrt(self):
        hitze = Decision(70, R.HEAT)
        self.assertFalse(may_move(hitze, last_auto_move=0, now=600))
        self.assertTrue(may_move(hitze, last_auto_move=0, now=1200))
        self.assertTrue(may_move(Decision(100, R.SAFETY), last_auto_move=0, now=1))
        self.assertTrue(may_move(Decision(25, R.WINDOW_TILTED), last_auto_move=0, now=1))

    def test_licht_gemittelt_mit_wartezeit(self):
        f = LuxFilter(2500, 4000)
        self.assertFalse(f.update(6000, 0))  # nach dem Start sofort richtig
        # eine Wolke für drei Minuten: kein Wechsel
        self.assertEqual([f.update(v, t) for t, v in ((60, 900), (120, 900), (180, 900), (240, 6000), (300, 6000), (600, 6000))],
                         [False] * 6)
        # echte Dämmerung: erst nach fünf Minuten unter der Schwelle im Mittel
        g = LuxFilter(2500, 4000)
        g.update(2000, 0)
        self.assertTrue(g.dark)
        h = LuxFilter(2500, 4000)
        h.update(3500, 0)  # Start über der Mitte zwischen beiden Schwellen: hell
        results = [h.update(1000, t) for t in range(60, 900, 60)]
        first = 60 + 60 * results.index(True)
        self.assertGreaterEqual(first, 300)
        self.assertLessEqual(first, 600)

    def test_licht_dunkel_trotz_kurzer_lichtblicke(self):
        # Dämmerung mit einem hellen Moment alle vier Minuten: ein Momentwert finge die Wartezeit immer neu an
        f = LuxFilter(2500, 4000)
        f.update(3500, 0)
        self.assertTrue(any(f.update(5000 if t % 240 == 0 else 1000, t) for t in range(60, 1200, 60)))

    def test_licht_bei_aprilwetter_laenger_warten(self):
        calm, stormy = LuxFilter(2500, 4000), LuxFilter(2500, 4000)
        calm.update(3500, 0)
        stormy.update(3500, 0)
        t_calm = next(t for t in range(60, 2000, 60) if calm.update(1000, t))
        # wechselnd 100 und 3000 lx: im Mittel dunkel, aber stark schwankend
        t_storm = next(t for t in range(60, 2000, 60) if stormy.update(100 if t % 120 else 3000, t))
        self.assertGreater(t_storm, t_calm)

    def test_licht_merkt_das_mittel(self):
        f = LuxFilter(2500, 4000)
        f.update(1000, 0)
        f.update(3000, 60)
        self.assertEqual(f.mean, 2000)
        f.update(500, 700)  # die ersten beiden sind älter als 10 Minuten
        self.assertEqual(f.mean, 500)

    def test_tagesprotokoll_je_minute_ein_punkt(self):
        log = DayLog()
        self.assertTrue(log.add(120, 10, 10))
        self.assertFalse(log.add(150, 20.04, 15))  # dieselbe Minute: der letzte Wert zählt
        self.assertTrue(log.add(185, 30, 20))
        self.assertEqual(log.points, [[120, 20.0, 15], [180, 30, 20]])

    def test_tagesprotokoll_vergisst_nach_24_stunden(self):
        log = DayLog()
        for t in range(0, 2 * 86400, 600):
            log.add(t, 1, 1)
        self.assertEqual(log.points[0][0], 2 * 86400 - 600 - 86400)
        self.assertEqual(len(log.points), 145)

    def test_tagesprotokoll_wechsel(self):
        log = DayLog()
        log.phase(0, "day", "start")
        log.phase(10, "day", "light")  # keine neue Phase, kein Strich
        log.phase(50000, "dusk", "light")
        log.phase(80000, "night", "time")
        log.phase(100000, "day", "light")
        # Fenster ab 13600: dort gilt noch „day“ vom Start, der Wechsel bleibt als Anfangsphase
        self.assertEqual([e[1] for e in log.events], ["day", "dusk", "night", "day"])
        log.phase(150000, "dusk", "light")
        # Fenster ab 63600: jetzt reicht „dusk“ von 50000 als Anfang, der Start fällt weg
        self.assertEqual([e[0] for e in log.events], [50000, 80000, 100000, 150000])

    def test_regenprotokoll_werte_und_raeume(self):
        # Regen in mm/h mit zwei Stellen, Wind ohne Messung leer, dazu die Räume mit Schutz
        log = DayLog(digits=2)
        log.add(60, 0.014, None, [])
        log.add(120, 2.456, 12.04, ["r1"])
        self.assertEqual(log.points, [[60, 0.01, None, []], [120, 2.46, 12.04, ["r1"]]])

    def test_tagesprotokoll_uebersteht_neustart(self):
        log = DayLog()
        log.add(60, 5, 5)
        log.add(86400 + 120, 7, 6)
        log.phase(100, "night", "start")
        copy = DayLog()
        copy.load(log.dump(), 86400 + 120)
        self.assertEqual(copy.dump(), log.dump())
        copy.load(log.dump(), 3 * 86400)  # zwei Tage aus: Punkte weg, Anfangsphase bleibt
        self.assertEqual(copy.points, [])
        self.assertEqual(copy.events, [[100, "night", "start"]])

    def test_heizung_pausieren(self):
        W = Window
        self.assertFalse(heating_paused(W.CLOSED, None, 1000))
        self.assertFalse(heating_paused(W.TILTED, 1000, 1119))  # kurz gekippt: weiterheizen
        self.assertTrue(heating_paused(W.TILTED, 1000, 1120))
        self.assertTrue(heating_paused(W.OPEN, 1000, 5000))
        # nach dem Schließen sofort aus, auch wenn die Zeit von vorhin noch dasteht
        self.assertFalse(heating_paused(W.CLOSED, 1000, 5000))
        self.assertFalse(heating_paused(W.OPEN, None, 5000))

    def test_fenster_aussetzer_ist_kein_schliessen(self):
        # Kontakt offen ab 0, Funkaussetzer von 60 bis 90 s, dann wieder offen
        W, since, last = Window, None, None
        trace = []
        for now, value in ((0, "on"), (60, "unavailable"), (90, "on"), (130, "on")):
            last = contact_step(value, last, now)
            window = window_state(last[0], None, W.OPEN)
            since = open_since_step(window, since, now)
            trace.append((since, heating_paused(window, since, now)))
        self.assertEqual([s for s, _ in trace], [0, 0, 0, 0])  # die 2 Minuten laufen weiter
        self.assertTrue(trace[-1][1])
        # wirklich geschlossen: sofort vorbei
        self.assertIsNone(open_since_step(W.CLOSED, 0, 200))
        # meldet der Kontakt länger als 10 Minuten nichts, gilt er als zu: keine Heizpause für immer
        self.assertEqual(contact_step("unknown", ("on", 100), 699), ("on", 100))
        self.assertEqual(contact_step("unknown", ("on", 100), 700), ("unknown", 700))
        self.assertEqual(contact_step("off", ("on", 100), 101), ("off", 101))  # wirklich zu gilt sofort
        self.assertEqual(contact_step("unavailable", None, 5), ("unavailable", 5))  # noch nie gemeldet

    def test_tagesprotokoll_speichern_gedrosselt(self):
        # gedrosselt, nicht verschoben: auch bei einem Punkt je Minute kommt alle 10 Minuten ein Schreiben
        log = DayLog()
        due = [t for t in range(0, 3600, 60) if log.save_due(t)]
        self.assertEqual(due, [0, 600, 1200, 1800, 2400, 3000])

    def test_tagesprotokoll_abruf_schneidet_veraltetes_ab(self):
        # Sensor meldet nicht mehr: ohne add kein Abschneiden, der Abruf muss es selbst tun
        log = DayLog()
        log.add(60, 5, 5)
        log.phase(60, "day", "start")
        self.assertEqual(len(log.dump()["points"]), 1)
        self.assertEqual(log.dump(60 + 2 * 86400), {"points": [], "events": [[60, "day", "start"]]})

    def test_abendkuehlung_flattert_nicht(self):
        self.assertTrue(warm_step("24.0", 24, False))
        self.assertFalse(warm_step("23.8", 24, False))
        self.assertTrue(warm_step("23.6", 24, True))  # bleibt warm bis unter 23,5
        self.assertFalse(warm_step("23.4", 24, True))
        self.assertFalse(warm_step(None, 24, True))

    def test_abendkuehlung_nur_wenn_draussen_kuehler(self):
        self.assertTrue(warm_step("25", 24, False, outside="18", need_cooler=True))
        self.assertFalse(warm_step("25", 24, False, outside="27", need_cooler=True))
        self.assertFalse(warm_step("25", 24, False, outside=None, need_cooler=True))
        self.assertTrue(warm_step("25", 24, False, outside="27"))  # ohne Option egal

    def test_frostschutz(self):
        hour = 3600
        self.assertFalse(frost_step(False, "-2", None, 0))  # kein Regen
        self.assertTrue(frost_step(False, "-2", 0, 11 * hour))
        self.assertFalse(frost_step(False, "-2", 0, 13 * hour))  # Regen zu lange her
        self.assertFalse(frost_step(False, "0.5", 0, hour))  # nicht kalt genug
        self.assertTrue(frost_step(True, "0.8", 0, 30 * hour))  # Eis hält, bis es taut
        self.assertFalse(frost_step(True, "1.5", 0, 30 * hour))
        self.assertTrue(frost_step(True, "unavailable", 0, 12 * hour))  # Sensor weg: Schutz bleibt
        self.assertFalse(frost_step(True, "unavailable", 0, 13 * hour))  # aber nicht für immer
        self.assertFalse(frost_step(False, "unavailable", 0, hour))
        self.assertTrue(raining("0.3"))
        self.assertTrue(raining("on"))
        self.assertFalse(raining("0.0"))

    def test_frost_haelt_position(self):
        state = RoomState(frost=True, manual=0)
        self.assertEqual(decide(RoomConfig(), state, House(Phase.NIGHT, 23.5), current=60), Decision(60, R.FROST))
        alarm = RoomState(frost=True, safety=100)  # Menschen vor Gerät
        self.assertEqual(decide(RoomConfig(), alarm, House(Phase.NIGHT, 23.5), current=60), Decision(100, R.SAFETY))

    def test_sicherheit_nennt_ausloeser(self):
        triggers = [{"entity": "binary_sensor.rauch", "states": ["on"], "home": 100, "away": None}]
        self.assertEqual(safety_trigger(triggers, {"binary_sensor.rauch": "on"}, True), ("binary_sensor.rauch", 100))
        self.assertIsNone(safety_trigger(triggers, {"binary_sensor.rauch": "on"}, False))

    def test_regen_weht_hinein(self):
        self.assertTrue(rain_in_why(180, "190", "20")[0])  # Büro Süd, Wind aus 190°
        self.assertFalse(rain_in_why(180, "10", "20")[0])  # Wind von der anderen Seite
        self.assertTrue(rain_in_why(0, "350", "20")[0])  # über Norden hinweg
        self.assertFalse(rain_in_why(180, "180", "2")[0])  # windstill: Regen fällt senkrecht
        self.assertTrue(rain_in_why(180, None, None)[0])  # ohne Messung im Zweifel schützen

    def test_regen_warum(self):
        self.assertEqual(rain_in_why(180, "195", "15"), (True, "blowing", 15))
        self.assertEqual(rain_in_why(180, "280", "15"), (False, "direction", 100))
        # Grenze des Kegels: 45° weht noch herein, 46° nicht mehr
        self.assertEqual(rain_in_why(180, "225", "15"), (True, "blowing", 45))
        self.assertEqual(rain_in_why(180, "226", "15"), (False, "direction", 46))
        self.assertEqual(rain_in_why(180, "195", "4"), (False, "calm", None))  # Vorgabe 5 km/h
        self.assertEqual(rain_in_why(180, "195", "4", wind_min=3), (True, "blowing", 15))
        self.assertEqual(rain_in_why(180, "195", "12", wind_min=15), (False, "calm", None))
        self.assertEqual(rain_in_why(None, "195", "15"), (True, "nodata", None))  # Fenster ohne Richtung
        # Schwelle 0: Wind zählt nicht, auch von hinten
        self.assertEqual(rain_in_why(180, "0", "20", wind_min=0), (True, "always", None))

    def test_regen_nachlauf(self):
        held, last = rain_in_step(None, False, 0)
        self.assertFalse(held)
        held, last = rain_in_step(last, True, 100)
        self.assertTrue(held)  # sofort an
        held, last = rain_in_step(last, False, 399)
        self.assertTrue(held)  # ein Ausreißer zurück: noch 5 Minuten
        held, last = rain_in_step(last, False, 400)
        self.assertFalse(held)

    def test_regenstufen_und_trocken(self):
        self.assertTrue(rain_at_least("0.4", rain_min(None, "light")))
        self.assertFalse(rain_at_least("0.4", rain_min(None, "moderate")))
        self.assertTrue(rain_at_least("2.5", rain_min(None, "moderate")))
        self.assertFalse(rain_at_least("9", rain_min(None, "heavy")))
        self.assertTrue(rain_at_least("on", rain_min(None, "heavy")))
        # eigene Schwelle schlägt die alte Stufe
        self.assertEqual(rain_min(1.5, "heavy"), 1.5)
        self.assertTrue(rain_at_least("1.5", rain_min(1.5, "heavy")))
        self.assertFalse(rain_at_least("1.4", rain_min(1.5, "light")))
        self.assertTrue(wet(0, 899))
        self.assertFalse(wet(0, 900))
        self.assertFalse(wet(None, 0))

    def test_regenspalt(self):
        state = RoomState(window=Window.TILTED, rain=True)
        self.assertEqual(decide(RoomConfig(), state, House(Phase.DAY, 12), current=100), Decision(10, R.RAIN))
        closed = RoomState(rain=True)  # Fenster zu: Regen egal
        self.assertEqual(decide(RoomConfig(), closed, House(Phase.DAY, 12), current=100), Decision(100, R.SCHEDULE))
        hand = RoomState(window=Window.OPEN, rain=True, manual=80)
        self.assertEqual(decide(RoomConfig(), hand, House(Phase.DAY, 12), current=80).reason, R.MANUAL)

    def test_sturm(self):
        storm, last = wind_step(None, "55", 50, 0)
        self.assertTrue(storm)
        storm, last = wind_step(last, "20", 50, 599)
        self.assertTrue(storm)  # erst nach 10 ruhigen Minuten vorbei
        storm, last = wind_step(last, "20", 50, 600)
        self.assertFalse(storm)
        self.assertEqual(decide(RoomConfig(), RoomState(wind=True, manual=0), House(Phase.NIGHT, 23.5), current=0),
                         Decision(100, R.WIND))

    def test_lamellen(self):
        self.assertEqual(blind_tilt(R.HEAT, Phase.DAY, 45), 45)
        self.assertEqual(blind_tilt(R.SCHEDULE, Phase.DAY, 45), 100)
        self.assertEqual(blind_tilt(R.VACATION, Phase.NIGHT, 45), 0)
        self.assertIsNone(blind_tilt(R.MANUAL, Phase.DAY, 45))

    def test_urlaub_versetzt(self):
        a, b = vacation_offset("kueche2026-11-01"), vacation_offset("buero2026-11-01")
        self.assertEqual(a, vacation_offset("kueche2026-11-01"))  # am selben Tag gleich
        self.assertNotEqual(a, b)
        offsets = [vacation_offset(f"raum{i}") for i in range(200)]
        self.assertTrue(all(0 <= s <= 1200 and -10 <= d <= 10 for s, d in offsets))
        self.assertGreater(len({d for _, d in offsets}), 15)  # wirklich gestreut
        self.assertEqual(lagged_phase(Phase.NIGHT, Phase.DAY, changed_at=0, now=599, offset=600), Phase.NIGHT)
        self.assertEqual(lagged_phase(Phase.NIGHT, Phase.DAY, changed_at=0, now=600, offset=600), Phase.DAY)
        self.assertEqual(lagged_phase(None, Phase.DAY, changed_at=0, now=0, offset=600), Phase.DAY)
        self.assertEqual(vacation_position(95, 10), 100)
        self.assertEqual(vacation_position(5, -10), 0)

    def test_lamellen_von_hand_bleiben(self):
        self.assertTrue(tilt_due(45, None))  # erstes Mal
        self.assertFalse(tilt_due(45, 45))  # schon geschickt: auch wenn jemand sie verstellt hat
        self.assertTrue(tilt_due(100, 45))  # neues Ziel, etwa Hitze vorbei
        self.assertFalse(tilt_due(None, 45))

    def test_einheiten(self):
        for value, unit, want in (("20", "m/s", 72), ("50", "km/h", 50), ("10", None, 10), ("10", "kn", 18.52),
                                  ("32", "°F", 0), ("75.2", "°F", 24), ("-3", "°C", -3), ("273.15", "K", 0),
                                  ("0.2", "in/h", 5.08), ("24", "mm/d", 1), ("2.5", "mm/h", 2.5)):
            with self.subTest(value=value, unit=unit):
                self.assertAlmostEqual(float(to_metric(value, unit)), want)
        self.assertEqual(to_metric("unavailable", "°F"), "unavailable")
        self.assertEqual(to_metric("on", None), "on")

    def test_stehen_bleiben(self):
        self.assertTrue(stand_still(R.FROST, False, True))
        self.assertTrue(stand_still(R.MANUAL, True, True))  # von Hand bewegt: so lassen
        self.assertFalse(stand_still(R.MANUAL, False, True))  # über die Gruppe: fahren
        self.assertTrue(stand_still(R.SITUATION, False, False))  # Situation „halten“
        self.assertFalse(stand_still(R.SITUATION, False, True))  # Situation mit Position
        self.assertFalse(stand_still(R.SCHEDULE, True, False))

    def test_aussperrschutz(self):
        nacht = House(Phase.NIGHT, 23.5)
        tuer = RoomState(window=Window.TILTED, door=True)  # einfacher Kontakt, als „gekippt“ gezählt
        self.assertEqual(decide(RoomConfig(), tuer, nacht, current=100), Decision(100, R.DOOR))
        schlaf = RoomState(window=Window.OPEN, door=True, asleep=True)
        self.assertEqual(decide(RoomConfig(), schlaf, nacht, current=100), Decision(100, R.DOOR))
        gruppe = RoomState(window=Window.OPEN, door=True, manual=0)  # „Alle runter“ per Sprache
        self.assertEqual(decide(RoomConfig(), gruppe, nacht, current=100), Decision(100, R.DOOR))
        zu = RoomState(door=True)
        self.assertEqual(decide(RoomConfig(), zu, nacht, current=100), Decision(0, R.SCHEDULE))
        fenster = RoomState(window=Window.TILTED)  # ein Fenster bleibt beim Lüftungsspalt
        self.assertEqual(decide(RoomConfig(), fenster, nacht, current=100), Decision(25, R.WINDOW_TILTED))
        alarm = RoomState(window=Window.OPEN, door=True, safety=0)  # Haus leer und Alarm: Sicherheit geht vor
        self.assertEqual(decide(RoomConfig(), alarm, nacht, current=100), Decision(0, R.SAFETY))
        tag = RoomState(window=Window.OPEN, door=True)
        self.assertEqual(decide(RoomConfig(), tag, House(Phase.DAY, 12), current=100), Decision(100, R.SCHEDULE))

    def test_hitzeschutz_schnell_rein_langsam_raus(self):
        hitze = Decision(70, R.HEAT)
        self.assertTrue(may_move(hitze, last_auto_move=0, now=60, closing=True))  # abschatten sofort
        self.assertFalse(may_move(hitze, last_auto_move=0, now=60, closing=False))
        self.assertFalse(may_move(Decision(100, R.SCHEDULE), last_auto_move=0, now=60, closing=False))  # öffnen mit Ruhe

    def test_nachsenden(self):
        log = CommandLog()
        log.sent("cover.a", 0, 25)
        self.assertFalse(log.retry_due("cover.a", 100, 59))
        self.assertTrue(log.retry_due("cover.a", 100, 60))  # nach einer Minute nicht angekommen
        self.assertFalse(log.retry_due("cover.a", 100, 200))  # nur einmal
        log.sent("cover.b", 0, 25)
        self.assertFalse(log.retry_due("cover.b", 26, 60))  # angekommen
        log.sent("cover.a", 300, 0)  # neues Ziel: wieder einmal erlaubt
        self.assertTrue(log.retry_due("cover.a", 100, 360))

    def test_fensterzustaende(self):
        self.assertIs(window_state("on", None, Window.TILTED), Window.TILTED)  # einfacher Kontakt
        self.assertIs(window_state("on", None, Window.OPEN), Window.OPEN)
        self.assertIs(window_state("on", "off", Window.TILTED), Window.OPEN)  # mit Kippsensor: ganz offen
        self.assertIs(window_state("on", "on", Window.OPEN), Window.TILTED)
        self.assertIs(window_state("tilted", None, Window.OPEN), Window.TILTED)  # Griff mit drei Zuständen
        self.assertIs(window_state("Open", None, Window.TILTED), Window.OPEN)
        self.assertIs(window_state("closed", None, Window.OPEN), Window.CLOSED)
        self.assertIs(window_state("off", "off", Window.OPEN), Window.CLOSED)
        self.assertIs(window_state(None, None, Window.OPEN), Window.CLOSED)

    def test_regen_je_fensterzustand(self):
        self.assertTrue(rain_protect(Window.OPEN, True, False, True))  # ganz offen: schon leichter Regen
        self.assertFalse(rain_protect(Window.TILTED, True, False, True))  # gekippt: erst ab der Stufe
        self.assertTrue(rain_protect(Window.TILTED, True, True, True))
        self.assertFalse(rain_protect(Window.OPEN, True, True, False))  # Wind von der anderen Seite
        self.assertFalse(rain_protect(Window.CLOSED, True, True, True))

    def test_naechste_fahrt(self):
        self.assertEqual(next_change(22, 23, 7), (1, Phase.NIGHT))
        self.assertEqual(next_change(1, 23, 7), (6, Phase.DAY))
        self.assertEqual(next_change(12, 23, 7), (11, Phase.NIGHT))
        self.assertEqual(next_change(23, 23, 7), (8, Phase.DAY))  # gerade begonnen: der nächste Wechsel zählt

    def test_fenster_hinweise(self):
        self.assertEqual(window_hint(Window.TILTED, 900, 5, 21, 12), "tilted_cold")
        self.assertIsNone(window_hint(Window.TILTED, 899, 5, 21, 12))
        self.assertEqual(window_hint(Window.OPEN, 600, 3, 21, 12), "open_cold")
        self.assertIsNone(window_hint(Window.OPEN, 3600, 15, 21, 12))  # nicht kalt
        self.assertEqual(window_hint(Window.OPEN, 0, 31, 25, 12), "heat")  # draußen viel wärmer
        self.assertIsNone(window_hint(Window.OPEN, 0, 26, 25, 12))
        self.assertIsNone(window_hint(Window.CLOSED, 9999, 0, 21, 12))

    def test_lueftungsrechner(self):
        # Werte von der Konzepttafel: draußen 8,1 °C und 99 %
        self.assertAlmostEqual(absolute_humidity(22.7, 66), 13.3, delta=0.1)
        self.assertAlmostEqual(absolute_humidity(8.1, 99), 8.2, delta=0.1)
        self.assertAlmostEqual(humidity_at(absolute_humidity(22.7, 66), 22.7), 66, delta=0.01)
        advice, after = ventilation(22.7, 66, 8.1, 99)
        self.assertEqual(advice, "ventilate")
        self.assertAlmostEqual(after, 41, delta=1)
        self.assertEqual(ventilation(24, 50, 30, 60)[0], "close")  # schwüler Sommer
        self.assertEqual(ventilation(24, 40, 18, 50)[0], "cool")  # kühler und nicht feuchter
        self.assertEqual(ventilation(24, 40, 20, 70)[0], "neutral")  # kühler, aber mehr Wasser in der Luft
        self.assertEqual(ventilation(20, 50, 20, 50)[0], "neutral")

    def test_schimmelwarner(self):
        level, rh = mold_risk(22.7, 66, 8.1)
        self.assertEqual(level, "high")  # Badezimmer von der Tafel
        self.assertAlmostEqual(rh, 85, delta=1.5)
        self.assertEqual(mold_risk(19.1, 63, 8.1)[0], "medium")
        self.assertEqual(mold_risk(21, 40, 8.1)[0], "low")
        self.assertEqual(mold_risk(20, 60, 0, wall=19)[0], "low")  # gemessene Wand statt Schätzung

    def test_himmelsrichtung(self):
        self.assertEqual(direction_range("e"), (45, 135))
        self.assertEqual(direction_range("n"), (315, 45))
        self.assertTrue(in_range(10, *direction_range("n")))

    def test_tagesphase(self):
        self.assertEqual(phase_for(23.5, 23, 7, dark=True), Phase.NIGHT)
        self.assertEqual(phase_for(6.9, 23, 7, dark=False), Phase.NIGHT)
        self.assertEqual(phase_for(7.5, 23, 7, dark=True), Phase.DUSK)  # dunkler Wintermorgen: Spalt wie abends
        self.assertEqual(phase_for(7.5, 23, 7, dark=False), Phase.DAY)
        self.assertEqual(phase_for(17, 23, 7, dark=True), Phase.DUSK)
        self.assertEqual(phase_for(17, 23, 7, dark=False), Phase.DAY)

    def test_dunkler_tag_nach_sonnenhoehe(self):
        for elevation, want in ((15, Phase.GLOOMY), (5, Phase.GLOOMY), (4.9, Phase.DUSK), (-3, Phase.DUSK), (None, Phase.DUSK)):
            with self.subTest(elevation=elevation):
                self.assertEqual(gloomy_phase(Phase.DUSK, elevation), want)
        # nur aus der Dämmerung: heller Tag und Nacht bleiben, auch im Sommer bei hoher Sonne
        self.assertEqual(gloomy_phase(Phase.DAY, 50), Phase.DAY)
        self.assertEqual(gloomy_phase(Phase.NIGHT, 50), Phase.NIGHT)

    def test_handbetrieb_erkennen(self):
        log = CommandLog(grace=120)
        self.assertTrue(log.is_manual("c", 100, 50, now=10))
        log.sent("c", now=10)
        self.assertFalse(log.is_manual("c", 100, 25, now=60))  # eigene Fahrt
        self.assertTrue(log.is_manual("c", 25, 60, now=200))  # später von Hand
        self.assertFalse(log.is_manual("c", 60, 61, now=300))  # Messrauschen
        self.assertFalse(log.is_manual("c", None, 26, now=300))  # Neustart
        # manche melden unterwegs jeden kleinen Schritt: zusammen ist es trotzdem eine Handfahrt
        steps = [log.is_manual("c", p + 1, p, now=400) for p in range(25, 19, -1)]
        self.assertEqual(steps, [False, False, True, False, False, True])

    def test_waehrend_der_fahrt_nicht_nachsenden(self):
        log = CommandLog(grace=120)
        log.sent("c", now=0, target=25)
        self.assertTrue(log.in_flight("c", 25, now=30))
        self.assertFalse(log.in_flight("c", 70, now=30))  # neues Ziel geht sofort raus
        self.assertFalse(log.in_flight("c", 25, now=130))  # nicht angekommen: nachsenden

    def test_aufstehpause(self):
        self.assertTrue(still_asleep(True, None, 0))
        self.assertFalse(still_asleep(False, 30, 0))  # ohne Pause sofort wach
        self.assertTrue(still_asleep(False, 120, 600))  # kurz auf Klo
        self.assertFalse(still_asleep(False, 600, 600))  # Pause vorbei
        self.assertFalse(still_asleep(False, None, 600))  # Sensor fehlt

    def test_schlafen_ueber_leistung(self):
        self.assertTrue(sleep_on("on", None))
        self.assertFalse(sleep_on("off", None))
        self.assertTrue(sleep_on("35.2", 5))  # Gerät läuft
        self.assertFalse(sleep_on("1.1", 5))  # Standby
        self.assertTrue(sleep_on("5", 5))  # „ab 5 W“: das Gerät läuft mit genau 5 W
        self.assertFalse(sleep_on("4.9", 5))
        self.assertFalse(sleep_on("unavailable", 5))
        self.assertFalse(sleep_on(None, 5))

    def test_beim_verlassen(self):
        W, D = LEAVE_WAITING, LEAVE_DONE
        self.assertEqual(leave_step(W, 0, 60, False, True, False), (W, None))  # GPS kann noch springen
        self.assertEqual(leave_step(W, 0, 120, False, True, False), (LEAVE_WARNED, "warn_person"))
        self.assertEqual(leave_step(LEAVE_WARNED, 0, 300, False, True, False), (LEAVE_WARNED, None))
        self.assertEqual(leave_step(LEAVE_WARNED, 0, 420, False, True, False), (LEAVE_FORWARDED, "warn_others"))
        self.assertEqual(leave_step(LEAVE_FORWARDED, 0, 900, False, True, False), (LEAVE_FORWARDED, None))
        # nur ein Fenster offen: keine Weiterleitung an die anderen
        self.assertEqual(leave_step(LEAVE_WARNED, 0, 900, False, False, True), (LEAVE_WARNED, None))
        self.assertEqual(leave_step(W, 0, 30, True, True, False), (D, None))  # doch zu Hause
        self.assertEqual(leave_step(LEAVE_WARNED, 0, 200, False, False, False), (D, None))  # zugemacht
        self.assertEqual(leave_step(D, 0, 999, False, True, True), (D, None))  # „Ist gewollt“ bleibt erledigt

    def test_situation_waehlen(self):
        tv = {"entity": "media_player.tv", "states": ["on", "playing"], "position": None}
        kino = {"entity": "input_boolean.kino", "states": ["on"], "position": 0}
        both = [kino, tv]
        self.assertEqual(situation_hold(both, {"media_player.tv": "off"}, 100, None, None), (None, None, None))
        # Fernseher geht an: die jetzige Position wird gemerkt und gehalten
        self.assertEqual(situation_hold(both, {"media_player.tv": "playing"}, 25, None, None), ("media_player.tv", 25, 25))
        # später hat der Raum sich bewegt, gehalten wird weiter die gemerkte
        self.assertEqual(
            situation_hold(both, {"media_player.tv": "on"}, 70, "media_player.tv", 25), ("media_player.tv", 25, 25)
        )
        # Kinomodus steht vorne und hat eine feste Position
        self.assertEqual(
            situation_hold(both, {"media_player.tv": "on", "input_boolean.kino": "on"}, 25, "media_player.tv", 25),
            ("input_boolean.kino", 25, 0),
        )

    def test_abendkuehlung_schwelle(self):
        self.assertTrue(at_least("24", 24))  # wie die alte Automation: unter 24 °C wird geschlossen
        self.assertTrue(at_least("25.3", 24))
        self.assertFalse(at_least("23.9", 24))
        self.assertFalse(at_least("unavailable", 24))
        self.assertFalse(at_least(None, 24))

    def test_sicherheit_ausloeser(self):
        alarm = {"entity": "alarm_control_panel.alarmanlage", "states": ["triggered"], "home": None, "away": 0}
        rauch = {"entity": "binary_sensor.rauch", "states": ["on"], "home": 100, "away": 100}
        both = [alarm, rauch]
        self.assertIsNone(safety_trigger(both, {"alarm_control_panel.alarmanlage": "armed_away"}, False))
        self.assertEqual(safety_trigger(both, {"alarm_control_panel.alarmanlage": "triggered"}, False), ("alarm_control_panel.alarmanlage", 0))
        # zu Hause tut der Alarm nichts, damit niemand eingesperrt wird
        self.assertIsNone(safety_trigger(both, {"alarm_control_panel.alarmanlage": "triggered"}, True))
        # Rauch geht immer hoch, auch wenn der Alarm vorne steht und nichts tut
        self.assertEqual(
            safety_trigger(both, {"alarm_control_panel.alarmanlage": "triggered", "binary_sensor.rauch": "on"}, True),
            ("binary_sensor.rauch", 100),
        )

    def test_wecker(self):
        alarm, noon = 6.5 * 3600, 12 * 3600
        self.assertIsNone(wake_until(alarm, 6 * 3600, None, 0, noon))  # noch nicht
        self.assertEqual(wake_until(alarm, 6.25 * 3600, None, 900, noon), noon)  # 15 Minuten Vorlauf
        # nach dem Klingeln meldet das Handy die Weckzeit von morgen, der Raum bleibt trotzdem wach
        self.assertEqual(wake_until(alarm + 86400, 8 * 3600, noon, 0, noon), noon)
        self.assertIsNone(wake_until(alarm + 86400, noon, noon, 0, noon))  # mittags vorbei
        self.assertIsNone(wake_until(alarm, 8 * 3600, None, 0, noon))  # Neustart lange danach
        self.assertEqual(wake_phase(Phase.NIGHT, True, False), Phase.DUSK)  # dunkel: Spalt
        self.assertEqual(wake_phase(Phase.NIGHT, True, True), Phase.NIGHT)  # dunkel: warten
        self.assertEqual(wake_phase(Phase.NIGHT, False, True), Phase.DAY)
        self.assertEqual(wake_phase(Phase.DUSK, True, False), Phase.DUSK)

    def test_nicht_erreichbar_melden(self):
        down, sent = {}, set()
        self.assertEqual(due_unreachable(down, sent, {"cover.kueche"}, 0), [])
        self.assertEqual(due_unreachable(down, sent, {"cover.kueche"}, 899), [])
        self.assertEqual(due_unreachable(down, sent, {"cover.kueche"}, 900), ["cover.kueche"])
        self.assertEqual(due_unreachable(down, sent, {"cover.kueche"}, 2000), [])  # nur einmal je Ausfall
        self.assertEqual(due_unreachable(down, sent, set(), 2100), [])  # wieder da
        self.assertEqual(due_unreachable(down, sent, {"cover.kueche"}, 2200), [])  # neuer Ausfall beginnt neu
        self.assertEqual(due_unreachable(down, sent, {"cover.kueche"}, 3100), ["cover.kueche"])

    def test_vorhang(self):
        self.assertEqual(curtain_position(Decision(90, R.SCHEDULE), Phase.GLOOMY), 100)  # dunkler Tag ist Tag
        self.assertEqual(blind_tilt(R.SCHEDULE, Phase.GLOOMY, 50), 100)
        self.assertEqual(blind_tilt(R.SCHEDULE, Phase.DUSK, 50), 0)
        self.assertEqual(curtain_position(Decision(100, R.SCHEDULE), Phase.DAY), 100)
        self.assertEqual(curtain_position(Decision(25, R.SCHEDULE), Phase.DUSK), 0)  # Sichtschutz am Abend
        self.assertEqual(curtain_position(Decision(70, R.HEAT), Phase.DAY), 100)  # Hitzeschutz wirkt innen kaum
        self.assertEqual(curtain_position(Decision(25, R.WINDOW_TILTED), Phase.NIGHT), 0)  # kein Lüftungsspalt
        self.assertEqual(curtain_position(Decision(25, R.SLEEP), Phase.DAY), 0)
        self.assertEqual(curtain_position(Decision(0, R.SITUATION), Phase.DAY), 0)  # Kinomodus
        self.assertEqual(curtain_position(Decision(60, R.MANUAL), Phase.NIGHT), 60)

    def test_richtung_in_grad(self):
        self.assertEqual(direction_range(172), (127, 217))  # auf der Karte gemessen
        self.assertEqual(direction_range(20), (335, 65))
        self.assertEqual(direction_range("s"), (135, 225))

    def test_wecker_nur_zu_hause(self):
        self.assertFalse(away("home"))
        self.assertTrue(away("not_home"))
        self.assertTrue(away("Arbeit"))  # andere Zone
        self.assertFalse(away(None))  # Sensor gehört keiner Person
        self.assertFalse(away("unknown"))  # lieber wecken als verschlafen

    def test_durchsage_mit_ruhe(self):
        last = {}
        self.assertFalse(may_announce("a", 0, last, quiet=True))  # nachts oder jemand schläft
        self.assertTrue(may_announce("a", 0, last, quiet=False))
        self.assertFalse(may_announce("a", 1799, last, quiet=False))  # dieselbe nicht sofort wieder
        self.assertTrue(may_announce("b", 1799, last, quiet=False))  # eine andere schon
        self.assertTrue(may_announce("a", 1800, last, quiet=False))

    def test_winkel_mit_ueberlauf(self):
        self.assertTrue(in_range(350, 300, 30))
        self.assertTrue(in_range(10, 300, 30))
        self.assertFalse(in_range(180, 300, 30))
        self.assertTrue(situation_active(23.5, 22, 6))
        self.assertFalse(situation_active(12, 22, 6))


if __name__ == "__main__":
    unittest.main()
