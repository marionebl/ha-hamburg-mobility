import pytest
from homeassistant.exceptions import ServiceValidationError

ARGS = dict(origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00")


async def test_polyline_returns_encoded_string_and_no_geometry(hass, setup, call):
    await setup()
    res = await call("plan_trip", **ARGS, include_geometry="polyline")
    legs = [leg for o in res["options"] for leg in o["legs"]]
    assert all("geometry" not in leg for leg in legs)
    with_line = [leg for leg in legs if leg.get("polyline")]
    assert with_line and all(isinstance(leg["polyline"], str) for leg in with_line)


async def test_true_still_returns_raw_geometry(hass, setup, call):
    await setup()
    res = await call("plan_trip", **ARGS, include_geometry=True)
    legs = [leg for o in res["options"] for leg in o["legs"]]
    assert any(leg["geometry"] for leg in legs)
    assert all("polyline" not in leg for leg in legs)


async def test_invalid_include_geometry_is_rejected(hass, setup, call):
    await setup()
    with pytest.raises(Exception):
        await call("plan_trip", **ARGS, include_geometry="nonsense")
