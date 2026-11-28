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
