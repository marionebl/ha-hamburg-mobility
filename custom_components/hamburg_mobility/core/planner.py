"""Trip planner: runs the relevant strategies concurrently and ranks the options."""
from __future__ import annotations

import asyncio
import copy
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import aiohttp

from .cambio import CLASS_PROFILES, _UNKNOWN_CLASS, CambioClient, CambioStation, VehicleClass
from .cambio_account import CambioAccount, CambioError, Proposal
from .geo import haversine_m
from .google import GoogleClient, GoogleError
from .models import TRANSIT_CATEGORIES, PROFILES, Leg, Option, Place, Profile, RuleResult, _Serializable
from .rules import BERLIN, check_option
from .transitous import TransitousClient, TransitousError

_LOGGER = logging.getLogger(__name__)
_GOOGLE_NOTE = "Google Routes, with traffic"
CAR_RADIUS_M = 3000
# Below this straight-line distance, booking, unlocking and parking cost more than the drive saves.
CAR_MIN_TRIP_M = 5000
MAX_OPTIONS = 4
BIKE_ONLY_MAX_S = 90 * 60
# The user's mode preference (bike > train/bus > car), as minutes added to the arrival offset.
_MODE_PENALTY_S = {"bike": 0, "bike_transit": 5 * 60, "transit": 5 * 60, "car_share": 15 * 60}
_LEG_PENALTY_S = 4 * 60  # per extra leg: fewer legs are preferred
_SHORT_LEG_S = 120  # walks under 2 min (platform changes) do not count as a leg
# Access legs to the car station are estimated, not routed: this keeps a trip at
# 4 Transitous plan calls (transit, bike, bike_transit, car).
_DETOUR = 1.3
_WALK_MPS, _BIKE_MPS = 1.3, 4.0
_BIKE_MAX_DIRECT_S = 2 * 3600
_BIKE_MAX_PREPOST_S = 30 * 60  # server default is 15 min
_CAR_MAX_DIRECT_S = 4 * 3600  # server default (30 min) drops coast trips
# Only places the Cambio booking window for arrive_by, where the drive is not routed yet (about 40 km/h).
_CAR_MPS = 11.0
_CAR_URBAN_MPS = 25 / 3.6  # estimate for the unrouted drive station -> home
_HOME_STOP_S = 5 * 60  # loading the family and the seat
_STATION_NOTE = "Cambio is station-based: the car returns to this station"


@dataclass
class TripResult(_Serializable):
    options: list[Option]
    origin: Place
    destination: Place
    notes: list[str] = field(default_factory=list)  # why a strategy gave nothing, errors
    cambio_return_at: datetime | None = None  # end of the Cambio window that was checked


async def _resolve(client: TransitousClient, place: str | Place | tuple[float, float],
                   google: GoogleClient | None = None) -> Place:
    if isinstance(place, Place):
        return place
    if isinstance(place, tuple):
        return Place(f"{place[0]:.5f},{place[1]:.5f}", place[0], place[1])
    if google:  # finds businesses and farms the Transitous geocoder misses
        try:
            if hit := await google.search_place(place):
                return hit
        except GoogleError as err:
            _LOGGER.warning("Google Places failed, using the Transitous geocoder: %s", err)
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


def _fmt_dur(s: int) -> str:
    m = round(s / 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min"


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


# The user does not take bikes on buses (HVV would allow it), so bike trips use rail and ferry only.
_BIKE_TRANSIT_MODES = ("SUBWAY,SUBURBAN,TRAM,FERRY,REGIONAL_RAIL,REGIONAL_FAST_RAIL,RAIL,"
                       "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL")


async def _bike_transit(client, o, d, when, arrive_by, profile) -> list[Option]:
    res = await client.plan(o, d, when, arrive_by, pre_modes="BIKE", post_modes="BIKE",
                            max_prepost_s=_BIKE_MAX_PREPOST_S, transit_modes=_BIKE_TRANSIT_MODES)
    out = []
    for legs in res.itineraries:
        if _has_transit(legs):
            _mark_bike(legs, profile, {"bike"} | TRANSIT_CATEGORIES)
            out.append(_make_option("bike_transit", legs, profile))
    if profile.bike == "cargo_bike":  # always violates; one example makes that visible
        out.sort(key=lambda x: x.end)
        out = out[:1]
    return out


def pick_class(classes: list[VehicleClass], profile: Profile) -> tuple[VehicleClass, bool] | None:
    """Return (class, carry_bike). A bike that does not fit stays locked at the station:
    Cambio cars return to their station, so the bike is there on the way back."""
    ok = [c for c in classes if c.seats >= profile.party_size]
    if not ok:
        return None
    if profile.bike == "cargo_bike":
        fits = [c for c in ok if c.cargo_bike]
    elif profile.bike == "bike":
        fits = [c for c in ok if c.bike]
    else:
        return ok[0], False
    return (fits[0], True) if fits else (ok[0], False)


def _pick_class(station: CambioStation, profile: Profile) -> tuple[VehicleClass, bool] | None:
    return pick_class(station.classes, profile)


def _carries_bike(profile: Profile, class_name: str | None) -> bool:
    p = CLASS_PROFILES.get(class_name or "", _UNKNOWN_CLASS)
    return p.cargo_bike if profile.bike == "cargo_bike" else p.bike if profile.bike == "bike" else False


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


def _estimate_car_leg(a: Place, b: Place, start: datetime) -> Leg:
    # No extra Transitous call: the plan-call budget is spent, so the short drive is estimated.
    dist = haversine_m(a.lat, a.lon, b.lat, b.lon) * _DETOUR
    dur = int(dist / _CAR_URBAN_MPS)
    return Leg(
        mode="CAR", category="car", start=start, end=start + timedelta(seconds=dur), duration_s=dur,
        distance_m=dist, from_place=a, to_place=b, geometry=[[a.lat, a.lon], [b.lat, b.lon]],
        provider_note="Estimated from straight-line distance x1.3 at 25 km/h, not routed",
    )


async def _google_car_leg(google: GoogleClient | None, a: Place, b: Place, depart: datetime) -> Leg | None:
    """A traffic-aware drive from Google, or None (no key, no route, error) so the caller falls back."""
    if google is None:
        return None
    try:
        route = await google.drive(a, b, depart)
    except GoogleError as err:
        _LOGGER.warning("Google Routes failed, using the fallback: %s", err)
        return None
    if route is None:
        return None
    return Leg(
        mode="CAR", category="car", start=depart, end=depart + timedelta(seconds=route.duration_s),
        duration_s=route.duration_s, distance_m=route.distance_m, from_place=a, to_place=b,
        geometry=route.geometry, provider_note=_GOOGLE_NOTE)


def _shift(leg: Leg, start: datetime) -> Leg:
    leg.start, leg.end = start, start + timedelta(seconds=leg.duration_s)
    return leg


def _hhmm(dt: datetime) -> str:
    return dt.astimezone(BERLIN).strftime("%H:%M")


async def _availability(account: CambioAccount, o: Place, d: Place, when: datetime, arrive_by: bool,
                        profile: Profile, st: CambioStation, cls: VehicleClass, return_at: datetime,
                        ) -> tuple[Proposal | None, dict, str | None]:
    """Ask Cambio for a car of class `cls` around the origin from pickup until `return_at`."""
    use_bike = profile.bike in ("bike", "cargo_bike")
    if arrive_by:
        pickup = when - timedelta(seconds=haversine_m(o.lat, o.lon, d.lat, d.lon) * _DETOUR / _CAR_MPS)
    else:
        pickup = when + timedelta(seconds=_estimate_leg(o, Place(st.name, st.lat, st.lon), when, profile,
                                                        use_bike).duration_s)
    if cls.id is None:
        return None, {"checked": False, "reason": "Cambio class id unknown"}, None
    if return_at <= pickup:
        return None, {"checked": False, "reason": "return_at is not after the car pickup"}, \
            "return_at is not after the car pickup time, availability not checked"
    try:
        proposals = await account.check_availability(cls.id, pickup, return_at, center=(o.lat, o.lon))
    except CambioError as err:  # keep the static option, but say it is unchecked
        reason = f"Cambio availability check failed: {err}"
        return None, {"checked": False, "reason": reason}, reason
    near = [(haversine_m(o.lat, o.lon, p.lat, p.lon), p) for p in proposals
            if p.lat is not None and p.lon is not None and (p.requested_class or p.class_id == cls.id)]
    near = [(m, p) for m, p in near if m <= CAR_RADIUS_M]
    if not near:
        return None, {"checked": True, "available": False}, (
            f"No Cambio car of class {cls.name} is free within {CAR_RADIUS_M / 1000:.0f} km "
            f"between {_hhmm(pickup)} and {_hhmm(return_at)}.")
    _, best = min(near, key=lambda x: (not x[1].requested_period, x[0], x[1].begin))
    avail = {"checked": True, "proposal_id": best.id, "station": best.station_name,
             "class": best.class_name, "begin": best.begin.isoformat(), "end": best.end.isoformat()}
    return best, avail, None  # a shifted window is used as offered: _car_share moves the trip


async def _car_share(client, cambio, account, o, d, when, arrive_by, profile,
                     return_at, google=None) -> tuple[list[Option], str | None]:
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
    station, cls_name = Place(st.name, st.lat, st.lon), cls.name
    use_bike = profile.bike in ("bike", "cargo_bike")
    availability: dict = {"checked": False, "reason": "no Cambio account configured"}
    note, best = None, None
    if account is not None and return_at is None:
        availability = {"checked": False, "reason": "give return_at to check Cambio availability"}
    elif account is not None:
        best, availability, note = await _availability(account, o, d, when, arrive_by, profile, st, cls,
                                                       return_at)
        if availability.get("checked") and not best:
            return [], note  # checked, and no car is free
        if best:
            station = Place(best.station_name or st.name, best.lat, best.lon)
            cls_name, carry = best.class_name or cls.name, _carries_bike(profile, best.class_name)
    need_seat = profile.own_seats_needed > 0
    variants = ["direct"] if not need_seat else (
        (["seat_by_bike"] if profile.bike == "cargo_bike" else []) + (["pickup"] if profile.adults >= 1 else []))
    if not variants:  # never offer a car without a child seat
        return [], "No way to bring the own child seat to a Cambio car for this party."
    walk_s = _estimate_leg(o, station, when, profile, use_bike).duration_s
    if best and not best.requested_period and not arrive_by and when + timedelta(seconds=walk_s) < best.begin:
        when = best.begin - timedelta(seconds=walk_s)  # the next window Cambio offers: start later
    # The pickup variant drives from home, so plan the car from the origin (the station is always within
    # CAR_RADIUS_M); seat_by_bike reuses that route. One CAR call either way keeps the trip at 4 calls.
    plan_from = o if "pickup" in variants else station
    # Google: at most 2 Routes calls (station -> home, start -> destination) and no Transitous CAR call.
    # Without Google the drive home is estimated and Transitous routes the main car leg.
    home_route = None
    if "pickup" in variants:
        est_home = _estimate_car_leg(station, o, when)
        home_route = await _google_car_leg(google, station, o, when - timedelta(seconds=est_home.duration_s + walk_s)
                                           if arrive_by else when + timedelta(seconds=walk_s))
    home_s = int((home_route or _estimate_car_leg(station, o, when)).duration_s) if "pickup" in variants else 0
    lead_s = walk_s + (home_s + _HOME_STOP_S if "pickup" in variants else 0)
    t = when if arrive_by else when + timedelta(seconds=lead_s)
    route = None
    if google:
        # arrivalTime is not available for DRIVE: depart one estimated drive before the arrival.
        est_s = haversine_m(plan_from.lat, plan_from.lon, d.lat, d.lon) * _DETOUR / _CAR_MPS
        route = await _google_car_leg(google, plan_from, d, t - timedelta(seconds=est_s) if arrive_by else t)
    if route is None:
        res = await client.plan(plan_from, d, t, arrive_by, transit=False, direct_modes="CAR",
                                max_direct_s=_CAR_MAX_DIRECT_S)
        if not res.direct:
            return [], "No car route from the Cambio station to the destination."
        route = res.direct[0][0]
    options = []
    for variant in variants:
        car = copy.deepcopy(route)
        pickup = variant == "pickup"
        # Car routing has no timetable: pin the leg to the requested time instead of trusting the echo.
        lead = walk_s + (home_s + _HOME_STOP_S if pickup else 0)
        car_start = when - timedelta(seconds=car.duration_s) if arrive_by else when + timedelta(seconds=lead)
        car.start, car.end = car_start, car_start + timedelta(seconds=car.duration_s)
        car.from_place = o if pickup else station
        car.provider_note = f"{_STATION_NOTE} ({station.name}, class {cls_name})"
        if route.provider_note == _GOOGLE_NOTE:
            car.provider_note += f". {_GOOGLE_NOTE}"
        if use_bike and carry:
            car.carries_bike, car.bike_kind = True, profile.bike
        elif use_bike:
            car.provider_note += (f". The {profile.bike.replace('_', ' ')} does not fit this class: "
                                  "lock it at the station and take it when you return the car")
        if variant == "seat_by_bike":
            car.provider_note += ". Bring the own child seat in the cargo bike"
            if not carry:
                car.provider_note += "; the cargo bike stays at the station"
            car.provider_note += (". Car route planned from the start, not the station"
                                  if "pickup" in variants else "")
        if pickup:
            access = _estimate_leg(o, station, car.start - timedelta(seconds=walk_s + home_s + _HOME_STOP_S),
                                   profile, use_bike and profile.bike != "stadtrad")
            home = (_shift(copy.deepcopy(home_route), access.end) if home_route
                    else _estimate_car_leg(station, o, access.end))
            home.provider_note += f". {_STATION_NOTE}. One adult only; the family and the own child seat wait at home"
            car.provider_note += f". {_HOME_STOP_S // 60} min stop at home to load the family and the child seat"
            legs = [access, home, car]
        else:
            legs = [_estimate_leg(o, station, car.start - timedelta(seconds=walk_s), profile, use_bike), car]
        opt = _make_option("car_share", legs, profile)
        opt.variant, opt.availability = variant, availability
        if pickup:
            a = legs[0]
            how = "bikes" if a.category == "bike" else "walks"
            opt.summary = (f"One adult {how} {_fmt_dist(a.distance_m)} to {station.name} and drives home; "
                           f"then drive {_fmt_dist(car.distance_m)} with everyone. "
                           f"{_fmt_dur(opt.duration_s)}.")
        elif variant == "seat_by_bike":
            opt.summary = opt.summary.rstrip(".") + ", own child seat in the cargo bike."
        if use_bike and not carry and variant != "pickup":
            opt.summary = opt.summary.rstrip(".") + ", bike stays at the station."
        options.append(opt)
    return options, note


async def plan_trip_result(
    session: aiohttp.ClientSession, origin: str | Place | tuple[float, float],
    destination: str | Place | tuple[float, float], when: datetime, arrive_by: bool = False,
    profile: Profile | str = "alone", contact: str | None = None,
    return_at: datetime | None = None, cambio: CambioAccount | None = None,
    google_key: str | None = None, max_options: int | None = MAX_OPTIONS,
    return_leave_at: datetime | None = None,
) -> TripResult:
    """max_options=None returns every option, rule breakers ranked last (used by tests of the strategies)."""
    profile = PROFILES[profile] if isinstance(profile, str) else profile
    when = when.replace(tzinfo=BERLIN) if when.tzinfo is None else when
    if return_at is not None and return_at.tzinfo is None:
        return_at = return_at.replace(tzinfo=BERLIN)
    client = TransitousClient(session, contact)
    google = GoogleClient(session, google_key) if google_key else None
    o, d = await asyncio.gather(_resolve(client, origin, google), _resolve(client, destination, google))
    if return_at is None and return_leave_at is not None:
        return_at = _cambio_return(return_leave_at, o, d)

    has_bike = profile.bike != "none"
    tasks: dict[str, object] = {"transit": _transit(client, o, d, when, arrive_by, profile)}
    if has_bike:
        tasks["bike"] = _bike(client, o, d, when, arrive_by, profile)
    if profile.bike in ("bike", "cargo_bike"):
        tasks["bike_transit"] = _bike_transit(client, o, d, when, arrive_by, profile)
    trip_m = haversine_m(o.lat, o.lon, d.lat, d.lon)
    if trip_m >= CAR_MIN_TRIP_M:
        tasks["car_share"] = _car_share(client, CambioClient(session, contact), cambio, o, d, when,
                                        arrive_by, profile, return_at, google)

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

    seen: set = set()  # MOTIS returns the same trip more than once when pages overlap
    options = [o for o in options if (k := (o.strategy, o.summary, o.start)) not in seen and not seen.add(k)]
    options = _select(options, when, arrive_by, notes, max_options)
    if trip_m < CAR_MIN_TRIP_M:
        notes.append(f"car_share: skipped, trip under {CAR_MIN_TRIP_M / 1000:.0f} km")
    for i, opt in enumerate(options, 1):
        opt.id = f"{opt.strategy}-{i}"
    return TripResult(options, o, d, notes, return_at)


def _cambio_return(leave: datetime, o: Place, d: Place) -> datetime:
    """The car must be back at the station: leave time + estimated drive back + 15 min, up to the quarter hour."""
    leave = leave.replace(tzinfo=BERLIN) if leave.tzinfo is None else leave
    back = leave + timedelta(seconds=haversine_m(o.lat, o.lon, d.lat, d.lon) * _DETOUR / _CAR_MPS + 15 * 60)
    q = back.replace(second=0, microsecond=0)
    return q + timedelta(minutes=(-q.minute) % 15) if q < back or q.minute % 15 else q


def _select(options: list[Option], when: datetime, arrive_by: bool, notes: list[str],
            max_options: int | None = MAX_OPTIONS) -> list[Option]:
    """The best MAX_OPTIONS: always the fastest, a bike-only trip if it takes at most 90 min,
    the rest by preference score. Options that break a rule are dropped (counted in notes)."""
    def offset(o: Option) -> float:  # lower = arrives earlier (or leaves later for arrive-by)
        return ((when - o.start) if arrive_by else (o.end - when)).total_seconds()

    for o in options:
        legs = sum(1 for leg in o.legs if leg.duration_s >= _SHORT_LEG_S)
        o.score = offset(o) + _MODE_PENALTY_S.get(o.strategy, 0) + _LEG_PENALTY_S * max(0, legs - 1)
    broken = [o for o in options if o.violations]
    valid = sorted((o for o in options if not o.violations), key=lambda o: o.score)
    if max_options is None:
        return valid + sorted(broken, key=lambda o: o.score)
    if broken:
        notes.append(f"{len(broken)} option(s) dropped because they break a rule "
                     f"({', '.join(sorted({v.rule_id for o in broken for v in o.violations}))})")
    if not valid:
        return []
    picked = [min(valid, key=offset)]
    bike = [o for o in valid if o.strategy == "bike" and o.duration_s <= BIKE_ONLY_MAX_S]
    if bike and bike[0] not in picked:
        picked.append(bike[0])
    for o in valid:
        if len(picked) >= max_options:
            break
        if o not in picked:
            picked.append(o)
    return sorted(picked, key=lambda o: o.score)


async def plan_trip(session, origin, destination, when, arrive_by=False, profile="alone",
                    contact=None, return_at=None, cambio=None, google_key=None) -> list[Option]:
    return (await plan_trip_result(session, origin, destination, when, arrive_by, profile, contact,
                                   return_at, cambio, google_key)).options
