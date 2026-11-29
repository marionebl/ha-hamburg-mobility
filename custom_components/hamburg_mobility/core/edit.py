"""Per-trip leg edits on a planned option (plain dict, as kept in the last plan). Nothing here is saved as a rule."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta
from typing import Any

from .geo import haversine_m

MODES = ("car", "walk", "bike", "taxi", "other")
_MODE = {"car": ("CAR", "car"), "walk": ("WALK", "walk"), "bike": ("BIKE", "bike"),
         "taxi": ("TAXI", "other"), "other": ("OTHER", "other")}
_TRANSIT = {"u_bahn", "s_bahn", "a_bahn", "bus", "ferry", "regional_rail", "long_distance", "other_transit"}


def _t(iso: str) -> datetime:
    return datetime.fromisoformat(iso)


def _summary(legs: list[dict[str, Any]], duration_s: int, transfers: int) -> str:
    parts = [(l.get("label") or l.get("line") or l["category"]) + f" to {l['to_place']['name']}" for l in legs]
    n = "no transfers" if transfers == 0 else f"{transfers} transfer{'s' if transfers > 1 else ''}"
    text = ", ".join(parts)
    return f"{text[:1].upper()}{text[1:]}. {round(duration_s / 60)} min, {n}."


def _recompute(option: dict[str, Any]) -> None:
    legs = option["legs"]
    option["start"], option["end"] = legs[0]["start"], legs[-1]["end"]
    option["duration_s"] = int((_t(option["end"]) - _t(option["start"])).total_seconds())
    option["transfers"] = max(sum(1 for l in legs if l["category"] in _TRANSIT) - 1, 0)
    option["summary"] = _summary(legs, option["duration_s"], option["transfers"])


def _remap_rules(option: dict[str, Any], first: int, last: int, new_count: int) -> None:
    """Rules about replaced or removed legs go; later ones follow their leg to its new index."""
    delta = (last - first + 1) - new_count
    for key in ("violations", "warnings"):
        kept = []
        for r in option.get(key, []):
            i = r.get("leg_index")
            if r.get("rule_id") == "edit_overlap" or (i is not None and first <= i <= last):
                continue
            if i is not None and i > last:
                r = {**r, "leg_index": i - delta}
            kept.append(r)
        option[key] = kept


def _remember(option: dict[str, Any]) -> None:
    if not option.get("edited"):
        option["original_legs"] = copy.deepcopy(option["legs"])
        option["original_rules"] = {k: copy.deepcopy(option.get(k, [])) for k in ("violations", "warnings", "summary")}
    option["edited"] = True


_DETOUR = 1.3
_CITY_M, _CITY_MPS, _MOTORWAY_MPS = 20_000, 11.0, 25.0  # the same estimate as the Cambio return in the planner


def estimate_drive(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Unrouted drive between two places: straight line x1.3, 11 m/s for the first 20 km and 25 m/s beyond."""
    road_m = haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]) * _DETOUR
    city_m = min(road_m, _CITY_M)
    return {"duration_s": city_m / _CITY_MPS + (road_m - city_m) / _MOTORWAY_MPS, "distance_m": road_m,
            "geometry": [[a["lat"], a["lon"]], [b["lat"], b["lon"]]]}


def edit_legs(option: dict[str, Any], first: int, last: int, action: str, mode: str | None = None,
              label: str | None = None, duration_min: int | None = None, route: dict[str, Any] | None = None) -> None:
    """`route` ({duration_s, distance_m, geometry}) is the drive for a car leg without duration_min; the service computes it."""
    legs = option["legs"]
    if not 0 <= first <= last < len(legs):
        raise ValueError(f"first_leg and last_leg must be a range inside 0..{len(legs) - 1}")
    if action == "remove" and first != 0 and last != len(legs) - 1:
        raise ValueError("Only legs at the start or the end of the trip can be removed")
    if action == "remove" and first == 0 and last == len(legs) - 1:
        raise ValueError("The whole trip cannot be removed")
    if action == "replace" and mode not in _MODE:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    if action not in ("replace", "remove"):
        raise ValueError("action must be replace or remove")
    _remember(option)  # only after the checks, so a refused edit changes nothing
    if action == "remove":
        del legs[first:last + 1]
        _remap_rules(option, first, last, 0)
    else:
        span = legs[first:last + 1]
        if duration_min:
            minutes = duration_min
        elif route:
            minutes = max(1, round(route["duration_s"] / 60))
        else:
            minutes = max(1, round((_t(span[-1]["end"]) - _t(span[0]["start"])).total_seconds() / 60))
        start = _t(span[0]["start"])
        end = start + timedelta(minutes=minutes)
        name, category = _MODE[mode]
        leg = {
            "mode": name, "category": category, "start": start.isoformat(), "end": end.isoformat(),
            "duration_s": minutes * 60,
            "distance_m": route["distance_m"] if route and not duration_min else sum(l.get("distance_m") or 0 for l in span),
            "from_place": span[0]["from_place"], "to_place": span[-1]["to_place"], "line": None, "headsign": None,
            "carries_bike": mode == "bike", "bike_kind": None,
            "geometry": route["geometry"] if route and not duration_min else [], "provider_note": label or None,
            "route_color": None, "route_text_color": None, "stops": None, "edited": True, "label": label or None,
        }
        legs[first:last + 1] = [leg]
        _remap_rules(option, first, last, 1)
        if first + 1 < len(legs) and end > _t(legs[first + 1]["start"]):
            option["warnings"].append({"rule_id": "edit_overlap", "severity": "warning", "leg_index": first,
                                       "message": "Overlaps the next leg"})
    _recompute(option)


def reset_legs(option: dict[str, Any]) -> None:
    if not option.get("edited"):
        return
    option["legs"] = copy.deepcopy(option.pop("original_legs"))
    for k, v in option.pop("original_rules").items():
        option[k] = v
    option.pop("edited")
    legs = option["legs"]
    option["start"], option["end"] = legs[0]["start"], legs[-1]["end"]
    option["duration_s"] = int((_t(option["end"]) - _t(option["start"])).total_seconds())
    option["transfers"] = max(sum(1 for l in legs if l["category"] in _TRANSIT) - 1, 0)
