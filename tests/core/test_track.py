"""Trip tracking: vehicle matching, journey phase and arrival. Tracks are synthetic; no real person's data is stored."""
from datetime import datetime, timedelta, timezone

import pytest
from hm_core import Place
from hm_core.geo import encode_polyline, haversine_m
from hm_core.track import Fix, analyze, build_legs, find_stays, match_fixes, phase, score_segment, parse_segment

T0 = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
HOME = (53.5875, 9.9782)


def line_east(lat, lon0, km, n=20):
    """A straight line heading east: [[lat, lon], ...]."""
    dlon = km * 1000 / (111320 * 0.6)
    return [[lat, lon0 + dlon * i / (n - 1)] for i in range(n)]


def raw_segment(trip, name, pts, dep, arr, mode="SUBURBAN", rt=False, late_s=0, frm="A", to="B"):
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    return {
        "trips": [{"tripId": trip, "displayName": name}], "mode": mode,
        "from": {"name": frm, "lat": pts[0][0], "lon": pts[0][1]}, "to": {"name": to, "lat": pts[-1][0], "lon": pts[-1][1]},
        "departure": iso(dep + timedelta(seconds=late_s)), "arrival": iso(arr + timedelta(seconds=late_s)),
        "scheduledDeparture": iso(dep), "scheduledArrival": iso(arr), "realTime": rt,
        "polyline": encode_polyline(pts, 5),
    }


def source_of(segments):
    async def source(sw, ne, start, end):
        return segments
    return source


def fix_on_line(pts, frac, t, speed=None, acc=15.0):
    i = int(frac * (len(pts) - 1))
    return Fix(t, pts[i][0], pts[i][1], speed, acc)


S = line_east(53.6, 10.0, 20)  # 20 km line, 20 points
TRAIN = raw_segment("t1", "S1", S, T0, T0 + timedelta(minutes=20), rt=True, late_s=120, frm="Alpha", to="Omega")


def test_parse_segment_reads_line_stops_and_delay():
    seg = parse_segment(TRAIN)
    assert seg.line == "S1" and seg.category == "s_bahn" and seg.real_time
    assert seg.delay_s == 120 and seg.from_name == "Alpha" and round(seg.length_m / 1000) == 20


def test_fix_on_the_line_at_the_right_time_scores_low_and_wrong_time_is_rejected():
    seg = parse_segment(TRAIN)
    f = fix_on_line(S, 0.5, T0 + timedelta(minutes=12))  # half way at 10 min plus 2 min delay
    assert score_segment(seg, f) < 1.0
    late = fix_on_line(S, 0.5, T0 + timedelta(minutes=70))  # an hour later the train is long gone
    assert score_segment(seg, late) is None


def test_vehicle_running_the_other_way_is_rejected():
    seg = parse_segment(TRAIN)
    f = fix_on_line(S, 0.5, T0 + timedelta(minutes=12))
    assert score_segment(seg, f, heading=90.0) is not None  # east, as the train
    assert score_segment(seg, f, heading=270.0) is None


def test_walking_beside_a_bus_line_is_not_on_the_bus():
    bus = parse_segment(raw_segment("b1", "5", S, T0, T0 + timedelta(minutes=20), mode="BUS"))
    f = fix_on_line(S, 0.5, T0 + timedelta(minutes=10), speed=1.2)
    assert score_segment(bus, f, speed=1.2) is None
    assert score_segment(bus, f, speed=12.0) is not None


async def test_match_puts_fixes_on_the_vehicle_that_fits_and_names_it():
    other = raw_segment("t2", "S2", S, T0 + timedelta(minutes=30), T0 + timedelta(minutes=50))  # next train
    fixes = [fix_on_line(S, f, T0 + timedelta(minutes=2 + 20 * f), speed=15.0) for f in (0.1, 0.3, 0.5, 0.7, 0.9)]
    placed = await match_fixes(fixes, source_of([TRAIN, other]))
    assert {p.seg.line for p in placed} == {"S1"}
    assert {p.kind for p in placed} == {"s_bahn"}
    (leg,) = build_legs(placed)
    assert leg.line == "S1" and leg.from_name == "Alpha" and leg.to_name == "Omega" and leg.delay_s == 120


async def test_without_a_timetable_fit_the_speed_decides():
    fixes = [Fix(T0 + timedelta(minutes=5 * i), 53.6, 10.0 + 0.02 * i, None, 15) for i in range(5)]  # about 4 m/s
    placed = await match_fixes(fixes, source_of([]))
    assert {p.kind for p in placed} == {"bike"}
    walk = [Fix(T0 + timedelta(minutes=5 * i), 53.6, 10.0 + 0.004 * i, None, 15) for i in range(5)]  # about 1 m/s
    assert {p.kind for p in await match_fixes(walk, source_of([]))} == {"walk"}


async def test_one_vehicle_is_kept_through_a_fix_the_timetable_misses():
    # The middle fix is 9 minutes off the timetable (real-time not caught up); the neighbours fit well.
    fixes = [fix_on_line(S, 0.2, T0 + timedelta(minutes=4), 15.0),
             fix_on_line(S, 0.5, T0 + timedelta(minutes=19), 15.0),
             fix_on_line(S, 0.8, T0 + timedelta(minutes=16), 15.0)]
    placed = await match_fixes(fixes, source_of([TRAIN]))
    assert [p.seg and p.seg.line for p in placed] == ["S1", "S1", "S1"]


async def test_two_vehicles_on_one_line_are_told_apart_by_time():
    early = raw_segment("t0", "RE1", S, T0 - timedelta(minutes=10), T0 + timedelta(minutes=10), mode="REGIONAL_RAIL")
    fixes = [fix_on_line(S, f, T0 + timedelta(minutes=2 + 20 * f), 15.0) for f in (0.2, 0.4, 0.6, 0.8)]
    placed = await match_fixes(fixes, source_of([early, TRAIN]))
    assert {p.seg.line for p in placed} == {"S1"}  # RE1 is 10 minutes ahead of her position


def moving_track(origin, step, n, start, every_min=5):
    return [Fix(start + timedelta(minutes=every_min * i), origin[0] + step[0] * i, origin[1] + step[1] * i, 10.0, 15) for i in range(n)]


def stay_at(pos, start, minutes, every_min=20):
    return [Fix(start + timedelta(minutes=m), pos[0] + 0.001 * (m % 3), pos[1], 0.0, 20) for m in range(0, minutes + 1, every_min)]


def test_phase_at_home_and_outbound():
    near = [Fix(T0, HOME[0] + 0.001, HOME[1], 0.0, 10)]
    assert phase(near, HOME, T0)["phase"] == "at_home"
    out = moving_track((53.5, 10.2), (-0.05, 0.1), 4, T0)
    assert phase(out, HOME, T0 + timedelta(minutes=16))["phase"] == "outbound"


def test_a_short_wait_is_a_change_of_train_not_the_destination():
    dest = (52.5, 13.4)
    fixes = stay_at(dest, T0, 40) + moving_track(dest, (0.05, 0.0), 2, T0 + timedelta(minutes=60))
    assert find_stays(fixes, T0 + timedelta(minutes=70)) == []
    assert phase(fixes, HOME, T0 + timedelta(minutes=70))["phase"] != "at_place"


def test_stay_then_leaving_toward_home_is_returning():
    dest = (52.5, 13.4)  # about 250 km from home
    stay = stay_at(dest, T0, 200)
    now_open = T0 + timedelta(minutes=205)
    assert phase(stay, HOME, now_open)["phase"] == "at_place"
    left = stay + [Fix(T0 + timedelta(minutes=210), 52.52, 13.37, 12.0, 15),  # 2 km NW... nearer to home
                   Fix(T0 + timedelta(minutes=215), 52.56, 13.3, 20.0, 15)]
    ph = phase(left, HOME, T0 + timedelta(minutes=216))
    assert ph["phase"] == "returning" and ph["since"]
    away = stay + [Fix(T0 + timedelta(minutes=210), 52.5, 13.45, 12.0, 15), Fix(T0 + timedelta(minutes=215), 52.5, 13.55, 20.0, 15)]
    assert phase(away, HOME, T0 + timedelta(minutes=216))["phase"] == "leaving_place"


class FakeClient:
    def __init__(self, segments, plan_end):
        self.segments, self.plan_end, self.planned = segments, plan_end, []

    async def map_trips(self, sw, ne, start, end):
        return self.segments

    async def trip(self, trip_id):
        return {"legs": [{"headsign": "Terminal", "to": {"name": "Terminal"}}]}

    async def _get(self, path, params):
        return [{"areas": [{"name": "Testtown", "adminLevel": 8.0, "default": True}]}]

    async def plan(self, origin, destination, when):
        from hm_core import Leg
        self.planned.append((origin, when))
        leg = Leg(mode="RAIL", category="regional_rail", start=when, end=self.plan_end, duration_s=0, distance_m=0,
                  from_place=origin, to_place=destination, line="RE9")
        return type("R", (), {"itineraries": [[leg]]})()


async def test_analyze_names_vehicle_place_and_arrival_from_the_next_stop():
    far = line_east(52.5, 13.3, 20)
    seg = raw_segment("t9", "RE9", far, T0, T0 + timedelta(minutes=20), mode="REGIONAL_RAIL", frm="Alpha", to="Omega")
    fixes = stay_at((52.5, 13.3), T0 - timedelta(hours=3), 120) + [fix_on_line(far, 0.4, T0 + timedelta(minutes=8), 15.0)]
    now = T0 + timedelta(minutes=9)
    client = FakeClient([seg], plan_end=now + timedelta(hours=3))
    out = await analyze(fixes, HOME, "Home", now, client, {})
    assert out["mode"] == "regional_rail" and out["area"] == "Testtown"
    assert out["vehicle"]["line"] == "RE9" and out["vehicle"]["headsign"] == "Terminal" and out["vehicle"]["to"] == "Omega"
    assert out["eta"]["minutes"] == 180 and out["eta"]["from_next_stop"] is True
    origin, when = client.planned[0]
    assert (origin.lat, origin.lon) == (far[-1][0], far[-1][1]) and when == T0 + timedelta(minutes=20)  # plans from the next stop


async def test_analyze_at_a_place_estimates_leaving_now():
    pos = (52.5, 13.4)
    fixes = stay_at(pos, T0 - timedelta(hours=5), 240)
    now = fixes[-1].t + timedelta(minutes=3)
    client = FakeClient([], plan_end=now + timedelta(hours=3, minutes=20))
    out = await analyze(fixes, HOME, "Home", now, client, {})
    assert out["phase"] == "at_place" and out["eta"]["if_leaving_now"] is True and "vehicle" not in out
    assert out["eta"]["minutes"] == 200


async def test_analyze_with_no_fixes_is_unknown():
    assert (await analyze([], HOME, "Home", T0, FakeClient([], T0), {}))["phase"] == "unknown"
