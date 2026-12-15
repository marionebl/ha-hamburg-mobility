"""The planner warns when the cargo bike's last known charge may not last the ride."""
from datetime import datetime, timedelta

import pytest

from hm_core import BikeBattery, Leg, Option, Place, check_battery, plan_trip_result
from hm_core.rules import BERLIN
from test_planner import SAT, api, session  # noqa: F401

P = Place("x", 53.5, 10.0)


def ride(km, kind="cargo_bike", category="bike"):
    s = datetime(2026, 12, 5, 10, tzinfo=BERLIN)
    leg = Leg("BIKE", category, s, s + timedelta(minutes=30), 1800, km * 1000, P, P, bike_kind=kind)
    return Option("o", "bike", [leg], leg.start, leg.end, 1800, 0)


def rules(km, soc, age_s=3600, **kw):
    return [r.rule_id for r in check_battery(ride(km, **kw), BikeBattery(soc, age_s, 40))]


@pytest.mark.parametrize("km,soc,expected", [
    (10, 90, []),                                # 25 % needed, 65 % left
    (10, 40, ["cargo_battery_tight"]),           # 25 % needed, 15 % left
    (20, 40, ["cargo_battery_insufficient"]),    # 50 % needed
])
def test_thresholds(km, soc, expected):
    assert rules(km, soc) == expected


def test_only_the_ridden_cargo_bike_counts():
    assert rules(20, 10, kind="bike") == []
    assert rules(20, 10, kind="stadtrad") == []
    assert rules(20, 10, category="car") == []
    assert check_battery(ride(20), None) == []


def test_message_has_charge_and_age():
    (r,) = check_battery(ride(20), BikeBattery(30, 3 * 3600, 40))
    assert r.severity == "warning" and r.leg_index == 0
    assert "30 %" in r.message and "3 h ago" in r.message and "20.0 km" in r.message


async def test_plan_trip_adds_the_warning_to_cargo_bike_options(session, api):
    api.state["date"] = "2026-12-05"
    low = BikeBattery(15, 7200, 40)
    res = await plan_trip_result(session, (53.5776, 9.9763), "Blankenese", SAT, False, "family",
                                 max_options=None, bike_battery=low)
    bike = [o for o in res.options if o.strategy == "bike"][0]
    assert "cargo_battery_insufficient" in [w.rule_id for w in bike.warnings]
    res = await plan_trip_result(session, (53.5776, 9.9763), "Blankenese", SAT, False, "family",
                                 max_options=None, bike_battery=BikeBattery(100, 0, 400))
    assert all("cargo_battery" not in w.rule_id for o in res.options for w in o.warnings)
