"""plan_trip warns about the cargo bike battery; the last value comes from the recorder while the sensor is unknown."""
from datetime import timedelta

import pytest
from homeassistant.components.recorder import get_instance

SENSOR = "sensor.maki_battery"
OPTS = {"bike_battery": SENSOR, "bike_range_km": 40}


@pytest.fixture(autouse=True)
def _enable(recorder_mock, enable_custom_integrations):
    """Overrides conftest: the recorder must start before the hass fixture is used."""


async def _warnings(call):
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
                     when="2026-12-05T09:00:00", profile="family")
    return [w for o in res["options"] if o["strategy"] == "bike" for w in o["warnings"]
            if w["rule_id"].startswith("cargo_battery")]


async def _recorded(hass):
    await hass.async_block_till_done()
    await get_instance(hass).async_block_till_done()


async def test_live_value_warns(hass, setup, call):
    await setup(OPTS)
    hass.states.async_set(SENSOR, "15")
    (w,) = await _warnings(call)
    assert w["rule_id"] == "cargo_battery_insufficient" and "15 %" in w["message"]


async def test_full_battery_does_not_warn(hass, setup, call):
    await setup(OPTS)
    hass.states.async_set(SENSOR, "100")
    assert await _warnings(call) == []


async def test_unknown_sensor_uses_the_last_recorded_value_with_its_age(hass, setup, call, freezer):
    await setup(OPTS)
    hass.states.async_set(SENSOR, "15")
    await _recorded(hass)
    freezer.tick(timedelta(hours=3))
    hass.states.async_set(SENSOR, "unknown")  # the bike left; the charge is stale from here
    await _recorded(hass)
    freezer.tick(timedelta(hours=2))
    (w,) = await _warnings(call)
    assert "15 %" in w["message"] and "2 h ago" in w["message"]


async def test_no_sensor_configured_adds_nothing(hass, setup, call):
    await setup()
    hass.states.async_set(SENSOR, "5")
    assert await _warnings(call) == []
