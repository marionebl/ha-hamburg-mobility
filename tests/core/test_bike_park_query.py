"""bike_park has its own Transitous query: bike to the first stop, then any mode, walking at the end."""
import functools
import dataclasses
from datetime import timedelta

import pytest

from hm_core import plan_trip_result as _plan_trip_result
from hm_core.gbfs import GbfsStation
from hm_core.transitous import TransitousClient
from test_planner import SAT, api, session  # noqa: F401

plan_trip_result = functools.partial(_plan_trip_result, max_options=None)
ORIGIN = (53.5776, 9.9763)
FAR = (51.3500, 6.9400)  # about 400 km away


@pytest.fixture(autouse=True)
def saturday(api):
    api.state["date"] = "2026-12-05"


def _park_calls(api):
    return [c for c in api.calls if c.get("preTransitModes") == "BIKE" and c["postTransitModes"] == "WALK"]


async def _plan(session, profile="alone", dest="Blankenese", **kw):
    return await plan_trip_result(session, ORIGIN, dest, SAT, False, profile, **kw)


async def test_bike_park_comes_from_its_own_query_not_from_bike_transit(session, api):
    res = await _plan(session)
    parks = [o for o in res.options if o.strategy == "bike_park"]
    (call,) = _park_calls(api)
    assert call["maxPreTransitTime"] == call["maxPostTransitTime"] == "1800" and "transitModes" not in call
    assert parks and all(l.category != "bike" for o in parks for l in o.legs[1:])  # walk at the end
    first = parks[0].legs[0]
    assert first.category == "bike" and not first.carries_bike and first.bike_kind == "bike"
    assert not any(l.carries_bike for o in parks for l in o.legs)
    assert len(parks) == len({o.start for o in parks})  # no duplicates
    assert len(api.calls) == 5  # transit, bike, bike_transit, bike_park, car


async def test_buses_after_the_first_stop_are_fine(session, api, monkeypatch):
    orig = TransitousClient.plan

    async def plan(self, *a, **kw):
        res = await orig(self, *a, **kw)
        if kw.get("post_modes") == "WALK" and kw.get("pre_modes") == "BIKE":
            for legs in res.itineraries:
                rail = legs[1]
                bus = dataclasses.replace(rail, mode="BUS", category="bus", line="774",
                                          start=rail.end, end=rail.end + timedelta(minutes=10))
                legs.insert(2, bus)
        return res

    monkeypatch.setattr(TransitousClient, "plan", plan)
    parks = [o for o in (await _plan(session)).options if o.strategy == "bike_park"]
    assert parks and all([l.category for l in o.legs][:3] == ["bike", "s_bahn", "bus"] for o in parks)
    assert all(o.violations == [] for o in parks)


async def test_family_locks_both_bikes_at_the_first_stop(session, api):
    parks = [o for o in (await _plan(session, "family")).options if o.strategy == "bike_park"]
    assert parks and all(o.bikes == ["cargo_bike", "bike"] for o in parks)
    assert parks[0].legs[0].bike_kind == "cargo_bike" and not any(l.carries_bike for l in parks[0].legs)
    assert parks[0].bike_parking["stop"] == "Ottensen"


async def test_excluded_bike_or_modes_skip_the_query(session, api):
    await _plan(session, exclude=["bike"])
    await _plan(session, "family", exclude=["cargo_bike"])
    await _plan(session, exclude=["rapid", "bus", "train", "ferry"])
    assert _park_calls(api) == []
    await _plan(session, exclude=["bus"])
    (call,) = _park_calls(api)
    assert "BUS" not in call["transitModes"].split(",") and "SUBURBAN" in call["transitModes"]


async def test_long_trips_use_long_walk_caps_for_plain_transit(session, api):
    def transit_calls():
        return [c for c in api.calls if c.get("preTransitModes") == "WALK" and c["directModes"] == "WALK"]

    await _plan(session, dest=FAR)
    (long,) = transit_calls()
    assert long["maxPreTransitTime"] == long["maxPostTransitTime"] == "1800"
    api.calls.clear()
    await _plan(session)
    (short,) = transit_calls()
    assert "maxPreTransitTime" not in short  # short trips keep the server defaults


async def test_one_adult_with_the_seat_child_locks_the_cargo_bike(session, api):
    # The cargo bike cannot board a train, so bike-and-ride is the way to take it to the station.
    parks = [o for o in (await _plan(session, "adult_two_children")).options if o.strategy == "bike_park"]
    assert parks and parks[0].legs[0].bike_kind == "cargo_bike"
    assert not any(l.carries_bike for l in parks[0].legs[1:])
