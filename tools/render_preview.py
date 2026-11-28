#!/usr/bin/env python3
"""Write a standalone HTML map preview: render_preview.py <plan.json> <out.html> [--no-cambio].

Uses the same hm-map.js as the Home Assistant panel. Leaflet is loaded from unpkg
by the browser that opens the file.
"""
import argparse
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components" / "hamburg_mobility"

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hamburg Mobility preview</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<style>html,body{{margin:0;height:100%}}#app{{height:100%}}</style>
</head><body>
<div id="app"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
{map_js}
</script>
<script>
const DATA = {data};
HmMap.mount(document.getElementById("app"), L).update(DATA);
</script>
</body></html>
"""


def load_core():
    """Load the core without importing the integration package (which needs homeassistant)."""
    core = PKG / "core"
    spec = importlib.util.spec_from_file_location(
        "hm_core", core / "__init__.py", submodule_search_locations=[str(core)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hm_core"] = mod
    spec.loader.exec_module(mod)
    return mod


def cambio_stations() -> list[dict]:
    load_core()
    from hm_core.cambio import _parse
    raw = json.loads((ROOT / "tests" / "fixtures" / "cambio_stations.json").read_text())
    return [s.to_dict() for s in _parse(raw)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("out")
    ap.add_argument("--no-cambio", action="store_true")
    args = ap.parse_args()
    data = {
        "plan": json.loads(pathlib.Path(args.plan).read_text()),
        "cambio": [] if args.no_cambio else cambio_stations(),
        "getaround": [], "stadtrad": {"stations": [], "vehicles": []}, "errors": {},
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # "</" must not appear inside an inline script
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    map_js = (PKG / "frontend" / "hm-map.js").read_text().replace("</script", "<\\/script")
    out.write_text(PAGE.format(map_js=map_js, data=payload), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
