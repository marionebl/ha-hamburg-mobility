"""A place MOTIS cannot snap to the street network (airport grounds, parks) is routed via a nearby point."""
import re
from datetime import datetime

import aiohttp
import pytest
from aioresponses import CallbackResult, aioresponses

from hm_core import plan_trip_result
from hm_core.rules import BERLIN

PLAN = re.compile(r"https://api\.transitous\.org/api/v6/plan.*")
REVERSE = re.compile(r"https://api\.transitous\.org/api/v1/reverse-geocode.*")
SAT = datetime(2026, 12, 5, 7, 30, tzinfo=BERLIN)
ORIGIN = (53.5826, 9.9766)
INSIDE = (53.5901, 9.9790)  # a point inside a large area: the router finds nothing for it
STOP = {"type": "STOP", "name": "Test Stop", "id": "x", "lat": 53.5937, "lon": 9.9790}
NEAR_STOP = {**STOP, "lat": INSIDE[0] + 0.0002}  # about 22 m from INSIDE


@pytest.fixture
async def session():
    async with aiohttp.ClientSession() as s:
        yield s


@pytest.fixture
def api(fixture):
    calls = {"plan": [], "reverse": []}
    bad = {"to": f"{INSIDE[0]},{INSIDE[1]}"}

    def plan(url, **kw):
        q = dict(url.query)
        calls["plan"].append(q)
        if q["toPlace"] == bad["to"] or q["fromPlace"] == bad["to"]:
            return CallbackResult(payload={"itineraries": [], "direct": []})
        key = "plan_bike.json" if q.get("transitModes") == "" else "plan_transit.json"
        return CallbackResult(payload=fixture(key))

    def reverse(url, **kw):
        calls["reverse"].append(dict(url.query))
        return CallbackResult(payload=[{"type": "PLACE", "name": "Apron 1", "lat": 53.6, "lon": 10.0}, calls.get("stop", STOP)])

    with aioresponses() as m:
        m.get(PLAN, callback=plan, repeat=True)
        m.get(REVERSE, callback=reverse, repeat=True)
        m.calls = calls
        yield m


async def test_unroutable_destination_is_moved_to_the_nearest_stop(session, api):
    res = await plan_trip_result(session, ORIGIN, INSIDE, SAT, False, "alone", max_options=None)
    bike = next(o for o in res.options if o.strategy == "bike")
    last = bike.legs[-1]
    assert last.mode == "WALK" and (last.to_place.lat, last.to_place.lon) == INSIDE
    assert (last.from_place.lat, last.from_place.lon) == (STOP["lat"], STOP["lon"])
    assert f"{STOP['lat']},{STOP['lon']}" in [q["toPlace"] for q in api.calls["plan"]]
    assert last.provider_note == "Estimated from straight-line distance x1.3, not routed"
    assert bike.end == last.end and last.start == bike.legs[-2].end
    assert "Destination moved to Test Stop for routing" in res.notes
    assert res.destination.lat == INSIDE[0]  # the trip still ends at the requested place
    assert len(api.calls["reverse"]) == 1


async def test_normal_trip_makes_no_reverse_geocode_call(session, api):
    res = await plan_trip_result(session, ORIGIN, (53.5950, 9.9800), SAT, False, "alone", max_options=None)
    assert any(o.strategy == "bike" for o in res.options)
    assert api.calls["reverse"] == []


async def test_snapped_point_within_50_m_adds_no_walk_leg(session, api):
    api.calls["stop"] = NEAR_STOP
    res = await plan_trip_result(session, ORIGIN, INSIDE, SAT, False, "alone", max_options=None)
    bike = next(o for o in res.options if o.strategy == "bike")
    assert all(not (l.mode == "WALK" and l.provider_note and "x1.3" in l.provider_note) for l in bike.legs)
    assert any(n.startswith("Destination moved to") for n in res.notes)


async def test_an_airport_point_snaps_to_its_railway_station_not_the_flight_stop():
    # Live case: Google puts the airport on the apron; reverse-geocode offers only flight-data stops there.
    from hm_core.planner import _snap
    from hm_core.models import Place

    class Client:
        async def reverse_geocode(self, lat, lon):
            return None, Place("Apron South 1", 53.6283863, 10.002664)

    hit = await _snap(Client(), Place("Hamburg Airport", 53.6318994, 9.9957995))
    assert hit.name == "Hamburg Airport" and (round(hit.lat, 3), round(hit.lon, 3)) == (53.633, 10.006)


async def test_flight_data_stops_are_not_ground_stops(session):
    from hm_core.transitous import TransitousClient
    c = TransitousClient(session)
    data = [{"type": "STOP", "name": "Airport (it)", "lat": 53.6304, "lon": 9.98823, "modes": []},
            {"type": "STOP", "name": "Airport (planes)", "lat": 53.6304, "lon": 9.98823, "modes": ["AIRPLANE"]},
            {"type": "PLACE", "name": "Apron South 1", "lat": 53.6284, "lon": 10.0027}]

    async def fake_get(path, params):
        return data
    c._get = fake_get
    stop, other = await c.reverse_geocode(53.6319, 9.9958)
    assert stop is None and other.name == "Airport (it)"
