"""Hits the live public APIs. Run with: pytest -m live -s"""
from datetime import datetime

import aiohttp
import pytest
from hm_core import plan_trip_result
from hm_core.rules import BERLIN

pytestmark = pytest.mark.live
CONTACT = None


def dump(title, res):
    print(f"\n=== {title}: {res.origin.name} -> {res.destination.name}")
    for o in res.options:
        v = "; ".join(f"[{r.rule_id}] {r.message}" for r in o.violations) or "-"
        w = ", ".join(r.rule_id for r in o.warnings) or "-"
        print(f"{o.id:15} {o.start:%a %H:%M}-{o.end:%H:%M} | {o.summary}\n{'':15} violations: {v}\n{'':15} warnings: {w}")
    for n in res.notes:
        print("NOTE:", n)


async def run(origin, dest, when, profile):
    async with aiohttp.ClientSession() as s:
        return await plan_trip_result(s, origin, dest, when, False, profile, CONTACT)


async def test_tuesday_peak():
    res = await run("Hoheluftbrücke", "Blankenese", datetime(2026, 12, 1, 7, 30, tzinfo=BERLIN), "alone")
    dump("Tuesday 2026-12-01 07:30, alone", res)
    bt = [o for o in res.options if o.strategy == "bike_transit"]
    assert bt and all(o.violations for o in bt if any(l.category in ("s_bahn", "u_bahn") for l in o.legs))
    assert any(r.rule_id == "bike_peak_hours" for o in bt for r in o.violations)


async def test_saturday():
    res = await run("Hoheluftbrücke", "Blankenese", datetime(2026, 12, 5, 7, 30, tzinfo=BERLIN), "alone")
    dump("Saturday 2026-12-05 07:30, alone", res)
    bt = [o for o in res.options if o.strategy == "bike_transit"]
    assert bt and not any(o.violations for o in bt)


async def test_family_coast():
    res = await run("Hoheluftbrücke", "Timmendorfer Strand", datetime(2026, 12, 5, 9, 0, tzinfo=BERLIN), "family")
    dump("Saturday 2026-12-05 09:00, family", res)
    car = [o for o in res.options if o.strategy == "car_share"]
    if car:
        assert "Transporter" in car[0].legs[1].provider_note
    else:
        assert any(n.startswith("car_share:") for n in res.notes)
