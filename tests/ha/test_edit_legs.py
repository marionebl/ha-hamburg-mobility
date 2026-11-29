"""edit_legs / reset_legs on the last plan (invented labels)."""
import pytest
from homeassistant.exceptions import ServiceValidationError

PLAN = dict(origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00")


async def _planned(hass, setup, call):
    entry = await setup()
    res = await call("plan_trip", **PLAN, profile="alone")
    opt = next(o for o in res["options"] if len(o["legs"]) >= 3)
    stored = next(o for o in entry.runtime_data.last_plan["options"] if o["id"] == opt["id"])
    return entry, stored


async def test_replace_range_at_the_end_with_a_labelled_car_leg(hass, setup, call):
    entry, stored = await _planned(hass, setup, call)
    n, first_start = len(stored["legs"]), stored["start"]
    last = stored["legs"][-1]
    res = await call("edit_legs", option_id=stored["id"], first_leg=n - 2, last_leg=n - 1, action="replace",
                     mode="car", label="Pickup", duration_min=25)
    legs = stored["legs"]
    assert len(legs) == n - 1 and stored["edited"] is True and len(stored["original_legs"]) == n
    new = legs[-1]
    assert (new["category"], new["mode"], new["label"], new["edited"], new["duration_s"]) == ("car", "CAR", "Pickup", True, 1500)
    assert new["to_place"] == last["to_place"] and new["from_place"] == stored["original_legs"][n - 2]["from_place"]
    assert stored["start"] == first_start and stored["end"] == new["end"]
    assert stored["duration_s"] == int((__import__("datetime").datetime.fromisoformat(new["end"]) - __import__("datetime").datetime.fromisoformat(first_start)).total_seconds())
    assert res["option"]["edited"] is True and "geometry" not in res["option"]["legs"][0] and "original_legs" not in res["option"]


async def test_replace_in_the_middle_warns_when_it_overlaps_the_next_leg(hass, setup, call):
    _, stored = await _planned(hass, setup, call)
    await call("edit_legs", option_id=stored["id"], first_leg=0, last_leg=0, action="replace", mode="taxi", duration_min=600)
    assert stored["legs"][0]["category"] == "other" and stored["legs"][0]["mode"] == "TAXI"
    assert [w["rule_id"] for w in stored["warnings"] if w["rule_id"] == "edit_overlap"] == ["edit_overlap"]
    await call("edit_legs", option_id=stored["id"], first_leg=0, last_leg=0, action="replace", mode="walk", duration_min=1)
    assert not [w for w in stored["warnings"] if w["rule_id"] == "edit_overlap"]  # recomputed, not stacked


async def test_remove_at_the_end_and_start_but_not_in_the_middle(hass, setup, call):
    _, stored = await _planned(hass, setup, call)
    n = len(stored["legs"])
    with pytest.raises(ServiceValidationError, match="start or the end"):
        await call("edit_legs", option_id=stored["id"], first_leg=1, last_leg=1, action="remove")
    assert len(stored["legs"]) == n and not stored.get("edited")  # nothing changed
    await call("edit_legs", option_id=stored["id"], first_leg=n - 1, last_leg=n - 1, action="remove")
    assert len(stored["legs"]) == n - 1 and stored["end"] == stored["legs"][-1]["end"]
    await call("edit_legs", option_id=stored["id"], first_leg=0, last_leg=0, action="remove")
    assert stored["start"] == stored["legs"][0]["start"]
    with pytest.raises(ServiceValidationError, match="whole trip"):
        await call("edit_legs", option_id=stored["id"], first_leg=0, last_leg=len(stored["legs"]) - 1, action="remove")


async def test_reset_restores_the_original_and_the_map_shows_the_edit(hass, setup, call, hass_client):
    _, stored = await _planned(hass, setup, call)
    before = {k: stored[k] for k in ("start", "end", "duration_s", "transfers", "summary")}
    n = len(stored["legs"])
    await call("edit_legs", option_id=stored["id"], first_leg=n - 1, last_leg=n - 1, action="replace", mode="other", label="Lift")
    client = await hass_client()
    body = await (await client.get("/api/hamburg_mobility/map")).json()
    opt = next(o for o in body["plan"]["options"] if o["id"] == stored["id"])
    assert opt["edited"] and opt["legs"][-1]["label"] == "Lift"
    await call("reset_legs", option_id=stored["id"])
    assert {k: stored[k] for k in before} == before and "edited" not in stored and len(stored["legs"]) == n
    assert "original_legs" not in stored and stored["legs"][-1].get("label") is None


async def test_edit_errors(hass, setup, call):
    _, stored = await _planned(hass, setup, call)
    with pytest.raises(ServiceValidationError, match="Unknown option_id"):
        await call("edit_legs", option_id="nope", first_leg=0, last_leg=0, action="remove")
    with pytest.raises(ServiceValidationError, match="range"):
        await call("edit_legs", option_id=stored["id"], first_leg=2, last_leg=1, action="remove")
    with pytest.raises(ServiceValidationError, match="mode"):
        await call("edit_legs", option_id=stored["id"], first_leg=0, last_leg=0, action="replace")


ROUTES = "https://routes.googleapis.com/directions/v2:computeRoutes"
AIR = "https://airquality.googleapis.com/v1/currentConditions:lookup"
KEY = "AIza-SERVER-SECRET"


def _route_posts(api):
    return [c.kwargs for (m, u), calls in api.requests.items() if m == "POST" and str(u) == ROUTES for c in calls]


async def test_car_without_duration_uses_google_routes_with_traffic_and_its_polyline(hass, setup, call, api):
    from conftest import fixture
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    entry = await setup({"google_server_api_key": KEY})
    res = await call("plan_trip", **PLAN, profile="alone")
    stored = next(o for o in entry.runtime_data.last_plan["options"] if len(o["legs"]) >= 3)
    n = len(stored["legs"])
    api.post(ROUTES, payload=fixture("google_routes_drive.json"), repeat=True)
    before = len(_route_posts(api))
    await call("edit_legs", option_id=stored["id"], first_leg=n - 1, last_leg=n - 1, action="replace", mode="car", label="Pick up")
    new = stored["legs"][-1]
    assert (new["category"], new["label"], new["duration_s"], new["distance_m"]) == ("car", "Pick up", 1320, 14250.0)  # 22 min from Google
    assert len(new["geometry"]) >= 2 and new["geometry"][0] != new["geometry"][-1]  # Google's polyline
    posts = _route_posts(api)[before:]
    assert len(posts) == 1 and posts[0]["json"]["routingPreference"] == "TRAFFIC_AWARE" and posts[0]["json"]["departureTime"].endswith("Z")
    assert stored["end"] == new["end"]


async def test_car_without_duration_falls_back_to_the_straight_line_estimate(hass, setup, call):
    from custom_components.hamburg_mobility.core.geo import haversine_m
    entry = await setup()  # no server key
    await call("plan_trip", **PLAN, profile="alone")
    stored = next(o for o in entry.runtime_data.last_plan["options"] if len(o["legs"]) >= 3)
    n = len(stored["legs"])
    a, b = stored["legs"][n - 2]["from_place"], stored["legs"][n - 1]["to_place"]
    road = haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]) * 1.3
    expect = min(road, 20000) / 11.0 + max(road - 20000, 0) / 25.0
    await call("edit_legs", option_id=stored["id"], first_leg=n - 2, last_leg=n - 1, action="replace", mode="car", label="Pick up")
    new = stored["legs"][-1]
    assert new["duration_s"] == max(1, round(expect / 60)) * 60 and round(new["distance_m"]) == round(road)
    assert new["geometry"] == [[a["lat"], a["lon"]], [b["lat"], b["lon"]]]


async def test_a_failing_google_call_falls_back_and_other_modes_keep_the_span_default(hass, setup, call, api):
    from conftest import fixture
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    entry = await setup({"google_server_api_key": KEY})
    await call("plan_trip", **PLAN, profile="alone")
    stored = next(o for o in entry.runtime_data.last_plan["options"] if len(o["legs"]) >= 3)
    n = len(stored["legs"])
    api.post(ROUTES, status=500, payload={}, repeat=True)
    await call("edit_legs", option_id=stored["id"], first_leg=n - 1, last_leg=n - 1, action="replace", mode="car")
    assert stored["legs"][-1]["duration_s"] > 0 and len(stored["legs"][-1]["geometry"]) == 2  # the estimate
    await call("reset_legs", option_id=stored["id"])
    span = round((__import__("datetime").datetime.fromisoformat(stored["legs"][-1]["end"]) - __import__("datetime").datetime.fromisoformat(stored["legs"][-1]["start"])).total_seconds() / 60) * 60
    before = len(_route_posts(api))
    await call("edit_legs", option_id=stored["id"], first_leg=n - 1, last_leg=n - 1, action="replace", mode="walk")
    assert stored["legs"][-1]["duration_s"] == span and len(_route_posts(api)) == before  # no routing without mode car
    await call("reset_legs", option_id=stored["id"])
    await call("edit_legs", option_id=stored["id"], first_leg=n - 1, last_leg=n - 1, action="replace", mode="car", duration_min=25)
    assert stored["legs"][-1]["duration_s"] == 1500 and stored["legs"][-1]["geometry"] == [] and len(_route_posts(api)) == before  # explicit minutes win
