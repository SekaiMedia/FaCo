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

    def test_entfernen_raeumt_tageslicht_und_merkzustand(self):
        integration = importlib.import_module("custom_components.facade_conductor")
        day, rain = mock.AsyncMock(), mock.AsyncMock()
        stores = {("e1", "daylight"): day, ("e1", "rain"): rain}
        hass = types.SimpleNamespace(data={"facade_conductor": {"kept": {"house": {}}, "daylog_stores": stores}})
        asyncio.run(integration.async_remove_entry(hass, types.SimpleNamespace(entry_id="e1")))
        day.async_remove.assert_awaited_once()
        rain.async_remove.assert_awaited_once()
        self.assertEqual(hass.data["facade_conductor"], {"daylog_stores": {}})


if __name__ == "__main__":
    unittest.main()
