"""Routes: every plan_trip is a draft, plan_save makes a planned trip, plan_discard deletes either (invented data)."""
import functools

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.hamburg_mobility import services
from custom_components.hamburg_mobility.const import EVENT_PLAN_UPDATED
from custom_components.hamburg_mobility.core import planner
from custom_components.hamburg_mobility.saved_plans import SavedPlansStore

from test_cambio import CREDS, BOOKING, CONFIRM, REQUEST, mock_login, proposal  # noqa: F401

PLAN = dict(origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00", profile="alone")


async def test_plan_trip_creates_a_draft_and_returns_its_id(hass, setup, call):
    entry = await setup()
    res = await call("plan_trip", **PLAN)
    store = entry.runtime_data.saved_plans
    rec = store.get(res["draft_id"])
    assert rec["status"] == "draft" and entry.runtime_data.last_plan["draft_id"] == res["draft_id"]
    assert [o["id"] for o in rec["plan"]["options"]] == [o["id"] for o in entry.runtime_data.last_plan["options"]]  # all options
    assert "draft_id" not in rec["plan"]
    (item,) = (await call("plans_saved"))["plans"]
    assert item["status"] == "draft" and item["id"] == res["draft_id"] and item["options"] == len(res["options"]) and item["selected"] is None and item["updated_at"]


async def test_plan_trip_with_draft_id_updates_the_same_draft_and_without_creates_another(hass, setup, call):
    entry = await setup()
    first = await call("plan_trip", **PLAN)
    second = await call("plan_trip", **{**PLAN, "when": "2026-12-05T09:00:00"}, draft_id=first["draft_id"])
    assert second["draft_id"] == first["draft_id"]
    (item,) = (await call("plans_saved"))["plans"]
    assert item["when"].startswith("2026-12-05T09:00")
    third = await call("plan_trip", **PLAN)
    assert third["draft_id"] != first["draft_id"] and len((await call("plans_saved"))["plans"]) == 2
    unknown = await call("plan_trip", **PLAN, draft_id="gone")
    assert unknown["draft_id"] not in ("gone", first["draft_id"], third["draft_id"])  # an unknown id starts a new draft


async def test_only_the_newest_twenty_drafts_are_kept_and_planned_ones_are_not_dropped(hass, setup, call):
    entry = await setup()
    res = await call("plan_trip", **PLAN)
    await call("plan_save", option_id=res["options"][0]["id"], name="Keep")
    ids = [(await call("plan_trip", **PLAN))["draft_id"] for _ in range(21)]
    drafts = (await call("plans_saved", status="draft", limit=100))["plans"]
    assert len(drafts) == 20 and ids[0] not in [d["id"] for d in drafts] and ids[-1] == drafts[0]["id"]
    assert [p["name"] for p in (await call("plans_saved", status="planned"))["plans"]] == ["Keep"]


async def test_plan_save_from_a_draft_makes_it_planned_and_deletes_the_draft(hass, setup, call):
    entry = await setup()
    res = await call("plan_trip", **PLAN)
    rec = await call("plan_save", option_id=res["options"][1]["id"])
    assert rec["status"] == "planned" and rec["id"] != res["draft_id"]
    assert entry.runtime_data.saved_plans.get(res["draft_id"]) is None and "draft_id" not in entry.runtime_data.last_plan
    assert [p["status"] for p in (await call("plans_saved"))["plans"]] == ["planned"]


async def test_status_filter_lists_and_orders_both_kinds(hass, setup, call):
    await setup()
    a = await call("plan_trip", **PLAN)
    await call("plan_save", option_id=a["options"][0]["id"], name="P")
    d = await call("plan_trip", **PLAN)
    both = (await call("plans_saved"))["plans"]
    assert [(p["status"]) for p in both] == ["draft", "planned"] and both[0]["id"] == d["draft_id"]
    assert [p["status"] for p in (await call("plans_saved", status="planned"))["plans"]] == ["planned"]
    assert [p["status"] for p in (await call("plans_saved", status="draft"))["plans"]] == ["draft"]


async def test_a_draft_opens_with_all_its_options_and_edits_persist_into_it(hass, setup, call):
    entry = await setup()
    res = await call("plan_trip", **PLAN)
    opt = next(o for o in res["options"] if len(o["legs"]) >= 3)
    n = len(opt["legs"])
    await call("edit_legs", option_id=opt["id"], first_leg=n - 1, last_leg=n - 1, action="replace", mode="car", label="Pickup", duration_min=25)
    await call("plan_trip", **{**PLAN, "destination": "Altona"})  # another plan replaces the open one
    out = await call("plan_open", id=res["draft_id"])
    cur = entry.runtime_data.last_plan
    assert out["status"] == "draft" and len(cur["options"]) == len(res["options"]) and cur["draft_id"] == res["draft_id"] and "saved_id" not in cur
    assert next(o for o in cur["options"] if o["id"] == opt["id"])["legs"][-1]["label"] == "Pickup"


async def test_booking_a_car_share_option_of_a_draft_turns_it_planned(hass, setup, call, api, monkeypatch):
    monkeypatch.setattr(services, "plan_trip_result", functools.partial(planner.plan_trip_result, max_options=None))
    entry = await setup(dict(CREDS))
    mock_login(api)
    api.post(REQUEST, payload={"data": {"bookingProposals": [proposal()]}})
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese", when="2026-12-05T07:30:00", profile="alone",
                     return_at="2026-12-05T17:30:00")
    (car,) = [o for o in res["options"] if o["strategy"] == "car_share"]
    api.post(CONFIRM, payload=BOOKING)  # the mocked Cambio, nothing real is booked
    out = await call("cambio_book", proposal_id="p1", confirm=True)
    assert out["booked"] is True
    plans = (await call("plans_saved"))["plans"]
    assert [p["status"] for p in plans] == ["planned"] and plans[0]["selected_option_id"] == car["id"]
    assert entry.runtime_data.saved_plans.get(res["draft_id"]) is None


async def test_booking_an_unrelated_proposal_leaves_drafts_alone(hass, setup, call, api):
    await setup(dict(CREDS))
    mock_login(api)
    res = await call("plan_trip", **PLAN)
    api.post(CONFIRM, payload=BOOKING)
    await call("cambio_book", proposal_id="p1", confirm=True)
    assert [p["status"] for p in (await call("plans_saved"))["plans"]] == ["draft"] and res["draft_id"]


async def test_discarding_the_open_plan_clears_it_and_fires_the_event(hass, setup, call, hass_client):
    entry = await setup()
    res = await call("plan_trip", **PLAN)
    events = []
    hass.bus.async_listen(EVENT_PLAN_UPDATED, events.append)
    out = await call("plan_discard", draft_id=res["draft_id"])
    await hass.async_block_till_done()
    assert out == {"discarded": res["draft_id"], "status": "draft"} and entry.runtime_data.last_plan is None and len(events) == 1
    body = await (await (await hass_client()).get("/api/hamburg_mobility/map")).json()
    assert body["plan"] is None and (await call("plans_saved"))["plans"] == []
    with pytest.raises(ServiceValidationError, match="Unknown route"):
        await call("plan_discard", id=res["draft_id"])


async def test_discarding_another_route_keeps_the_open_plan_and_planned_ones_can_be_discarded(hass, setup, call):
    entry = await setup()
    a = await call("plan_trip", **PLAN)
    rec = await call("plan_save", option_id=a["options"][0]["id"])
    await call("plan_trip", **PLAN)
    open_plan = entry.runtime_data.last_plan
    out = await call("plan_discard", id=rec["id"])
    assert out["status"] == "planned" and entry.runtime_data.last_plan is open_plan
    await call("plan_open", id=(await call("plans_saved"))["plans"][0]["id"])
    saved = await call("plan_save", option_id=entry.runtime_data.last_plan["options"][0]["id"])
    await call("plan_open", id=saved["id"])
    await call("plan_discard", id=saved["id"])
    assert entry.runtime_data.last_plan is None
    with pytest.raises(Exception):
        await call("plan_discard")  # id or draft_id is required


async def test_old_records_become_planned_on_load(hass, hass_storage):
    hass_storage["hamburg_mobility.saved_plans"] = {"version": 1, "key": "hamburg_mobility.saved_plans", "data": {"records": [
        {"id": "old1", "created_at": "2026-11-01T10:00:00+00:00", "name": "Old trip", "selected_option_id": "a-0",
         "plan": {"origin": {"name": "A"}, "destination": {"name": "B"}, "when": "2026-12-05T07:30:00+01:00",
                  "options": [{"id": "a-0", "strategy": "transit", "summary": "x", "start": "", "end": "", "duration_s": 60, "legs": []}]}}]}}
    store = SavedPlansStore(hass)
    await store.async_load()
    assert store.get("old1")["status"] == "planned"
    (item,) = store.newest_first(status="planned")
    assert item["id"] == "old1" and item["status"] == "planned" and store.newest_first(status="draft") == []


async def test_saving_with_a_draft_id_promotes_that_draft_and_leaves_a_newer_chat_plan_alone(hass, setup, call):
    entry = await setup()
    a = await call("plan_trip", **PLAN)  # the route the user has open in the panel
    b = await call("plan_trip", **{**PLAN, "destination": "Altona", "when": "2026-12-07T09:00:00"})  # planned from chat later: last_plan is B
    store = entry.runtime_data.saved_plans
    assert entry.runtime_data.last_plan["draft_id"] == b["draft_id"] != a["draft_id"]
    a_opt = a["options"][-1]["id"]
    rec = await call("plan_save", option_id=a_opt, draft_id=a["draft_id"])
    assert store.get(a["draft_id"]) is None and store.get(b["draft_id"])["status"] == "draft"
    saved = store.get(rec["id"])["plan"]  # the trip saved is A's, not the newer chat plan
    assert saved["when"] != entry.runtime_data.last_plan["when"]  # A was planned for another time than B
    assert [o["id"] for o in saved["options"]] == [a_opt]
    assert [p["status"] for p in (await call("plans_saved"))["plans"] if p["id"] == rec["id"]] == ["planned"]
    assert entry.runtime_data.last_plan["draft_id"] == b["draft_id"]  # the open plan keeps its own draft
    await call("plan_save", option_id=b["options"][0]["id"], draft_id="gone")  # an unknown draft_id deletes nothing
    assert store.get(b["draft_id"]) is not None
