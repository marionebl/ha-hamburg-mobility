"""Trip planner: runs the relevant strategies concurrently and ranks the options."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import aiohttp

from .cambio import CambioClient, CambioStation, VehicleClass
from .geo import haversine_m
from .models import TRANSIT_CATEGORIES, PROFILES, Leg, Option, Place, Profile, RuleResult, _Serializable
from .rules import BERLIN, check_option
from .transitous import TransitousClient, TransitousError

CAR_RADIUS_M = 3000
# Below this straight-line distance, booking, unlocking and parking cost more than the drive saves.
CAR_MIN_TRIP_M = 5000
MAX_PER_STRATEGY = 3
# Access legs to the car station are estimated, not routed: this keeps a trip at
# 4 Transitous plan calls (transit, bike, bike_transit, car).
_DETOUR = 1.3
_WALK_MPS, _BIKE_MPS = 1.3, 4.0
_BIKE_MAX_DIRECT_S = 2 * 3600
_BIKE_MAX_PREPOST_S = 30 * 60  # server default is 15 min
_CAR_MAX_DIRECT_S = 4 * 3600  # server default (30 min) drops coast trips
_STATION_NOTE = "Cambio is station-based: the car returns to this station"


@dataclass
class TripResult(_Serializable):
    options: list[Option]
    origin: Place
    destination: Place
    notes: list[str] = field(default_factory=list)  # why a strategy gave nothing, errors


async def _resolve(client: TransitousClient, place: str | Place | tuple[float, float]) -> Place:
    if isinstance(place, Place):
        return place
    if isinstance(place, tuple):
        return Place(f"{place[0]:.5f},{place[1]:.5f}", place[0], place[1])
    found = await client.geocode(place)
    if not found:
        raise ValueError(f"No place found for {place!r}")
    return found[0]


def _fmt_dist(m: float) -> str:
    return f"{round(m, -1):.0f} m" if m < 1000 else f"{m / 1000:.1f} km"


def _summary(legs: list[Leg], duration_s: int, transfers: int) -> str:
    parts = []
    for leg in legs:
        to = leg.to_place.name
        if leg.category == "walk":
            if leg.distance_m >= 50:
                parts.append(f"walk {_fmt_dist(leg.distance_m)}")
        elif leg.category == "bike":
            parts.append(f"bike {_fmt_dist(leg.distance_m)} to {to}")
        elif leg.category == "car":
            parts.append(f"drive {_fmt_dist(leg.distance_m)} to {to}")
        else:
            parts.append(f"{leg.line or leg.category} to {to}")
    text = ", ".join(parts) or "no movement"
    n = "no transfers" if transfers == 0 else f"{transfers} transfer{'s' if transfers > 1 else ''}"
    return f"{text[0].upper()}{text[1:]}. {round(duration_s / 60)} min, {n}."


def _make_option(strategy: str, legs: list[Leg], profile: Profile) -> Option:
    transfers = max(sum(1 for l in legs if l.category in TRANSIT_CATEGORIES) - 1, 0)
    start, end = legs[0].start, legs[-1].end
    duration = int((end - start).total_seconds())
    opt = Option(id="", strategy=strategy, legs=legs, start=start, end=end, duration_s=duration,
                 transfers=transfers, summary=_summary(legs, duration, transfers))
    opt.violations, opt.warnings = check_option(opt, profile)
    return opt


def _mark_bike(legs: list[Leg], profile: Profile, categories: set[str]) -> None:
    for leg in legs:
        if leg.category in categories:
            leg.carries_bike, leg.bike_kind = True, profile.bike


def _has_transit(legs: list[Leg]) -> bool:
    return any(l.category in TRANSIT_CATEGORIES for l in legs)


async def _transit(client, o, d, when, arrive_by, profile) -> list[Option]:
    res = await client.plan(o, d, when, arrive_by)
    return [_make_option("transit", legs, profile) for legs in res.itineraries if _has_transit(legs)]


async def _bike(client, o, d, when, arrive_by, profile) -> list[Option]:
    res = await client.plan(o, d, when, arrive_by, transit=False, direct_modes="BIKE",
                            max_direct_s=_BIKE_MAX_DIRECT_S)
    out = []
    for legs in res.direct[:1]:
        _mark_bike(legs, profile, {"bike"})
        opt = _make_option("bike", legs, profile)
        if profile.bike == "stadtrad":
            legs[0].provider_note = "StadtRAD must be returned to a station; availability not checked"
        out.append(opt)
    return out


async def _bike_transit(client, o, d, when, arrive_by, profile) -> list[Option]:
    res = await client.plan(o, d, when, arrive_by, pre_modes="BIKE", post_modes="BIKE",
                            max_prepost_s=_BIKE_MAX_PREPOST_S)
    out = []
    for legs in res.itineraries:
        if _has_transit(legs):
            _mark_bike(legs, profile, {"bike"} | TRANSIT_CATEGORIES)
            out.append(_make_option("bike_transit", legs, profile))
    if profile.bike == "cargo_bike":  # always violates; one example makes that visible
        out.sort(key=lambda x: x.end)
        out = out[:1]
    return out


def _pick_class(station: CambioStation, profile: Profile) -> tuple[VehicleClass, bool] | None:
    """Return (class, carry_bike). A bike that does not fit stays locked at the station:
    Cambio cars return to their station, so the bike is there on the way back."""
    ok = [c for c in station.classes if c.seats >= profile.party_size]
    if not ok:
        return None
    if profile.bike == "cargo_bike":
        fits = [c for c in ok if c.cargo_bike]
    elif profile.bike == "bike":
        fits = [c for c in ok if c.bike]
    else:
        return ok[0], False
    return (fits[0], True) if fits else (ok[0], False)


def _estimate_leg(a: Place, b: Place, start: datetime, profile: Profile, bike: bool) -> Leg:
    dist = haversine_m(a.lat, a.lon, b.lat, b.lon) * _DETOUR
    dur = int(dist / (_BIKE_MPS if bike else _WALK_MPS))
    return Leg(
        mode="BIKE" if bike else "WALK", category="bike" if bike else "walk",
        start=start, end=start + timedelta(seconds=dur), duration_s=dur, distance_m=dist,
        from_place=a, to_place=b, carries_bike=bike, bike_kind=profile.bike if bike else None,
        geometry=[[a.lat, a.lon], [b.lat, b.lon]],
        provider_note="Estimated from straight-line distance x1.3, not routed",
    )


async def _car_share(client, cambio, o, d, when, arrive_by, profile) -> tuple[list[Option], str | None]:
    near = await cambio.nearby(o.lat, o.lon, CAR_RADIUS_M)
    by_id = {s.id: s for s in await cambio.stations()}
    chosen = None
    for hit in near:  # nearest first
        st = by_id[hit["id"]]
        pick = _pick_class(st, profile) if st.vehicle_count > 0 else None
        if pick:
            chosen = (st, *pick)
            break
    if not chosen:
        return [], (
            f"No Cambio station within {CAR_RADIUS_M / 1000:.0f} km of the start has a car with "
            f"at least {profile.party_size} seats ({len(near)} station(s) in range). "
            "Seat counts and load sizes per class are assumptions, see cambio.CLASS_PROFILES."
        )
    st, cls, carry = chosen
    station = Place(st.name, st.lat, st.lon)
    use_bike = profile.bike in ("bike", "cargo_bike")
    walk_s = _estimate_leg(o, station, when, profile, use_bike).duration_s
    t = when if arrive_by else when + timedelta(seconds=walk_s)
    res = await client.plan(station, d, t, arrive_by, transit=False, direct_modes="CAR",
                            max_direct_s=_CAR_MAX_DIRECT_S)
    if not res.direct:
        return [], "No car route from the Cambio station to the destination."
    car = res.direct[0][0]
    # Car routing has no timetable: pin the leg to the requested time instead of trusting the echo.
    car_start = when - timedelta(seconds=car.duration_s) if arrive_by else when + timedelta(seconds=walk_s)
    car.start, car.end = car_start, car_start + timedelta(seconds=car.duration_s)
    car.from_place = station
    car.provider_note = f"{_STATION_NOTE} ({st.name}, class {cls.name})"
    if use_bike and carry:
        car.carries_bike, car.bike_kind = True, profile.bike
    elif use_bike:
        car.provider_note += (f". The {profile.bike.replace('_', ' ')} does not fit this class: "
                              "lock it at the station and take it when you return the car")
    access = _estimate_leg(o, station, car.start - timedelta(seconds=walk_s), profile, use_bike)
    legs = [access, car]
    opt = _make_option("car_share", legs, profile)
    if use_bike and not carry:
        opt.summary = opt.summary.rstrip(".") + ", bike stays at the station."
    return [opt], None


async def plan_trip_result(
    session: aiohttp.ClientSession, origin: str | Place | tuple[float, float],
    destination: str | Place | tuple[float, float], when: datetime, arrive_by: bool = False,
    profile: Profile | str = "alone", contact: str | None = None,
) -> TripResult:
    profile = PROFILES[profile] if isinstance(profile, str) else profile
    when = when.replace(tzinfo=BERLIN) if when.tzinfo is None else when
    client = TransitousClient(session, contact)
    o, d = await asyncio.gather(_resolve(client, origin), _resolve(client, destination))

    has_bike = profile.bike != "none"
    tasks: dict[str, object] = {"transit": _transit(client, o, d, when, arrive_by, profile)}
    if has_bike:
        tasks["bike"] = _bike(client, o, d, when, arrive_by, profile)
    if profile.bike in ("bike", "cargo_bike"):
        tasks["bike_transit"] = _bike_transit(client, o, d, when, arrive_by, profile)
    trip_m = haversine_m(o.lat, o.lon, d.lat, d.lon)
    if trip_m >= CAR_MIN_TRIP_M:
        tasks["car_share"] = _car_share(client, CambioClient(session, contact), o, d, when, arrive_by, profile)

    results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    options: list[Option] = []
    notes: list[str] = []
    for name, res in zip(tasks, results):
        if isinstance(res, (TransitousError, aiohttp.ClientError, asyncio.TimeoutError)):
            notes.append(f"{name}: failed ({res})")
        elif isinstance(res, BaseException):
            raise res
        elif name == "car_share":
            opts, reason = res
            options += opts
            if reason:
                notes.append(f"car_share: {reason}")
        else:
            if not res:
                notes.append(f"{name}: no connection found")
            options += res

    for opt in options:
        # lower is better; a violation outweighs any time difference, transfers only break ties
        offset = (when - opt.start) if arrive_by else (opt.end - when)
        opt.score = (1e9 if opt.violations else 0.0) + offset.total_seconds() + opt.transfers / 1000
    options.sort(key=lambda x: x.score)
    seen: set = set()  # MOTIS returns the same trip more than once when pages overlap
    options = [o for o in options if (k := (o.strategy, o.summary, o.start)) not in seen and not seen.add(k)]
    per: dict[str, int] = {}  # the best few per strategy keep an LLM response readable
    capped = []
    for opt in options:
        per[opt.strategy] = per.get(opt.strategy, 0) + 1
        if per[opt.strategy] <= MAX_PER_STRATEGY:
            capped.append(opt)
    options = capped
    if trip_m < CAR_MIN_TRIP_M:
        notes.append(f"car_share: skipped, trip under {CAR_MIN_TRIP_M / 1000:.0f} km")
    for i, opt in enumerate(options, 1):
        opt.id = f"{opt.strategy}-{i}"
    return TripResult(options, o, d, notes)


async def plan_trip(session, origin, destination, when, arrive_by=False, profile="alone",
                    contact=None) -> list[Option]:
    return (await plan_trip_result(session, origin, destination, when, arrive_by, profile, contact)).options
