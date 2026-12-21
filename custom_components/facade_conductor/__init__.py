"""Facade Conductor: Rollläden, Vorhänge und Fenster im Gleichlauf."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.frontend import DATA_PANELS, async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import websocket
from .conductor import Conductor, daylog_store
from .const import DOMAIN
from .entity import hub_fields

PLATFORMS = [Platform.BINARY_SENSOR, Platform.COVER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PANEL_URL = "facade-conductor"
STATIC_URL = f"/{DOMAIN}_static"

type FacadeConfigEntry = ConfigEntry[Conductor]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
    )
    websocket.async_register(hass)

    async def _service(call: ServiceCall) -> None:
        if not (entries := hass.config_entries.async_loaded_entries(DOMAIN)):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
        for entry in entries:
            entry.runtime_data.async_service(call.service, dict(call.data))

    # so ruft eine Alarmanlage oder ein Wecker Facade Conductor auf, statt selbst zu fahren
    rooms = {vol.Optional("entity_id"): cv.entity_ids}
    for name in ("pause", "resume", "wake"):
        hass.services.async_register(DOMAIN, name, _service, vol.Schema(rooms))
    position = vol.All(vol.Coerce(int), vol.Range(min=0, max=100))
    hass.services.async_register(DOMAIN, "alarm", _service, vol.Schema({vol.Optional("position"): position}))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FacadeConfigEntry) -> bool:
    conductor = Conductor(hass, entry)
    entry.runtime_data = conductor
    # das Hausgerät zuerst anlegen: die Raumgeräte verweisen über seine id darauf (via_device_id)
    hub = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, **hub_fields(entry.entry_id))
    conductor.hub_id = hub.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Jedes Speichern lädt den Eintrag neu. Die Seite bleibt dabei stehen, sonst springt der Browser weg.
    if PANEL_URL not in hass.data.get(DATA_PANELS, {}):
        version = (await async_get_integration(hass, DOMAIN)).version
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_URL,
            webcomponent_name="facade-conductor-panel",
            sidebar_title="Facade Conductor",
            sidebar_icon="mdi:window-shutter",
            module_url=f"{STATIC_URL}/panel.js?v={version}",
            require_admin=True,
            config={"version": version},
        )

    async def _start(_hass: HomeAssistant) -> None:
        await conductor.async_start()

    # erst loslegen, wenn alle Geräte geladen sind, sonst fehlen Positionen
    entry.async_on_unload(async_at_started(hass, _start))
    entry.async_on_unload(conductor.async_stop)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FacadeConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FacadeConfigEntry) -> None:
    if PANEL_URL in hass.data.get(DATA_PANELS, {}):
        async_remove_panel(hass, PANEL_URL)
    data = hass.data.get(DOMAIN, {})
    # sonst erbte ein neu angelegter Eintrag den Merkzustand samt Tageslichtkurve des entfernten
    data.pop("kept", None)
    for kind in ("daylight", "rain", "state"):
        await daylog_store(hass, entry.entry_id, kind).async_remove()
        data.get("daylog_stores", {}).pop((entry.entry_id, kind), None)


async def _async_reload(hass: HomeAssistant, entry: FacadeConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
