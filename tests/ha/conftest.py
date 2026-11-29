"""Home Assistant test setup: external HTTP is mocked with the recorded fixtures."""
import json
import pathlib
import re

import pytest
from aioresponses import CallbackResult, aioresponses
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hamburg_mobility.const import DOMAIN

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "fixtures"
GEO = re.compile(r"https://api\.transitous\.org/api/v1/geocode.*")
PLAN = re.compile(r"https://api\.transitous\.org/api/v6/plan.*")
STOPTIMES = re.compile(r"https://api\.transitous\.org/api/v6/stoptimes.*")
CAMBIO = "https://cwapi.cambio-carsharing.com/pub/HAM/stations"
GA = "https://getaround.com/gbfs/v3/hamburg/"
HOHELUFT = (53.5776, 9.9763)


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    """Let HA load custom_components from this repo."""


@pytest.fixture(autouse=True)
def _clear_core_caches():
    from custom_components.hamburg_mobility.core import cambio, transitous
    cambio._CACHE.clear()
    transitous._GEOCODE_CACHE.clear()
    from custom_components.hamburg_mobility.core import google
    google._PLACE_CACHE.clear(); google._PLACE_TYPES.clear()
    from custom_components.hamburg_mobility.core import db_booking
    db_booking._STATIONS.clear()


@pytest.fixture
def api():
    """Mock Transitous, Cambio and Getaround. `state` lets a test change the replay."""
    state = {"date": "2026-12-01", "getaround": 200}  # recording is from a Tuesday

    def load(name):
        return json.loads(json.dumps(fixture(name)).replace("2026-12-01", state["date"]))

    def plan(url, **kw):
        q = dict(url.query)
        if q.get("transitModes") == "":
            key = "plan_car.json" if q["directModes"] == "CAR" else "plan_bike.json"
        elif q["preTransitModes"] == "BIKE":
            key = "plan_bike_transit.json"
        else:
            key = "plan_transit.json"
        return CallbackResult(payload=load(key))

    def geocode(url, **kw):
        key = "geocode_hoheluft.json" if url.query["text"] == "Hoheluftbrücke" else "geocode_blankenese.json"
        return CallbackResult(payload=fixture(key))

    def getaround(name):
        def cb(url, **kw):
            if state["getaround"] != 200:
                return CallbackResult(status=state["getaround"], reason="Server Error", payload={})
            return CallbackResult(payload=fixture(name))
        return cb

    # The HA test client talks to a local server; let those requests through.
    with aioresponses(passthrough=["http://127.0.0.1", "http://localhost"]) as m:
        m.get(GEO, callback=geocode, repeat=True)
        m.get(PLAN, callback=plan, repeat=True)
        m.get(STOPTIMES, payload=fixture("stoptimes_hoheluft.json"), repeat=True)
        m.get(CAMBIO, payload=fixture("cambio_stations.json"), repeat=True)
        m.get(GA + "gbfs", callback=getaround("getaround_gbfs.json"), repeat=True)
        for f in ("vehicle_types", "vehicle_status", "system_information"):
            m.get(GA + f, callback=getaround(f"getaround_{f}.json"), repeat=True)
        m.state = state
        yield m


@pytest.fixture
async def setup(hass, api):
    """Set up the integration with the home zone at Hoheluftbruecke."""
    hass.config.latitude, hass.config.longitude = HOHELUFT
    from homeassistant.setup import async_setup_component
    await async_setup_component(hass, "zone", {})
    hass.states.async_set("zone.home", "zoning", {"latitude": HOHELUFT[0], "longitude": HOHELUFT[1]})

    async def _setup(data=None):
        entry = MockConfigEntry(domain=DOMAIN, data=data or {})
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        return entry

    return _setup


@pytest.fixture
def call(hass):
    async def _call(service, **data):
        return await hass.services.async_call(DOMAIN, service, data, blocking=True, return_response=True)
    return _call
