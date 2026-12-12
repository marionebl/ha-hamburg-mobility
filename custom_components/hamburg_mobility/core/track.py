"""Follow a phone's GPS track: how she travels and in which vehicle, from public timetable and real-time data.

Pure Python. A fix is matched to the vehicle segments (one per stop pair) that Transitous lists for the box and
minute: the fix must lie near the segment's line, and near where a vehicle running on the segment's times would be.
Fixes without a match are classified by speed.
"""
from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable

from .geo import decode_polyline, haversine_m
from .models import Place

STAY_RADIUS_M = 1500.0  # phones report on significant change only, so a visit spreads over a neighbourhood
STAY_MIN_S = 90 * 60  # shorter waits are changes of train
WALK_MAX = 2.2  # m/s
BIKE_MAX = 7.5
PLANE_MIN = 110.0
TIME_SLACK = timedelta(minutes=4)
_CATEGORY = {
    "SUBWAY": "u_bahn", "SUBURBAN": "s_bahn", "TRAM": "tram", "BUS": "bus", "FERRY": "ferry", "COACH": "coach",
    "REGIONAL_RAIL": "regional_rail", "REGIONAL_FAST_RAIL": "regional_rail",
    "HIGHSPEED_RAIL": "long_distance", "LONG_DISTANCE": "long_distance", "NIGHT_RAIL": "long_distance",
}
TRANSIT_KINDS = frozenset(_CATEGORY.values())
_LONG_RUN = frozenset({"long_distance", "regional_rail", "a_bahn", "s_bahn", "coach"})


@dataclass(frozen=True)
class Fix:
    t: datetime
    lat: float
    lon: float
    speed: float | None = None  # m/s as reported by the phone
    accuracy: float | None = None  # m
    state: str | None = None  # tracker state, e.g. home


@dataclass
class Segment:
    trip_id: str
    line: str
    mode: str
    category: str
    from_name: str
    to_name: str
    to_lat: float
    to_lon: float
    dep: datetime
    arr: datetime
    real_time: bool
    delay_s: int
    geometry: list[tuple[float, float]]
    _cum: list[float] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        total = 0.0
        self._cum = [0.0]
        for a, b in zip(self.geometry, self.geometry[1:]):
            total += haversine_m(*a, *b)
            self._cum.append(total)

    @property
    def length_m(self) -> float:
        return self._cum[-1] if self._cum else 0.0

    def point_at(self, fraction: float) -> tuple[float, float]:
        if not self.geometry:
            raise ValueError("empty geometry")
        target = max(0.0, min(1.0, fraction)) * self.length_m
        for i in range(1, len(self._cum)):
            if self._cum[i] >= target:
                span = self._cum[i] - self._cum[i - 1] or 1.0
                f = (target - self._cum[i - 1]) / span
                a, b = self.geometry[i - 1], self.geometry[i]
                return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
        return self.geometry[-1]

    def project(self, lat: float, lon: float) -> tuple[float, float, float]:
        """Distance in m from the point to the line, the position along it (fraction 0..1) and the line's bearing."""
        kx = 111320.0 * math.cos(math.radians(lat))
        best, best_at, bearing = float("inf"), 0.0, 0.0
        for i, (a, b) in enumerate(zip(self.geometry, self.geometry[1:])):
            ax, ay = (a[1] - lon) * kx, (a[0] - lat) * 110540.0
            bx, by = (b[1] - lon) * kx, (b[0] - lat) * 110540.0
            dx, dy = bx - ax, by - ay
            seg2 = dx * dx + dy * dy
            t = 0.0 if seg2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / seg2))
            d = math.hypot(ax + t * dx, ay + t * dy)
            if d < best:
                best, best_at = d, self._cum[i] + t * (self._cum[i + 1] - self._cum[i])
                bearing = math.degrees(math.atan2(dx, dy)) % 360
        return best, (best_at / self.length_m if self.length_m else 0.0), bearing


def parse_segment(raw: dict[str, Any]) -> Segment | None:
    trips = raw.get("trips") or []
    if not trips or not raw.get("polyline"):
        return None
    when = lambda k: datetime.fromisoformat(raw[k].replace("Z", "+00:00"))  # noqa: E731
    mode = raw.get("mode", "")
    category = _CATEGORY.get(mode)
    if category is None:
        return None
    line = trips[0].get("displayName") or trips[0].get("routeShortName") or ""
    if category == "regional_rail" and line.startswith("A") and line[1:].isdigit():
        category = "a_bahn"
    geometry = [(p[0], p[1]) for p in decode_polyline(raw["polyline"], 5)]
    return Segment(
        trip_id=trips[0]["tripId"], line=line, mode=mode, category=category,
        from_name=raw["from"]["name"], to_name=raw["to"]["name"], to_lat=raw["to"]["lat"], to_lon=raw["to"]["lon"],
        dep=when("departure"), arr=when("arrival"), real_time=bool(raw.get("realTime")),
        delay_s=int((when("arrival") - when("scheduledArrival")).total_seconds()),
        geometry=geometry,
    )


def score_segment(seg: Segment, fix: Fix, speed: float | None = None, relaxed: bool = False,
                  heading: float | None = None) -> float | None:
    """Lower is better; None when the fix cannot be on this segment at that time.

    The score is the minutes between the fix time and the time a vehicle on the segment's timetable passes the
    fix's position (weighted 0.4), plus the distance to the line in units of 150 m. `relaxed` accepts a vehicle that runs up to an
    hour off its timetable (a delay that the real-time feed has not caught up with) at a fixed extra cost."""
    if seg.length_m < 50:
        return None
    acc = min(fix.accuracy or 30.0, 300.0)
    line_d, frac, bearing = seg.project(fix.lat, fix.lon)
    if line_d > max(400.0, 1.5 * acc):  # the map geometry is simplified, so 100 m is too tight
        return None
    if heading is not None and math.cos(math.radians(heading - bearing)) < 0:  # runs the other way
        return None
    span = (seg.arr - seg.dep).total_seconds() or 1.0
    predicted = seg.dep + timedelta(seconds=frac * span)
    err = abs((fix.t - predicted).total_seconds())
    # Linear timing between two stops is rough on a long segment, so the allowed error grows with its duration.
    if err > min(180 + 0.15 * span, 1200):
        if not relaxed or err > 3600:
            return None
        return _RELAXED_COST + err / 900.0 + line_d / 150.0
    if speed is not None and span > 0:
        v_seg = seg.length_m / span
        end_m = min(frac, 1 - frac) * seg.length_m
        if speed < 0.2 * v_seg and end_m > 250:  # standing still mid-way: not on this vehicle
            return None
    return 0.4 * err / 60.0 + line_d / 150.0


def classify_speed(v: float | None) -> str:
    if v is None:
        return "unknown"
    if v < 0.4:
        return "stationary"
    if v <= WALK_MAX:
        return "walk"
    if v <= BIKE_MAX:
        return "bike"
    if v >= PLANE_MIN:
        return "plane"
    return "car"


@dataclass
class Placed:
    fix: Fix
    kind: str  # stationary, walk, bike, car, plane, unknown or a transit category
    seg: Segment | None = None
    speed: float | None = None  # reported or derived, m/s


def _derived_speed(fixes: list[Fix], i: int) -> float | None:
    f = fixes[i]
    if f.speed is not None and f.speed >= 0:
        return f.speed
    best = None
    for j in (i - 1, i + 1):
        if 0 <= j < len(fixes):
            dt = abs((fixes[j].t - f.t).total_seconds())
            if 0 < dt <= 600:
                v = haversine_m(f.lat, f.lon, fixes[j].lat, fixes[j].lon) / dt
                best = v if best is None else max(best, v)
    return best


def _heading(fixes: list[Fix], i: int) -> float | None:
    """Direction of travel from the neighbouring fixes, when they are far enough apart to tell."""
    a, b = fixes[max(i - 1, 0)], fixes[min(i + 1, len(fixes) - 1)]
    if haversine_m(a.lat, a.lon, b.lat, b.lon) < 800:
        return None
    return math.degrees(math.atan2((b.lon - a.lon) * math.cos(math.radians(a.lat)), b.lat - a.lat)) % 360


SegmentSource = Callable[[tuple[float, float], tuple[float, float], datetime, datetime], Awaitable[list[dict[str, Any]]]]
_NO_VEHICLE_FAST = 6.0  # cost of "no vehicle" while moving faster than a bike
_NO_VEHICLE_SLOW = {"walk": 1.0, "bike": 2.5}
_RELAXED_COST = 3.0
_SWITCH = 4.0  # cost of changing from one vehicle to another between two fixes
_BOARD = 1.5  # cost of getting on or off


def _box_key(fix: Fix) -> tuple[int, int, int]:
    r = 0.02  # about 2 km per box step
    return round(fix.lat / r), round(fix.lon / r), int(fix.t.timestamp() // 600)


async def _fetch_boxes(keys: set, tz, source: SegmentSource, cache: dict) -> None:
    """Fetch the vehicle lists of the boxes not cached yet, four at a time (Transitous asks for low load)."""
    r = 0.02
    gate = asyncio.Semaphore(4)

    async def one(key):
        async with gate:
            sw, ne = ((key[0] - 1) * r, (key[1] - 1) * r), ((key[0] + 1) * r, (key[1] + 1) * r)
            start = datetime.fromtimestamp(key[2] * 600 - 900, tz)
            end = datetime.fromtimestamp(key[2] * 600 + 1500, tz)
            cache[key] = [s for s in (parse_segment(x) for x in await source(sw, ne, start, end)) if s]

    await asyncio.gather(*(one(k) for k in keys if k not in cache))


def _candidates(fix: Fix, speed: float | None, heading: float | None, cache: dict) -> dict[str, tuple[float, Segment]]:
    best: dict[str, tuple[float, Segment]] = {}
    for seg in cache.get(_box_key(fix), []):
        sc = score_segment(seg, fix, speed, relaxed=seg.category in _LONG_RUN, heading=heading)
        if sc is not None and (seg.trip_id not in best or sc < best[seg.trip_id][0]):
            best[seg.trip_id] = (sc, seg)
    return best


async def match_fixes(fixes: list[Fix], source: SegmentSource, cache: dict | None = None) -> list[Placed]:
    """Place every fix: on a transit vehicle, or by speed. `cache` keeps segment lists between calls.

    One vehicle carries her over many fixes, so the vehicles are chosen over the whole track (Viterbi), with a cost for
    every change of vehicle."""
    cache = cache if cache is not None else {}
    placed = [Placed(f, classify_speed(v), None, v) for i, f in enumerate(fixes) for v in [_derived_speed(fixes, i)]]
    n = len(placed)
    near_fast = [any(placed[j].speed is not None and placed[j].speed > 3 for j in (i - 1, i, i + 1) if 0 <= j < n)
                 for i in range(n)]
    if n:
        await _fetch_boxes({_box_key(placed[i].fix) for i in range(n) if near_fast[i]}, placed[0].fix.t.tzinfo, source, cache)
    cands = [_candidates(p.fix, p.speed, _heading(fixes, i), cache) if near_fast[i] else {} for i, p in enumerate(placed)]
    # state None = no vehicle
    cost: list[dict[str | None, float]] = []
    back: list[dict[str | None, str | None]] = []
    for i, p in enumerate(placed):
        fast = p.kind not in ("stationary", "walk", "bike", "unknown")
        emit: dict[str | None, float] = {None: _NO_VEHICLE_FAST if fast else _NO_VEHICLE_SLOW.get(p.kind, 0.0)}
        emit.update({tid: sc for tid, (sc, _) in cands[i].items()})
        c: dict[str | None, float] = {}
        bk: dict[str | None, str | None] = {}
        for state, e in emit.items():
            if i == 0:
                c[state], bk[state] = e, None
                continue
            options = []
            for prev, pc in cost[i - 1].items():
                if prev == state:
                    step = 0.0
                elif prev is None or state is None:
                    step = _BOARD
                else:
                    step = _SWITCH
                options.append((pc + step, prev))
            best_cost, best_prev = min(options, key=lambda x: x[0])
            c[state], bk[state] = best_cost + e, best_prev
        cost.append(c)
        back.append(bk)
    state = min(cost[-1], key=lambda k: cost[-1][k]) if n else None
    for i in range(n - 1, -1, -1):
        if state is not None:
            seg = cands[i][state][1]
            placed[i].seg, placed[i].kind = seg, seg.category
        state = back[i][state]
    return placed


@dataclass
class Leg:
    kind: str
    start: datetime
    end: datetime
    trip_id: str | None
    line: str | None
    from_name: str | None
    to_name: str | None
    real_time: bool
    delay_s: int | None
    first: Fix
    last: Fix

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": self.kind, "from_time": self.start.isoformat(), "to_time": self.end.isoformat(),
            "line": self.line, "trip_id": self.trip_id, "from": self.from_name, "to": self.to_name,
            "real_time": self.real_time, "delay_min": None if self.delay_s is None else round(self.delay_s / 60),
        }


def build_legs(placed: list[Placed]) -> list[Leg]:
    legs: list[Leg] = []
    for p in placed:
        trip = p.seg.trip_id if p.seg else None
        if legs and legs[-1].kind == p.kind and legs[-1].trip_id == trip:
            legs[-1].end, legs[-1].last = p.fix.t, p.fix
            if p.seg:
                legs[-1].to_name, legs[-1].delay_s = p.seg.to_name, p.seg.delay_s
            continue
        legs.append(Leg(p.kind, p.fix.t, p.fix.t, trip, p.seg.line if p.seg else None,
                        p.seg.from_name if p.seg else None, p.seg.to_name if p.seg else None,
                        bool(p.seg and p.seg.real_time), p.seg.delay_s if p.seg else None, p.fix, p.fix))
    return legs


@dataclass
class Stay:
    start: datetime
    end: datetime
    lat: float
    lon: float
    open: bool  # still there at the last fix


def find_stays(fixes: list[Fix], now: datetime) -> list[Stay]:
    """Places where the phone stayed within STAY_RADIUS_M of the group's centre for STAY_MIN_S.

    A stay is open while the last fix is in it. The time between the last fix of a group and the next fix counts as
    staying: a phone that does not move reports nothing."""
    stays: list[Stay] = []
    i = 0
    while i < len(fixes):
        j = i
        clat, clon = fixes[i].lat, fixes[i].lon
        while j + 1 < len(fixes) and haversine_m(clat, clon, fixes[j + 1].lat, fixes[j + 1].lon) <= STAY_RADIUS_M:
            j += 1
            n = j - i + 1
            clat += (fixes[j].lat - clat) / n
            clon += (fixes[j].lon - clon) / n
        is_last = j == len(fixes) - 1
        end = now if is_last else fixes[j + 1].t
        if (end - fixes[i].t).total_seconds() >= STAY_MIN_S:
            stays.append(Stay(fixes[i].t, now if is_last else fixes[j].t, clat, clon, is_last))
        i = j + 1
    return stays


def phase(fixes: list[Fix], home: tuple[float, float], now: datetime, home_radius_m: float = 400.0) -> dict[str, Any]:
    """Where in the journey she is: at_home, outbound, at_place (open stay), returning.

    Returning begins when she leaves the latest stay (more than STAY_RADIUS_M away) and is nearer to home than the stay was,
    or already 1 km nearer to home than at any earlier stay."""
    if not fixes:
        return {"phase": "unknown"}
    last = fixes[-1]
    d_home = lambda f: haversine_m(f.lat, f.lon, *home)  # noqa: E731
    if d_home(last) <= home_radius_m:
        return {"phase": "at_home"}
    stays = [s for s in find_stays(fixes, now) if haversine_m(s.lat, s.lon, *home) > 10000]
    if not stays:
        return {"phase": "outbound"}
    stay = stays[-1]
    if stay.open and haversine_m(last.lat, last.lon, stay.lat, stay.lon) <= STAY_RADIUS_M:
        return {"phase": "at_place", "since": stay.start.isoformat(), "place": (stay.lat, stay.lon)}
    d_stay = haversine_m(stay.lat, stay.lon, *home)
    left = [f for f in fixes if f.t > stay.end]
    moved = bool(left) and haversine_m(last.lat, last.lon, stay.lat, stay.lon) > STAY_RADIUS_M
    if moved and d_home(last) < d_stay - 300:
        returned_since = next((f.t for f in left if haversine_m(f.lat, f.lon, stay.lat, stay.lon) > STAY_RADIUS_M), left[0].t)
        return {"phase": "returning", "since": returned_since.isoformat(), "place": (stay.lat, stay.lon)}
    if moved and not stay.open:
        return {"phase": "leaving_place", "since": stay.end.isoformat(), "place": (stay.lat, stay.lon)}
    return {"phase": "outbound"}


def area_of(results: list[dict[str, Any]]) -> str | None:
    """'Town' or 'Town, District' from the areas of a reverse-geocode result."""
    for r in results:
        areas = {a.get("adminLevel"): a.get("name") for a in r.get("areas", [])}
        town = next((a["name"] for a in r.get("areas", []) if a.get("default")), None)
        if town:
            sub = areas.get(9.0) or areas.get(10.0)
            return f"{town}, {sub}" if sub and sub != town else town
    return None


async def analyze(fixes: list[Fix], home: tuple[float, float], home_name: str, now: datetime, client: Any,
                  cache: dict | None = None) -> dict[str, Any]:
    """Everything the trip mode needs from a track: mode now, vehicle, phase, legs, arrival estimate."""
    if not fixes:
        return {"phase": "unknown", "legs": []}
    placed = await match_fixes(fixes, client.map_trips, cache)
    legs = build_legs(placed)
    last = placed[-1]
    ph = phase(fixes, home, now)
    age_min = round((now - last.fix.t).total_seconds() / 60)
    out: dict[str, Any] = {
        "phase": ph["phase"], "since": ph.get("since"), "fix_age_min": age_min,
        "distance_home_km": round(haversine_m(last.fix.lat, last.fix.lon, *home) / 1000, 1),
        "mode": last.kind, "legs": [l.as_dict() for l in legs if l.kind not in ("stationary", "unknown")],
    }
    try:
        out["area"] = area_of(await client._get("/v1/reverse-geocode", {"place": f"{last.fix.lat},{last.fix.lon}"}))
    except Exception:  # noqa: BLE001 - the place name is a nicety, never fail the analysis for it
        out["area"] = None
    on_vehicle = last.seg is not None and age_min <= 15
    if on_vehicle:
        seg = last.seg
        out["vehicle"] = {"line": seg.line, "category": seg.category, "trip_id": seg.trip_id, "from": seg.from_name,
                          "to": seg.to_name, "arrives": seg.arr.isoformat(), "delay_min": round(seg.delay_s / 60),
                          "real_time": seg.real_time}
        try:
            trip = await client.trip(seg.trip_id)
            leg = trip["legs"][0]
            out["vehicle"]["headsign"] = leg.get("headsign") or leg["to"]["name"]
            out["vehicle"]["final_stop"] = leg["to"]["name"]
        except Exception:  # noqa: BLE001
            pass
        origin, when = Place("next stop", seg.to_lat, seg.to_lon), max(seg.arr, now)
    else:
        origin, when = Place("here", last.fix.lat, last.fix.lon), now
    if ph["phase"] != "at_home" and out["distance_home_km"] > 1.0:
        try:
            res = await client.plan(origin, Place(home_name, *home), when)
            best = min((it for it in res.itineraries if it), key=lambda it: it[-1].end, default=None)
            if best is not None:
                out["eta"] = {
                    "arrival": best[-1].end.isoformat(),
                    "minutes": max(0, round((best[-1].end - now).total_seconds() / 60)),
                    "from_next_stop": on_vehicle,
                    "if_leaving_now": ph["phase"] in ("at_place", "outbound") and not on_vehicle,
                    "summary": " > ".join(l.line for l in best if l.line) or None,
                }
        except Exception:  # noqa: BLE001
            pass
    return out
