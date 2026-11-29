"""plan_trip adds a bahn.de deep link to options with a long-distance train (bahn.de mocked, invented stations)."""
import re

from aioresponses import CallbackResult

from custom_components.hamburg_mobility.core import transitous

ORTE = re.compile(r"https://www\.bahn\.de/web/api/reiseloesung/orte.*")
PLAN = dict(origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00")


def _orte(url, **kw):
    name = url.query["suchbegriff"]
    return CallbackResult(payload=[{"name": name, "id": f"A=1@O={name}@L=8001234@", "extId": "8001234", "type": "ST"}])


async def test_plan_trip_has_db_booking_for_an_ice_leg(hass, setup, call, api, monkeypatch):
    monkeypatch.setitem(transitous._MODE_CATEGORY, "SUBURBAN", "long_distance")  # the recorded S1 now counts as a DB train
    api.get(ORTE, callback=_orte, repeat=True)
    entry = await setup()
    res = await call("plan_trip", **PLAN, profile="two_adults", include_geometry=False)
    with_link = [o for o in res["options"] if o.get("db_booking")]
    assert with_link and all(any(l["category"] == "long_distance" for l in o["legs"]) for o in with_link)
    b = with_link[0]["db_booking"]
    assert set(b) == {"url", "from", "to", "departure"}
    assert b["to"] == "Blankenese" and "soid=A%3D1%40O%3D" in b["url"] and "KLASSENLOS%3A2" in b["url"]
    assert all(not o.get("db_booking") for o in res["options"] if not any(l["category"] == "long_distance" for l in o["legs"]))
    rec = await call("plan_save", option_id=with_link[0]["id"])
    stored = entry.runtime_data.saved_plans.get(rec["id"])["plan"]["options"][0]
    assert stored["db_booking"] == b  # the saved record keeps it


async def test_plan_trip_without_long_distance_has_no_link(hass, setup, call, api):
    await setup()
    res = await call("plan_trip", **PLAN, profile="alone", include_geometry=False)
    assert all(not o.get("db_booking") for o in res["options"])
