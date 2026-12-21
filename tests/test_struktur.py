"""Was erst beim Import in Home Assistant auffiele; die Tests laufen ohne Home Assistant."""

import ast
import json
import re
import unittest
from pathlib import Path

BASE = Path(__file__).parents[1] / "custom_components" / "facade_conductor"


class Struktur(unittest.TestCase):
    def test_dataclass_felder_in_erlaubter_reihenfolge(self):
        # ein Feld ohne Vorgabe nach einem mit Vorgabe lässt den Import scheitern (Beta 13)
        for path in BASE.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
                if not any(getattr(d, "id", getattr(d, "func", None) and getattr(d.func, "id", None)) == "dataclass" for d in cls.decorator_list):
                    continue
                seen_default = None
                for stmt in cls.body:
                    if not isinstance(stmt, ast.AnnAssign):
                        continue
                    name = stmt.target.id
                    with self.subTest(file=path.name, cls=cls.name, field=name):
                        if stmt.value is None:
                            self.assertIsNone(seen_default, f"{name} ohne Vorgabe nach {seen_default}")
                        else:
                            seen_default = name


    def test_doku_nennt_jede_einstellung(self):
        # gleicher Wortlaut wie in der Oberfläche, sonst findet man sie dort nicht
        texts = json.loads((BASE / "frontend" / "strings.json").read_text(encoding="utf-8"))
        panel = (BASE / "frontend" / "panel.js").read_text(encoding="utf-8")
        # jede feste Beschriftung eines Feldes; die übrigen baut das Panel aus Teilen zusammen
        keys = set(re.findall(r'class="(?:field|switch)">(?:<input[^>]*>)?\s*\$\{esc\(this\._t\("(\w+)"', panel))
        self.assertGreater(len(keys), 25)
        keys.remove("contacts_all")  # blendet nur Zeilen ein
        # was das Panel aus Teilen zusammensetzt
        keys |= {k for k in texts["de"] if re.fullmatch(r"msg_\w+_long|pos_\w+|group_\w+|sec_(?!about)\w+", k)}
        keys |= {"night_start", "night_end", "vacation_switch", "covers", "situations", "positions", "leave_contacts", "leave_persons"}
        keys |= {"safety_home", "safety_away", "aliases", "cover_directions"}
        for lang, name in (("de", "einstellungen.md"), ("en", "settings.md")):
            page = (BASE.parents[1] / "docs" / name).read_text(encoding="utf-8").lower()
            for key in sorted(keys):
                with self.subTest(lang=lang, key=key):
                    self.assertIn(texts[lang][key].lower(), page)
        # beide Sprachen haben gleich viele Zeilen in ihren Tabellen
        rows = [len(re.findall(r"(?m)^\| \*\*", (BASE.parents[1] / "docs" / n).read_text(encoding="utf-8"))) for n in ("einstellungen.md", "settings.md")]
        self.assertEqual(rows[0], rows[1])

    def test_readme_nennt_jede_aktion(self):
        readme = (BASE.parents[1] / "README.md").read_text(encoding="utf-8")
        actions = re.findall(r"(?m)^(\w+):", (BASE / "services.yaml").read_text(encoding="utf-8"))
        self.assertEqual(len(actions), 4)
        for part in readme.split("## English"):
            for action in actions:
                with self.subTest(action=action):
                    self.assertIn(f"`facade_conductor.{action}`", part)

    def test_hilfe_nennt_jede_entitaet(self):
        for lang, name in (("de", "hilfe.md"), ("en", "help.md")):
            page = (BASE.parents[1] / "docs" / name).read_text(encoding="utf-8")
            entities = json.loads((BASE / "translations" / f"{lang}.json").read_text(encoding="utf-8"))["entity"]
            names = [e["name"].removesuffix(" {floor}") for platform in entities.values() for e in platform.values()]
            self.assertGreater(len(names), 10)
            for entity in names:
                with self.subTest(lang=lang, entity=entity):
                    self.assertIn(f"| **{entity}** ", page)

    def test_symbole_stehen_in_icons_json(self):
        icons = json.loads((BASE / "icons.json").read_text(encoding="utf-8"))
        entities = json.loads((BASE / "translations" / "de.json").read_text(encoding="utf-8"))["entity"]
        for path in BASE.glob("*.py"):
            self.assertNotIn("_attr_icon", path.read_text(encoding="utf-8"), path.name)
        # ein Schlüssel ohne Entität wäre ein Tippfehler, und das Symbol fehlte
        for platform, keys in icons["entity"].items():
            self.assertLessEqual(set(keys), set(entities[platform]))
        # Rollläden und „Nächste Fahrt“ bekommen ihr Symbol von der Geräteklasse
        for platform in set(entities) - {"cover"}:
            self.assertEqual(set(entities[platform]) - set(icons["entity"][platform]) - {"next_move"}, set())
        actions = re.findall(r"(?m)^(\w+):", (BASE / "services.yaml").read_text(encoding="utf-8"))
        self.assertEqual(set(icons["services"]), set(actions))

    def test_parallel_updates_ausdruecklich(self):
        # in jeder Plattform; 0 heißt keine Grenze, mit 1 führen mehrere Gruppen nacheinander statt im Gleichlauf
        listed = re.search(r"PLATFORMS = \[(.*?)\]", (BASE / "__init__.py").read_text(encoding="utf-8")).group(1)
        names = [n.lower() for n in re.findall(r"Platform\.(\w+)", listed)]
        self.assertEqual(len(names), 5)
        for name in names:
            with self.subTest(platform=name):
                self.assertRegex((BASE / f"{name}.py").read_text(encoding="utf-8"), r"(?m)^PARALLEL_UPDATES = 0$")

    def test_heizung_pausieren_je_raum_mit_fenster(self):
        sensor = (BASE / "binary_sensor.py").read_text(encoding="utf-8")
        self.assertIn("HeatingPauseSensor(conductor, room) for room in conductor.rooms if room.window_sensor", sensor)
        conductor = (BASE / "conductor.py").read_text(encoding="utf-8")
        self.assertRegex(conductor, r"\n            room\.heating_pause = heating_paused\(window, room\.window_since, stamp\)")
        # sonst wird der Sensor nie neu geschrieben: nach 2 Minuten ändert sich außer der Pause nichts
        snapshot = re.search(r"snapshot = \((.*?)\n        \)", conductor, re.S).group(1)
        self.assertIn("r.heating_pause", snapshot)
        keep = re.search(r"KEEP_ROOM = \((.*?)\)", conductor, re.S).group(1)
        for name in ("contacts", "window_since", "heating_pause"):
            self.assertIn(f'"{name}"', keep)
        # gilt auch bei ausgeschalteter Betriebsart: verfügbar hängt nicht am Modus
        avail = re.search(r"class HeatingPauseSensor.*?def available.*?return (.*?)\n", sensor, re.S).group(1)
        self.assertNotIn("mode", avail)
        for lang in ("de", "en"):
            names = json.loads((BASE / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
            self.assertIn("heating_pause", names["entity"]["binary_sensor"])

    def test_fehlerbox_bekommt_ausfaelle_und_sicherheit(self):
        source = (BASE / "websocket.py").read_text(encoding="utf-8")
        self.assertIn('"unreachable": conductor.messages.unreachable,', source)
        self.assertIn('"safety": conductor.safety_active,', source)
        messages = (BASE / "messages.py").read_text(encoding="utf-8")
        # nur, was gerade noch fehlt: bei ausgeschalteter Betriebsart läuft die Prüfung nicht
        self.assertIn("return sorted(c for c in self._sent if (s := self.hass.states.get(c)) is None or s.state == STATE_UNAVAILABLE)", messages)
        conductor = (BASE / "conductor.py").read_text(encoding="utf-8")
        self.assertIn('return self._safety_trigger or ("alarm" if self.external_alarm is not None else None)', conductor)

    def test_raumuebersicht_bekommt_eigene_entitaeten(self):
        source = (BASE / "websocket.py").read_text(encoding="utf-8")
        self.assertIn('"entities": sorted(own.get(sub.subentry_id, []))', source)
        # von Hand deaktivierte haben keinen Zustand und stünden als Fehler da
        self.assertRegex(source, r"if not reg\.disabled_by:\n\s+own\.setdefault")

    def test_tageslicht_einmal_von_der_platte(self):
        # Der Merker reist mit dem Protokoll durch jedes Neuladen. Ein Neuladen vor dem Start reicht ein
        # ungeladenes weiter, dann lädt der Nachfolger; sonst überschriebe er die Datei mit fast nichts.
        source = (BASE / "conductor.py").read_text(encoding="utf-8")
        start = re.search(r"\n    async def async_start\(self\).*?\n    @callback", source, re.S).group(0)
        self.assertRegex(start, r"if not self\.daylog\.loaded:\n.*async_load\(\).*\n.*\n\s+self\.daylog\.loaded = True")
        self.assertRegex(source, re.compile(r"def _save_log\(self.{0,250}?if log\.loaded and log\.save_due", re.S))

    def test_veroeffentlicht_erst_nach_allen_pruefungen(self):
        flows = BASE.parents[1] / ".github" / "workflows"
        release, checks = ((flows / f"{n}.yml").read_text(encoding="utf-8") for n in ("release", "validate"))
        self.assertIn("uses: ./.github/workflows/validate.yml\n    permissions:\n      contents: read", release)
        self.assertRegex(release, r"\n  release:\n    needs: checks\n")
        self.assertIn("  workflow_call:", checks)
        for job in ("tests", "tests_ha", "hassfest", "hacs"):
            self.assertIn(f"\n  {job}:\n", checks)

    def test_kein_deviceinfo_entpacken(self):
        # **device_info ist seit Home Assistant 2026.12 abgekündigt und bricht in 2027.12
        for path in BASE.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            unpacked = [
                ast.unparse(k.value)
                for n in ast.walk(tree)
                if isinstance(n, ast.Call)
                for k in n.keywords
                if k.arg is None and isinstance(k.value, ast.Call) and getattr(k.value.func, "id", "") in ("hub_device", "DeviceInfo")
            ]
            with self.subTest(file=path.name):
                self.assertEqual(unpacked, [])

    def test_kein_via_device(self):
        # via_device ist seit Home Assistant 2026.8 abgekündigt und bricht in 2027.8; via_device_id ersetzt es
        for path in BASE.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            used = [k.arg for n in ast.walk(tree) if isinstance(n, ast.Call) for k in n.keywords if k.arg == "via_device"]
            with self.subTest(file=path.name):
                self.assertEqual(used, [])


    def test_kein_bereich_am_geraet(self):
        # ein Bereich am Raumgerät steht seit HA 2026.8 vor jeder neuen Entitäts-ID: aus „Büro“ würde buro_buro_…
        for path in BASE.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            calls = [
                n.func.attr
                for n in ast.walk(tree)
                if isinstance(n, ast.Call)
                and getattr(n.func, "attr", "") == "async_update_device"
                and any(k.arg == "area_id" for k in n.keywords)
            ]
            with self.subTest(file=path.name):
                self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
