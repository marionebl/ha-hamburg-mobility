"""Trips the user saved: one option of the last plan (geometry and leg edits included) with its query, newest 50 kept."""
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
OPEN_ONLY = ("saved_id", "selected_option_id")  # set on an opened plan, never stored inside a record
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

    async def _save(self) -> None:
        del self.records[:-MAX_PLANS]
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
        record = {"id": old["id"] if old else uuid.uuid4().hex, "created_at": dt_util.utcnow().isoformat(),
                  "name": name or (old["name"] if old else default_name(plan)),
                  "selected_option_id": option_id, "plan": body}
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

    def newest_first(self, limit: int | None = None) -> list[dict[str, Any]]:
        return [summary(r) for r in reversed(self.records)][:limit]


def summary(record: dict[str, Any]) -> dict[str, Any]:
    """The record without the plan body: destination, when and a trimmed selected option."""
    plan = record["plan"]
    opts = plan["options"]
    opt = next((o for o in opts if o["id"] == record["selected_option_id"]), opts[0] if opts else None)
    return {
        "id": record["id"], "name": record["name"], "created_at": record["created_at"],
        "origin": plan["origin"]["name"], "destination": plan["destination"]["name"], "when": plan.get("when"),
        "selected_option_id": record["selected_option_id"],
        "selected": None if opt is None else {
            "id": opt["id"], "strategy": opt["strategy"], "summary": opt["summary"], "start": opt["start"], "end": opt["end"],
            "duration_s": opt["duration_s"], "edited": bool(opt.get("edited")),
            "legs": [{k: leg.get(k) for k in LEG_KEYS} for leg in opt["legs"]],
        },
    }
