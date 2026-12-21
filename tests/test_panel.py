"""Die Einstellungsseite: Texte auf Deutsch und Englisch gleich, Auswahllisten passend zu const.py."""

import ast
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

BASE = Path(__file__).parents[1] / "custom_components" / "facade_conductor"
PANEL = (BASE / "frontend" / "panel.js").read_text(encoding="utf-8")
STRINGS = json.loads((BASE / "frontend" / "strings.json").read_text(encoding="utf-8"))


def _const(name):
    tree = ast.parse((BASE / "const.py").read_text(encoding="utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == name)
    if isinstance(node.value, ast.List | ast.Tuple):
        return [e.value if isinstance(e, ast.Constant) else _const_value(tree, e.id) for e in node.value.elts]
    return node.value.value


def _const_value(tree, name):
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == name)
    return node.value.value


def _js_list(name):
    match = re.search(rf"const {name} = \[(.*?)\];", PANEL)
    return re.findall(r'"(\w+)"', match.group(1))


def _section_groups():
    block = re.search(r"const SECTION_GROUPS = \{(.*?)\};", PANEL, re.S).group(1)
    return {g: re.findall(r'"(\w+)"', ids) for g, ids in re.findall(r"(\w+): \[(.*?)\]", block)}


def _node(names, call):
    """Die genannten Hilfsfunktionen aus panel.js in Node ausführen und das Ergebnis als JSON lesen."""
    source = "".join(re.search(rf"const {n} = .*?;\n(?=const |// |\n)", PANEL, re.S).group(0) for n in names)
    out = subprocess.run(["node", "-e", source + f"console.log(JSON.stringify({call}));"], capture_output=True,
                         encoding="utf-8", check=True)
    return json.loads(out.stdout)


class Einstellungsseite(unittest.TestCase):
    def test_gleiche_schluessel(self):
        self.assertEqual(set(STRINGS["de"]), set(STRINGS["en"]))

    def test_texte_mit_version_laden(self):
        # ohne die Versionsnummer zeigte der Browser nach einem Update Schlüssel statt Texte
        self.assertIn("strings.json${new URL(import.meta.url).search}", PANEL)

    def test_listen_wie_in_const(self):
        self.assertEqual(_js_list("MODES"), _const("MODES"))
        self.assertEqual(_js_list("DIRECTIONS"), _const("DIRECTION_OPTIONS"))
        self.assertEqual(_js_list("POSITIONS"), list(_const("POSITION_KEYS")))
        self.assertEqual(_js_list("GROUPS"), _const("GROUP_OPTIONS"))
        self.assertEqual(_js_list("WINDOW_CLASSES"), _const("WINDOW_CLASSES"))
        self.assertEqual(_js_list("EVENTS"), _const("EVENTS"))
        self.assertTrue(set(_js_list("DOOR_CLASSES")) <= set(_const("WINDOW_CLASSES")))

    def test_raumseite_uebersicht_und_zeilen(self):
        self.assertEqual(_js_list("ROOM_PARTS")[0], "overview")  # die Übersicht ist der Einstieg
        # Zeile öffnet das Detailfenster von Home Assistant; das Ereignis muss aus dem Shadow DOM heraus
        more = re.search(r"\n  _moreInfo\(entityId\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn('new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true })', more)
        # Kopieren auch ohne HTTPS: dort fehlt navigator.clipboard
        copy = re.search(r"\n  async _copy\(text\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("window.isSecureContext && navigator.clipboard", copy)
        self.assertIn('document.execCommand("copy")', copy)
        self.assertLess(copy.index("navigator.clipboard"), copy.index("execCommand"))
        # fehlende Quellen eines Raums über seine id, nicht über den Namen (Bad steckt in Badezimmer)
        self.assertIn("this._missing(info).filter((s) => s.rooms.includes(room.id))", PANEL)

    def test_seitenleisten_gleich_gebaut(self):
        # Räume und Einstellungen: dunklere Gruppenköpfe, eingerückte Unterpunkte mit Linie dazwischen
        self.assertIn('<div class="nhead">${esc(this._t(`grp_${g}`))}</div>', PANEL)
        self.assertIn('<button class="room sub" data-sec="${s}"', PANEL)
        self.assertIn('<button class="room nhead" data-room="${esc(r.id)}"', PANEL)
        self.assertIn('<button class="room sub" data-part="${p}"', PANEL)
        head = re.search(r"\n  \.nhead \{([^}]*)\}", PANEL)
        self.assertIn("background: var(--primary-background-color", head.group(1))
        # .room setzt den Hintergrund auf none; .nhead gewinnt nur, wenn es danach steht
        self.assertGreater(head.start(), PANEL.index("\n  .room {"))
        line = re.search(r"\n  \.room\.sub \+ \.room\.sub::before \{([^}]*)\}", PANEL).group(1)
        self.assertIn("border-top: 1px solid var(--divider-color)", line)
        sub = re.search(r"\n  \.room\.sub \{([^}]*)\}", PANEL).group(1)
        self.assertIn("position: relative", sub)
        self.assertIn("padding-left: 28px", sub)
        self.assertIn("left: 28px", line)  # Linie beginnt an der Einrückung

    def test_erklaerungen_hinter_fragezeichen(self):
        # jede lange Erklärung steckt hinter „?“; offen bleibt sie über das Neuzeichnen wie eine Rubrik
        self.assertNotRegex(PANEL, r'<p class="muted">\$\{esc\(this\._t\("\w+_hint"\)\)\}</p>\n')
        self.assertGreaterEqual(len(re.findall(r'\$\{this\._hint\("\w+_hint"\)\}', PANEL)), 25)
        hint = re.search(r"\n  _hint\(key\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn('data-section="${id}" ${this._open.has(id) ? "open" : ""}', hint)
        # die Regeln der Rubriken (Pfeil, Abstand) dürfen das „?“ darin nicht treffen
        self.assertNotRegex(PANEL, r"\n  \.section(\[open\])? summary")
        self.assertIn("  .section > summary::before", PANEL)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_fehlerbox_oben_in_der_uebersicht(self):
        # die Methode selbst ausführen, mit Texten als Schlüssel
        body = re.search(r"\n  _alerts\(info\) \{(.*?)\n  \}\n", PANEL, re.S).group(1)
        fake = "{_t: (k, v) => k + (v ? JSON.stringify(v) : ''), _name: (id) => id}"
        info = {"mode": "off", "safety": "alarm", "unreachable": ["cover.a"], "frost": True, "wind": True,
                "rooms": [{"name": "Büro", "data": {"covers": ["cover.a"]}}]}
        call = f"(function(info) {{{body}}}).call({fake}, {json.dumps(info)}).map((a) => [a.text, a.more || null, a.go || null])"
        out = subprocess.run(["node", "-e", f"console.log(JSON.stringify({call}));"], capture_output=True, encoding="utf-8", check=True)
        rows = json.loads(out.stdout)
        self.assertEqual([r[0].split("{")[0] for r in rows], ["alert_off", "alert_safety_idle", "alert_unreachable", "frost_now", "wind_now"])
        self.assertIn('"name":"alarm_action"', rows[1][0])
        self.assertEqual(rows[2][1], "cover.a")  # Details öffnen am Rollladen
        self.assertIn('"room":"Büro"', rows[2][0])
        run = lambda info: json.loads(subprocess.run(
            ["node", "-e", f"console.log(JSON.stringify((function(info) {{{body}}}).call({fake}, {json.dumps(info)})));"],
            capture_output=True, encoding="utf-8", check=True).stdout)
        for mode in ("auto", "dry_run"):  # der Probelauf ist kein Fehler
            with self.subTest(mode=mode):
                quiet = {"mode": mode, "safety": None, "unreachable": [], "frost": False, "wind": False, "rooms": []}
                self.assertEqual(run(quiet), [])
        # Sicherheit: nur in Automatik heißt es, die Räume stünden richtig
        for mode, key in (("auto", "alert_safety{"), ("dry_run", "alert_safety_idle"), ("off", "alert_safety_idle")):
            with self.subTest(safety=mode):
                texts = [a["text"] for a in run({**info, "mode": mode, "unreachable": [], "frost": False, "wind": False})]
                self.assertTrue(any(t.startswith(key) for t in texts), texts)
        # ein Rollladen in keinem Raum mehr ist nicht Sache von Facade Conductor
        self.assertEqual(run({**info, "mode": "auto", "safety": None, "frost": False, "wind": False, "rooms": []}), [])
        # die Box selbst: Kopf, Details am Rollladen, ohne Fehler gar nichts
        box = re.search(r"\n  _alertBox\(info\) \{(.*?)\n  \}\n", PANEL, re.S).group(1)
        esc_src = re.search(r"const esc = .*?;\n", PANEL, re.S).group(0)
        this = (f"{{_t: (k) => k, _name: (id) => id, _goAttr: (g) => 'data-go=\"x\"', "
                f"_alerts: function(info) {{{body}}}}}")
        render = lambda i: subprocess.run(
            ["node", "-e", esc_src + f"console.log(JSON.stringify((function(info) {{{box}}}).call({this}, {json.dumps(i)})));"],
            capture_output=True, encoding="utf-8", check=True).stdout
        html = json.loads(render({**info, "mode": "auto", "safety": None, "frost": False, "wind": False}))
        self.assertIn('<section class="alerts"', html)
        self.assertIn('data-more="cover.a"', html)
        self.assertEqual(json.loads(render({"mode": "auto", "safety": None, "unreachable": [], "frost": False, "wind": False, "rooms": []})), "")
        # ganz oben, vor allem anderen, auf jedem Weg aus der Übersicht
        overview = re.search(r"\n  _overview\(info\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        # die Rückgaben der Übersicht selbst beginnen mit Bausteinen; die Raumkarten darin mit Markup
        returns = re.findall(r"return `(\$\{[^`]{0,40})", overview)
        self.assertGreaterEqual(len(returns), 2)
        for start in returns:
            self.assertTrue(start.startswith("${alerts}"), start)
        # Frost und Sturm stehen nur noch in der Box, nicht zusätzlich als Chip
        status = re.search(r"\n  _status\(info, sources\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertNotIn("frost_now", status)
        self.assertNotIn("wind_now", status)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_aussentemperatur_in_der_einheit_der_grenze(self):
        body = re.search(r"\n  _status\(info, sources\) \{(.*?)\n  \}\n", PANEL, re.S).group(1)
        info = {"house": {"weather": "weather.x", "hot_temperature": 23}, "persons": [], "rooms": []}
        for value, unit, want in ((86, "°F", "30 °C"), (30.5, "°C", "30.5 °C"), (12, None, "12 °C")):
            with self.subTest(unit=unit):
                states = {"weather.x": {"attributes": {"temperature": value, "temperature_unit": unit}}}
                fake = f"{{_hass: {{states: {json.dumps(states)}}}, _goAttr: () => '', _t: (k, v) => k + ' ' + (v ? v.t : '')}}"
                out = subprocess.run(["node", "-e", "const esc = String, worstMold = () => null, sourceState = () => 'ok';"
                                      f"console.log((function(info, sources) {{{body}}}).call({fake}, {json.dumps(info)}, []));"],
                                     capture_output=True, encoding="utf-8", check=True).stdout
                self.assertIn(f"chip_outside {want}<", out)

    def test_fensterregel_nennt_offen(self):
        # hinter dem Zustand „Geschlossen“ las sich „zählt als gekippt“ wie eine Aussage über das geschlossene Fenster
        self.assertTrue(STRINGS["de"]["counts_as"].startswith("offen "))
        self.assertTrue(STRINGS["en"]["counts_as"].startswith("open "))
        # Griff oder Kippsensor melden gekippt selbst, dort entfällt die Regel
        self.assertRegex(PANEL, r'window_sensor\.startsWith\("binary_sensor\."\) && !r\.data\.window_tilt_sensor\s*\?\s*` · \$\{esc\(this\._t\("counts_as"')

    def test_gruppen_enthalten_jede_rubrik_einmal(self):
        groups = _section_groups()
        self.assertGreaterEqual(len(groups), 3)
        self.assertEqual([s for ids in groups.values() for s in ids], _js_list("SECTIONS"))

    def test_quellen_zeigen_auf_rubriken_und_abschnitte(self):
        house = re.findall(r'\["\w+", "(\w+)", "(\w+)"\]', re.search(r"const HOUSE_SOURCES = \[(.*?)\];", PANEL, re.S).group(1))
        room = re.findall(r'\["\w+", "(\w+)", "(\w+)"\]', re.search(r"const ROOM_SOURCES = \[(.*?)\];", PANEL, re.S).group(1))
        self.assertGreater(len(house), 5)
        self.assertGreater(len(room), 5)
        for label, section in house:
            with self.subTest(label=label):
                self.assertIn(section, _js_list("SECTIONS"))
                self.assertIn(label, STRINGS["de"])
        for label, part in room:
            with self.subTest(label=label):
                self.assertIn(part, _js_list("ROOM_PARTS"))
                self.assertIn(label, STRINGS["de"])

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_zustand_einer_quelle(self):
        cases = [
            ("sensor.a", None, "gone"),
            ("sensor.a", {"state": "unavailable"}, "down"),
            ("binary_sensor.a", {"state": "unknown"}, "unknown"),
            ("cover.a", {"state": "unknown"}, "unknown"),
            ("sensor.a", {"state": "unknown"}, "ok"),  # Weckzeit ohne Wecker
            ("binary_sensor.a", {"state": "off"}, "ok"),
        ]
        got = _node(["sourceState"], f"{json.dumps([c[:2] for c in cases])}.map(([id, s]) => sourceState(id, s))")
        self.assertEqual(got, [c[2] for c in cases])
        got = _node(["RANK", "worst"], '[[], ["ok", "missing"], ["unknown", "down", "ok"], ["ok", "gone"]].map(worst)')
        self.assertEqual(got, ["ok", "missing", "down", "gone"])

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_tageslichtkurve(self):
        now, keep = 200000, 86400
        start = now - keep
        # alle 60 s ein Punkt, ab 08:00 Fensterzeit hell bis 100 000 lx, dazwischen 20 Minuten Lücke (Neustart)
        points = [[t, 100000 if 30000 < t - start < 50000 else 0, 100000 if 30000 < t - start < 50000 else 0]
                  for t in range(start, now, 60) if not 60000 < t - start < 61200]
        events = [[start - 5000, "night", "start"], [start + 20000, "dusk", "time"], [start + 30500, "day", "light"],
                  [start + 50500, "dusk", "light"], [start + 70000, "night", "start"]]  # Neustart in der Nacht
        points.insert(0, [start - 3600, 50000, 50000])  # zu alt: läge links neben der Achse
        data = {"points": points, "events": events, "now": now, "keep": keep}
        opts = ('{dark: 1500, bright: 3000, darkText: "D", brightText: "B", title: "T", '
                'label: {day: "Tag", dusk: "Dämmerung", night: "Nacht"}, pos: {day: 100, dusk: 30, night: 0}, '
                'time: (t) => String(t), hour: (t) => Math.floor(t / 3600) % 24}')
        svg = _node(["DAY", "daylightSvg", "esc"], f"daylightSvg({json.dumps(data)}, {opts})")
        marks = re.findall(r'<line class="mark (\w+)"', svg)
        self.assertEqual(marks, ["time", "light", "light"])  # ein Start ist kein Wechsel, auch im Fenster nicht
        self.assertIn(f">{start + 30500} Tag · 100 %<", svg)
        # Hintergrund: Nacht vom Fensteranfang, Dämmerung, Dämmerung, Nacht; Tag bleibt frei
        self.assertEqual(re.findall(r'<rect class="(night|dusk)"', svg), ["night", "dusk", "dusk", "night"])
        y = {cls: float(re.search(rf'class="thr {cls}"[^>]*y1="([\d.]+)"', svg).group(1)) for cls in ("bright", "dark")}
        self.assertLess(y["bright"], y["dark"])  # hell liegt höher
        # logarithmisch: 100 000 lx oben, die Schwellen über der Mitte; linear läge 1500 lx fast am Boden (228)
        self.assertIn(">100k<", svg)
        self.assertLess(y["dark"], 228 - 0.5 * (228 - 56))
        # Lücke: jede Linie beginnt zweimal neu; nichts links neben der Achse
        for cls in ("raw", "mean"):
            path = re.search(rf'class="{cls}" d="([^"]*)"', svg).group(1)
            self.assertEqual(path.count("M"), 2, cls)
            self.assertGreaterEqual(min(float(x) for x in re.findall(r"[ML]([\d.-]+) ", path)), 40, cls)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_dunkler_tag_im_haus(self):
        # leer wird als null gespeichert und heißt wie Dämmerung; im Feld steht deren Wert grau
        body = re.search(r"\n  _housePos\(key\) \{(.*?)\n  \}\n", PANEL, re.S).group(1)
        self.assertIn('this._check(el, key === "gloomy", this._info.positions[key])', PANEL)
        self.assertIn("saveHouse({ positions: { [key]: num(el.value) } }", PANEL)
        for value, want, bad in (("null", 'value="" placeholder="25"', "null"), ("0", 'value="0">', "placeholder")):
            fake = f"{{_t: (k) => k, _info: {{positions: {{dusk: 25, gloomy: {value}}}}}}}"
            out = subprocess.run(["node", "-e", f"const esc = (s) => String(s ?? ''); console.log((function(key) {{{body}}}).call({fake}, 'gloomy'));"],
                                 capture_output=True, encoding="utf-8", check=True).stdout
            with self.subTest(value=value):
                self.assertIn(want, out)
                self.assertNotIn(bad, out)
        # die Kurve nennt die Position, die wirklich gilt
        self.assertIn("gloomy: this._info.positions.gloomy ?? this._info.positions.dusk", PANEL)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_karte_ueber_home_assistant(self):
        # OpenStreetMap sperrt Anfragen ohne Referer, und den lässt Home Assistant immer weg
        self.assertNotIn("tile.openstreetmap.org", PANEL)
        view = re.search(r"\n  _mapView\(\) \{(.*?)\n  \}\n", PANEL, re.S).group(1)
        fake = "{_t: (k) => k, _map: {room: 'r', token: 'a/b'}, _hass: {config: {latitude: 0, longitude: 0}}}"
        out = subprocess.run(["node", "-e", f"const esc = String; console.log((function() {{{view}}}).call({fake}));"],
                             capture_output=True, encoding="utf-8", check=True).stdout
        tiles = re.findall(r'<img alt="" src="([^"]*)"', out)
        self.assertEqual(len(tiles), 9)
        # Breite 0, Länge 0 liegt genau in der Mitte: Kachel 2^18, ringsum je eine
        self.assertEqual(tiles[0], "/api/map_tiles/raster/19/262143/262143.png?token=a%2Fb")
        self.assertEqual(tiles[4], "/api/map_tiles/raster/19/262144/262144.png?token=a%2Fb")
        # Vorschrift von OpenStreetMap: Quelle mit Link auf der Karte selbst
        box = re.search(r'<div class="map" data-map>.*?</div>', out, re.S).group(0)
        self.assertIn('href="https://www.openstreetmap.org/copyright"', box)
        # den Kartendienst gibt es erst ab Home Assistant 2026.9
        need = json.loads((BASE.parents[1] / "hacs.json").read_text(encoding="utf-8"))["homeassistant"]
        self.assertGreaterEqual([int(x) for x in need.split(".")], [2026, 9, 0])

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_karte_oeffnen(self):
        self.assertIn('"[data-map-open]")?.addEventListener("click", () => this._openMap())', PANEL)
        body = re.search(r"\n  async _openMap\(\) \{(.*?)\n  \}\n", PANEL, re.S).group(1)

        def run(reply, during=""):
            script = f"""const log = []; const p = {{_room: "r1", _map: null, _compass: null, _t: (k, v) => k + v.msg,
                _fail: (t) => log.push(t), _render: () => log.push("render")}};
                p._hass = {{callWS: async (m) => {{ log.push(m.type); {during}; {reply} }}}};
                (async function() {{{body}}}).call(p).then(() => console.log(JSON.stringify([log, p._map])));"""
            return json.loads(subprocess.run(["node", "-e", script], capture_output=True, encoding="utf-8", check=True).stdout)

        ask, ok = "map_tiles/access_token", 'return {token: "t"}'
        self.assertEqual(run(ok), [[ask, "render"], {"room": "r1", "token": "t"}])
        # lehnt Home Assistant ab, steht der Grund da statt einer leeren Karte
        self.assertEqual(run('throw {message: "weg"}'), [[ask, "errorweg"], None])
        # wer inzwischen den Raum wechselt oder den Kompass öffnet, bekommt keine Karte
        self.assertEqual(run(ok, 'p._room = "r2"'), [[ask], None])
        self.assertEqual(run(ok, "p._compass = {}"), [[ask], None])

    def test_tageslichtkurve_abruf_endet_mit_dem_panel(self):
        # eine Antwort, die erst nach dem Schließen kommt, darf keinen neuen Minutenabruf anstoßen
        body = re.search(r"\n  async _loadLog\(kind\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertRegex(body, r"if \(!box \|\| !this\.isConnected\) return;")
        self.assertLess(body.index("isConnected"), body.index("setTimeout"))
        # „jetzt“ nur mit einem Punkt aus den letzten 5 Minuten
        self.assertIn("d.points.at(-1)?.[0] > d.now - 300", PANEL)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_regenkurve(self):
        # zwei Stunden statt 24, sonst wird die Kommandozeile für Node zu lang
        now, keep = 200000, 7200
        start = now - keep
        # Regen 0 bis 3 mm/h, Wind 12 km/h mit fünf Minuten ohne Messung, Schutz im Raum r1 von Minute 60 bis 90
        points = [[t, 3 if 60 <= (t - start) // 60 < 100 else 0, None if 30 <= (t - start) // 60 < 35 else 12,
                   ["r1"] if 60 <= (t - start) // 60 < 90 else []] for t in range(start, now, 60)]
        data = {"points": points, "now": now, "keep": keep}
        names = ["DAY", "spansOf", "RAIN", "lineSvg", "esc"]

        def svg(i, cls, floor, thr):
            opts = (f'{{i: {i}, cls: "{cls}", floor: {floor}, thr: {thr}, thrText: "S", title: "X", width: 720, '
                    'time: (t) => String(t), hour: () => 1}')
            return _node(names, f"lineSvg({json.dumps(data)}, {opts})")

        rain, wind = svg(1, "rain", 1, 2.5), svg(2, "wind", 10, 5)
        # genau ein hinterlegter Abschnitt, eine halbe Stunde breit: (720 - 48) / 4
        rects = re.findall(r'<rect class="prot" x="([\d.]+)" y="\d+" width="([\d.]+)"', rain)
        self.assertEqual(len(rects), 1)
        self.assertAlmostEqual(float(rects[0][1]), 168, delta=0.2)
        # Schwelle 2,5 bei Obergrenze 4 (die 1,5-fache Schwelle, aufgerundet)
        bottom, top = 110, 8
        y = float(re.search(r'class="thr rain"[^>]*y1="([\d.]+)"', rain).group(1))
        self.assertAlmostEqual(y, bottom - 2.5 / 4 * (bottom - top), delta=0.2)
        # Lücke ohne Windmessung: die Windlinie beginnt zweimal, die Regenlinie einmal
        self.assertEqual(re.search(r'path class="wind" d="([^"]*)"', wind).group(1).count("M"), 2)
        self.assertEqual(re.search(r'path class="rain" d="([^"]*)"', rain).group(1).count("M"), 1)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_tageslichtkurve_beschriftung_eng(self):
        now, keep = 200000, 86400
        start = now - keep
        opts = ('{dark: 1500, bright: 3000, darkText: "D", brightText: "B", title: "T", '
                'label: {day: "Tag", dusk: "Dämmerung", night: "Nacht"}, pos: {day: 100, dusk: 30, night: 0}, '
                'time: (t) => "12:34", hour: () => 1, width: WIDTH}')
        # dicht: vier Wechsel in 75 Minuten, alle nach rechts beschriftet, brauchen vier Reihen; locker: weit auseinander
        dense = [start + 40000 + k * 1500 for k in range(4)]
        loose = [start + t for t in (8000, 28000, 48000, 84000)]  # der letzte kurz vor jetzt: nach links beschriften
        for name, times, width, long in (("dicht", dense, 2000, False), ("locker", loose, 720, True)):
            events = [[start - 10, "night", "start"]] + [[t, p, "light"] for t, p in zip(times, ("dusk", "day", "dusk", "day"))]
            data = {"points": [[start, 5, 5]], "events": events, "now": now, "keep": keep}
            with self.subTest(name=name):
                svg = _node(["DAY", "daylightSvg", "esc"], f"daylightSvg({json.dumps(data)}, {opts.replace('WIDTH', str(width))})")
                labels = re.findall(r'<text class="label" x="([\d.]+)" y="(\d+)" text-anchor="(\w+)">([^<]*)<', svg)
                self.assertEqual(len(labels), 4)
                self.assertEqual(all("Dämmerung" in t or "Tag" in t for *_, t in labels), long)
                # geschätzte Breite wie im Panel: keine zwei Beschriftungen derselben Reihe überdecken sich
                spans = [(y, float(x) - (len(t) * 6 if a == "end" else 0), float(x) + (0 if a == "end" else len(t) * 6))
                         for x, y, a, t in labels]
                for i, (y1, a1, b1) in enumerate(spans):
                    self.assertTrue(0 <= a1 and b1 <= width, labels[i])
                    for y2, a2, b2 in spans[i + 1:]:
                        self.assertFalse(y1 == y2 and a1 < b2 and a2 < b1, labels)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_schimmel_schlechtester_raum(self):
        rooms = [
            {"name": "A", "mold": "medium", "humidity_spot": 72},
            {"name": "B", "mold": "high", "humidity_spot": 81},
            {"name": "C", "mold": "high", "humidity_spot": 86},
            {"name": "D", "mold": None, "humidity_spot": None},
        ]
        call = f"[{json.dumps(rooms)}, {json.dumps(rooms[:1] + rooms[3:])}, {json.dumps(rooms[3:])}].map((r) => worstMold(r)?.name ?? null)"
        self.assertEqual(_node(["MOLD_RANK", "worstMold"], call), ["C", "A", None])

    def test_jeder_reiter_hat_seite(self):
        for tab in _js_list("TABS"):
            with self.subTest(tab=tab):
                self.assertRegex(PANEL, rf"\n  _{tab}\(")

    def test_jede_rubrik_hat_inhalt(self):
        self.assertGreaterEqual(len(_js_list("SECTIONS")), 6)
        for section in _js_list("SECTIONS"):
            with self.subTest(section=section):
                self.assertRegex(PANEL, rf"\n  _sec_{section}\(")

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_uhrzeit_lesen(self):
        source = re.search(r"const parseTime = .*?\n\};\n", PANEL, re.S).group(0)
        cases = {"7": "07:00", "730": "07:30", "7:30": "07:30", "07:30": "07:30", "23:59": "23:59", "0": "00:00",
                 "24:00": None, "7:60": None, "7.30": None, "": None, "abc": None}
        script = source + f"console.log(JSON.stringify({json.dumps(list(cases))}.map((t) => parseTime(t) ?? null)));"
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(dict(zip(cases, json.loads(out))), cases)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_zahl_ausserhalb(self):
        cases = [["50", "0", "100", False], ["0", "0", "100", False], ["100", "0", "100", False],
                 ["-1", "0", "100", True], ["101", "0", "100", True], ["0.29", "0.3", "1", True],
                 ["5000", "0", "", False], ["abc", "0", "100", True]]
        call = f"{json.dumps(cases)}.map(([v, lo, hi]) => outOfRange(v, lo, hi))"
        self.assertEqual(_node(["outOfRange"], call), [c[3] for c in cases])

    def test_meldungen_bleiben_stehen(self):
        # Live-Bereiche einmal im Gerüst, nicht bei jedem Neuzeichnen neu (sonst sagt der Bildschirmleser nichts)
        ctor = re.search(r"\n  constructor\(\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn('<div class="toast" role="status"></div><div class="errbar" role="alert"></div><div class="sr" role="alert"></div>', ctor)
        render = re.search(r"\n  _render\(\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("this._app.innerHTML = `", render)
        self.assertNotIn("root.innerHTML", render)
        self.assertNotIn("toast", render)
        flash = re.search(r"\n  _flash\(text\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertNotIn("_render", flash)
        self.assertIn("toast.textContent = text", flash)

    def test_fehler_am_feld(self):
        call = re.search(r"\n  async _call\(.*?\n  \}\n", PANEL, re.S).group(0)
        failed = call[call.index("catch"):]
        # ein Fehler geht ans Feld mit dem eingegebenen Wert, sonst in den bleibenden Fehlerbereich, nie in „Gespeichert“
        self.assertNotIn("_flash", failed)
        self.assertIn("this._errors.set(field, { text, value:", failed)
        self.assertIn("this._fail(text)", failed)
        self.assertIn("this._errors.delete(field)", call[: call.index("catch")])
        render = re.search(r"\n  _render\(\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("this._showErrors();", render)  # nach dem Neuzeichnen wieder anbringen
        show = re.search(r"\n  _showErrors\(\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        for part in ("el.value = value", 'setAttribute("aria-invalid", "true")', 'setAttribute("aria-describedby", id)'):
            self.assertIn(part, show)
        # kein Fehler mehr nur als kurze Einblendung
        self.assertNotRegex(PANEL, r'_flash\(this\._t\("(time_invalid|error|err_\w+)"')
        # Feldfehler werden angesagt, nicht nur über aria-describedby beim nächsten Fokus
        self.assertIn("this._announce(el, text);", failed)
        helper = re.search(r"const invalid = \(el, text\) => \{.*?\n    \};\n", PANEL, re.S).group(0)
        self.assertIn("this._announce(el, text);", helper)
        # die Fehlerleiste gibt den Fokus beim Schließen zurück
        fail = re.search(r"\n  _fail\(text\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("this._calm(target)", fail)
        self.assertIn("if (inBar) close.focus();", fail)
        # mehrere Fehler in einem Zug: eine gesammelte Ansage
        announce = re.search(r"\n  _announce\(el, text\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn('sr.textContent = this._said.join(" ")', announce)

    def test_ecken_statt_kreise(self):
        # Karten 12px, Bedienelemente 8px, kleine Marken 6px; rund sind nur die Statuspunkte
        style = PANEL[PANEL.index("const STYLE"):]
        round_ = re.findall(r"\n  ([^{\n]+?) \{[^}]*border-radius: 50%", style)
        self.assertEqual(sorted(round_), [".dot", ".sdot"])
        radii = {int(r) for r in re.findall(r"border-radius: (\d+)px", style)}
        self.assertLessEqual(max(radii), 12, "Pille statt runder Ecke")
        # Hilfe als Endstück der Modus-Leiste, aber außerhalb der Auswahlgruppe (sonst ein vierter „Modus“)
        self.assertIn('<div class="modebar">${this._modes(info)}<button class="help" data-help', PANEL)
        modes = re.search(r"\n  _modes\(info\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertNotIn("help", modes)
        self.assertRegex(style, r"\.modebar \{[^}]*border-radius: 8px;[^}]*overflow: hidden;")
        # overflow: hidden schneidet den Fokusring außen ab
        self.assertIn(".modebar button:focus-visible { outline: 2px solid currentColor; outline-offset: -4px; }", style)
        # eigener Name, nicht derselbe wie die Auswahlgruppe; verweist auf den Hilfetext
        self.assertIn('aria-controls="mode-help" aria-label="${esc(this._t("mode_help"))}"', PANEL)
        self.assertIn('<div class="helpbox" id="mode-help">', PANEL)
        # schmal: die Verengung muss hinter den Grundregeln stehen, sonst überschreiben die sie
        narrow = style.index("@media (max-width: 400px) { .seg button { padding: 0 8px;")
        self.assertGreater(narrow, style.index("\n  .seg button {"))
        self.assertGreater(narrow, style.index("\n  .help {"))

    def test_fehler_wandert_nicht(self):
        # Raumwechsel: gleiche Feld-IDs in jedem Raum, also alle Fehler weg
        leave = re.search(r"\n  _leaveRoom\(\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("this._errors.clear();", leave)
        # Korrigieren räumt den Hinweis, sonst stellt das Neuzeichnen den alten Wert wieder her
        ctor = re.search(r"\n  constructor\(\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        typing = ctor[ctor.index('addEventListener("input"'):]
        self.assertIn("if (sel && this._errors.delete(sel)) this._showErrors();", typing[: typing.index("});")])
        # Lux: der nie gespeicherte Wert des Nachbarn fällt weg, auch aus dem Feld
        self.assertIn("if (this._errors.delete(`#h-${other}`)) {", PANEL)
        self.assertIn("root.getElementById(`h-${other}`).value = this._info.house[other];", PANEL)
        # späte Antwort nach Raum- oder Ansichtswechsel gehört nicht ans gleichnamige Feld dort
        call = re.search(r"\n  async _call\(.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("const here = () => field && view === this._view;", call)
        self.assertIn("if (here()) this._errors.delete(field);", call)
        self.assertIn("const el = here() && this.shadowRoot.querySelector(field);", call)
        # Auswahl im Entwurf kommt ohne input-Ereignis: dort räumen
        self.assertIn("if (value) this._errors.delete(`#${CSS.escape(combo.dataset.combo)}`);", PANEL)
        self.assertIn("if (states?.value) this._errors.delete(`#${states.id}`);", PANEL)

    def test_pruefen_vor_dem_senden(self):
        check = re.search(r"\n  _check\(el, allowEmpty, old\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("el.validity?.badInput", check)
        self.assertIn('allowEmpty ? null : this._t("err_required"', check)
        self.assertIn("parseTime(el.value) ? null", check)
        self.assertIn("outOfRange(el.value, el.min, el.max)", check)
        # jeder Speicherweg mit Zahlen oder Uhrzeiten prüft vorher
        for attr in ("data-house", "data-hpos", "data-field", "data-pause", "data-pos", "data-cover-dir"):
            with self.subTest(attr=attr):
                block = re.search(rf'root\.querySelectorAll\("\[{attr}\]"\)\.forEach\(\(el\) =>\n.*?\n    \);\n', PANEL, re.S).group(0)
                # jede Prüfung bricht ab, und keine Speicherung (außer der Auswahlliste) steht davor
                checks = list(re.finditer(r"if \([^\n]*\b(invalid|invalidAny)\(", block))
                self.assertTrue(checks)
                for check in checks:
                    line = block[check.start() : block.index(";", check.start()) + 1]
                    self.assertRegex(line, r"\)\)\s*return;$")
                body = "\n".join(l for l in block.split("\n") if 'el.tagName === "SELECT"' not in l)
                first = re.search(r"if \([^\n]*\b(invalid|invalidAny)\(", body).start()
                self.assertNotRegex(body[:first], r"\b(save|saveHouse)\(")
        self.assertIn('lux.lux_dark >= lux.lux_bright ? this._t("err_lux_order")', PANEL)

    def test_entwurf_bleibt_bei_fehler(self):
        add = re.search(r"const addDraft = async \(saving\) => \{.*?\n    \};\n", PANEL, re.S).group(0)
        self.assertIn("if (!(await saving))", add)
        self.assertIn("this._draft = draft;", add)
        # die Hinzufügen-Knöpfe leeren den Entwurf nicht selbst vor dem Speichern, sondern über addDraft
        for action in ("sit-add", "safety-add"):
            with self.subTest(action=action):
                block = re.search(rf'\[data-action={action}\]"\)\?\.addEventListener\("click", \(\) => \{{.*?\n    \}}\);\n', PANEL, re.S).group(0)
                self.assertNotIn("this._draft = {}", block)
                self.assertIn("addDraft(", block)

    @unittest.skipUnless(shutil.which("node"), "node fehlt")
    def test_felder_und_listen_stehen_in_spalten(self):
        methods = "".join(
            re.search(rf"\n  {name}\([^\n]*\) \{{.*?\n  \}}\n", PANEL, re.S).group(0) + ","
            for name in ("_housePos", "_posRow", "_sec_schedule", "_sec_windows", "_sec_leave")
        )
        source = "const esc = String; const TIME_FIELD = 'data-time'; const DOOR_CLASSES = ['door'];" + (
            "const panel = {" + methods + """
              _t: (k) => k, _name: (id) => `<${id}>`, _stateText: () => "offen", _hint: () => "", _houseInput: (k) => `[${k}]`,
              _area: () => "flur", _isContact: () => true, _all: ["k.tuer", "k.fenster"],
              _hass: { states: { "k.tuer": { attributes: { device_class: "door" } }, "k.fenster": { attributes: {} } } },
            };
            const house = { night_end: "07:00", night_start: "23:00", leave_contacts: ["k.tuer"], leave_exclude_persons: [] };
            const positions = { day: 100, gloomy: null, dusk: 25, night: 0, tilted: 25, open: 100 };
            const info = panel._info = { house, positions, rooms: [], persons: [
              { id: "p.a", phones: ["mobile_app_handy"] }, { id: "p.b", phones: [] }] };
            const body = (k) => panel[k](info)[1];
            console.log(JSON.stringify([body("_sec_schedule"), body("_sec_windows"), body("_sec_leave")]));"""
        )
        out = subprocess.run(["node", "-e", source], capture_output=True, encoding="utf-8", check=True)
        schedule, windows, leave = json.loads(out.stdout)
        # jede Position in einer eigenen Zeile, die Uhrzeit davor und nur bei Tag und Nacht
        rows = re.findall(r'<div class="prow"><label for="hp-(\w+)">.*?</label>\s*(\S*?)<span class="pos">', schedule, re.S)
        self.assertEqual(rows, [("day", "[night_end]"), ("gloomy", ""), ("dusk", ""), ("night", "[night_start]")])
        self.assertEqual(re.findall(r'class="prow"><label for="hp-(\w+)"', windows), ["tilted", "open"])
        # Name und Zustand gemeinsam in einer Spalte neben dem Kästchen, sonst brechen sie einzeln um
        lines = re.findall(r'>\s*<span><([\w.]+)><span class="cstate">(.*?)</span></span></label>', leave)
        self.assertEqual(lines, [("k.fenster", "window · offen"), ("k.tuer", "door · offen"), ("p.a", "handy"), ("p.b", "no_phone")])
        self.assertEqual(re.findall(r'data-leave-test="(.*?)"', leave), ["p.a"])
        # der Text steht allein; ein Platzhalter für ein Feld bliebe als {pos} sichtbar
        for lang, texts in STRINGS.items():
            for key in ("schedule_morning", "schedule_gloomy", "schedule_evening", "schedule_night",
                        "windows_tilted", "windows_open", "rain_gap"):
                with self.subTest(lang=lang, key=key):
                    self.assertNotIn("{", texts[key])
        # Fehlermeldung unter der ganzen Zeile, nicht in der schmalen Spalte des Feldes
        self.assertIn('el.closest("label, .prow")', PANEL)

    def test_fokus_bleibt(self):
        render = re.search(r"\n  _render\(\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertIn("const focused = active && this._selector(active);", render)
        self.assertIn("this._calm(target)", render)
        self.assertIn("c.scrollTop = scrolls[i]", render)
        # Suchfeld: Fokus zurück, ohne dass die Liste aufgeht
        self.assertIn('input.addEventListener("focus", () => this._calmFocus || (input.select(), draw()));', PANEL)
        calm = re.search(r"\n  _calm\(el\) \{.*?\n  \}\n", PANEL, re.S).group(0)
        self.assertLess(calm.index("this._calmFocus = true"), calm.index("el.focus()"))
        # Neuladen nur blockieren, solange die Liste offen ist, nicht schon bei Fokus im Suchfeld
        self.assertIn(""".matches('.combo-input[aria-expanded="true"]')""", PANEL)
        self.assertEqual(PANEL.count('this._fallback = "[data-action='), 2)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_suche(self):
        source = re.search(r"const matches = .*?;\n", PANEL, re.S).group(0)
        text = "kontakt 08 binary_sensor.kontakt_08_kueche küche"
        cases = {"": True, "küche": True, "KÜCHE kontakt": True, "08 küche": True, "büro": False, "küche büro": False}
        script = source + f"console.log(JSON.stringify({json.dumps(list(cases))}.map((q) => matches(q, {json.dumps(text)}))));"
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(dict(zip(cases, json.loads(out))), cases)

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_kompass(self):
        source = re.search(r"const heading = .*?;\n", PANEL, re.S).group(0)
        cases = [
            ({"webkitCompassHeading": 176}, 176),  # iPhone
            ({"absolute": True, "alpha": 90}, 270),  # Android: Oberkante nach Westen
            ({"absolute": True, "alpha": 0}, 0),
            ({"absolute": False, "alpha": 90}, None),  # relativ zum Start, ohne Norden
            ({"absolute": True, "alpha": None}, None),
        ]
        script = source + f"console.log(JSON.stringify({json.dumps([c[0] for c in cases])}.map((e) => heading(e))));"
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [c[1] for c in cases])

    @unittest.skipUnless(shutil.which("node"), "Node.js fehlt")
    def test_aehnliche_namen(self):
        source = re.search(r"const words = .*?const sameName = .*?;\n", PANEL, re.S).group(0)
        cases = [
            ("Rollläden Erdgeschoss", "Rolladen - Erdgeschoss", True),
            ("Büro Rollläden", "Rollladen Büro", True),  # Reihenfolge egal
            ("Rollos Erdgeschoss", "Rolladen Erdgeschoss", False),
            ("Rollläden Obergeschoss", "Rolladen Erdgeschoss", False),
        ]
        script = source + f"console.log(JSON.stringify({json.dumps([c[:2] for c in cases])}.map(([a, b]) => sameName(a, b))));"
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [c[2] for c in cases])

    def test_uhrzeit_im_backend(self):
        # das Panel prüft selbst, das Backend muss trotzdem Unsinn wie 99:99 ablehnen
        source = (BASE / "websocket.py").read_text(encoding="utf-8")
        pattern = re.search(r'TIME_TEXT = vol.Match\(r"(.*?)"\)', source).group(1)
        for text, ok in (("07:30", True), ("23:59:00", True), ("00:00", True), ("24:00", False),
                         ("99:99", False), ("7:30", False), ("07:60", False)):
            with self.subTest(text=text):
                self.assertEqual(bool(re.match(pattern, text)), ok)

    def test_jeder_text_vorhanden(self):
        used = set(re.findall(r'_t\("(\w+)"', PANEL)) | set(re.findall(r'_hint\("(\w+)"', PANEL))
        used |= {f"mode_{m}" for m in _js_list("MODES")}
        used |= {f"dir_{d}" for d in _js_list("DIRECTIONS")}
        used |= {f"pos_{p}" for p in _js_list("POSITIONS")}
        used |= {f"means_{m}" for m in _const("WINDOW_MEANS_OPTIONS")}
        used |= {f"tab_{t}" for t in _js_list("TABS")}
        used |= {f"sec_{s}" for s in _js_list("SECTIONS")}
        used |= {f"mode_{m}_text" for m in _js_list("MODES")}
        engine = (BASE / "engine.py").read_text(encoding="utf-8")
        phases = re.findall(r'= "(\w+)"', re.search(r"class Phase\(.*?\n\n", engine, re.S).group(0))
        self.assertEqual(set(phases), {"day", "gloomy", "dusk", "night"})
        used |= {f"phase_{p}" for p in phases}
        used |= {f"group_{g}" for g in _js_list("GROUPS")}
        used |= {f"alias_{g}" for g in _js_list("GROUPS")}
        used |= {f"msg_{e}{x}" for e in _js_list("EVENTS") for x in ("", "_long")}
        # Gründe aus engine.rain_in_why und dem Takt im conductor.py
        engine = (BASE / "engine.py").read_text(encoding="utf-8")
        codes = set(re.findall(r"„(\w+)“", re.search(r"Gründe:(.*?)\"\"\"", engine, re.S).group(1)))
        codes |= set(re.findall(r'why = "(\w+)"', (BASE / "conductor.py").read_text(encoding="utf-8")))
        self.assertGreaterEqual(codes, {"always", "calm", "nodata", "direction", "blowing", "closed", "dry", "below", "hold"})
        used |= {f"rain_why_{c}" for c in codes}
        used |= {f"grp_{g}" for g in _section_groups()}
        used |= {f"part_{p}" for p in _js_list("ROOM_PARTS")}
        used |= {f"src_{s}" for s in ("unknown", "down", "gone", "missing")}
        used |= {f"mold_{m}" for m in ("low", "medium", "high")}
        # Arten der eigenen Entitäten eines Raums: Sensor, Schlafen, Heizung pausieren, Handbetrieb, Raumgruppe
        used |= {f"kind_{d}" for d in ("sensor", "binary_sensor", "switch", "cover")}
        self.assertGreater(len(used), 40)
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                self.assertEqual(used - set(STRINGS[lang]), set())


if __name__ == "__main__":
    unittest.main()
