"""Hamburg Mobility: multimodal trip planning and car/bike sharing data for Home Assistant."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import (
    AIR_QUALITY_INTERVAL, CAMBIO_INTERVAL, CAMBIO_RETRY, DEPARTURES_INTERVAL, DOMAIN, GETAROUND_INTERVAL, PANEL_PATH,
    STADTRAD_INTERVAL, STATIC_URL,
)
from .coordinator import DeparturesCoordinator, SourceCoordinator
from .core import rules
from .core import GETAROUND_HAMBURG, STADTRAD_HAMBURG, CambioClient, GbfsClient, GoogleClient, TransitousClient
from .data import (
    HmConfigEntry, HmData, build_cambio_account, entry_contact, google_server_key, home_location, parse_stops,
    resolve_stop, settings, stadtrad_headers,
)
from .feedback import FeedbackStore
from .saved_plans import SavedPlansStore
from .http import HamburgMobilityFeedbackView, HamburgMobilityMapView, HamburgMobilitySuggestView, HamburgMobilityPlaceView
from .services import async_register_services

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_FRONTEND_DIR = Path(__file__).parent / "frontend"


def _frontend_hash() -> str:
    """Cache key from the panel files, so a panel-only update needs an entry reload, not a restart."""
    digest = hashlib.sha256()
    for path in sorted((Path(__file__).parent / "frontend").glob("*.js")):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # Services and the HTTP view are global, so they exist before an entry is set up
    # and answer with a clear error when none is configured.
    async_register_services(hass)
    hass.http.register_view(HamburgMobilityMapView())
    hass.http.register_view(HamburgMobilityFeedbackView())
    hass.http.register_view(HamburgMobilitySuggestView())
    hass.http.register_view(HamburgMobilityPlaceView())
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(_FRONTEND_DIR), cache_headers=False)]
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HmConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    # The holidays package imports its country module on first use; HA flags that import in the event loop.
    year = dt_util.now().year
    for y in (year, year + 1):
        await hass.async_add_executor_job(rules._hh_holidays, y)
    contact = entry_contact(entry)
    cfg = settings(entry)

    async def cambio():
        return [s.to_dict() for s in await CambioClient(session, contact).stations()]

    async def getaround():
        return [v.to_dict() for v in await GbfsClient(session, GETAROUND_HAMBURG, contact=contact).vehicles()]

    headers = stadtrad_headers(entry)

    # One client, so discovery and the station list stay cached. StadtRAD is station-based:
    # station_status has the bike counts, so the free-bike feed is not polled (saves calls).
    stadtrad_client = GbfsClient(session, STADTRAD_HAMBURG, headers=headers, contact=contact)

    async def stadtrad():
        return {"stations": [s.to_dict() for s in await stadtrad_client.stations()], "vehicles": []}

    c_cambio = SourceCoordinator(hass, entry, "cambio", CAMBIO_INTERVAL, cambio, [], retry=CAMBIO_RETRY)
    c_getaround = SourceCoordinator(hass, entry, "getaround", GETAROUND_INTERVAL, getaround, [])
    c_stadtrad = (SourceCoordinator(hass, entry, "stadtrad", STADTRAD_INTERVAL, stadtrad,
                                    {"stations": [], "vehicles": []}) if headers else None)
    google_key = google_server_key(entry)

    async def air_quality():
        return await GoogleClient(session, google_key).air_quality(*home_location(hass))

    c_air = (SourceCoordinator(hass, entry, "air_quality", AIR_QUALITY_INTERVAL, air_quality, None)
             if google_key else None)
    client = TransitousClient(session, contact)
    deps = [DeparturesCoordinator(hass, entry, client, stop, resolve_stop, DEPARTURES_INTERVAL)
            for stop in parse_stops(cfg.get("stops"))]
    feedback = FeedbackStore(hass)
    await feedback.async_load()
    saved_plans = SavedPlansStore(hass)
    await saved_plans.async_load()
    entry.runtime_data = HmData(c_cambio, c_getaround, c_stadtrad, deps,
                                cambio_account=build_cambio_account(session, entry), feedback=feedback, saved_plans=saved_plans,
                                air_quality=c_air)

    # async_refresh (not async_config_entry_first_refresh): a dead source must not block setup.
    for coordinator in (c_cambio, c_getaround, c_stadtrad, c_air, *deps):
        if coordinator is not None:
            await coordinator.async_refresh()

    # A reload after an options change must not hit "panel already registered".
    frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)
    version = await hass.async_add_executor_job(_frontend_hash)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_PATH,
        webcomponent_name="hamburg-mobility-panel",
        sidebar_title="Mobility",
        sidebar_icon="mdi:map-marker-path",
        module_url=f"{STATIC_URL}/hamburg-mobility-panel.js?v={version}",
        require_admin=True,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HmConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)
    return unloaded
