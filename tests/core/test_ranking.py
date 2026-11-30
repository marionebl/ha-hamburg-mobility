"""Top-four selection: fastest always in, bike-only up to 90 min, then mode preference and fewer legs."""
from datetime import datetime, timedelta

from hm_core.models import Leg, Option, Place, RuleResult
from hm_core.planner import _select
from hm_core.rules import BERLIN

T0 = datetime(2026, 11, 29, 10, 0, tzinfo=BERLIN)
P = Place("x", 53.5, 10.0)


def leg(cat: str, minutes: int) -> Leg:
    # The line name stands for a distinct route, so legs of different lengths are different routes.
    return Leg(cat.upper(), cat, T0, T0 + timedelta(minutes=minutes), minutes * 60, 1000.0, P, P, line=f"L{minutes}")


def opt(strategy: str, minutes: int, legs: list[tuple[str, int]], broken: bool = False) -> Option:
    o = Option(f"{strategy}-{minutes}", strategy, [leg(c, m) for c, m in legs], T0,
               T0 + timedelta(minutes=minutes), minutes * 60, max(0, len(legs) - 1))
    if broken:
        o.violations.append(RuleResult("bike_peak_hours", "violation", 0, "x"))
    return o


def pick(options):
    notes: list[str] = []
    return [o.id for o in _select(options, T0, False, notes)], notes


def test_fastest_is_always_in_even_if_it_is_a_car():
    ids, _ = pick([opt("car_share", 34, [("bike", 3), ("car", 31)]),
                   *[opt("transit", 60 + i, [("walk", 10), ("bus", 50 + i)]) for i in range(5)]])
    assert "car_share-34" in ids and len(ids) == 4


def test_bike_only_within_90_min_is_kept_even_when_slower():
    options = [opt("transit", 50 + i, [("walk", 5), ("u_bahn", 45 + i)]) for i in range(5)]
    ids, _ = pick(options + [opt("bike", 85, [("bike", 85)])])
    assert "bike-85" in ids


def test_bike_only_under_an_hour_is_kept_among_many_faster_options():
    faster = [opt("transit", 20 + i, [("walk", 5), ("u_bahn", 15 + i)]) for i in range(5)]
    ids, _ = pick(faster + [opt("car_share", 25, [("car", 25)]), opt("bike", 55, [("bike", 55)])])
    assert "bike-55" in ids and len(ids) == 4


def test_bike_only_over_90_min_is_not_forced_in():
    options = [opt("transit", 50 + i, [("walk", 5), ("u_bahn", 45 + i)]) for i in range(5)]
    ids, _ = pick(options + [opt("bike", 95, [("bike", 95)])])
    assert "bike-95" not in ids


def test_bike_beats_transit_beats_car_at_equal_time():
    ids, _ = pick([opt("car_share", 40, [("car", 40)]), opt("transit", 40, [("u_bahn", 40)]),
                   opt("bike", 40, [("bike", 40)])])
    assert ids == ["bike-40", "transit-40", "car_share-40"]


def test_fewer_legs_win_at_equal_time():
    many = opt("transit", 60, [("walk", 5), ("bus", 20), ("walk", 5), ("u_bahn", 20), ("walk", 10)])
    many.id = "many"
    few = opt("transit", 60, [("walk", 10), ("u_bahn", 50)])
    few.id = "few"
    ids, _ = pick([many, few])
    assert ids == ["few", "many"]


def test_rule_breakers_are_dropped_with_a_note():
    ids, notes = pick([opt("bike_transit", 30, [("bike", 10), ("s_bahn", 20)], broken=True),
                       opt("transit", 50, [("walk", 5), ("s_bahn", 45)])])
    assert ids == ["transit-50"] and "bike_peak_hours" in notes[0]


def test_same_route_at_a_later_time_is_dropped():
    def shifted(o, minutes):
        d = timedelta(minutes=minutes)
        o.id, o.start, o.end = f"{o.id}+{minutes}", o.start + d, o.end + d
        for l in o.legs:
            l.start, l.end = l.start + d, l.end + d
        return o
    route = [("walk", 5), ("u_bahn", 20)]
    first = opt("transit", 25, route)
    later = shifted(opt("transit", 25, route), 5)
    other = opt("transit", 40, [("walk", 5), ("s_bahn", 35)])
    ids, _ = pick([later, first, other])
    assert ids == ["transit-25", "transit-40"]
