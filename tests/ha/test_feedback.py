"""User comments on trip options: storage, services, HTTP endpoint, plan_trip feedback."""
import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.hamburg_mobility.const import DOMAIN
from custom_components.hamburg_mobility.feedback import MAX_RECORDS

PLAN = dict(origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00", profile="alone")


async def _plan(call, **over):
    return await call("plan_trip", **{**PLAN, **over})


async def test_trip_feedback_stores_snapshot_of_known_option(hass, setup, call):
    await setup()
    res = await _plan(call)
    opt = res["options"][0]
    rec = await call("trip_feedback", option_id=opt["id"], comment="Too many changes")
    assert rec["verdict"] == "reject" and rec["comment"] == "Too many changes"
    assert rec["strategy"] == opt["strategy"] and rec["summary"] == opt["summary"]
    assert rec["duration_s"] == opt["duration_s"] and rec["transfers"] == opt["transfers"]
    assert rec["query"] == {"origin": res["origin"]["name"], "destination": "Blankenese",
                            "when": rec["query"]["when"], "profile": "alone"}
    assert rec["categories"] == sorted({leg["category"] for leg in opt["legs"]})
    assert "geometry" not in str(rec) and rec["id"] and rec["created_at"]


async def test_trip_feedback_unknown_option_is_rejected(hass, setup, call):
    await setup()
    with pytest.raises(ServiceValidationError):
        await call("trip_feedback", option_id="car_share-99", comment="x")
    await _plan(call)
    with pytest.raises(ServiceValidationError):
        await call("trip_feedback", option_id="nope-1", comment="x")


async def test_feedback_survives_entry_reload(hass, setup, call, hass_storage):
    entry = await setup()
    res = await _plan(call)
    await call("trip_feedback", option_id=res["options"][0]["id"], comment="Slow", verdict="like")
    assert hass_storage["hamburg_mobility.feedback"]["data"]["records"][0]["comment"] == "Slow"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    listed = await call("feedback_list")
    assert [r["comment"] for r in listed["feedback"]] == ["Slow"]


async def test_feedback_list_newest_first_with_strategy_filter(hass, setup, call):
    await setup()
    res = await _plan(call)
    a, b = res["options"][0], res["options"][1]
    assert a["strategy"] != b["strategy"]
    await call("trip_feedback", option_id=a["id"], comment="first")
    await call("trip_feedback", option_id=b["id"], comment="second")
    await call("trip_feedback", option_id=a["id"], comment="third")
    assert [r["comment"] for r in (await call("feedback_list"))["feedback"]] == ["third", "second", "first"]
    only = await call("feedback_list", strategy=a["strategy"], limit=1)
    assert [r["comment"] for r in only["feedback"]] == ["third"]


async def test_plan_trip_returns_past_feedback_for_matching_strategy_only(hass, setup, call):
    await setup()
    res = await _plan(call)
    assert res["past_feedback"] == []
    opt = res["options"][0]
    await call("trip_feedback", option_id=opt["id"], comment="Not with kids")
    again = await _plan(call, destination="Hoheluftbrücke")  # other destination, same strategies
    assert [(f["comment"], f["strategy"]) for f in again["past_feedback"]] == [("Not with kids", opt["strategy"])]
    assert set(again["past_feedback"][0]) == {"created_at", "verdict", "comment", "strategy", "variant", "summary"}
    # Unrelated: only a strategy that is not returned and another destination.
    d = hass.config_entries.async_loaded_entries(DOMAIN)[0].runtime_data
    d.feedback.records[0]["strategy"] = "ferry"
    assert (await _plan(call, destination="Hoheluftbrücke"))["past_feedback"] == []
    assert len((await _plan(call))["past_feedback"]) == 1  # same destination still matches


async def test_feedback_endpoint_needs_auth_and_stores(hass, setup, call, hass_client, hass_client_no_auth):
    await setup()
    res = await _plan(call)
    body = {"option_id": res["options"][0]["id"], "comment": "Nope", "verdict": "reject"}
    resp = await (await hass_client_no_auth()).post("/api/hamburg_mobility/feedback", json=body)
    assert resp.status == 401
    client = await hass_client()
    resp = await client.post("/api/hamburg_mobility/feedback", json=body)
    assert resp.status == 200 and (await resp.json())["comment"] == "Nope"
    assert (await client.post("/api/hamburg_mobility/feedback", json={**body, "option_id": "x-1"})).status == 400
    assert (await client.post("/api/hamburg_mobility/feedback", json={"comment": "no id"})).status == 400


async def test_map_view_has_feedback_for_current_plan_options(hass, setup, call, hass_client):
    await setup()
    client = await hass_client()
    assert (await (await client.get("/api/hamburg_mobility/map")).json())["feedback"] == []
    res = await _plan(call)
    await call("trip_feedback", option_id=res["options"][0]["id"], comment="old plan")
    await _plan(call)  # new plan, same option ids: the old comment must not show
    assert (await (await client.get("/api/hamburg_mobility/map")).json())["feedback"] == []
    res = await _plan(call)
    await call("trip_feedback", option_id=res["options"][1]["id"], comment="this plan")
    fb = (await (await client.get("/api/hamburg_mobility/map")).json())["feedback"]
    assert [(f["option_id"], f["comment"]) for f in fb] == [(res["options"][1]["id"], "this plan")]


async def test_feedback_is_capped_at_500_dropping_oldest(hass, setup, call):
    await setup()
    res = await _plan(call)
    for i in range(MAX_RECORDS + 3):
        await call("trip_feedback", option_id=res["options"][0]["id"], comment=f"c{i}")
    recs = (await call("feedback_list", limit=500))["feedback"]
    assert len(recs) == MAX_RECORDS
    assert recs[0]["comment"] == f"c{MAX_RECORDS + 2}" and recs[-1]["comment"] == "c3"
