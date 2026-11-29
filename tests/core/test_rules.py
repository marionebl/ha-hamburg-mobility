from datetime import datetime, timedelta

import pytest
from hm_core import PROFILES, Leg, Option, Place, Profile, check_option, is_bike_restricted
from hm_core.rules import BERLIN

P = Place("x", 53.5, 10.0)


def leg(category, start, minutes=20, bike=True, kind="bike", line="S1"):
    s = datetime.fromisoformat(start).replace(tzinfo=BERLIN)
    e = s + timedelta(minutes=minutes)
    return Leg("X", category, s, e, minutes * 60, 5000, P, P, line=line,
               carries_bike=bike, bike_kind=kind if bike else None)


def option(*legs):
    return Option("o", "bike_transit", list(legs), legs[0].start, legs[-1].end,
                  int((legs[-1].end - legs[0].start).total_seconds()), 0)


def ids(results):
    return [r.rule_id for r in results]


ALONE = PROFILES["alone"]


@pytest.mark.parametrize("start,expected", [
    ("2026-12-01T07:30", True),    # Tuesday morning peak
    ("2026-12-05T07:30", False),   # Saturday
    ("2026-07-14T07:30", False),   # Tuesday in summer school holidays
    ("2026-12-24T07:30", False),   # 24 Dec (Thursday)
    ("2026-12-31T07:30", False),   # 31 Dec (Thursday)
    ("2026-12-25T07:30", False),   # public holiday (Friday)
    ("2026-12-01T09:00", False),   # window end is exclusive
    ("2026-12-01T08:50", True),    # leg 08:50-09:10 overlaps
])
def test_s_bahn_windows(start, expected):
    v, _ = check_option(option(leg("s_bahn", start, 20)), ALONE)
    assert bool(v) is expected
    if expected:
        assert ids(v) == ["bike_peak_hours"]


def test_leg_ending_exactly_at_0600_passes():
    v, _ = check_option(option(leg("s_bahn", "2026-12-01T05:40", 20)), ALONE)
    assert v == []


def test_leg_0850_to_0910_is_violation():
    v, _ = check_option(option(leg("s_bahn", "2026-12-01T08:50", 20)), ALONE)
    assert ids(v) == ["bike_peak_hours"]


def test_leg_starting_0900_passes():
    v, _ = check_option(option(leg("u_bahn", "2026-12-01T09:00", 30, line="U3")), ALONE)
    assert v == []


def test_evening_window_and_end_exclusive():
    assert check_option(option(leg("u_bahn", "2026-12-01T15:50", 20)), ALONE)[0]
    assert check_option(option(leg("u_bahn", "2026-12-01T18:00", 20)), ALONE)[0] == []
    assert check_option(option(leg("u_bahn", "2026-12-01T17:59", 5)), ALONE)[0]


def test_a_bahn_is_restricted():
    v, _ = check_option(option(leg("a_bahn", "2026-12-01T07:30", line="A2")), ALONE)
    assert ids(v) == ["bike_peak_hours"]


def test_waiting_on_platform_counts():
    ride = leg("bike", "2026-12-01T08:30", 25, line=None)  # arrives 08:55
    train = leg("s_bahn", "2026-12-01T09:00", 20)
    v, _ = check_option(option(ride, train), ALONE)
    assert ids(v) == ["bike_peak_hours"] and v[0].leg_index == 1


def test_bike_not_on_board_no_violation():
    v, _ = check_option(option(leg("s_bahn", "2026-12-01T07:30", bike=False)), ALONE)
    assert v == []


def test_cargo_bike_on_sunday_bus_is_violation():
    family = PROFILES["family"]
    v, _ = check_option(option(leg("bus", "2026-12-06T12:00", kind="cargo_bike", line="5")), family)
    assert ids(v) == ["cargo_bike_excluded"]


def test_cargo_bike_on_s_bahn_reports_cargo_only():
    v, _ = check_option(option(leg("s_bahn", "2026-12-01T07:30", kind="cargo_bike")), PROFILES["family"])
    assert ids(v) == ["cargo_bike_excluded"]


def test_bike_on_any_bus_is_a_violation():
    # HVV allows bikes on buses, but the user does not take bikes on buses.
    for profile in (ALONE, PROFILES["two_adults"]):
        v, _ = check_option(option(leg("bus", "2026-12-06T12:00", line="5")), profile)
        assert ids(v) == ["bike_on_bus"]
    v, w = check_option(option(leg("bus", "2026-12-06T12:00", line="5", bike=False)), ALONE)
    assert v == [] and w == []


def test_bus_in_peak_hours_reports_only_the_bus_rule():
    v, _ = check_option(option(leg("bus", "2026-12-01T07:30", line="5")), ALONE)
    assert ids(v) == ["bike_on_bus"]  # the HVV peak-hour ban does not cover buses


@pytest.mark.parametrize("category,rule", [
    ("regional_rail", "regional_rail_fahrradkarte"),
    ("ferry", "ferry_marked_spots"),
    ("long_distance", "long_distance_reservation"),
])
def test_warnings(category, rule):
    v, w = check_option(option(leg(category, "2026-12-01T07:30", line="X")), ALONE)
    assert v == [] and ids(w) == [rule]


def test_car_legs_get_no_seat_hints():
    car = leg("car", "2026-12-05T10:00", bike=False)
    for profile in ("adult_child", "adult_two_children", "family", "alone"):
        assert check_option(option(car, car), PROFILES[profile])[1] == []


def test_is_bike_restricted_reasons():
    restricted, reason = is_bike_restricted(datetime(2026, 12, 1, 7, 30, tzinfo=BERLIN))
    assert restricted and "06:00-09:00" in reason
    restricted, reason = is_bike_restricted(datetime(2026, 12, 5, 7, 30, tzinfo=BERLIN))
    assert not restricted and "weekend" in reason
    restricted, reason = is_bike_restricted(datetime(2026, 7, 14, 7, 30, tzinfo=BERLIN))
    assert not restricted and "summer" in reason
    assert not is_bike_restricted(datetime(2026, 12, 25, 7, 30, tzinfo=BERLIN))[0]


def test_utc_input_is_converted_to_berlin():
    from datetime import timezone
    # 06:30Z is 07:30 in Berlin in December
    assert is_bike_restricted(datetime(2026, 12, 1, 6, 30, tzinfo=timezone.utc))[0]


def test_cargo_bike_on_ice_is_violation():
    # One adult with both children rides the cargo bike; it cannot board an ICE.
    p = PROFILES["adult_two_children"]
    v, _ = check_option(option(leg("long_distance", "2026-12-07T08:11", minutes=163, kind=p.bike, line="ICE 1")), p)
    assert ids(v) == ["cargo_bike_excluded"]
