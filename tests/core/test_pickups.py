"""Long trips with a rural end: a pick-up car after the last long-distance train, rental cars near train stops."""
import dataclasses
import functools
from datetime import datetime, timedelta

import pytest

from hm_core import PROFILES, Place, plan_trip_result as _plan_trip_result
from hm_core.google import GoogleClient, DriveRoute, _RENTAL_CACHE
from hm_core.models import Leg, Option
from hm_core.planner import PICKUP_NOTE, RENTAL_NOTE, _extra_options, _make_option, _select
from hm_core.rules import BERLIN
from hm_core.transitous import TransitousClient
from test_planner import SAT, api, session  # noqa: F401

plan_trip_result = functools.partial(_plan_trip_result, max_options=None)
T0 = datetime(2026, 12, 19, 9, 0, tzinfo=BERLIN)
DEST = Place("Far Town Hall", 51.3267, 6.9692)
ALONE, FAMILY = PROFILES["alone"], PROFILES["family"]


@pytest.fixture(autouse=True)
def _fresh_rental_cache():
    _RENTAL_CACHE.clear()


def _leg(cat, start_min, minutes, a, b, line=None, **kw):
    s = T0 + timedelta(minutes=start_min)
    return Leg(cat.upper(), cat, s, s + timedelta(minutes=minutes), minutes * 60, 1000.0,
               Place(*a), Place(*b), line=line, **kw)


HOME, HBF, DORT, ESSEN = ("Home", 53.58, 9.98), ("Hbf", 53.553, 10.006), ("Dortmund Hbf", 51.517, 7.459), ("Essen Hbf", 51.451, 7.014)


def trip(tail_min=45, essen=ESSEN, one_train=False):
    legs = [_leg("bike", 0, 10, HOME, HBF, bike_kind="bike"),
            _leg("long_distance", 15, 180, HBF, DORT, "ICE 42"),
            _leg("long_distance", 200, 20, DORT, essen, "ICE 91"),
            _leg("bus", 225, tail_min, essen, ("Far Rathaus", 51.33, 6.97), "774"),
            _leg("walk", 225 + tail_min, 3, ("Far Rathaus", 51.33, 6.97), ("Far Town Hall", 51.3267, 6.9692))]
    if one_train:  # a single train straight to the last stop
        legs = [legs[0], _leg("long_distance", 15, 200, HBF, essen, "ICE 1"), *legs[3:]]
    o = _make_option("bike_park", legs, ALONE)
    o.bike_parking = {"stop": "Hbf", "secured": None, "bookable_daily": False}
    return o


class FakeGoogle:
    def __init__(self, rentals=None):
        self.rentals, self.drives, self.searches = rentals or {}, [], []

    async def drive(self, a, b, depart):
        self.drives.append((a.name, b.name))
        return DriveRoute(1500, 30000.0, [[a.lat, a.lon], [b.lat, b.lon]])

    async def car_rentals_near(self, lat, lon):
        self.searches.append((lat, lon))
        return self.rentals.get(round(lat, 2), [])


async def test_pickup_sibling_replaces_the_tail_with_one_car_leg():
    src = trip()
    sibs = await _extra_options([src], ALONE, DEST, None, T0, False)
    assert [s.legs[-1].from_place.name for s in sibs] == ["Essen Hbf", "Dortmund Hbf"]  # last stop, then the one before
    sib = sibs[0]
    assert sib.speculative and sib.strategy == "bike_park" and sib.rental is None
    assert [l.category for l in sib.legs] == ["bike", "long_distance", "long_distance", "car"]
    train, car = sib.legs[-2], sib.legs[-1]
    assert car.start == train.end + timedelta(minutes=5) and car.mode == "CAR" and not car.carries_bike
    assert car.from_place.name == "Essen Hbf" and car.to_place == DEST and car.provider_note == PICKUP_NOTE
    assert "Pick up?" in sib.summary and f"Pick up? {round(car.duration_s / 60)} min" in sib.summary
    assert sib.bike_parking == src.bike_parking
    # estimate without a key: 11 m/s for the first 20 km, 25 m/s beyond
    assert car.provider_note == PICKUP_NOTE and car.duration_s > 0 and len(car.geometry) == 2
    assert sib.violations == [] and not any(l.carries_bike for l in sib.legs)


async def test_no_sibling_for_a_short_tail():
    rental = FakeGoogle({51.45: [Place("Rent", 51.45, 7.01)]})
    assert await _extra_options([trip(tail_min=2, one_train=True)], ALONE, DEST, rental, T0, False) == []


async def test_google_routes_the_pickup_and_is_asked_once_per_stop_and_twice_per_plan():
    stops = [("Essen Hbf", 51.451, 7.014), ("Bochum Hbf", 51.479, 7.223), ("Duisburg Hbf", 51.430, 6.775)]
    g = FakeGoogle()
    out = await _extra_options([trip(essen=s) for s in stops] + [trip(essen=stops[0])], ALONE, DEST, g, T0, False)
    assert len([o for o in out if o.speculative]) == 8  # the last stop and the long-distance stop before it
    assert len(g.drives) == 2 and len({d[0] for d in g.drives}) == 2  # a third stop falls back to the estimate
    assert len(g.searches) == 2  # nearby searches are capped at two per plan
    routed = [o for o in out if o.legs[-1].geometry == [[o.legs[-1].from_place.lat, o.legs[-1].from_place.lon],
                                                          [DEST.lat, DEST.lon]]]
    assert routed


async def test_rental_siblings_at_the_last_and_the_previous_long_distance_stop():
    g = FakeGoogle({51.52: [Place("Dortmund Rent", 51.518, 7.460)], 51.45: [Place("Essen Rent", 51.452, 7.015)]})
    out = await _extra_options([trip()], ALONE, DEST, g, T0, False)
    rentals = {o.rental["station"]: o for o in out if o.rental}
    assert set(rentals) == {"Essen Hbf", "Dortmund Hbf"}
    essen = rentals["Essen Hbf"]
    assert [l.category for l in essen.legs] == ["bike", "long_distance", "long_distance", "walk", "car"]
    walk, car = essen.legs[-2:]
    assert car.provider_note == RENTAL_NOTE and car.from_place.name == "Essen Rent" and not car.carries_bike
    assert car.start == walk.end + timedelta(minutes=15) and walk.start == essen.legs[2].end
    assert walk.duration_s == int(walk.distance_m / 1.25) and essen.rental["name"] == "Essen Rent"
    dort = rentals["Dortmund Hbf"]
    assert [l.category for l in dort.legs] == ["bike", "long_distance", "walk", "car"]
    assert dort.legs[1].to_place.name == "Dortmund Hbf"
    assert not dort.speculative and dort.warnings == []  # no child seats for one adult


async def test_no_key_no_rentals_and_families_are_warned_about_child_seats():
    assert not [o for o in await _extra_options([trip()], ALONE, DEST, None, T0, False) if o.rental]
    g = FakeGoogle({51.45: [Place("Essen Rent", 51.452, 7.015)]})
    src = trip()
    src = _make_option("bike_park", src.legs, FAMILY)
    out = await _extra_options([src], FAMILY, DEST, g, T0, False)
    (rent,) = [o for o in out if o.rental]
    assert [w.rule_id for w in rent.warnings] == ["rental_child_seats"] and rent.warnings[0].leg_index == len(rent.legs) - 1


def _sel(oid, minutes, **kw):
    legs = [_leg("walk", 0, 5, HOME, HBF), _leg("bus", 5, minutes - 5, HBF, DORT, oid)]
    o = Option(oid, "transit", legs, legs[0].start, legs[-1].end, minutes * 60, 0)
    for k, v in kw.items():
        setattr(o, k, v)
    return o


def _ids(options):
    return [o.id for o in _select(options, T0, False, [])]


def test_extras_are_slots_five_and_six_unless_they_arrive_before_every_plain_option():
    plain = [_sel(f"p{i}", 200 + 10 * i) for i in range(6)]
    slow = [_sel("s1", 300, speculative=True), _sel("s2", 301, speculative=True),
            _sel("r1", 302, rental={"station": "x", "name": "y"}), _sel("r2", 303, rental={"station": "x", "name": "y"})]
    top = ["p0", "p1", "p2", "p3"]
    assert _ids(plain + slow) == top + ["s1", "r1"]  # best of each kind, pick-up before rental
    assert _ids(plain + slow[2:]) == top + ["r1"] and _ids(plain + slow[:1]) == top + ["s1"] and _ids(plain) == top
    fast_rental = _sel("fr", 150, rental={"station": "x", "name": "y"})
    fast_pickup = _sel("fs", 160, speculative=True)
    assert _ids(plain + slow[:1] + [fast_rental]) == ["fr"] + top + ["s1"]  # fastest overall: first, still not in the four
    assert _ids(plain + [fast_pickup] + slow[2:3]) == ["fs"] + top + ["r1"]
    assert _ids(plain + [fast_pickup, fast_rental]) == ["fr", "fs"] + top
    assert len(_select(plain + slow, T0, False, [], None)) == 10  # max_options=None keeps everything
    # arrive-by: an extra that leaves later than every plain option comes first
    late = _sel("late", 300, speculative=True)
    late.start = T0 + timedelta(hours=9)
    ids = [o.id for o in _select(plain + [late], T0 + timedelta(hours=12), True, [])]
    assert ids[0] == "late"



def _pickup(oid, station, train_end_min, drive_min):
    legs = [_leg("long_distance", 0, train_end_min, HBF, station, "ICE"),
            _leg("car", train_end_min + 5, drive_min, station, ("Far Town Hall", 51.3267, 6.9692))]
    o = Option(oid, "bike_park", legs, legs[0].start, legs[-1].end, int((legs[-1].end - legs[0].start).total_seconds()), 0)
    o.speculative = True
    return o


def test_a_second_pickup_station_with_the_shortest_drive_also_shows():
    # User: Dortmund was offered, Essen (closer to the destination) was expected too.
    plain = [_sel(f"p{i}", 300 + 10 * i) for i in range(5)]
    dort = _pickup("dort", DORT, 190, 56)   # arrives first
    essen = _pickup("essen", ESSEN, 215, 33)  # less driving for the person who picks up
    dort2 = _pickup("dort2", DORT, 200, 56)
    ids = _ids(plain + [dort, dort2, essen])
    assert "dort" in ids and "essen" in ids and "dort2" not in ids
    assert ids.index("dort") < ids.index("essen")
    assert _ids(plain + [dort, dort2]).count("dort2") == 0  # one station: one pick-up

# --- Google client and wiring ------------------------------------------------------------------

NEARBY = "https://places.googleapis.com/v1/places:searchNearby"


async def test_car_rentals_near_asks_nearby_search_and_caches(session, api):
    api.post(NEARBY, payload={"places": [{"displayName": {"text": "Rent A"}, "location": {"latitude": 51.45, "longitude": 7.01}}]})
    g = GoogleClient(session, "K")
    found = await g.car_rentals_near(51.451, 7.014)
    assert found == [Place("Rent A", 51.45, 7.01)]
    assert await g.car_rentals_near(51.451, 7.014) == found  # cached: no second request
    (req,) = [c.kwargs for (m, u), calls in api.requests.items() if str(u) == NEARBY for c in calls]
    assert req["json"]["includedTypes"] == ["car_rental"] and req["json"]["maxResultCount"] == 3
    assert req["json"]["locationRestriction"]["circle"]["radius"] == 600.0
    assert req["headers"]["X-Goog-FieldMask"] == "places.displayName,places.location"


@pytest.fixture
def long_distance_tail(monkeypatch):
    orig = TransitousClient.plan

    async def plan(self, *a, **kw):
        res = await orig(self, *a, **kw)
        if kw.get("pre_modes", "WALK") == "WALK" and kw.get("transit", True):
            for legs in res.itineraries:
                for l in legs:
                    if l.category == "s_bahn":
                        l.category, l.mode, l.line = "long_distance", "LONG_DISTANCE", "ICE 1"
                last = legs[-1]
                legs.append(dataclasses.replace(last, category="bus", mode="BUS", line="774", start=last.end,
                                                end=last.end + timedelta(minutes=45), duration_s=2700))
        return res

    monkeypatch.setattr(TransitousClient, "plan", plan)


async def test_pickups_only_on_trips_over_50_km(session, api, long_distance_tail):
    api.state["date"] = "2026-12-05"
    far = await plan_trip_result(session, (53.5776, 9.9763), (51.3267, 6.9692), SAT, False, "alone")
    spec = [o for o in far.options if o.speculative]
    assert spec and all(o.legs[-1].category == "car" and o.legs[-1].provider_note == PICKUP_NOTE for o in spec)
    near = await plan_trip_result(session, (53.5776, 9.9763), "Blankenese", SAT, False, "alone")
    assert not any(o.speculative for o in near.options)
