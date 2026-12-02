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
    out = subprocess.run(["node", "-e", source + f"console.log(JSON.stringify({call}));"], capture_output=True, text=True, check=True)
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
        used = set(re.findall(r'_t\("(\w+)"', PANEL))
        used |= {f"mode_{m}" for m in _js_list("MODES")}
        used |= {f"dir_{d}" for d in _js_list("DIRECTIONS")}
        used |= {f"pos_{p}" for p in _js_list("POSITIONS")}
        used |= {f"means_{m}" for m in _const("WINDOW_MEANS_OPTIONS")}
        used |= {f"tab_{t}" for t in _js_list("TABS")}
        used |= {f"sec_{s}" for s in _js_list("SECTIONS")}
        used |= {f"mode_{m}_text" for m in _js_list("MODES")}
        used |= {f"phase_{p}" for p in ("day", "dusk", "night")}
        used |= {f"group_{g}" for g in _js_list("GROUPS")}
        used |= {f"alias_{g}" for g in _js_list("GROUPS")}
        used |= {f"msg_{e}{x}" for e in _js_list("EVENTS") for x in ("", "_long")}
        used |= {f"rain_{x}" for x in _const("RAIN_LEVEL_OPTIONS")}
        used |= {f"grp_{g}" for g in _section_groups()}
        used |= {f"part_{p}" for p in _js_list("ROOM_PARTS")}
        used |= {f"src_{s}" for s in ("unknown", "down", "gone", "missing")}
        used |= {f"mold_{m}" for m in ("low", "medium", "high")}
        self.assertGreater(len(used), 40)
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                self.assertEqual(used - set(STRINGS[lang]), set())


if __name__ == "__main__":
    unittest.main()
