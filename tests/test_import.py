"""Alle Module der Integration importieren, mit nachgebautem Home Assistant.

Fängt Fehler, die erst beim Laden auffallen (Beta 13: Feldreihenfolge einer Dataclass), auch ohne
installiertes Home Assistant. Ob die echten Schnittstellen passen, prüft das nicht.
"""

import asyncio
import importlib
import importlib.abc
import importlib.machinery
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).parents[1]
STUBBED = ("homeassistant", "voluptuous")


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return mock.MagicMock(name=f"{cls.__name__}.{name}")


class _Base(metaclass=_Meta):
    """Ersatz für alles Großgeschriebene: erbbar (auch mit domain=), aufrufbar, mit beliebigen Attributen."""

    def __init__(self, *args, **kwargs):
        pass

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    def __class_getitem__(cls, item):
        return cls

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return mock.MagicMock(name=name)

    def __call__(self, *args, **kwargs):
        return mock.MagicMock()


class _Module(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "callback":  # der Dekorator lässt die Funktion, wie sie ist; sonst bliebe von ihr nur ein Mock
            return lambda func: func
        # Großgeschriebenes kann eine Basisklasse sein, der Rest wird nur aufgerufen
        value = type(name, (_Base,), {}) if name[:1].isupper() else mock.MagicMock(name=f"{self.__name__}.{name}")
        setattr(self, name, value)
        return value


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path, target=None):
        if fullname.split(".")[0] in STUBBED:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        module = _Module(spec.name)
        module.__path__ = []
        return module

    def exec_module(self, module):
        pass


class ImportOhneHomeAssistant(unittest.TestCase):
    def setUp(self):
        self.finder = _Finder()
        self.saved = dict(sys.modules)
        sys.meta_path.insert(0, self.finder)
        sys.path.insert(0, str(ROOT))

    def tearDown(self):
        sys.meta_path.remove(self.finder)
        sys.path.remove(str(ROOT))
        for name in set(sys.modules) - set(self.saved):
            del sys.modules[name]

    def test_alle_module_laden(self):
        for path in sorted((ROOT / "custom_components" / "facade_conductor").glob("*.py")):
            name = "custom_components.facade_conductor" + ("" if path.stem == "__init__" else f".{path.stem}")
            with self.subTest(module=name):
                importlib.import_module(name)

    def test_tageslicht_ablage_je_eintrag_einmal(self):
        # sonst löscht das Entfernen nur eine neue Instanz, und die alte schreibt die Datei gleich wieder
        conductor = importlib.import_module("custom_components.facade_conductor.conductor")
        hass = types.SimpleNamespace(data={})
        self.assertIs(conductor.daylog_store(hass, "a"), conductor.daylog_store(hass, "a"))
        self.assertIsNot(conductor.daylog_store(hass, "a"), conductor.daylog_store(hass, "b"))
        self.assertIsNot(conductor.daylog_store(hass, "a"), conductor.daylog_store(hass, "a", "rain"))
        self.assertIn("daylog", conductor.KEEP_HOUSE)
        self.assertIn("rainlog", conductor.KEEP_HOUSE)

    def test_aktionen_melden_fehler(self):
        integration = importlib.import_module("custom_components.facade_conductor")
        conductor = importlib.import_module("custom_components.facade_conductor.conductor")

        class Fehler(Exception):
            def __init__(self, **kwargs):
                self.key, self.placeholders = kwargs["translation_key"], kwargs.get("translation_placeholders")

        # „fremd“ steht in der Registry, gehört aber zu keinem Raum; „tippfehler“ steht gar nicht darin
        registry = {"switch.a": "ra", "switch.b": "rb", "switch.fremd": "x"}
        lookup = lambda i: types.SimpleNamespace(config_subentry_id=registry[i]) if i in registry else None

        def call(service, **data):
            rooms = [types.SimpleNamespace(subentry_id=i, woken_until=None) for i in ("ra", "rb")]
            log = []
            fake = types.SimpleNamespace(hass=None, rooms=rooms, external_alarm=50, _safety_states={}, _schedule=lambda: log.append("takt"),
                                         set_manual=lambda room, on: log.append((room.subentry_id, on)))
            with (mock.patch.object(conductor, "ServiceValidationError", Fehler),
                  mock.patch.object(conductor.er, "async_get", lambda hass: types.SimpleNamespace(async_get=lookup))):
                try:
                    conductor.Conductor.async_service(fake, service, data)
                except Fehler as err:
                    return (err.key, err.placeholders, log, fake.external_alarm)
            return (None, None, log, fake.external_alarm)

        self.assertEqual(call("pause", entity_id=["switch.a"]), (None, None, [("ra", True), "takt"], 50))
        self.assertEqual(call("resume")[2:], ([("ra", False), ("rb", False), "takt"], None))  # alle Räume, Alarm endet
        self.assertEqual(call("resume", entity_id=["switch.b"])[2:], ([("rb", False), "takt"], 50))  # der Alarm bleibt
        # Fehler vor jeder Änderung, auch wenn eine andere Entität stimmt
        for bad in ("switch.tippfehler", "switch.fremd"):
            with self.subTest(entity=bad):
                self.assertEqual(call("pause", entity_id=["switch.a", bad]), ("not_a_room", {"entities": bad}, [], 50))

        # nicht geladen: melden statt still nichts tun
        hass = mock.MagicMock()
        hass.http.async_register_static_paths = mock.AsyncMock()
        hass.config_entries.async_loaded_entries.return_value = []
        asyncio.run(integration.async_setup(hass, {}))
        handler = hass.services.async_register.call_args.args[2]
        with mock.patch.object(integration, "ServiceValidationError", Fehler), self.assertRaises(Fehler) as caught:
            asyncio.run(handler(types.SimpleNamespace(service="pause", data={})))
        self.assertEqual(caught.exception.key, "not_loaded")
        entry = mock.MagicMock()
        hass.config_entries.async_loaded_entries.return_value = [entry]
        asyncio.run(handler(types.SimpleNamespace(service="alarm", data={"position": 0})))
        entry.runtime_data.async_service.assert_called_once_with("alarm", {"position": 0})

    def test_wetterfehler_nur_einmal_im_protokoll(self):
        conductor = importlib.import_module("custom_components.facade_conductor.conductor")
        good = {"weather.x": {"forecast": [{"temperature": 30}]}}
        call = mock.AsyncMock(side_effect=[OSError, OSError, good, good, OSError])
        fake = types.SimpleNamespace(house={"weather": "weather.x", "hot_temperature": 23}, _high=None, _forecast_failed=False,
                                     hass=types.SimpleNamespace(services=types.SimpleNamespace(async_call=call),
                                                                states=types.SimpleNamespace(get=lambda _: None)))
        high = []
        with mock.patch.object(conductor, "_LOGGER") as log:
            for _ in range(5):
                asyncio.run(conductor.Conductor._refresh_forecast(fake))
                high.append(fake._high and fake._high[1:])
        # ein späterer Ausfall wirft die Vorhersage von heute nicht weg
        self.assertEqual(high, [None, None, *[("weather.x", 30.0)] * 3])
        self.assertEqual((log.warning.call_count, log.info.call_count), (2, 1))  # zwei Ausfälle, eine Rückkehr

    def test_dunkler_tag_je_raum(self):
        # leer (None) darf beim Laden nicht zu int(None) werden; der Raum geht vor dem Haus
        conductor = importlib.import_module("custom_components.facade_conductor.conductor")
        const = importlib.import_module("custom_components.facade_conductor.const")
        for house, room, want in ((None, None, None), (60, None, 60), (60, 0, 0), (None, 90, 90)):
            with self.subTest(haus=house, raum=room):
                fake = types.SimpleNamespace(_defaults={**const.DEFAULT_POSITIONS, "gloomy": house})
                data = {"covers": ["cover.a"], "positions": {"gloomy": room, "dusk": 75}}
                positions = conductor.Conductor._room(fake, "id", "Raum", data).cfg.positions
                self.assertEqual((positions.gloomy, positions.dusk), (want, 75))
        self.assertIn("shown_phase", conductor.KEEP_HOUSE)

    def test_entfernen_raeumt_tageslicht_und_merkzustand(self):
        integration = importlib.import_module("custom_components.facade_conductor")
        day, rain, state = mock.AsyncMock(), mock.AsyncMock(), mock.AsyncMock()
        stores = {("e1", "daylight"): day, ("e1", "rain"): rain, ("e1", "state"): state}
        hass = types.SimpleNamespace(data={"facade_conductor": {"kept": {"house": {}}, "daylog_stores": stores}})
        asyncio.run(integration.async_remove_entry(hass, types.SimpleNamespace(entry_id="e1")))
        day.async_remove.assert_awaited_once()
        rain.async_remove.assert_awaited_once()
        state.async_remove.assert_awaited_once()
        self.assertEqual(hass.data["facade_conductor"], {"daylog_stores": {}})


if __name__ == "__main__":
    unittest.main()
