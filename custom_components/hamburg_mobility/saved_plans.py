"""Routes: `planned` records are trips the user saved (one option of a plan, geometry and leg edits included, newest 50 kept);
`draft` records are whole plans (all options) that plan_trip stores automatically (newest 20 kept). A route is either one or the other."""
from __future__ import annotations

import copy
import uuid
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

STORAGE_KEY = "hamburg_mobility.saved_plans"
MAX_PLANS = 50
MAX_DRAFTS = 20
PLANNED, DRAFT = "planned", "draft"
OPEN_ONLY = ("saved_id", "selected_option_id", "draft_id")  # set on an opened plan, never stored inside a record
LEG_KEYS = ("category", "bike_kind", "mode", "line", "route_color", "route_text_color", "duration_s", "label", "edited")


def default_name(plan: dict[str, Any]) -> str:
    when = datetime.fromisoformat(plan["when"])
    return f"{plan['destination']['name']}, {when:%a %d.%m. %H:%M}"


def strip_geometry(plan: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(plan)
    for opt in out["options"]:
        opt.pop("original_legs", None)
        for leg in opt["legs"]:
            leg.pop("geometry", None)
    return out


class SavedPlansStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, 1, STORAGE_KEY)
        self.records: list[dict[str, Any]] = []  # oldest first

    async def async_load(self) -> None:
        self.records = (await self._store.async_load() or {}).get("records", [])
        for r in self.records:  # records from before drafts existed are saved trips
            r.setdefault("status", PLANNED)

    async def _save(self) -> None:
        for status, cap in ((PLANNED, MAX_PLANS), (DRAFT, MAX_DRAFTS)):  # oldest first; one kind never pushes out the other
            mine = [r for r in self.records if r["status"] == status]
            for r in mine[:-cap]:
                self.records.remove(r)
        await self._store.async_save({"records": self.records})

    def get(self, plan_id: str) -> dict[str, Any] | None:
        return next((r for r in self.records if r["id"] == plan_id), None)

    async def async_save(self, plan: dict[str, Any], name: str | None, option_id: str,
                         plan_id: str | None = None) -> dict[str, Any]:
        old = self.get(plan_id) if plan_id else None
        if plan_id and old is None:
            raise KeyError(plan_id)
        # One trip: the query (origin, destination, when, party, via, ...) and only the chosen option.
        body = {k: v for k, v in copy.deepcopy(plan).items() if k not in OPEN_ONLY}
        body["options"] = [o for o in body["options"] if o["id"] == option_id]
        if not body["options"]:
            raise ValueError(f"Unknown option_id {option_id!r}")
        record = {"id": old["id"] if old and old["status"] == PLANNED else uuid.uuid4().hex, "created_at": dt_util.utcnow().isoformat(),
                  "name": name or (old["name"] if old else default_name(plan)), "status": PLANNED,
                  "selected_option_id": option_id, "plan": body}
        if old:
            self.records.remove(old)
        self.records.append(record)
        await self._save()
        return record

    async def async_draft(self, plan: dict[str, Any], draft_id: str | None = None) -> dict[str, Any]:
        """Store the whole plan as a draft: an unknown (or not draft) draft_id starts a new draft, a known one is updated."""
        old = self.get(draft_id) if draft_id else None
        if old is not None and old["status"] != DRAFT:
            old = None
        now = dt_util.utcnow().isoformat()
        body = {k: v for k, v in copy.deepcopy(plan).items() if k not in OPEN_ONLY}
        record = {"id": old["id"] if old else uuid.uuid4().hex, "created_at": old["created_at"] if old else now, "updated_at": now,
                  "name": default_name(plan), "status": DRAFT, "selected_option_id": None, "plan": body}
        if old:
            self.records.remove(old)
        self.records.append(record)
        await self._save()
        return record

    async def async_delete(self, plan_id: str) -> None:
        record = self.get(plan_id)
        if record is None:
            raise KeyError(plan_id)
        self.records.remove(record)
        await self._save()

    def newest_first(self, limit: int | None = None, status: str | None = None) -> list[dict[str, Any]]:
        rows = [r for r in self.records if status is None or r["status"] == status]
        rows.sort(key=lambda r: r.get("updated_at") or r["created_at"], reverse=True)
        return [summary(r) for r in rows][:limit]


def summary(record: dict[str, Any]) -> dict[str, Any]:
    """The record without the plan body: destination, when and a trimmed selected option."""
    plan = record["plan"]
    opts = plan["options"]
    draft = record["status"] == DRAFT
    opt = None if draft else next((o for o in opts if o["id"] == record["selected_option_id"]), opts[0] if opts else None)
    return {
        "id": record["id"], "name": record["name"], "created_at": record["created_at"], "status": record["status"],
        "updated_at": record.get("updated_at") or record["created_at"], "options": len(opts),
        "origin": plan["origin"]["name"], "destination": plan["destination"]["name"], "when": plan.get("when"),
        "selected_option_id": record["selected_option_id"],
        "selected": None if opt is None else {
            "id": opt["id"], "strategy": opt["strategy"], "summary": opt["summary"], "start": opt["start"], "end": opt["end"],
            "duration_s": opt["duration_s"], "edited": bool(opt.get("edited")),
            "legs": [{k: leg.get(k) for k in LEG_KEYS} for leg in opt["legs"]],
        },
    }
