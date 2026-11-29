"""plan_save / plans_saved / plan_open / plan_delete (invented names)."""
import pytest
import voluptuous as vol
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
    named = await call("plan_save", name="Weekend", option_id=opt["id"])
    assert named["name"] == "Weekend"
    assert [o["id"] for o in stored["plan"]["options"]] == [opt["id"]]  # only the chosen option is stored
    assert stored["plan"]["destination"]["name"] and stored["plan"]["when"] and "arrive_by" in stored["plan"] and "profile" in stored["plan"]
    assert len(res["options"]) > 1


async def test_save_without_a_plan_or_with_an_unknown_option_errors(hass, setup, call):
    await setup()
    with pytest.raises(ServiceValidationError, match="plan a trip first"):
        await call("plan_save", option_id="transit-0")
    res = await call("plan_trip", **PLAN, profile="alone")
    with pytest.raises(vol.Invalid):
        await call("plan_save")  # the option is required
    ok = res["options"][0]["id"]
    with pytest.raises(ServiceValidationError, match="Unknown option_id"):
        await call("plan_save", option_id="nope-9")
    with pytest.raises(ServiceValidationError, match="Unknown saved plan"):
        await call("plan_save", id="missing", option_id=ok)


async def test_list_is_newest_first_and_limited(hass, setup, call):
    _, res = await _plan(setup, call)
    for n in ("A", "B", "C"):
        await call("plan_save", name=n, option_id=res["options"][0]["id"])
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
    assert [o["id"] for o in cur["options"]] == [opt["id"]]  # the opened plan has just this trip
    got = cur["options"][0]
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
    _, res = await _plan(setup, call)
    ids = [(await call("plan_save", name=f"P{i}", option_id=res["options"][0]["id"]))["id"] for i in range(52)]
    plans = (await call("plans_saved", limit=50))["plans"]
    assert len(plans) == 50 and plans[0]["name"] == "P51" and plans[-1]["name"] == "P2"
    assert (await call("plan_delete", id=ids[51])) == {"deleted": ids[51]}
    assert len((await call("plans_saved", limit=50))["plans"]) == 49
    with pytest.raises(ServiceValidationError, match="Unknown saved plan"):
        await call("plan_delete", id=ids[51])
    with pytest.raises(ServiceValidationError, match="Unknown saved plan"):
        await call("plan_open", id=ids[0])  # dropped by the cap


async def test_an_opened_trip_is_saved_over_its_own_record_by_id(hass, setup, call):
    entry, res = await _plan(setup, call)
    oid = res["options"][0]["id"]
    rec = await call("plan_save", option_id=oid)
    await call("plan_open", id=rec["id"])
    assert entry.runtime_data.last_plan["saved_id"] == rec["id"]
    again = await call("plan_save", option_id=oid, id=entry.runtime_data.last_plan["saved_id"])
    assert again["id"] == rec["id"] and len((await call("plans_saved"))["plans"]) == 1


async def test_saving_two_options_of_one_plan_makes_two_records(hass, setup, call):
    entry, res = await _plan(setup, call)
    a, b = res["options"][0]["id"], res["options"][1]["id"]
    ra, rb = await call("plan_save", option_id=a), await call("plan_save", option_id=b)
    assert ra["id"] != rb["id"] and len((await call("plans_saved"))["plans"]) == 2
    assert entry.runtime_data.last_plan.get("saved_id") is None  # saving does not turn the fresh plan into an opened one
