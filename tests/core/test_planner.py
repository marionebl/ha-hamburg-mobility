import json
import re
from datetime import datetime

import aiohttp
import pytest
from aioresponses import CallbackResult, aioresponses
import functools

from hm_core import PROFILES, plan_trip, plan_trip_result as _plan_trip_result
from hm_core.rules import BERLIN

# These tests check the strategies and rules, so they see every option, not the top four.
plan_trip_result = functools.partial(_plan_trip_result, max_options=None)

GEO = re.compile(r"https://api\.transitous\.org/api/v1/geocode.*")
PLAN = re.compile(r"https://api\.transitous\.org/api/v6/plan.*")
CAMBIO = "https://cwapi.cambio-carsharing.com/pub/HAM/stations"
TUE = datetime(2026, 12, 1, 7, 30, tzinfo=BERLIN)
SAT = datetime(2026, 12, 5, 7, 30, tzinfo=BERLIN)
EMPTY = {"itineraries": [], "direct": []}


@pytest.fixture
async def session():
    async with aiohttp.ClientSession() as s:
        yield s


@pytest.fixture
def api(fixture):
    """Mock all hosts with recorded responses; returns the list of plan query dicts."""
    calls = []
    state = {"date": "2026-12-01", "cambio": None}  # tests may replay the recording on another day

    def load(name):
        return json.loads(json.dumps(fixture(name)).replace("2026-12-01", state["date"]))

    def plan(url, **kw):
        q = dict(url.query)
        calls.append(q)
        if q.get("transitModes") == "":  # no transit: direct only
            key = "plan_car.json" if q["directModes"] == "CAR" else "plan_bike.json"
        elif q["preTransitModes"] == "BIKE":  # bike_park asks for a walk at the end
            key = "plan_bike_park.json" if q["postTransitModes"] == "WALK" else "plan_bike_transit.json"
        else:
            key = "plan_transit.json"
        return CallbackResult(payload=load(key))

    def geocode(url, **kw):
        text = url.query["text"]
        key = {"Hoheluftbrücke": "geocode_hoheluft.json"}.get(text, "geocode_blankenese.json")
        return CallbackResult(payload=fixture(key))

    with aioresponses() as m:
        m.get(GEO, callback=geocode, repeat=True)
        m.get(PLAN, callback=plan, repeat=True)
        m.get(CAMBIO, callback=lambda url, **kw: CallbackResult(
            payload=state["cambio"] or fixture("cambio_stations.json")), repeat=True)
        m.calls, m.state = calls, state
        yield m


async def test_tuesday_bike_transit_violates_and_ranks_last(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", TUE, False, "alone")
    by = {}
    for o in res.options:
        by.setdefault(o.strategy, []).append(o)
    bt = by["bike_transit"][0]
    assert [r.rule_id for r in bt.violations] == ["bike_peak_hours"]
    assert bt.legs[1].carries_bike and bt.legs[1].bike_kind == "bike"
    assert "S1" in bt.summary and bt.summary.endswith("min, no transfers.")
    # transit without a bike has no violation; options with violations come last
    assert all(not o.violations for o in by["transit"])
    first_bad = next(i for i, o in enumerate(res.options) if o.violations)
    assert all(o.violations for o in res.options[first_bad:])
    assert res.options[0].score < res.options[-1].score
    assert len({o.id for o in res.options}) == len(res.options)
    d = res.options[0].to_dict()  # JSON-serialisable
    import json
    json.dumps(res.to_dict())
    assert d["legs"][0]["start"].startswith("2026-12-01T")


async def test_saturday_bike_transit_has_no_violation(session, api):
    api.state["date"] = "2026-12-05"  # replay the same S1 recording on a Saturday
    opts = await plan_trip(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone")
    bt = [o for o in opts if o.strategy == "bike_transit"]
    assert bt and all(o.violations == [] for o in bt)


async def test_at_most_four_plan_calls(session, api):
    await plan_trip(session, "Hoheluftbrücke", "Blankenese", TUE, False, "alone")
    assert len(api.calls) == 5  # transit, bike, bike_transit, bike_park, car


async def test_no_bike_profile_skips_bike_strategies(session, api):
    from hm_core import Profile
    p = Profile("walker", 1, 0, 0, "none", 0)
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", TUE, False, p)
    assert {o.strategy for o in res.options} <= {"transit", "car_share"}
    assert not any(c.get("preTransitModes") == "BIKE" for c in api.calls)


async def test_cargo_bike_family_parks_cargo_bike_at_station_when_no_van_has_seats(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "family")
    bt = [o for o in res.options if o.strategy == "bike_transit"]
    assert len(bt) == 1 and "cargo_bike_excluded" in [r.rule_id for r in bt[0].violations]
    assert res.options[-1] is bt[0]
    car = _cars(res)["seat_by_bike"]
    assert car.legs[0].carries_bike and not car.legs[1].carries_bike
    assert "the cargo bike stays at the station" in car.legs[1].provider_note
    assert "lock it at the station" in car.legs[1].provider_note
    assert car.summary.endswith("bike stays at the station.")
    assert car.violations == []


async def test_car_share_for_adult_child_has_station_note(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "adult_child")
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert [l.category for l in car.legs] == ["bike", "car"]
    assert "returns to this station" in car.legs[1].provider_note
    assert car.warnings == []
    assert car.variant == "direct" and "own child seat" not in car.legs[1].provider_note
    assert car.legs[0].end == car.legs[1].start
    assert car.violations == []
    assert any(c.get("directModes") == "CAR" for c in api.calls)


async def test_normal_bike_stays_at_station_when_only_small_cars(session, api):
    api.state["cambio"] = [{"id": "x", "name": "Small only", "vehicleCount": 1,
                            "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
                            "vehicleClasses": [{"id": "1", "displayName": "S Kleinwagen"}]}]
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone")
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert not car.legs[1].carries_bike
    assert "lock it at the station" in car.legs[1].provider_note


async def test_duplicate_itineraries_are_removed(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone")
    keys = [(o.strategy, o.summary, o.start) for o in res.options]
    assert len(keys) == len(set(keys))


async def test_estate_takes_normal_bike_without_warning(session, api):
    api.state["cambio"] = [{"id": "x", "name": "Estate", "vehicleCount": 1,
                            "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
                            "vehicleClasses": [{"id": "1", "displayName": "S Kleinwagen"},
                                               {"id": "2", "displayName": "M Kombi"}]}]
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone")
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert "M Kombi" in car.legs[1].provider_note
    assert [w.rule_id for w in car.warnings if w.rule_id == "car_bike_fit"] == []


async def test_cargo_bike_picks_van_when_it_has_enough_seats(session, api):
    from hm_core import Profile
    api.state["cambio"] = [{"id": "x", "name": "Van", "vehicleCount": 1,
                            "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
                            "vehicleClasses": [{"id": "1", "displayName": "M Kombi"},
                                               {"id": "2", "displayName": "L Transporter L"}]}]
    p = Profile("couple_cargo", 2, 0, 0, "cargo_bike", 1)
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, p)
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert "L Transporter L" in car.legs[1].provider_note
    assert car.legs[1].carries_bike and car.legs[1].bike_kind == "cargo_bike"
    assert car.violations == []  # HVV rules do not apply to a car leg


async def test_arrive_by_ranks_by_latest_departure(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, True, "alone")
    ok = [o for o in res.options if not o.violations]
    assert [o.score for o in ok] == sorted(o.score for o in ok)
    assert all(c["arriveBy"] == "true" for c in api.calls)


async def test_strategy_failure_becomes_note_not_exception(session, fixture):
    with aioresponses() as m:
        m.get(GEO, payload=fixture("geocode_hoheluft.json"), repeat=True)
        m.get(PLAN, status=500, repeat=True)
        m.get(CAMBIO, payload=fixture("cambio_stations.json"), repeat=True)
        res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", TUE, False, "alone")
    assert any(n.startswith("transit: failed") for n in res.notes)


async def test_short_trip_has_no_car_share_and_a_note(session, api):
    # Hoheluftbrücke -> Eppendorfer Baum is about 1 km
    res = await plan_trip_result(session, (53.5826, 9.9766), (53.5901, 9.9790), SAT, False, "alone")
    assert not [o for o in res.options if o.strategy == "car_share"]
    assert any(n.startswith("car_share: skipped") for n in res.notes)




# --- Cambio availability (account) ---------------------------------------------------------

from hm_core import CambioAccount  # noqa: E402
from test_cambio_account import REQUEST as CAMBIO_REQUEST, mock_login, proposal, sent_re  # noqa: E402

RETURN = datetime(2026, 12, 5, 17, 30, tzinfo=BERLIN)


def _proposals(m, *props):
    mock_login(m)
    m.post(CAMBIO_REQUEST, payload={"data": {"bookingProposals": list(props)}})


def _at(p, name, lat, lon):
    p["bookingObject"]["station"].update(displayName=name, geoposition={"latitude": lat, "longitude": lon})
    return p


async def test_car_share_with_account_picks_nearest_free_station_and_sets_availability(session, api):
    far = _at(proposal("far"), "Far", 53.5900, 9.9900)
    near = _at(proposal("near", cls="31-514"), "Near", 53.5800, 9.9770)
    near_late = _at(proposal("late", requested_period=False), "Nearest but shifted", 53.5779, 9.9764)
    _proposals(api, far, near_late, near)
    acc = CambioAccount(session, "me@example.com", "pw")
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone",
                                 return_at=RETURN, cambio=acc)
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    # requested period beats distance; among those the nearer station wins
    assert car.availability == {
        "checked": True, "proposal_id": "near", "station": "Near", "class": "M Kombi",
        "begin": "2026-12-05T08:00:00+01:00", "end": "2026-12-05T18:00:00+01:00"}
    assert car.legs[1].from_place.name == "Near"
    assert "Near" in car.legs[1].provider_note
    (req,) = sent_re(api, "POST", CAMBIO_REQUEST)
    body = req["json"]["data"]
    assert body["vehicleClassID"] == "31-514"  # the class picked for the profile (estate carries the bike)
    assert body["bookingPeriod"]["end"] == "2026-12-05T17:30"
    assert body["bookingPeriod"]["begin"].startswith("2026-12-05T07:3")  # 07:30 plus the walk
    assert set(body["centerPosition"]) == {"latitude", "longitude"}
    assert not any("instead of the requested" in n for n in res.notes)
    assert len(api.calls) <= 5  # Transitous plan calls; the Cambio check is a separate host


async def test_car_share_moves_to_the_window_cambio_offers_without_a_note(session, api):
    _proposals(api, _at(proposal("late", requested_period=False), "Shifted", 53.5800, 9.9770))
    acc = CambioAccount(session, "me@example.com", "pw")
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone",
                                 return_at=RETURN, cambio=acc)
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert car.availability["checked"] and car.availability["proposal_id"] == "late"
    assert not any("Cambio offers" in n for n in res.notes)
    # SAT is 07:30; the offered window starts at 08:00, so the car leg starts then
    assert car.legs[-1].start.strftime("%H:%M") == "08:00"


async def test_car_share_dropped_with_note_when_no_proposal(session, api):
    _proposals(api)
    acc = CambioAccount(session, "me@example.com", "pw")
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone",
                                 return_at=RETURN, cambio=acc)
    assert not [o for o in res.options if o.strategy == "car_share"]
    assert any("No Cambio car of class M Hochdachkombi is free" in n for n in res.notes)


async def test_car_share_without_return_at_is_unchecked_and_asks_for_it(session, api):
    mock_login(api)
    acc = CambioAccount(session, "me@example.com", "pw")
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone", cambio=acc)
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert car.availability == {"checked": False, "reason": "give return_at to check Cambio availability"}
    assert not sent_re(api, "POST", CAMBIO_REQUEST)  # no Cambio call at all


async def test_car_share_without_account_is_unchecked(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone",
                                 return_at=RETURN)
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert car.availability == {"checked": False, "reason": "no Cambio account configured"}


async def test_cambio_failure_keeps_the_option_unchecked(session, api):
    mock_login(api)
    api.post(CAMBIO_REQUEST, status=500, payload={})
    acc = CambioAccount(session, "me@example.com", "pw")
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone",
                                 return_at=RETURN, cambio=acc)
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert car.availability["checked"] is False and "availability check failed" in car.availability["reason"]
    assert any("availability check failed" in n for n in res.notes)


# --- Child seats ---------------------------------------------------------------------------

def _cars(res):
    return {o.variant: o for o in res.options if o.strategy == "car_share"}


async def test_family_gets_seat_by_bike_and_pickup_variants(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "family")
    cars = _cars(res)
    assert set(cars) == {"seat_by_bike", "pickup"} and len(res.options) == len(
        [o for o in res.options if o.strategy != "car_share"]) + 2
    sbb = cars["seat_by_bike"]
    assert [l.category for l in sbb.legs] == ["bike", "car"]
    assert "own child seat in the cargo bike" in sbb.legs[1].provider_note
    pick = cars["pickup"]
    assert [l.category for l in pick.legs] == ["bike", "car", "car"]
    access, home, main = pick.legs
    assert home.to_place.name == res.origin.name and home.provider_note.startswith("Estimated")
    assert main.from_place.name == res.origin.name and main.to_place.name == res.destination.name
    assert (main.start - home.end).total_seconds() == 300  # stop at home to load the family and seat
    assert access.end == home.start
    assert pick.summary.startswith("One adult bikes ") and "and drives home; then drive " in pick.summary
    assert "with everyone." in pick.summary and pick.summary.endswith(" min.")
    assert pick.violations == [] and sbb.violations == []
    assert len(api.calls) <= 5


async def test_adult_two_children_ride_the_cargo_bike_to_the_car(session, api):
    # The seat child means the cargo bike, so the own seat can ride along to the station.
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "adult_two_children")
    cars = _cars(res)
    assert set(cars) == {"seat_by_bike", "pickup"}
    assert len(api.calls) <= 5


async def test_alone_and_adult_child_have_one_direct_variant(session, api):
    for name in ("alone", "adult_child"):
        res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, name)
        assert set(_cars(res)) == {"direct"}


def test_own_seats_needed():
    from hm_core import Profile
    assert PROFILES["alone"].own_seats_needed == 0 and PROFILES["adult_child"].own_seats_needed == 0
    assert PROFILES["family"].own_seats_needed == 1 and PROFILES["family"].children == 2
    assert PROFILES["adult_two_children"].party_size == 3
    assert Profile("p", 1, 2, 0, "bike", 1).own_seats_needed == 1  # second booster child needs an own seat


async def test_pickup_availability_period_starts_at_the_adults_pickup(session, api):
    props = [_at(proposal("near", cls="31-514"), "Near", 53.5800, 9.9770)]
    _proposals(api, *props)
    acc = CambioAccount(session, "me@example.com", "pw")
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "family",
                                 return_at=RETURN, cambio=acc)
    cars = _cars(res)
    assert set(cars) == {"seat_by_bike", "pickup"}
    (req,) = sent_re(api, "POST", CAMBIO_REQUEST)  # one check serves both variants
    begin = req["json"]["data"]["bookingPeriod"]["begin"]
    for opt in cars.values():
        assert opt.availability["proposal_id"] == "near"
        assert opt.legs[0].end.strftime("%Y-%m-%dT%H:%M") == begin  # adult arrives at the station
    assert len(api.calls) <= 5


async def test_family_in_small_car_gets_no_trunk_hint(session, api):
    api.state["cambio"] = [{"id": "x", "name": "Small only", "vehicleCount": 1,
                            "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
                            "vehicleClasses": [{"id": "1", "displayName": "S Kleinwagen"}]}]
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "family")
    cars = [o for o in res.options if o.strategy == "car_share"]
    assert cars, "a 5-seat small car must be offered to a family of four"
    assert all(o.warnings == [] for o in cars)


async def test_return_leave_at_sets_the_cambio_window(session, api):
    _proposals(api, _at(proposal("near"), "Near", 53.5800, 9.9770))
    acc = CambioAccount(session, "me@example.com", "pw")
    leave = datetime(2026, 12, 5, 17, 0, tzinfo=BERLIN)
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone",
                                 cambio=acc, return_leave_at=leave)
    # leave + drive back (straight line x1.3 at 11 m/s, Blankenese to Hoheluft about 24 min) + 15 min,
    # rounded up to the quarter hour
    assert res.cambio_return_at == datetime(2026, 12, 5, 17, 45, tzinfo=BERLIN)
    (car,) = [o for o in res.options if o.strategy == "car_share"]
    assert car.availability["checked"] is True
    body = [c.kwargs["json"] for k, cs in api.requests.items() if "bookingRequest" in str(k[1]) for c in cs][0]
    assert "17:45" in json.dumps(body)
    assert res.to_dict()["cambio_return_at"] == "2026-12-05T17:45:00+01:00"


async def test_explicit_return_at_wins_over_return_leave_at(session, api):
    res = await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone",
                                 return_at=RETURN, return_leave_at=datetime(2026, 12, 5, 12, 0, tzinfo=BERLIN))
    assert res.cambio_return_at == RETURN


async def test_bike_transit_asks_transitous_without_buses(session, api):
    await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "alone")
    bt = [q for q in api.calls if q.get("preTransitModes") == "BIKE" and q["postTransitModes"] == "BIKE"]
    assert bt and all("BUS" not in q["transitModes"] and "SUBWAY" in q["transitModes"] for q in bt)
    park = [q for q in api.calls if q.get("preTransitModes") == "BIKE" and q["postTransitModes"] == "WALK"]
    assert len(park) == 1 and "transitModes" not in park[0]  # the bike stays at the first stop: buses are fine
    assert park[0]["maxPreTransitTime"] == park[0]["maxPostTransitTime"] == "1800"
    transit = [q for q in api.calls if q.get("preTransitModes") == "WALK" and q.get("transitModes") != ""]
    assert transit and all("transitModes" not in q for q in transit)  # without a bike, buses are fine


def test_cambio_return_uses_motorway_speed_for_long_trips():
    from hm_core.models import Place
    from datetime import timedelta
    from hm_core.planner import _cambio_return
    home, far = Place("Home", 53.5876, 9.9782), Place("Far", 48.1372, 11.5756)  # about 640 km straight line
    leave = datetime(2026, 12, 5, 10, 0, tzinfo=BERLIN)
    back = _cambio_return(leave, home, far)
    # a real drive of this length takes about 8-9 h; at city speed the estimate was over 20 h
    assert timedelta(hours=8) < back - leave < timedelta(hours=11)
    assert back.minute % 15 == 0
