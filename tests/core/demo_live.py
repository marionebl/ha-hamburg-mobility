"""Plan the family coast trip live and dump the options as JSON for map rendering.

Usage: python tests/core/demo_live.py   (writes /tmp/demo_plan.json)
"""
import asyncio
import importlib.util
import json
import pathlib
import sys
from datetime import datetime

import aiohttp

CORE = pathlib.Path(__file__).resolve().parents[2] / "custom_components" / "hamburg_mobility" / "core"
spec = importlib.util.spec_from_file_location("hm_core", CORE / "__init__.py",
                                              submodule_search_locations=[str(CORE)])
hm = importlib.util.module_from_spec(spec)
sys.modules["hm_core"] = hm
spec.loader.exec_module(hm)


async def main() -> None:
    when = datetime(2026, 12, 5, 9, 0, tzinfo=hm.rules.BERLIN)
    async with aiohttp.ClientSession() as session:
        res = await hm.plan_trip_result(session, "Hoheluftbrücke", "Timmendorfer Strand", when,
                                        False, "family")
    out = res.to_dict()
    pathlib.Path("/tmp/demo_plan.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    for o in res.options:
        print(o.id, "|", o.summary, "| violations:", [r.rule_id for r in o.violations])
    print("notes:", res.notes)


asyncio.run(main())
