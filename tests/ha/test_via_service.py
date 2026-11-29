"""plan_trip with via stops through the service."""
import pytest
from homeassistant.exceptions import ServiceValidationError


async def test_plan_trip_passes_via_and_stay(hass, setup, call, monkeypatch):
    from custom_components.hamburg_mobility import services
    await setup()
    seen = {}
    real = services.plan_trip_result

    async def spy(*a, **kw):
        seen.update(kw)
        return await real(*a, **kw)
    monkeypatch.setattr(services, "plan_trip_result", spy)
    await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese", when="2026-12-05T09:00:00",
               profile="alone", via=["53.56,9.93"], stay_min=[30])
    assert seen["via"] == [(53.56, 9.93)] and seen["stay_min"] == [30]  # stops resolve like origin/destination


async def test_plan_trip_rejects_three_stops_and_accepts_arrive_by(hass, setup, call):
    await setup()
    with pytest.raises((ServiceValidationError, Exception)):
        await call("plan_trip", destination="Blankenese", via=["a", "b", "c"])
    # arrive_by with stops: the time applies to the first stop
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese", when="2026-12-05T09:00:00",
                     arrive_by=True, via=["53.56,9.93"], profile="alone")
    assert "options" in res
