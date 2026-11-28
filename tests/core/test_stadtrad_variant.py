"""A locked own bike at the Cambio station also gets a StadtRAD variant."""
import functools
from datetime import datetime, timedelta

import pytest

from hm_core import Profile, plan_trip_result as _plan_trip_result
from hm_core.gbfs import GbfsStation
from hm_core.models import Leg, Option, Place
from hm_core.planner import _select
from hm_core.rules import BERLIN
from test_planner import SAT, api, session  # noqa: F401  (fixtures)

ROUTED = {"geometry": [[53.1, 9.1], [53.2, 9.2], [53.3, 9.3]], "distance_m": 3000.0, "duration_s": 900}


@pytest.fixture(autouse=True)
def short_cycle_routes(monkeypatch):
    """The recorded BIKE answer is a 50 min trip; StadtRAD rides get a short routed leg instead."""
    from hm_core.transitous import TransitousClient
    orig = TransitousClient.plan

    async def plan(self, origin, *a, **kw):
        res = await orig(self, origin, *a, **kw)
        if origin.name.endswith("Rack"):
            for legs in res.direct:
                for l in legs:
                    for k, v in ROUTED.items():
                        setattr(l, k, v)
        return res

    monkeypatch.setattr(TransitousClient, "plan", plan)


plan_trip_result = functools.partial(_plan_trip_result, max_options=None)

ORIGIN = (53.5776, 9.9763)
SMALL = [{"id": "x", "name": "Small only", "vehicleCount": 1,
          "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
          "vehicleClasses": [{"id": "1", "displayName": "S Kleinwagen"}]}]
KOMBI = [{**SMALL[0], "vehicleClasses": [{"id": "2", "displayName": "M Kombi"}]}]
NEAR_ORIGIN = GbfsStation("a", "Origin Rack", 53.5780, 9.9770, 5, 3)
NEAR_CAMBIO = GbfsStation("b", "Cambio Rack", 53.5822, 9.9770, 2, 4)
STATIONS = [NEAR_ORIGIN, NEAR_CAMBIO]


async def _cars(session, profile="alone", stadtrad=STATIONS):
    res = await plan_trip_result(session, ORIGIN, "Blankenese", SAT, False, profile, stadtrad=stadtrad)
    return {o.variant: o for o in res.options if o.strategy == "car_share"}


async def test_locked_bike_gets_a_stadtrad_sibling(session, api):
    api.state["cambio"] = SMALL
    cars = await _cars(session)
    sib, direct = cars["stadtrad"], cars["direct"]
    assert [l.category for l in sib.legs] == ["walk", "bike", "walk", "car"]
    bike = sib.legs[1]
    assert bike.bike_kind == "stadtrad" and not bike.carries_bike and bike.line is None
    assert (sib.legs[0].to_place.name, bike.to_place.name) == ("Origin Rack", "Cambio Rack")
    assert sib.legs[-1].start >= direct.legs[-1].start
    assert all(a.end == b.start for a, b in zip(sib.legs, sib.legs[1:]))
    assert sib.availability == direct.availability and sib.violations == []
    assert "StadtRAD" in sib.summary and "stays at the station" not in sib.summary
    assert "lock it" not in sib.legs[-1].provider_note


@pytest.mark.parametrize("name,cambio,profile,stations", [
    ("class carries the bike", KOMBI, "alone", STATIONS),
    ("children", SMALL, "adult_child", STATIONS),
    ("no bikes at the origin", SMALL, "alone", [GbfsStation("a", "Origin Rack", 53.5780, 9.9770, 0, 3), NEAR_CAMBIO]),
    ("no dock at the cambio station", SMALL, "alone", [NEAR_ORIGIN, GbfsStation("b", "Cambio Rack", 53.5822, 9.9770, 2, 0)]),
    ("no data", SMALL, "alone", None),
])
async def test_no_sibling(session, api, name, cambio, profile, stations):
    api.state["cambio"] = cambio
    assert "stadtrad" not in await _cars(session, profile, stations)


# --- selection ---------------------------------------------------------------------------

T0 = datetime(2026, 11, 29, 10, 0, tzinfo=BERLIN)
P = Place("x", 53.5, 10.0)


def _leg(cat, minutes, start):
    return Leg(cat.upper(), cat, start, start + timedelta(minutes=minutes), minutes * 60, 1000.0, P, P)


def _opt(oid, strategy, variant, specs):
    legs, t = [], T0
    for cat, m in specs:
        legs.append(_leg(cat, m, t))
        t += timedelta(minutes=m)
    o = Option(oid, strategy, legs, T0, t, int((t - T0).total_seconds()), 0)
    o.variant = variant
    return o


def test_picked_locked_bike_option_brings_its_stadtrad_sibling():
    direct = _opt("direct", "car_share", "direct", [("bike", 5), ("car", 20)])
    sib = _opt("sib", "car_share", "stadtrad", [("walk", 3), ("bike", 5), ("walk", 2), ("car", 20)])
    sib.legs[-1].start = direct.legs[-1].start  # same car leg
    sib.end = direct.end
    fastest = _opt("fast", "transit", None, [("walk", 5), ("u_bahn", 15)])
    # without the rule the top four are fast, t0, t1 and direct; the sibling scores below t2
    rest = [_opt(f"t{i}", "transit", None, [("walk", 5), ("bus", 25 + i if i < 2 else 40 + i)]) for i in range(4)]
    ids = [o.id for o in _select([direct, sib, fastest, *rest], T0, False, [])]
    assert len(ids) == 4 and {"direct", "sib", "fast"} <= set(ids)


# --- depart / arrive_by timing -----------------------------------------------------------------

async def test_depart_query_never_starts_before_when(session, api):
    api.state["cambio"] = SMALL
    cars = await _cars(session)
    sib, direct = cars["stadtrad"], cars["direct"]
    assert sib.start >= SAT and sib.legs[-1].start >= direct.legs[-1].start
    assert all(a.end == b.start for a, b in zip(sib.legs, sib.legs[1:]))


async def test_arrive_by_sibling_ends_with_the_direct_option(session, api):
    api.state["cambio"] = SMALL
    res = await plan_trip_result(session, ORIGIN, "Blankenese", SAT, True, "alone", stadtrad=STATIONS)
    cars = {o.variant: o for o in res.options if o.strategy == "car_share"}
    assert cars["stadtrad"].end == cars["direct"].end


# --- StadtRAD around the rail ride -------------------------------------------------------------

BT_START = GbfsStation("s1", "Start Rack", 53.5828, 9.9768, 4, 2)
BT_STOP1 = GbfsStation("s2", "Ottensen Rack", 53.5598, 9.9272, 1, 5)
BT_STOP2 = GbfsStation("s3", "Blankenese Rack", 53.5646, 9.8150, 3, 5)
BT_END = GbfsStation("s4", "End Rack", 53.5592, 9.8065, 1, 4)
BT_ALL = [BT_START, BT_STOP1, BT_STOP2, BT_END]
TUE_PEAK = datetime(2026, 12, 1, 7, 30, tzinfo=BERLIN)


async def _bt(session, when=TUE_PEAK, profile="alone", stations=BT_ALL, arrive_by=False):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", when, arrive_by, profile,
                                 stadtrad=stations)
    by = {}
    for o in res.options:
        by.setdefault(o.strategy, []).append(o)
    return by


async def test_transit_sibling_swaps_own_bike_legs_for_stadtrad(session, api):
    by = await _bt(session)
    sib = by["stadtrad_transit"][0]
    cats = [l.category for l in sib.legs]
    assert cats == ["walk", "bike", "walk", "s_bahn", "walk", "bike", "walk"]
    rides = [l for l in sib.legs if l.category == "bike"]
    assert all(l.bike_kind == "stadtrad" and not l.carries_bike and l.provider_note is None for l in rides)
    assert not any(l.carries_bike for l in sib.legs)
    assert all(a.end == b.start for a, b in zip(sib.legs, sib.legs[1:]))
    assert "StadtRAD" in sib.summary and sib.transfers == 0
    assert sib.start >= TUE_PEAK
    # the own-bike original breaks the peak-hour ban, the sibling does not
    assert [r.rule_id for r in by["bike_transit"][0].violations] == ["bike_peak_hours"]
    assert sib.violations == []


async def test_transit_sibling_absent_for_children_and_without_stations(session, api):
    assert "stadtrad_transit" not in await _bt(session, profile="adult_child")
    assert "stadtrad_transit" not in await _bt(session, stations=None)


async def test_transit_sibling_needs_stations_unless_the_bike_leg_is_short(session, api):
    # Start side has no bikes and its own-bike leg is long: no sibling.
    no_start = [GbfsStation("s1", "Start Rack", 53.5828, 9.9768, 0, 2), BT_STOP1, BT_STOP2, BT_END]
    assert "stadtrad_transit" not in await _bt(session, stations=no_start)
    # End side has no stations but its leg is under 1200 m: it is walked.
    sib = (await _bt(session, stations=[BT_START, BT_STOP1]))["stadtrad_transit"][0]
    assert [l.category for l in sib.legs] == ["walk", "bike", "walk", "s_bahn", "walk"]


async def test_transit_siblings_never_start_before_when(session, api):
    when = datetime(2026, 12, 1, 7, 34, tzinfo=BERLIN)
    for o in (await _bt(session, when=when)).get("stadtrad_transit", []):
        assert o.start >= when


# --- cycle routing of the StadtRAD rides ---------------------------------------------------------

from hm_core.planner import _route_stadtrad  # noqa: E402
from hm_core.transitous import TransitousClient, TransitousError  # noqa: E402


def _bike_calls(api):
    return [c for c in api.calls if c["directModes"] == "BIKE" and c.get("transitModes") == ""]


def _rides(o):
    return [l for l in o.legs if l.category == "bike"]


async def test_selected_transit_sibling_gets_routed_rides(session, api):
    by = await _bt(session)
    sib = by["stadtrad_transit"][0]
    for ride in _rides(sib):
        assert ride.geometry == ROUTED["geometry"] and ride.distance_m == ROUTED["distance_m"]
        assert ride.duration_s == ROUTED["duration_s"] and ride.end - ride.start == timedelta(minutes=15)
    assert len(_bike_calls(api)) == 1 + 2  # the bike strategy plus one call per distinct station pair


async def test_routed_sibling_is_rechained_around_the_transit_legs(session, api):
    by = await _bt(session)
    sib = by["stadtrad_transit"][0]
    ride_in = sib.legs[1]
    assert ride_in.duration_s == ROUTED["duration_s"]
    assert all(a.end == b.start for a, b in zip(sib.legs, sib.legs[1:]))
    transit = [l for l in sib.legs if l.category == "s_bahn"]
    assert any(l.start == t.start for l in transit for o in by["bike_transit"]
               for t in o.legs if t.category == "s_bahn")  # the rail legs keep their times
    assert sib.start == sib.legs[0].start and sib.end == sib.legs[-1].end
    assert sib.duration_s == int((sib.end - sib.start).total_seconds())
    assert sib.start >= TUE_PEAK


def _two_rides(n):
    legs = []
    for i in (2 * n, 2 * n + 1):
        a, b = Place(f"A{i}", 53.58, 9.97), Place(f"B{i}", 53.57, 9.96)
        legs.append(Leg("BIKE", "bike", T0, T0 + timedelta(minutes=5), 300, 900.0, a, b, bike_kind="stadtrad"))
    anchor = Leg("CAR", "car", T0 + timedelta(minutes=5), T0 + timedelta(minutes=30), 1500, 9000.0, P, P)
    return [legs[0], legs[1], anchor]


async def test_ride_routing_is_cached_and_capped_at_four(session, api):
    opts = []
    for n in range(3):  # six distinct pairs
        opts.append(_opt(f"o{n}", "car_share", "stadtrad", [("walk", 1)]))
        opts[-1].legs = _two_rides(n)
    opts.append(_opt("dup", "car_share", "stadtrad", [("walk", 1)]))
    opts[-1].legs = _two_rides(0)  # same pairs as o0: free
    await _route_stadtrad(TransitousClient(session), opts, T0, True)
    assert len(_bike_calls(api)) == 4


async def test_routing_error_keeps_the_estimate(session, api, monkeypatch):
    orig_plan = TransitousClient.plan

    async def plan(self, origin, *a, **kw):
        if origin.name.endswith("Rack"):
            raise TransitousError("boom")
        return await orig_plan(self, origin, *a, **kw)

    monkeypatch.setattr(TransitousClient, "plan", plan)
    by = await _bt(session)
    sib = by["stadtrad_transit"][0]
    assert all(len(r.geometry) == 2 for r in _rides(sib))  # straight-line estimate
    assert [l.category for l in sib.legs] == ["walk", "bike", "walk", "s_bahn", "walk", "bike", "walk"]
    assert not any("boom" in n for n in (await plan_trip_result(
        session, "Hoheluftbrücke", "Blankenese", TUE_PEAK, False, "alone", stadtrad=BT_ALL)).notes)


async def test_plan_calls_stay_within_base_plus_four_routes(session, api):
    api.state["cambio"] = SMALL
    await _plan_trip_result(session, ORIGIN, "Blankenese", TUE_PEAK, False, "alone", stadtrad=BT_ALL + STATIONS)
    assert len(api.calls) <= 4 + 4


# --- bike_park: lock the own bike at the first rail stop ------------------------------------------

def _tweak(monkeypatch, first_stop=None, far_end=False):
    """Rename the first rail stop and/or move the destination of the bike_transit recording."""
    orig = TransitousClient.plan

    async def plan(self, origin, *a, **kw):
        res = await orig(self, origin, *a, **kw)
        if kw.get("pre_modes") == "BIKE":
            for legs in res.itineraries:
                if first_stop:
                    stop = Place(first_stop, legs[0].to_place.lat, legs[0].to_place.lon)
                    legs[0].to_place = legs[1].from_place = stop
                if far_end:
                    legs[-1].to_place = Place("Far End", 53.600, 9.806)
        return res

    monkeypatch.setattr(TransitousClient, "plan", plan)


async def test_bike_park_locks_the_bike_at_the_first_stop(session, api):
    by = await _bt(session, stations=None)
    park = by["bike_park"][0]
    assert [l.category for l in park.legs] == ["bike", "s_bahn", "walk"]  # short egress is walked
    assert not any(l.carries_bike for l in park.legs)
    assert park.start >= TUE_PEAK and park.violations == []
    assert [r.rule_id for r in by["bike_transit"][0].violations] == ["bike_peak_hours"]
    assert park.bike_parking == {"stop": "Ottensen", "secured": None, "bookable_daily": False}


async def test_bike_park_at_a_secured_hub(session, api, monkeypatch):
    _tweak(monkeypatch, first_stop="Hamburg Hauptbahnhof")
    park = (await _bt(session, stations=None))["bike_park"][0]
    assert park.bike_parking == {"stop": "Hamburg Hauptbahnhof", "secured": 320, "bookable_daily": True}


async def test_bike_park_long_egress_uses_stadtrad_or_gives_up(session, api, monkeypatch):
    _tweak(monkeypatch, far_end=True)
    end = [BT_STOP2, GbfsStation("s5", "Far Rack", 53.5995, 9.8065, 1, 4)]
    park = (await _bt(session, stations=end))["bike_park"][0]
    assert [l.category for l in park.legs] == ["bike", "s_bahn", "walk", "bike", "walk"]
    assert park.legs[3].bike_kind == "stadtrad" and not park.legs[3].carries_bike
    assert "bike_park" not in await _bt(session, stations=None)
    assert "bike_park" not in await _bt(session, stations=[BT_START])


async def test_bike_park_needs_an_own_bike_that_fits_a_rack(session, api):
    assert "bike_park" not in await _bt(session, profile="family")
    none = Profile("walker", 1, 0, 0, "none", 0)
    assert "bike_park" not in await _bt(session, profile=none)


async def test_bike_park_adds_no_plan_calls(session, api):
    await _plan_trip_result(session, "Hoheluftbrücke", "Blankenese", TUE_PEAK, False, "alone")
    assert len(api.calls) == 4


def test_secured_hub_ranks_ahead_of_free_racks():
    def park(oid, secured):
        o = _opt(oid, "bike_park", None, [("bike", 10), ("s_bahn", 20), ("walk", 5)])
        o.bike_parking = {"stop": "x", "secured": secured, "bookable_daily": bool(secured)}
        return o
    free, hub = park("free", None), park("hub", 145)
    free.legs[1].from_place = Place("elsewhere", 53.6, 10.0)  # another route, so no dedupe
    ids = [o.id for o in _select([free, hub], T0, False, [])]
    assert ids == ["hub", "free"]
