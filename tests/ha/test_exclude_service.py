"""plan_trip with excluded modes through the service."""
import pytest
from homeassistant.exceptions import ServiceValidationError


async def test_plan_trip_excludes_car_share_and_rejects_unknown_ids(hass, setup, call):
    await setup()
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
                     when="2026-12-05T09:00:00", profile="alone", exclude=["car_share", "bike"])
    assert res["options"] and all(o["strategy"] not in ("car_share", "bike", "bike_transit") for o in res["options"])
    with pytest.raises(ServiceValidationError, match="valid"):
        await call("plan_trip", destination="Blankenese", exclude=["hovercraft"])
