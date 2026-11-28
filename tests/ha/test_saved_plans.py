"""plan_save / plans_saved / plan_open / plan_delete (invented names)."""
import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.hamburg_mobility.const import EVENT_PLAN_UPDATED

PLAN = dict(origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00")


async def _plan(setup, call, **extra):
    entry = await setup()
    res = await call("plan_trip", **PLAN, profile="alone", include_geometry=False, **extra)
    return entry, res


async def test_save_uses_a_default_name_and_returns_no_geometry(hass, setup, call):
    entry, res = await _plan(setup, call)
    opt = res["options"][1]
    rec = await call("plan_save", option_id=opt["id"])
    assert rec["name"] == "Blankenese, Sat 05.12. 07:30" and rec["destination"] == "Blankenese"
    assert rec["selected_option_id"] == opt["id"] and rec["selected"]["id"] == opt["id"] and rec["id"] and rec["created_at"]
    assert "plan" not in rec and "geometry" not in str(rec)
    stored = entry.runtime_data.saved_plans.get(rec["id"])
    assert any(leg["geometry"] for o in stored["plan"]["options"] for leg in o["legs"])  # the record keeps the geometry
    named = await call("plan_save", name="Weekend")
    assert named["name"] == "Weekend" and named["selected_option_id"] is None


async def test_save_without_a_plan_or_with_an_unknown_option_errors(hass, setup, call):
    await setup()
    with pytest.raises(ServiceValidationError, match="plan a trip first"):
        await call("plan_save")
    await call("plan_trip", **PLAN, profile="alone")
    with pytest.raises(ServiceValidationError, match="Unknown option_id"):
        await call("plan_save", option_id="nope-9")
    with pytest.raises(ServiceValidationError, match="Unknown saved plan"):
        await call("plan_save", id="missing")


async def test_list_is_newest_first_and_limited(hass, setup, call):
    await _plan(setup, call)
    for n in ("A", "B", "C"):
        await call("plan_save", name=n)
    names = [p["name"] for p in (await call("plans_saved"))["plans"]]
    assert names == ["C", "B", "A"]
    assert [p["name"] for p in (await call("plans_saved", limit=2))["plans"]] == ["C", "B"]


async def test_open_restores_the_plan_with_edits_and_fires_the_event(hass, setup, call, hass_client):
    entry, res = await _plan(setup, call)
    opt = next(o for o in res["options"] if len(o["legs"]) >= 3)
    n = len(opt["legs"])
    await call("edit_legs", option_id=opt["id"], first_leg=n - 1, last_leg=n - 1, action="replace", mode="car", label="Pickup", duration_min=25)
    rec = await call("plan_save", name="With pickup", option_id=opt["id"])
    await call("reset_legs", option_id=opt["id"])
    await call("plan_trip", **PLAN, profile="alone", return_leave_at="2026-12-05T18:00:00")  # a fresh plan replaces it
    events = []
    hass.bus.async_listen(EVENT_PLAN_UPDATED, events.append)
    out = await call("plan_open", id=rec["id"])
    await hass.async_block_till_done()
    assert len(events) == 1
    assert out["selected_option_id"] == opt["id"] and "geometry" not in str(out["plan"]) and "original_legs" not in str(out["plan"])
    cur = entry.runtime_data.last_plan
    got = next(o for o in cur["options"] if o["id"] == opt["id"])
    assert got["edited"] and got["legs"][-1]["label"] == "Pickup" and got["original_legs"] and any(l["geometry"] for l in got["legs"])
    client = await hass_client()
    body = await (await client.get("/api/hamburg_mobility/map")).json()
    assert body["plan"]["saved_id"] == rec["id"] and body["plan"]["selected_option_id"] == opt["id"]
    await call("reset_legs", option_id=opt["id"])  # edit services work on the opened plan
    assert "edited" not in got
    with pytest.raises(ServiceValidationError, match="Unknown saved plan"):
        await call("plan_open", id="missing")


async def test_editing_an_opened_plan_changes_the_saved_one_only_when_saved_again(hass, setup, call):
    entry, res = await _plan(setup, call)
    opt = next(o for o in res["options"] if len(o["legs"]) >= 3)
    rec = await call("plan_save", name="Trip", option_id=opt["id"])
    await call("plan_open", id=rec["id"])
    await call("edit_legs", option_id=opt["id"], first_leg=0, last_leg=0, action="replace", mode="walk", label="Stroll", duration_min=3)
    saved = entry.runtime_data.saved_plans.get(rec["id"])["plan"]
    assert not next(o for o in saved["options"] if o["id"] == opt["id"]).get("edited")  # untouched
    again = await call("plan_save", id=rec["id"], option_id=opt["id"])
    assert again["id"] == rec["id"] and again["name"] == "Trip" and again["selected"]["edited"] is True
    assert len((await call("plans_saved"))["plans"]) == 1
    assert next(o for o in entry.runtime_data.saved_plans.get(rec["id"])["plan"]["options"] if o["id"] == opt["id"])["edited"]
    assert "saved_id" not in entry.runtime_data.saved_plans.get(rec["id"])["plan"]


async def test_delete_and_the_cap_of_fifty(hass, setup, call):
    await _plan(setup, call)
    ids = [(await call("plan_save", name=f"P{i}"))["id"] for i in range(52)]
    plans = (await call("plans_saved", limit=50))["plans"]
    assert len(plans) == 50 and plans[0]["name"] == "P51" and plans[-1]["name"] == "P2"
    assert (await call("plan_delete", id=ids[51])) == {"deleted": ids[51]}
    assert len((await call("plans_saved", limit=50))["plans"]) == 49
    with pytest.raises(ServiceValidationError, match="Unknown saved plan"):
        await call("plan_delete", id=ids[51])
    with pytest.raises(ServiceValidationError, match="Unknown saved plan"):
        await call("plan_open", id=ids[0])  # dropped by the cap


async def test_saving_marks_the_open_plan_so_the_next_save_overwrites(hass, setup, call):
    entry, _ = await _plan(setup, call)
    rec = await call("plan_save")
    assert entry.runtime_data.last_plan["saved_id"] == rec["id"]
    assert "saved_id" not in entry.runtime_data.saved_plans.get(rec["id"])["plan"]
    again = await call("plan_save", id=entry.runtime_data.last_plan["saved_id"])
    assert again["id"] == rec["id"] and len((await call("plans_saved"))["plans"]) == 1
