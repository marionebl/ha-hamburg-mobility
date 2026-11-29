"""A family rides two bikes: the cargo bike and the normal bike, or a StadtRAD for the second adult."""
import functools

import pytest

from hm_core import plan_trip_result as _plan_trip_result, profile_for, PROFILES
from hm_core.gbfs import GbfsStation
from test_planner import SAT, api, session  # noqa: F401

plan_trip_result = functools.partial(_plan_trip_result, max_options=None)
ORIGIN = (53.5776, 9.9763)
SMALL = [{"id": "x", "name": "Small only", "vehicleCount": 1,
          "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
          "vehicleClasses": [{"id": "1", "displayName": "S Kleinwagen"}]}]
# near the origin, the destination (Blankenese), the Cambio station and the first rail stop (Ottensen)
RACKS = [GbfsStation("o", "Origin Rack", 53.5780, 9.9770, 3, 2),
         GbfsStation("d", "Dest Rack", 53.5645, 9.8150, 1, 4),
         GbfsStation("c", "Cambio Rack", 53.5822, 9.9770, 2, 4),
         GbfsStation("s", "Stop Rack", 53.5598, 9.9272, 1, 5)]


@pytest.fixture(autouse=True)
def saturday(api):
    api.state["date"] = "2026-12-05"
    api.state["cambio"] = SMALL


async def _by(session, exclude=None, stadtrad=None, profile="family"):
    res = await plan_trip_result(session, ORIGIN, "Blankenese", SAT, False, profile,
                                 exclude=exclude, stadtrad=stadtrad)
    by = {}
    for o in res.options:
        by.setdefault(o.strategy, []).append(o)
    return by


async def test_family_rides_the_cargo_bike_and_the_normal_bike(session, api):
    by = await _by(session)
    assert by["bike"][0].bikes == ["cargo_bike", "bike"] and by["bike"][0].stadtrad_for_second_adult is None
    cars = {o.variant: o for o in by["car_share"]}
    assert cars["seat_by_bike"].bikes == ["cargo_bike", "bike"] and cars["pickup"].bikes == ["cargo_bike"]


async def test_family_bike_park_locks_both_bikes(session, api):
    park = (await _by(session))["bike_park"][0]
    assert park.bikes == ["cargo_bike", "bike"]
    assert park.legs[0].bike_kind == "cargo_bike" and not any(l.carries_bike for l in park.legs)
    assert park.violations == [] and park.bike_parking["stop"] == "Ottensen"


async def test_without_the_normal_bike_the_second_adult_takes_a_stadtrad(session, api):
    by = await _by(session, ["bike"], RACKS)
    assert by["bike"][0].bikes == ["cargo_bike", "stadtrad"]
    assert by["bike"][0].stadtrad_for_second_adult == {"from": "Origin Rack", "to": "Dest Rack"}
    park = by["bike_park"][0]
    assert park.stadtrad_for_second_adult == {"from": "Origin Rack", "to": "Stop Rack"}
    seat = next(o for o in by["car_share"] if o.variant == "seat_by_bike")
    assert seat.stadtrad_for_second_adult == {"from": "Origin Rack", "to": "Cambio Rack"}


async def test_no_stations_no_second_bike_options(session, api):
    by = await _by(session, ["bike"], [RACKS[0]])  # a rack at the start only
    assert "bike" not in by and "bike_park" not in by
    assert {o.variant for o in by["car_share"]} == {"pickup"}
    by = await _by(session, ["bike"], None)
    assert "bike" not in by and "bike_park" not in by


async def test_cargo_bike_excluded_is_unchanged(session, api):
    by = await _by(session, ["cargo_bike"], RACKS)
    assert not {"bike", "bike_park", "bike_transit"} & by.keys()
    assert {o.variant for o in by["car_share"]} == {"pickup"}


async def test_one_adult_profiles_are_unchanged(session, api):
    by = await _by(session, profile="alone")
    assert all(o.bikes is None and o.stadtrad_for_second_adult is None for os in by.values() for o in os)


def test_profile_for_two_adults_with_children_has_both_bikes():
    assert PROFILES["family"].bikes_count == 2
    p = profile_for(2, 0, 1)
    assert (p.bike, p.bikes_count) == ("cargo_bike", 2)
    assert profile_for(1, 0, 1).bikes_count == 1 and profile_for(2, 0, 0).bikes_count == 2
