"""Persistent user comments on planned trip options."""
from __future__ import annotations

import uuid
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

STORAGE_KEY = "hamburg_mobility.feedback"
MAX_RECORDS = 500
PAST_LIMIT = 10
TRIM = ("created_at", "verdict", "comment", "strategy", "variant", "summary")


class FeedbackStore:
    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict[str, Any]] = Store(hass, 1, STORAGE_KEY)
        self.records: list[dict[str, Any]] = []  # oldest first

    async def async_load(self) -> None:
        self.records = (await self._store.async_load() or {}).get("records", [])

    async def async_add(self, plan: dict[str, Any], option: dict[str, Any], comment: str, verdict: str) -> dict[str, Any]:
        record = {
            "id": uuid.uuid4().hex, "created_at": dt_util.utcnow().isoformat(),
            "comment": comment, "verdict": verdict,
            "query": {"origin": plan["origin"]["name"], "destination": plan["destination"]["name"],
                      "when": plan.get("when"), "profile": plan.get("profile")},
            "option_id": option["id"], "planned_at": plan["planned_at"], "strategy": option["strategy"], "variant": option.get("variant"),
            "summary": option["summary"], "duration_s": option["duration_s"], "transfers": option["transfers"],
            "categories": sorted({leg["category"] for leg in option["legs"]}),
            "lines": sorted({leg["line"] for leg in option["legs"] if leg.get("line")}),
            "rules": sorted({r["rule_id"] for r in option["violations"] + option["warnings"]}),
        }
        self.records.append(record)
        del self.records[:-MAX_RECORDS]
        await self._store.async_save({"records": self.records})
        return record

    def newest_first(self, strategy: str | None = None, limit: int | None = None) -> list[dict[str, Any]]:
        found = [r for r in reversed(self.records) if strategy is None or r["strategy"] == strategy]
        return found[:limit]

    def for_plan(self, plan: dict[str, Any]) -> list[dict[str, Any]]:
        """Records written for this plan (option ids repeat across plans, so match planned_at)."""
        return [r for r in self.newest_first() if r["planned_at"] == plan["planned_at"]]

    def past_for(self, plan: dict[str, Any]) -> list[dict[str, Any]]:
        strategies = {o["strategy"] for o in plan["options"]}
        dest = plan["destination"]["name"].lower()
        hits = [r for r in self.newest_first()
                if r["strategy"] in strategies or r["query"]["destination"].lower() == dest]
        return [{k: r[k] for k in TRIM} for r in hits[:PAST_LIMIT]]
