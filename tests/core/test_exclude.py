"""Modes the user switches off are not requested and do not appear in any option."""
import functools

import pytest

from hm_core import plan_trip_result as _plan_trip_result
from hm_core.gbfs import GbfsStation
from test_planner import SAT, api, session  # noqa: F401
from test_via import later_segments  # noqa: F401  (autouse: later segments get later departures)

plan_trip_result = functools.partial(_plan_trip_result, max_options=None)
ORIGIN = (53.5776, 9.9763)
SMALL = [{"id": "x", "name": "Small only", "vehicleCount": 1,
          "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
          "vehicleClasses": [{"id": "1", "displayName": "S Kleinwagen"}]}]
RACKS = [GbfsStation("a", "Origin Rack", 53.5780, 9.9770, 5, 3), GbfsStation("b", "Cambio Rack", 53.5822, 9.9770, 2, 4)]


@pytest.fixture(autouse=True)
def saturday(api):
    api.state["date"] = "2026-12-05"
    api.state["cambio"] = SMALL


async def _plan(session, exclude=None, **kw):
    return await plan_trip_result(session, ORIGIN, "Blankenese", SAT, False, "alone", exclude=exclude, **kw)


def _cats(res):
    return {l.category for o in res.options for l in o.legs}


def _modes(api, key):
    return [c.get("transitModes") for c in api.calls if c.get(key)]


async def test_baseline_has_everything(session, api):
    res = await _plan(session, stadtrad=RACKS)
    assert {"transit", "bike", "bike_transit", "car_share", "bike_park"} <= {o.strategy for o in res.options}
    assert any(o.variant == "stadtrad" for o in res.options)
    assert {"s_bahn", "car"} <= _cats(res)


async def test_bike_leaves_out_every_own_bike_strategy_and_walks_to_the_car(session, api):
    res = await _plan(session, ["bike"], stadtrad=RACKS)
    assert not {o.strategy for o in res.options} & {"bike", "bike_transit", "bike_park", "stadtrad_transit"}
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert [l.category for l in car.legs] == ["walk", "car"]
    assert not any(c["directModes"] == "BIKE" or c.get("preTransitModes") == "BIKE" for c in api.calls)


async def test_stadtrad_leaves_out_variants_and_rides(session, api):
    res = await _plan(session, ["stadtrad"], stadtrad=RACKS)
    assert not any(o.strategy == "stadtrad_transit" or o.variant == "stadtrad" for o in res.options)
    assert not any(l.bike_kind == "stadtrad" for o in res.options for l in o.legs)
    assert any(o.strategy == "bike_transit" for o in res.options)


@pytest.mark.parametrize("ident,cats,gone,kept", [
    ("rapid", {"u_bahn", "s_bahn", "a_bahn"}, {"SUBWAY", "SUBURBAN"}, {"BUS", "REGIONAL_RAIL"}),
    ("bus", {"bus"}, {"BUS"}, {"SUBWAY", "SUBURBAN", "FERRY"}),
    ("ferry", {"ferry"}, {"FERRY"}, {"BUS", "SUBURBAN"}),
    ("train", {"regional_rail", "long_distance", "other_transit"},
     {"RAIL", "REGIONAL_FAST_RAIL", "HIGHSPEED_RAIL", "LONG_DISTANCE", "NIGHT_RAIL", "TRAM"},
     {"SUBWAY", "SUBURBAN", "REGIONAL_RAIL"}),  # AKN runs as REGIONAL_RAIL: kept for the A-Bahn
])
async def test_transit_modes_are_asked_without_the_excluded_ones(session, api, ident, cats, gone, kept):
    res = await _plan(session, [ident])
    sent = [set(m.split(",")) for m in _modes(api, "transitModes") if m]
    assert sent and all(not (m & gone) for m in sent)
    assert any(kept <= m for m in sent)
    assert not _cats(res) & cats  # the recordings ignore transitModes: the leg filter catches the rest
    assert res.options


async def test_car_share_is_not_requested_at_all(session, api):
    res = await _plan(session, ["car_share"])
    assert "car_share" not in {o.strategy for o in res.options}
    assert not any(c["directModes"] == "CAR" for c in api.calls) and len(api.calls) == 3


async def test_excluded_strategies_cost_no_requests(session, api):
    await _plan(session, ["bike", "car_share"])
    assert len(api.calls) == 1  # transit only
    api.calls.clear()
    res = await _plan(session, ["rapid", "bus", "train", "ferry", "car_share"])
    assert [c["directModes"] for c in api.calls] == ["BIKE"] and len(api.calls) == 1  # bike only
    assert {o.strategy for o in res.options} == {"bike"}
    api.calls.clear()
    res = await _plan(session, ["rapid", "bus", "train", "ferry", "bike", "car_share"])
    assert api.calls == [] and res.options == []


async def test_unknown_mode_lists_the_valid_ids(session, api):
    with pytest.raises(ValueError, match="Unknown mode taxi.*bike, stadtrad, rapid, bus, train, ferry, car_share"):
        await _plan(session, ["taxi"])
    assert api.calls == []


async def test_exclude_applies_to_every_segment(session, api):
    res = await plan_trip_result(session, ORIGIN, "Blankenese", SAT, False, "alone",
                                 via=[(53.5500, 9.9000)], stay_min=[10], exclude=["bike", "car_share", "bus"])
    assert len(api.calls) == 2  # transit per segment, nothing else
    assert all("BUS" not in (m or "").split(",") for m in _modes(api, "transitModes"))
    assert len(_modes(api, "transitModes")) == 2 and res.options
    assert not any(l.category in ("bike", "bus", "car") for o in res.options for l in o.legs)


async def _family(session, exclude=None):
    return await plan_trip_result(session, ORIGIN, "Blankenese", SAT, False, "family", exclude=exclude)


async def test_cargo_bike_is_its_own_id(session, api):
    res = await _family(session, ["cargo_bike"])
    assert not {o.strategy for o in res.options} & {"bike", "bike_transit", "bike_park"}
    assert not any(l.bike_kind == "cargo_bike" for o in res.options for l in o.legs)
    cars = {o.variant: o for o in res.options if o.strategy == "car_share"}
    assert set(cars) == {"pickup"}  # the child seat cannot travel by cargo bike
    assert [l.category for l in cars["pickup"].legs][0] == "walk"
    assert not any(c["directModes"] == "BIKE" or c.get("preTransitModes") == "BIKE" for c in api.calls)


async def test_bike_and_cargo_bike_do_not_affect_each_others_profiles(session, api):
    res = await _family(session, ["bike"])  # the second adult needs a StadtRAD: none configured here
    assert {o.variant for o in res.options if o.strategy == "car_share"} == {"pickup"}
    assert any(o.strategy == "bike_transit" for o in res.options)
    alone = await _plan(session, ["cargo_bike"])
    assert {"bike", "bike_transit", "bike_park"} <= {o.strategy for o in alone.options}


async def test_restricted_transit_allows_longer_walks(session, api):
    # Without buses the last stretch is often walked; Transitous caps walks at 15 min by default.
    await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone", exclude=["bus"])
    (q,) = [c for c in api.calls if c.get("preTransitModes") == "WALK" and c.get("transitModes")]
    assert q["maxPreTransitTime"] == q["maxPostTransitTime"] == "1800"  # query strings
    api.calls.clear()
    await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone")
    (q,) = [c for c in api.calls if c.get("preTransitModes") == "WALK" and c.get("transitModes") != ""]
    assert "maxPostTransitTime" not in q
