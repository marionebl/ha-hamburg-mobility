"""track_trip: reads a tracker's stored location reports and matches them to vehicles. Tracks are synthetic."""
import re
from datetime import datetime, timedelta, timezone

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.exceptions import ServiceValidationError


MAPTRIPS = re.compile(r"https://api\.transitous\.org/api/v5/map/trips.*")
TRIP = re.compile(r"https://api\.transitous\.org/api/v5/trip.*")
REVERSE = re.compile(r"https://api\.transitous\.org/api/v1/reverse-geocode.*")
T0 = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
LINE = [[53.0 + 0.0, 10.0 + 0.002 * i] for i in range(30)]  # heads east, far from the test home zone


def _poly(pts):
    from custom_components.hamburg_mobility.core.geo import encode_polyline as enc
    return enc(pts, 5)


@pytest.fixture(autouse=True)
def _enable(recorder_mock, enable_custom_integrations):
    """Overrides conftest: the recorder must start before the hass fixture is used."""


@pytest.fixture
def transit(api):
    from custom_components.hamburg_mobility.core import transitous
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    seg = {"trips": [{"tripId": "t1", "displayName": "RE9"}], "mode": "REGIONAL_RAIL",
           "from": {"name": "Alpha", "lat": LINE[0][0], "lon": LINE[0][1]}, "to": {"name": "Omega", "lat": LINE[-1][0], "lon": LINE[-1][1]},
           "departure": iso(T0), "arrival": iso(T0 + timedelta(minutes=20)), "scheduledDeparture": iso(T0),
           "scheduledArrival": iso(T0 + timedelta(minutes=18)), "realTime": True, "polyline": _poly(LINE)}
    api.get(MAPTRIPS, payload=[seg], repeat=True)
    api.get(TRIP, payload={"legs": [{"headsign": "Terminal", "to": {"name": "Terminal"}}]}, repeat=True)
    api.get(REVERSE, payload=[{"type": "PLACE", "name": "x", "areas": [{"name": "Testtown", "adminLevel": 8.0, "default": True}]}], repeat=True)
    transitous._GEOCODE_CACHE.clear()
    return api


async def async_wait_recording_done(hass):
    await hass.async_block_till_done()
    await get_instance(hass).async_block_till_done()
    await hass.async_block_till_done()


async def _report(hass, freezer, when, state, lat, lon, speed=None):
    freezer.move_to(when)
    attrs = {"latitude": lat, "longitude": lon, "gps_accuracy": 15, "source_type": "gps"}
    if speed is not None:
        attrs["speed"] = speed
    hass.states.async_set("device_tracker.phone", state, attrs)


async def test_track_trip_matches_the_vehicle_from_recorded_reports(hass, setup, call, transit, freezer):
    await setup()
    await _report(hass, freezer, T0 - timedelta(minutes=30), "home", 53.5776, 9.9763)  # at the home zone
    await _report(hass, freezer, T0 + timedelta(minutes=4), "not_home", LINE[6][0], LINE[6][1], 15)
    await _report(hass, freezer, T0 + timedelta(minutes=9), "not_home", LINE[13][0], LINE[13][1], 15)
    await _report(hass, freezer, T0 + timedelta(minutes=14), "not_home", LINE[20][0], LINE[20][1], 15)
    await async_wait_recording_done(hass)
    res = await call("track_trip", entity_id="device_tracker.phone", until=(T0 + timedelta(minutes=15)).isoformat())
    assert res["fixes_used"] == 4  # the last report at home, then the three on the way
    assert res["mode"] == "regional_rail" and res["phase"] == "outbound" and res["area"] == "Testtown"
    assert res["vehicle"]["line"] == "RE9" and res["vehicle"]["to"] == "Omega" and res["vehicle"]["delay_min"] == 2
    assert res["vehicle"]["headsign"] == "Terminal" and res["vehicle"]["real_time"] is True
    assert [l["mode"] for l in res["legs"]][-1] == "regional_rail"


async def test_only_the_reports_after_the_last_time_home_count(hass, setup, call, transit, freezer):
    await setup()
    await _report(hass, freezer, T0 - timedelta(hours=5), "not_home", 54.0, 11.0, 15)  # an earlier outing
    await _report(hass, freezer, T0 - timedelta(hours=3), "home", 53.5776, 9.9763)
    await _report(hass, freezer, T0 + timedelta(minutes=4), "not_home", LINE[6][0], LINE[6][1], 15)
    await async_wait_recording_done(hass)
    res = await call("track_trip", entity_id="device_tracker.phone", until=(T0 + timedelta(minutes=5)).isoformat())
    assert res["fixes_used"] == 2


async def test_unknown_entity_is_rejected(hass, setup, call):
    await setup()
    with pytest.raises(ServiceValidationError):
        await call("track_trip", entity_id="device_tracker.nobody")
