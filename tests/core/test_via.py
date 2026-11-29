"""One or two stops: segments are planned one after another and combined per strategy family."""
import functools
from datetime import timedelta

import pytest

from hm_core import CambioAccount, Place, plan_trip_result as _plan_trip_result
from hm_core.google import GoogleClient
from hm_core.models import Leg, Option
from hm_core.planner import _resolve
from hm_core.transitous import TransitousClient
from test_cambio_account import proposal
from test_planner import RETURN, SAT, _at, _proposals, api, session  # noqa: F401

plan_trip_result = functools.partial(_plan_trip_result, max_options=None)
ORIGIN = "Hoheluftbrücke"
SMALL_ONLY = [{"id": "x", "name": "Small only", "vehicleCount": 1,
               "geoposition": {"latitude": 53.5826, "longitude": 9.9766},
               "vehicleClasses": [{"id": "1", "displayName": "S Kleinwagen"}]}]
VIA = (53.5500, 9.9000)  # about 6 km from the origin, so a car is considered for the first segment


@pytest.fixture(autouse=True)
def later_segments(monkeypatch, api):
    """The recordings answer every plan call with the same times; later segments get the next departures."""
    api.state["date"] = "2026-12-05"
    orig, first = TransitousClient.plan, []

    async def plan(self, o, d, when, arrive_by=False, *a, **kw):
        res = await orig(self, o, d, when, arrive_by, *a, **kw)
        base = first[0] if first else first.append(when) or when
        delta = when - base + (timedelta(hours=1) if when != base else timedelta())  # the next departures
        if arrive_by:  # the recordings ignore arriveBy: let every trip end at the requested time
            delta = when - max(l.end for legs in [*res.itineraries, *res.direct] for l in legs)
        for legs in [*res.itineraries, *res.direct]:
            for l in legs:
                l.start, l.end = l.start + delta, l.end + delta
        return res

    monkeypatch.setattr(TransitousClient, "plan", plan)


def _split(o):
    i = next(i for i, l in enumerate(o.legs) if l.category == "stay")
    return o.legs[:i], o.legs[i], o.legs[i + 1:]


async def _plan(session, stay=None, profile="alone", arrive_by=False, **kw):
    res = await plan_trip_result(session, ORIGIN, "Blankenese", SAT, arrive_by, profile, via=[VIA],
                                 stay_min=stay, **kw)
    return res, [o for o in res.options if any(l.category == "stay" for l in o.legs)]


async def test_one_stop_combines_transit_with_a_stay_leg(session, api):
    res, opts = await _plan(session, [20])
    t = next(o for o in opts if o.strategy == "transit")
    before, stay, after = _split(t)
    assert stay.mode == "STAY" and stay.from_place == stay.to_place and stay.distance_m == 0
    assert stay.start == before[-1].end and stay.end == after[0].start
    assert stay.duration_s >= 20 * 60 and t.start == before[0].start and t.end == after[-1].end
    assert " · " in t.summary and t.duration_s == int((t.end - t.start).total_seconds())
    assert t.start >= SAT and not any(l.category == "stay" for l in before + after)


async def test_stay_minutes_shift_the_second_segment(session, api):
    _, short = await _plan(session, [0])
    _, long = await _plan(session, [45])
    first = lambda opts: min(_split(o)[2][0].start for o in opts if o.strategy == "transit")  # noqa: E731
    assert first(long) - first(short) >= timedelta(minutes=44)


async def test_families_pair_only_with_themselves(session, api):
    api.state["cambio"] = SMALL_ONLY
    _, opts = await _plan(session, [10])
    cars = [o for o in opts if o.strategy == "car_share"]
    assert cars
    for o in cars:  # the Cambio car goes on from the stop: one more drive, nothing else
        assert [l.category for l in _split(o)[2]] == ["car"]
    for o in opts:
        if o.strategy == "transit":
            assert not {l.category for l in _split(o)[2]} & {"car", "bike"}
        if o.strategy == "bike":
            assert [l.category for l in _split(o)[2]] == ["bike"]


async def test_cambio_is_asked_once_for_the_whole_window(session, api):
    from test_cambio_account import REQUEST, sent_re
    _proposals(api, _at(proposal("near"), "Near", 53.5800, 9.9770))
    acc = CambioAccount(session, "me@example.com", "pw")
    res, opts = await _plan(session, [30], cambio=acc, return_at=RETURN)
    car = next(o for o in opts if o.strategy == "car_share")
    assert car.availability["checked"] and car.availability["proposal_id"] == "near"
    (req,) = sent_re(api, "POST", REQUEST)
    assert req["json"]["data"]["bookingPeriod"]["end"] == "2026-12-05T17:30"
    assert car.end <= RETURN and _split(car)[1].duration_s >= 30 * 60


async def test_own_bike_locked_in_the_first_segment_is_not_reused(session, api):
    _, opts = await _plan(session, [10])
    assert not [o for o in opts if o.strategy == "bike_park"]
    from hm_core.planner import _combine
    leg = Leg("BIKE", "bike", SAT, SAT, 0, 0, Place("x", 1, 1), Place("y", 1, 1), bike_kind="bike")
    a, b = (Option(i, "bike_park", [leg], SAT, SAT, 0, 0) for i in "ab")
    assert _combine(a, b, Place("v", 1, 1), 0) is None


async def test_more_than_two_stops_are_rejected(session, api):
    for kw in ({"via": [VIA, VIA, VIA]}, {"via": [VIA], "stay_min": [1, 2]}):
        with pytest.raises(ValueError):
            await _plan_trip_result(session, ORIGIN, "Blankenese", SAT, **kw)
    assert api.calls == []


async def test_one_stop_costs_two_segments_of_plan_calls(session, api):
    api.state["cambio"] = SMALL_ONLY
    await _plan(session, [10])
    assert len(api.calls) == 5 + 5  # transit, bike, bike_transit, bike_park, car per segment


async def test_place_ids_resolve_through_google_details(session, monkeypatch):
    async def details(self, place_id, session_token=None):
        return Place("Cafe", 53.5, 9.9) if place_id == "abc" else None

    monkeypatch.setattr(GoogleClient, "place_details", details)
    client = TransitousClient(session)
    assert (await _resolve(client, "place:abc", GoogleClient(session, "k"))).name == "Cafe"
    with pytest.raises(ValueError):
        await _resolve(client, "place:zzz", GoogleClient(session, "k"))
    with pytest.raises(ValueError):
        await _resolve(client, "place:abc", None)


async def test_arrive_by_applies_to_the_first_stop(session, api):
    res, opts = await _plan(session, [20], arrive_by=True)
    assert opts
    for o in opts:
        before, stay, after = _split(o)
        assert before[-1].end <= SAT  # segment 1 arrives in time
        assert stay.start == before[-1].end and after[0].start >= stay.end
        assert after[0].start >= before[-1].end + timedelta(minutes=20) and stay.duration_s >= 20 * 60
    assert {"transit", "car_share"} <= {o.strategy for o in opts}


async def test_arrive_by_car_share_keeps_one_cambio_window(session, api):
    from test_cambio_account import REQUEST, sent_re
    _proposals(api, _at(proposal("near"), "Near", 53.5800, 9.9770))
    acc = CambioAccount(session, "me@example.com", "pw")
    res, opts = await _plan(session, [30], arrive_by=True, cambio=acc, return_at=RETURN)
    car = next(o for o in opts if o.strategy == "car_share")
    assert car.availability["checked"] and _split(car)[0][-1].end <= SAT
    (req,) = sent_re(api, "POST", REQUEST)
    period = req["json"]["data"]["bookingPeriod"]
    assert period["begin"] < "2026-12-05T07:30" and period["end"] == "2026-12-05T17:30"
