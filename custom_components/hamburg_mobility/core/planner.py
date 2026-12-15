"""Trip planner: runs the relevant strategies concurrently and ranks the options."""
from __future__ import annotations

import asyncio
import copy
import dataclasses
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import aiohttp

from .cambio import CLASS_PROFILES, _UNKNOWN_CLASS, CambioClient, CambioStation, VehicleClass
from .cambio_account import CambioAccount, CambioError, Proposal
from .db_booking import attach_db_booking, closest_station
from .gbfs import GbfsStation
from .geo import haversine_m
from .google import GoogleClient, GoogleError
from .models import TRANSIT_CATEGORIES, PROFILES, BikeBattery, Leg, Option, Place, Profile, RuleResult, _Serializable
from .rules import BERLIN, check_battery, check_option
from .transitous import TransitousClient, TransitousError

_LOGGER = logging.getLogger(__name__)
_GOOGLE_NOTE = "Google Routes, with traffic"
CAR_RADIUS_M = 3000
# Below this straight-line distance, booking, unlocking and parking cost more than the drive saves.
CAR_MIN_TRIP_M = 5000
MAX_OPTIONS = 4
BIKE_ONLY_MAX_S = 90 * 60
# The user's mode preference (bike > train/bus > car), as minutes added to the arrival offset.
_MODE_PENALTY_S = {"bike": 0, "bike_transit": 5 * 60, "transit": 5 * 60, "stadtrad_transit": 5 * 60, "bike_park": 5 * 60, "car_share": 15 * 60}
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
_CITY_M = 20_000
_MOTORWAY_MPS = 25.0  # 90 km/h average including breaks
_CAR_URBAN_MPS = 25 / 3.6  # estimate for the unrouted drive station -> home
_HOME_STOP_S = 5 * 60  # loading the family and the seat
# Secured, day-bookable Radstationen; every other rail stop is treated as free racks.
_BIKE_HUBS = (("Hauptbahnhof", 320), ("Hbf", 320), ("Kellinghusenstraße", 145), ("Altona", 115))
_HUB_BONUS_S = 5 * 60
_SHORT_BIKE_M = 1200  # an own-bike leg this short is walked when no StadtRAD stations fit
T_ZERO = datetime(2000, 1, 1, tzinfo=BERLIN)
_STATION_NOTE = "Cambio is station-based: the car returns to this station"
STADTRAD_ORIGIN_M = 1000  # max walk to the StadtRAD station where the ride starts
MAX_RIDE_ROUTES = 4  # Transitous bike-route calls per plan, for the shown options only
STADTRAD_CAMBIO_M = 500  # max distance from the drop-off station to the Cambio station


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
    if place.startswith("place:"):  # a Google place id picked in the panel
        hit = None
        if google:
            try:
                hit = await google.place_details(place[6:])
            except GoogleError as err:
                _LOGGER.warning("Google place details failed: %s", err)
        if not hit:
            raise ValueError(f"Place {place!r} could not be resolved" + ("" if google else " (needs a Google key)"))
        return hit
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
            parts.append(f"{'StadtRAD' if leg.bike_kind == 'stadtrad' else 'bike'} "
                         f"{_fmt_dist(leg.distance_m)} to {to}")
        elif leg.category == "car" and leg.provider_note == PICKUP_NOTE:
            parts.append(f"{PICKUP_NOTE} {round(leg.duration_s / 60)} min")
        elif leg.category == "car" and leg.provider_note == RENTAL_NOTE:
            parts.append(f"{RENTAL_NOTE.lower()} {_fmt_dist(leg.distance_m)} to {to}")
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


# Modes the user can switch off. Transitous reports AKN lines as REGIONAL_RAIL, so that mode stays
# unless both "rapid" and "train" go; the leg filter drops what is left of the excluded kind.
EXCLUDE_IDS = ("bike", "cargo_bike", "stadtrad", "rapid", "bus", "train", "ferry", "car_share")
_EXCLUDE_MODES = {
    "rapid": {"SUBWAY", "SUBURBAN"}, "bus": {"BUS"}, "ferry": {"FERRY"},
    "train": {"REGIONAL_FAST_RAIL", "RAIL", "HIGHSPEED_RAIL", "LONG_DISTANCE", "NIGHT_RAIL", "TRAM"},
}
_EXCLUDE_CATEGORIES = {
    "rapid": {"u_bahn", "s_bahn", "a_bahn"}, "bus": {"bus"}, "ferry": {"ferry"},
    "train": {"regional_rail", "long_distance", "other_transit"}, "car_share": {"car"},
}
_ALL_TRANSIT_MODES = ("SUBWAY,SUBURBAN,BUS,TRAM,FERRY,REGIONAL_RAIL,REGIONAL_FAST_RAIL,RAIL,"
                      "HIGHSPEED_RAIL,LONG_DISTANCE,NIGHT_RAIL")


def _transit_modes(exclude: frozenset, base: str | None) -> str | None:
    """The Transitous transitModes left after the exclusions: None = server default, "" = nothing left."""
    if not exclude & _EXCLUDE_MODES.keys():
        return base
    drop = set().union(*(_EXCLUDE_MODES[e] for e in exclude if e in _EXCLUDE_MODES))
    if {"rapid", "train"} <= exclude:
        drop.add("REGIONAL_RAIL")
    return ",".join(m for m in (base or _ALL_TRANSIT_MODES).split(",") if m not in drop)


def _excluded(opt: Option, exclude: frozenset) -> bool:
    cats = set().union(*(_EXCLUDE_CATEGORIES.get(e, set()) for e in exclude))
    return any(l.category in cats or (l.category == "bike" and l.bike_kind in exclude) for l in opt.legs)


# With modes switched off, the first or last stretch is often walked; Transitous caps it at 15 min by default.
_RESTRICTED_WALK_S = 30 * 60


LONG_TRIP_M = 50_000  # rural ends of a long trip need longer walks than the server default
_BIKE_PARK_PRE_S = 30 * 60


async def _transit(client, o, d, when, arrive_by, profile, modes=None) -> list[Option]:
    long = haversine_m(o.lat, o.lon, d.lat, d.lon) > LONG_TRIP_M
    res = await client.plan(o, d, when, arrive_by, transit_modes=modes,
                            max_prepost_s=_RESTRICTED_WALK_S if modes or long else None)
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


async def _bike_transit(client, o, d, when, arrive_by, profile, modes=_BIKE_TRANSIT_MODES) -> list[Option]:
    res = await client.plan(o, d, when, arrive_by, pre_modes="BIKE", post_modes="BIKE",
                            max_prepost_s=_BIKE_MAX_PREPOST_S, transit_modes=modes)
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


def _nearest(stations: list[GbfsStation], p: Place, max_m: float, ok, skip: str | None = None):
    hits = [(haversine_m(p.lat, p.lon, s.lat, s.lon), s) for s in stations if s.id != skip and ok(s)]
    hits = [h for h in hits if h[0] <= max_m]
    return min(hits, key=lambda h: h[0])[1] if hits else None


def _stadtrad_option(o: Place, station: Place, direct: Option, stations: list[GbfsStation],
                     profile: Profile, car_note: str, when: datetime, arrive_by: bool) -> Option | None:
    """The same trip with a StadtRAD to the Cambio station, so no own bike stays locked there."""
    a = _nearest(stations, o, STADTRAD_ORIGIN_M,
                 lambda s: s.vehicles_available is not None and s.vehicles_available >= profile.adults)
    b = a and _nearest(stations, station, STADTRAD_CAMBIO_M,
                       lambda s: s.docks_available is None or s.docks_available >= profile.adults, a.id)
    if not a or not b:
        return None
    pa, pb = Place(a.name, a.lat, a.lon), Place(b.name, b.lat, b.lon)
    car = copy.deepcopy(direct.legs[-1])
    car.provider_note = car_note  # without the locked-bike hint
    # Chained backwards from the car so its start (the booking) stays the same.
    walk2 = _estimate_leg(pb, station, car.start, profile, False)
    ride = _estimate_leg(pa, pb, car.start, profile, True)
    walk1 = _estimate_leg(o, pa, car.start, profile, False)
    t = car.start
    for leg in (walk2, ride, walk1):
        _shift(leg, t - timedelta(seconds=leg.duration_s))
        t = leg.start
    ride.carries_bike, ride.bike_kind = False, "stadtrad"
    ride.provider_note = "StadtRAD must be returned to a station; availability not checked"
    legs = [walk1, ride, walk2, car]
    if not arrive_by and walk1.start < when:  # a departure query never starts early: the car starts later
        late = when - walk1.start
        legs = [_shift(l, l.start + late) for l in legs]
    opt = _make_option("car_share", legs, profile)
    opt.variant, opt.availability = "stadtrad", direct.availability
    return opt


def _ride_chain(a: Place, b: Place, stations: list[GbfsStation], profile: Profile,
                a_m: float, b_m: float) -> list[Leg] | None:
    """walk, StadtRAD ride, walk from a to b (unplaced in time): bikes near a, docks near b."""
    sa = _nearest(stations, a, a_m,
                  lambda s: s.vehicles_available is not None and s.vehicles_available >= profile.adults)
    sb = sa and _nearest(stations, b, b_m,
                         lambda s: s.docks_available is None or s.docks_available >= profile.adults, sa.id)
    if not sa or not sb:
        return None
    pa, pb = Place(sa.name, sa.lat, sa.lon), Place(sb.name, sb.lat, sb.lon)
    ride = _estimate_leg(pa, pb, T_ZERO, profile, True)
    ride.carries_bike, ride.bike_kind, ride.provider_note = False, "stadtrad", None
    return [_estimate_leg(a, pa, T_ZERO, profile, False), ride, _estimate_leg(pb, b, T_ZERO, profile, False)]


def _bike_parking(stop: str) -> dict:
    for key, secured in _BIKE_HUBS:
        if key in stop:
            return {"stop": stop, "secured": secured, "bookable_daily": True}
    return {"stop": stop, "secured": None, "bookable_daily": False}


async def _bike_park(client, o, d, when, arrive_by, profile, modes) -> list[Option]:
    """Ride to the first stop, lock the bike(s) there, travel on without them (buses are fine)."""
    res = await client.plan(o, d, when, arrive_by, pre_modes="BIKE", post_modes="WALK",
                            max_prepost_s=_BIKE_PARK_PRE_S, transit_modes=modes)
    out = []
    for legs in res.itineraries:
        if len(legs) < 2 or legs[0].category != "bike" or not _has_transit(legs) \
                or any(l.category == "bike" for l in legs[1:]):
            continue
        for l in legs:
            l.carries_bike, l.bike_kind = False, None
        legs[0].bike_kind = profile.bike  # ridden, then locked at the first stop
        if (not arrive_by and legs[0].start < when) or (arrive_by and legs[-1].end > when):
            continue
        opt = _make_option("bike_park", legs, profile)
        opt.bike_parking = _bike_parking(legs[1].from_place.name)
        out.append(opt)
    return out


def _stadtrad_transit_option(bt: Option, stations: list[GbfsStation], profile: Profile,
                             when: datetime, arrive_by: bool) -> Option | None:
    """The own-bike legs around the rail ride become walk, StadtRAD, walk. None if a side has no stations
    and its bike leg is too long to walk."""
    legs = copy.deepcopy(bt.legs)
    first, last = legs[0].category == "bike", legs[-1].category == "bike"
    mid = legs[1 if first else 0: len(legs) - 1 if last else len(legs)]
    if not mid or any(l.category == "bike" for l in mid):
        return None
    for l in mid:
        l.carries_bike, l.bike_kind = False, None

    def side(leg: Leg, a_m: float, b_m: float) -> list[Leg] | None:
        a, b = leg.from_place, leg.to_place
        if chain := _ride_chain(a, b, stations, profile, a_m, b_m):
            return chain
        if haversine_m(a.lat, a.lon, b.lat, b.lon) * _DETOUR < _SHORT_BIKE_M:
            return [_estimate_leg(a, b, T_ZERO, profile, False)]
        return None

    pre = side(legs[0], STADTRAD_ORIGIN_M, STADTRAD_CAMBIO_M) if first else []
    post = side(legs[-1], STADTRAD_CAMBIO_M, STADTRAD_ORIGIN_M) if last else []
    if pre is None or post is None:
        return None
    t = mid[0].start
    for l in reversed(pre):
        _shift(l, t - timedelta(seconds=l.duration_s))
        t = l.start
    t = mid[-1].end
    for l in post:
        _shift(l, t)
        t = l.end
    new = pre + mid + post
    if (not arrive_by and new[0].start < when) or (arrive_by and new[-1].end > when):
        return None
    return _make_option("stadtrad_transit", new, profile)


async def _car_share(client, cambio, account, o, d, when, arrive_by, profile,
                     return_at, google=None, stadtrad=None) -> tuple[list[Option], str | None]:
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
        base_note = car.provider_note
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
        if stadtrad and variant == "direct" and profile.children == 0 and profile.bike == "bike" and not carry:
            if sib := _stadtrad_option(o, station, opt, stadtrad, profile, base_note, when, arrive_by):
                options.append(sib)
    return options, note


async def _car_in_hand(client: TransitousClient, google: GoogleClient | None, o: Place, d: Place,
                       when: datetime, profile: Profile) -> list[Option]:
    """The Cambio car kept from the previous stop: only the drive from here, no station."""
    car = await _google_car_leg(google, o, d, when)
    if car is None:
        res = await client.plan(o, d, when, False, transit=False, direct_modes="CAR",
                                max_direct_s=_CAR_MAX_DIRECT_S)
        if not res.direct:
            return []
        car = res.direct[0][0]
    _shift(car, when)
    car.provider_note = "The same Cambio car, parked at the stop"
    opt = _make_option("car_share", [car], profile)
    opt.variant = "direct"
    return [opt]


async def _plan_segment(session, client, google, contact, cambio, o: Place, d: Place, when: datetime,
                        arrive_by: bool, profile: Profile, return_at, stadtrad, first: bool,
                        exclude: frozenset = frozenset()) -> tuple[list[Option], list[str]]:
    """Every option of one origin-destination pair, before the top-four selection."""
    has_bike = profile.bike != "none"
    tasks: dict[str, object] = {}
    if (modes := _transit_modes(exclude, None)) != "":
        tasks["transit"] = _transit(client, o, d, when, arrive_by, profile, modes)
    if has_bike:
        tasks["bike"] = _bike(client, o, d, when, arrive_by, profile)
    if profile.bike in ("bike", "cargo_bike") and (bt := _transit_modes(exclude, _BIKE_TRANSIT_MODES)) != "":
        tasks["bike_transit"] = _bike_transit(client, o, d, when, arrive_by, profile, bt)
    if profile.bike in ("bike", "cargo_bike") and (pm := _transit_modes(exclude, None)) != "":
        tasks["bike_park"] = _bike_park(client, o, d, when, arrive_by, profile, pm)
    if "car_share" in exclude:
        pass
    elif first:
        if haversine_m(o.lat, o.lon, d.lat, d.lon) >= CAR_MIN_TRIP_M:
            tasks["car_share"] = _car_share(client, CambioClient(session, contact), cambio, o, d, when,
                                            arrive_by, profile, return_at, google, stadtrad)
    else:  # a car from the first segment goes on from here
        tasks["car_share"] = _car_in_hand(client, google, o, d, when, profile)

    results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    options: list[Option] = []
    notes: list[str] = []
    for name, res in zip(tasks, results):
        if isinstance(res, (TransitousError, aiohttp.ClientError, asyncio.TimeoutError)):
            notes.append(f"{name}: failed ({res})")
        elif isinstance(res, BaseException):
            raise res
        elif name == "car_share" and first:
            opts, reason = res
            options += opts
            if reason:
                notes.append(f"car_share: {reason}")
        else:
            if not res:
                notes.append(f"{name}: no connection found")
            options += res

    if stadtrad and profile.bike == "bike" and profile.children == 0:
        options += [s for x in options if x.strategy == "bike_transit"
                    if (s := _stadtrad_transit_option(x, stadtrad, profile, when, arrive_by))]


    seen: set = set()  # MOTIS returns the same trip more than once when pages overlap
    options = [x for x in options if (k := (x.strategy, x.summary, x.start)) not in seen and not seen.add(k)]
    if _two_bikes(profile):
        options = _second_adult(options, profile, exclude, stadtrad, o, d)
    if exclude:  # safety net: the requests above already leave excluded modes out
        options = [x for x in options if not _excluded(x, exclude)]
    return options, notes


_RACK_M = 500  # StadtRAD station radius for the second adult


def _two_bikes(profile: Profile) -> bool:
    """Two adults with children ride the cargo bike and the normal bike."""
    return profile.bike == "cargo_bike" and profile.bikes_count >= 2


def _rack_pair(stations: list[GbfsStation] | None, a: Place, b: Place) -> dict[str, str] | None:
    sa = _nearest(stations or [], a, _RACK_M, lambda s: s.vehicles_available is not None and s.vehicles_available >= 1)
    sb = sa and _nearest(stations or [], b, _RACK_M, lambda s: s.docks_available is None or s.docks_available >= 1, sa.id)
    return {"from": sa.name, "to": sb.name} if sa and sb else None


def _second_adult(options: list[Option], profile: Profile, exclude: frozenset,
                  stadtrad: list[GbfsStation] | None, o: Place, d: Place) -> list[Option]:
    """Cargo-bike options also move the second adult: the normal bike, or a StadtRAD if "bike" is excluded.
    The second adult's walks to the stations are not modelled."""
    out = []
    for opt in options:
        legs = opt.legs
        by_bike = {"bike": (o, d), "bike_park": (o, legs[1].from_place if len(legs) > 1 else None)}.get(opt.strategy)
        if opt.strategy == "car_share" and legs[0].category == "bike" and opt.variant == "seat_by_bike":
            by_bike = (o, legs[0].to_place)
        if opt.strategy == "car_share" and opt.variant == "pickup" and legs[0].category == "bike":
            opt.bikes = ["cargo_bike"]  # one adult fetches the car; the other bike stays out of it
        if not by_bike or by_bike[1] is None:
            out.append(opt)
            continue
        if "bike" not in exclude:
            opt.bikes = ["cargo_bike", "bike"]
        elif pair := _rack_pair(stadtrad, *by_bike):
            opt.bikes, opt.stadtrad_for_second_adult = ["cargo_bike", "stadtrad"], pair
        else:
            continue  # no second bike for the other adult
        out.append(opt)
    return out


MAX_VIA = 2
_UNTIMED = {"bike", "car_share"}  # no timetable: a later segment can start whenever the stop is left


def _bike_left(opt: Option) -> bool:
    """The own bike stays locked somewhere on this segment."""
    if opt.strategy == "bike_park":
        return True
    car = opt.legs[-1]
    return (opt.strategy == "car_share" and opt.legs[0].category == "bike" and opt.legs[0].bike_kind == "bike"
            and car.category == "car" and not car.carries_bike)


def _uses_own_bike(opt: Option) -> bool:
    return any(l.category == "bike" and l.bike_kind in ("bike", "cargo_bike") for l in opt.legs)


def _combine(a: Option, b: Option, via: Place, stay_s: int) -> Option | None:
    """a, a stay at `via`, then b. None if b cannot start after the stay or reuses a locked own bike."""
    if a.strategy != b.strategy or (_bike_left(a) and (_uses_own_bike(b) or _bike_left(b))):
        return None
    b = copy.deepcopy(b)
    ready = a.end + timedelta(seconds=stay_s)
    if b.start < ready:
        if b.strategy not in _UNTIMED:
            return None
        late = ready - b.start
        for l in b.legs:
            _shift(l, l.start + late)
    stay = Leg(mode="STAY", category="stay", start=a.end, end=b.legs[0].start,
               duration_s=int((b.legs[0].start - a.end).total_seconds()), distance_m=0.0,
               from_place=via, to_place=via)
    legs = copy.deepcopy(a.legs) + [stay] + b.legs
    offset = len(a.legs) + 1
    shifted = lambda rs: [RuleResult(r.rule_id, r.severity,  # noqa: E731
                                     None if r.leg_index is None else r.leg_index + offset, r.message)
                          for r in rs]
    start, end = legs[0].start, legs[-1].end
    return Option(
        id="", strategy=a.strategy, legs=legs, start=start, end=end,
        duration_s=int((end - start).total_seconds()),
        transfers=max(sum(1 for l in legs if l.category in TRANSIT_CATEGORIES) - 1, 0),
        violations=a.violations + shifted(b.violations), warnings=a.warnings + shifted(b.warnings),
        summary=f"{a.summary} · {b.summary}", availability=a.availability, variant=a.variant,
        bike_parking=a.bike_parking)


async def plan_trip_result(
    session: aiohttp.ClientSession, origin: str | Place | tuple[float, float],
    destination: str | Place | tuple[float, float], when: datetime, arrive_by: bool = False,
    profile: Profile | str = "alone", contact: str | None = None,
    return_at: datetime | None = None, cambio: CambioAccount | None = None,
    google_key: str | None = None, max_options: int | None = MAX_OPTIONS,
    return_leave_at: datetime | None = None, stadtrad: list[GbfsStation] | None = None,
    via: list[str | Place | tuple[float, float]] | None = None, stay_min: list[int] | None = None,
    exclude: list[str] | None = None, bike_battery: BikeBattery | None = None,
) -> TripResult:
    """max_options=None returns every option, rule breakers ranked last (used by tests of the strategies).
    via: up to two stops, stay_min the minutes spent at each. With arrive_by the arrival time applies to the
    first stop; the later segments depart from there."""
    via, stay_min = via or [], list(stay_min or [])
    if unknown := sorted(set(exclude or []) - set(EXCLUDE_IDS)):
        raise ValueError(f"Unknown mode {', '.join(unknown)}; valid: {', '.join(EXCLUDE_IDS)}")
    ex = frozenset(exclude or [])
    if len(via) > MAX_VIA:
        raise ValueError(f"At most {MAX_VIA} stops are supported")
    if len(stay_min) > len(via) or any(m < 0 for m in stay_min):
        raise ValueError("stay_min needs one non-negative number per stop")
    stay_min += [0] * (len(via) - len(stay_min))
    profile = PROFILES[profile] if isinstance(profile, str) else profile
    when = when.replace(tzinfo=BERLIN) if when.tzinfo is None else when
    if return_at is not None and return_at.tzinfo is None:
        return_at = return_at.replace(tzinfo=BERLIN)
    if profile.bike in ex:  # "bike", "cargo_bike" or "stadtrad" is also the profile's bike kind
        profile = dataclasses.replace(profile, bike="none", bikes_count=0)  # walk access, no bike strategies
    if "stadtrad" in ex:
        stadtrad = None
    client = TransitousClient(session, contact)
    google = GoogleClient(session, google_key) if google_key else None
    o, d, *stops = await asyncio.gather(_resolve(client, origin, google), _resolve(client, destination, google),
                                        *(_resolve(client, v, google) for v in via))
    if return_at is None and return_leave_at is not None:
        return_at = _cambio_return(return_leave_at, o, d)

    points = [o, *stops, d]
    options, notes = await _plan_segment(session, client, google, contact, cambio, points[0], points[1], when,
                                         arrive_by, profile, return_at, stadtrad, True, ex)
    for n, stay in enumerate(stay_min, 1):
        if not options:
            break
        seg_from = min(x.end for x in options) + timedelta(minutes=stay)
        nxt, seg_notes = await _plan_segment(session, client, google, contact, cambio, points[n], points[n + 1],
                                             seg_from, False, profile, None, stadtrad, False, ex)
        notes += [f"stop {n}: {t}" for t in seg_notes]
        nxt.sort(key=lambda x: x.start)
        combined = []
        for a in options:
            for b in nxt:
                if c := _combine(a, b, points[n], stay * 60):
                    combined.append(c)
                    break
        options = combined
        if not options:
            notes.append(f"stop {n}: no matching connection after the stay")
    if not via and _unrouted(options, notes):
        options, notes = await _plan_snapped(
            client, session, google, contact, cambio, o, d, when, arrive_by, profile, stadtrad, ex, options, notes)
    by_end = arrive_by and not via  # with stops the trip is ranked by its final arrival
    if haversine_m(o.lat, o.lon, d.lat, d.lon) > LONG_TRIP_M and "car_share" not in ex:
        options += await _extra_options(options, profile, d, google, when, arrive_by)
    options = _select(options, when, by_end, notes, max_options)
    if any(_is_ride(l) for x in options for l in x.legs if not _has_stay(x)):
        options = await _route_stadtrad(client, options, when, by_end)
    if haversine_m(o.lat, o.lon, points[1].lat, points[1].lon) < CAR_MIN_TRIP_M:
        notes.append(f"car_share: skipped, trip under {CAR_MIN_TRIP_M / 1000:.0f} km")
    for i, opt in enumerate(options, 1):
        opt.id = f"{opt.strategy}-{i}"
        opt.warnings += check_battery(opt, bike_battery)
    await attach_db_booking(options, profile.adults)
    return TripResult(options, o, d, notes, return_at)


SNAP_MAX_M = 1500  # farthest point a place may be moved to for routing
SNAP_WALK_MIN_M = 50  # closer than this, the move needs no walk leg


def _unrouted(options: list[Option], notes: list[str]) -> bool:
    """Only the car found something (or nothing): MOTIS may not have been able to snap an end to a street."""
    return not any(x.strategy != "car_share" for x in options) and any(n.endswith(": no connection found") for n in notes)


async def _snap(client: TransitousClient, p: Place) -> Place | None:
    try:
        stop, other = await client.reverse_geocode(p.lat, p.lon)
    except (TransitousError, aiohttp.ClientError, asyncio.TimeoutError):
        stop = other = None
    if stop is None:  # a railway station has transit; a nearby apron or shop may not
        st = await asyncio.get_running_loop().run_in_executor(None, closest_station, p.lat, p.lon, SNAP_MAX_M)
        stop = Place(*st) if st else None
    hits = [h for h in (stop, other) if h and haversine_m(p.lat, p.lon, h.lat, h.lon) <= SNAP_MAX_M]
    return hits[0] if hits else None


async def _plan_snapped(client, session, google, contact, cambio, o: Place, d: Place, when: datetime,
                        arrive_by: bool, profile: Profile, stadtrad, ex: frozenset, options: list[Option],
                        notes: list[str]) -> tuple[list[Option], list[str]]:
    """Re-plan once with the destination (then also the origin) moved to the nearest routable point, plus an
    estimated walk to the real place. Costs reverse-geocode and plan calls only when nothing was found."""
    d2 = await _snap(client, d)
    o2 = None
    for with_origin in (False, True):
        if with_origin:
            if (o2 := await _snap(client, o)) is None:
                break
        elif d2 is None:
            continue
        po, pd = (o2 if with_origin else None) or o, d2 or d
        walk_o = haversine_m(o.lat, o.lon, po.lat, po.lon) * _DETOUR / _WALK_MPS
        walk_d = haversine_m(pd.lat, pd.lon, d.lat, d.lon) * _DETOUR / _WALK_MPS
        shifted = when - timedelta(seconds=walk_d) if arrive_by else when + timedelta(seconds=walk_o)
        new, _ = await _plan_segment(session, client, google, contact, cambio, po, pd, shifted, arrive_by,
                                     profile, None, stadtrad, True, ex | {"car_share"})
        if not new:
            continue
        out = [x for x in options if x.strategy == "car_share"]
        for x in new:
            legs = list(x.legs)
            if haversine_m(pd.lat, pd.lon, d.lat, d.lon) >= SNAP_WALK_MIN_M:
                legs.append(_estimate_leg(pd, d, legs[-1].end, profile, False))
            if haversine_m(o.lat, o.lon, po.lat, po.lon) >= SNAP_WALK_MIN_M:
                w = _estimate_leg(o, po, legs[0].start, profile, False)
                legs.insert(0, _shift(w, legs[0].start - timedelta(seconds=w.duration_s)))
            r = _make_option(x.strategy, legs, profile)
            out.append(dataclasses.replace(x, legs=legs, start=r.start, end=r.end, duration_s=r.duration_s,
                                           summary=r.summary, violations=r.violations, warnings=r.warnings))
        found = {x.strategy for x in new}
        kept = [n for n in notes if not (n.endswith(": no connection found") and n.split(":")[0] in found)]
        if pd is not d:
            kept.append(f"Destination moved to {pd.name} for routing")
        if po is not o:
            kept.append(f"Origin moved to {po.name} for routing")
        return out, kept
    return options, notes


PICKUP_NOTE = "Pick up?"
RENTAL_NOTE = "Rental car"
_PICKUP_WAIT_S = 5 * 60
_RENTAL_WAIT_S = 15 * 60
_TAIL_MIN_S = 15 * 60
_RENTAL_WALK_MPS = 1.25
MAX_EXTRA_ROUTES = 2  # Google drives per kind (pick-up, rental) and plan
MAX_RENTAL_SEARCHES = 2


class _Drives:
    """Car legs for the extra options: Google at most `limit` times, once per start and end, else an estimate."""

    def __init__(self, google: GoogleClient | None, limit: int = MAX_EXTRA_ROUTES) -> None:
        self._google, self._limit, self._calls, self._cache = google, limit, 0, {}

    async def leg(self, a: Place, b: Place, start: datetime, note: str) -> Leg:
        key = (a.name, b.name)
        if key not in self._cache:
            route = None
            if self._google and self._calls < self._limit:
                self._calls += 1
                route = await _google_car_leg(self._google, a, b, start)
            self._cache[key] = route
        if route := self._cache[key]:
            car = _shift(copy.deepcopy(route), start)
        else:
            dist = haversine_m(a.lat, a.lon, b.lat, b.lon) * _DETOUR
            near = min(dist, _CITY_M)
            dur = int(near / _CAR_MPS + (dist - near) / _MOTORWAY_MPS)
            car = Leg(mode="CAR", category="car", start=start, end=start + timedelta(seconds=dur), duration_s=dur,
                      distance_m=dist, from_place=a, to_place=b, geometry=[[a.lat, a.lon], [b.lat, b.lon]])
        car.provider_note = note
        return car


def _train_stops(opt: Option) -> list[int]:
    """Indexes of the last long-distance or regional rail leg and of the long-distance leg before it."""
    rail = [i for i, l in enumerate(opt.legs) if l.category in ("long_distance", "regional_rail")]
    if not rail:
        return []
    last = rail[-1]
    prev = [i for i in rail[:-1] if opt.legs[i].category == "long_distance"]
    return [last, *prev[-1:]]


def _extra(opt: Option, legs: list[Leg], profile: Profile, **fields) -> Option:
    new = _make_option(opt.strategy, legs, profile)
    new.variant, new.availability, new.bike_parking = opt.variant, opt.availability, opt.bike_parking
    new.bikes, new.stadtrad_for_second_adult = opt.bikes, opt.stadtrad_for_second_adult
    for k, v in fields.items():
        setattr(new, k, v)
    return new


async def _extra_options(options: list[Option], profile: Profile, d: Place, google: GoogleClient | None,
                         when: datetime, arrive_by: bool) -> list[Option]:
    """Long trips with a rural end: a pick-up car instead of the tail after the last long-distance train,
    and rental cars near that stop or the one before it."""
    cands = [(o, [i for i in _train_stops(o)]) for o in options
             if not any(l.category in ("car", "stay") for l in o.legs)]
    cands = [(o, idx) for o, idx in cands if idx]
    pick, rent = _Drives(google), _Drives(google)
    rentals: dict[str, list[Place]] = {}
    searches = 0
    if google:  # last stops first: they matter most when the budget is short
        stops = [o.legs[i].to_place for rank in (0, 1) for o, idx in cands if len(idx) > rank for i in [idx[rank]]]
        for st in stops:
            if st.name in rentals or searches >= MAX_RENTAL_SEARCHES:
                continue
            searches += 1
            try:
                rentals[st.name] = await google.car_rentals_near(st.lat, st.lon)
            except GoogleError as err:
                _LOGGER.warning("Google nearby search failed: %s", err)
                rentals[st.name] = []
    out: list[Option] = []
    for o, idx in cands:
        for rank, i in enumerate(idx):
            train = o.legs[i]
            if (o.legs[-1].end - train.end).total_seconds() <= _TAIL_MIN_S:
                continue
            head, stop = copy.deepcopy(o.legs[: i + 1]), train.to_place
            # pick-up at the last train stop and at the long-distance stop before it
            car = await pick.leg(stop, d, train.end + timedelta(seconds=_PICKUP_WAIT_S), PICKUP_NOTE)
            out.append(_extra(o, [*head, car], profile, speculative=True))
            if rentals.get(stop.name):
                hit = min(rentals[stop.name], key=lambda p: haversine_m(stop.lat, stop.lon, p.lat, p.lon))
                walk = _estimate_leg(stop, hit, train.end, profile, False)
                walk.duration_s = int(walk.distance_m / _RENTAL_WALK_MPS)
                walk.end = walk.start + timedelta(seconds=walk.duration_s)
                car = await rent.leg(hit, d, walk.end + timedelta(seconds=_RENTAL_WAIT_S), RENTAL_NOTE)
                legs = [*head, walk, car]
                opt = _extra(o, legs, profile, rental={"station": stop.name, "name": hit.name})
                if profile.children:
                    opt.warnings.append(RuleResult("rental_child_seats", "warning", len(legs) - 1,
                                                   "Child seats needed for the rental car."))
                out.append(opt)
    return [x for x in out if not (arrive_by and x.end > when) and not (not arrive_by and x.start < when)]


def _has_stay(opt: Option) -> bool:
    return any(l.category == "stay" for l in opt.legs)


def _is_ride(leg: Leg) -> bool:
    return leg.category == "bike" and leg.bike_kind == "stadtrad" and not leg.carries_bike


async def _route_ride(client: TransitousClient, leg: Leg) -> Leg | None:
    try:
        res = await client.plan(leg.from_place, leg.to_place, leg.start, transit=False, direct_modes="BIKE",
                                max_direct_s=_BIKE_MAX_DIRECT_S)
    except (TransitousError, aiohttp.ClientError, asyncio.TimeoutError):
        return None  # the estimate stays
    return next((l for legs in res.direct[:1] for l in legs if l.category == "bike"), None)


def _rechain(opt: Option, when: datetime, arrive_by: bool) -> Option | None:
    """Re-place the access legs around the fixed anchor (car or transit legs); None if the option
    now breaks the time window and cannot be shifted."""
    legs = opt.legs
    fixed = [i for i, l in enumerate(legs) if l.category != "walk" and not _is_ride(l)]
    a, b = fixed[0], fixed[-1]
    t = legs[a].start
    for l in reversed(legs[:a]):
        _shift(l, t - timedelta(seconds=l.duration_s))
        t = l.start
    t = legs[b].end
    for l in legs[b + 1:]:
        _shift(l, t)
        t = l.end
    if not arrive_by and legs[0].start < when:
        if opt.strategy != "car_share":  # transit legs have fixed times
            return None
        late = when - legs[0].start
        for l in legs:
            _shift(l, l.start + late)
    if arrive_by and legs[-1].end > when:
        return None
    opt.start, opt.end = legs[0].start, legs[-1].end
    opt.duration_s = int((opt.end - opt.start).total_seconds())
    opt.summary = _summary(legs, opt.duration_s, opt.transfers)
    return opt


async def _route_stadtrad(client: TransitousClient, options: list[Option], when: datetime,
                          arrive_by: bool) -> list[Option]:
    """Replace the estimated StadtRAD rides of the shown options by cycle routes."""
    keys: dict[tuple, Leg] = {}
    for opt in options:  # trips with stops keep estimated rides: re-chaining across a stay is not supported
        for leg in opt.legs:
            if _is_ride(leg) and not _has_stay(opt):
                keys.setdefault((leg.from_place.name, leg.to_place.name), leg)
    todo = list(keys.items())[:MAX_RIDE_ROUTES]
    routed = dict(zip((k for k, _ in todo), await asyncio.gather(*(_route_ride(client, l) for _, l in todo))))
    out = []
    for opt in options:
        rides = [l for l in opt.legs if _is_ride(l)] if not _has_stay(opt) else []
        done = False
        for leg in rides:
            if r := routed.get((leg.from_place.name, leg.to_place.name)):
                leg.geometry, leg.distance_m, leg.duration_s = r.geometry, r.distance_m, r.duration_s
                leg.end = leg.start + timedelta(seconds=leg.duration_s)
                done = True
        if done:
            opt = _rechain(opt, when, arrive_by)
        if opt:
            out.append(opt)
    return out


def _cambio_return(leave: datetime, o: Place, d: Place) -> datetime:
    """The car must be back at the station: leave time + estimated drive back + 15 min, up to the quarter hour."""
    leave = leave.replace(tzinfo=BERLIN) if leave.tzinfo is None else leave
    road_m = haversine_m(o.lat, o.lon, d.lat, d.lon) * _DETOUR
    city_m = min(road_m, _CITY_M)  # beyond the city the drive back is mostly motorway
    back = leave + timedelta(seconds=city_m / _CAR_MPS + (road_m - city_m) / _MOTORWAY_MPS + 15 * 60)
    q = back.replace(second=0, microsecond=0)
    return q + timedelta(minutes=(-q.minute) % 15) if q < back or q.minute % 15 else q


def _route_key(o: Option) -> tuple:
    return (o.strategy, o.variant, o.speculative, tuple((l.category, l.line, l.from_place.name, l.to_place.name) for l in o.legs))


def _select(options: list[Option], when: datetime, arrive_by: bool, notes: list[str],
            max_options: int | None = MAX_OPTIONS) -> list[Option]:
    """The best MAX_OPTIONS: always the fastest, a bike-only trip if it takes at most 90 min,
    the rest by preference score. Options that break a rule are dropped (counted in notes)."""
    def offset(o: Option) -> float:  # lower = arrives earlier (or leaves later for arrive-by)
        return ((when - o.start) if arrive_by else (o.end - when)).total_seconds()

    for o in options:
        legs = sum(1 for leg in o.legs if leg.duration_s >= _SHORT_LEG_S and leg.category != "stay")
        mode = "car_share" if o.speculative or o.rental else o.strategy
        o.score = offset(o) + _MODE_PENALTY_S.get(mode, 0) + _LEG_PENALTY_S * max(0, legs - 1)
        if o.bike_parking and o.bike_parking["secured"]:
            o.score -= _HUB_BONUS_S
    broken = [o for o in options if o.violations]
    valid = sorted((o for o in options if not o.violations), key=lambda o: o.score)
    if max_options is not None:  # one place per route: keep its earliest departure (latest for arrive-by)
        best: dict[tuple, Option] = {}
        for o in valid:
            k = _route_key(o)
            if k not in best or (o.start > best[k].start if arrive_by else o.start < best[k].start):
                best[k] = o
        valid = [o for o in valid if best[_route_key(o)] is o]
    if max_options is None:
        return valid + sorted(broken, key=lambda o: o.score)
    if broken:
        notes.append(f"{len(broken)} option(s) dropped because they break a rule "
                     f"({', '.join(sorted({v.rule_id for o in broken for v in o.violations}))})")
    if not valid:
        return []
    # Pick-up and rental options are extras: slot 5 and 6, never part of the top four.
    pickups = [o for o in valid if o.speculative]
    first = pickups[:1]
    # Also the pick-up with the least driving, if it is at another station.
    if pickups and (near := min(pickups, key=lambda o: o.legs[-1].duration_s)).legs[-1].from_place.name \
            != first[0].legs[-1].from_place.name:
        first.append(near)
    extras = [*first, next((o for o in valid if o.rental), None)]
    extras = [e for e in extras if e]
    valid = [o for o in valid if not o.speculative and not o.rental]
    if not valid:
        return extras
    picked = [min(valid, key=offset)]
    bike = [o for o in valid if o.strategy == "bike" and o.duration_s <= BIKE_ONLY_MAX_S]
    if bike and bike[0] not in picked:
        picked.append(bike[0])
    for o in valid:
        if len(picked) >= max_options:
            break
        if o not in picked:
            picked.append(o)
    # A picked option that locks the own bike brings its StadtRAD variant.
    keep = [picked[0], *bike[:1]]
    for p in list(picked):
        sib = next((s for s in valid if s.variant == "stadtrad" and s.strategy == p.strategy
                    and p.variant == "direct" and s.legs[-1].start == p.legs[-1].start
                    and s.legs[-1].to_place == p.legs[-1].to_place), None)
        if not sib or sib in picked:
            continue
        keep.append(p)
        if len(picked) >= max_options:
            drop = [x for x in picked if x not in keep]
            if not drop:
                continue
            picked.remove(max(drop, key=lambda x: x.score))
        picked.append(sib)
        keep.append(sib)
    best = min(offset(o) for o in valid)
    front = sorted((e for e in extras if offset(e) < best), key=offset)  # an extra that beats every plain option
    return front + sorted(picked, key=lambda o: o.score) + [e for e in extras if e not in front]


async def plan_trip(session, origin, destination, when, arrive_by=False, profile="alone",
                    contact=None, return_at=None, cambio=None, google_key=None) -> list[Option]:
    return (await plan_trip_result(session, origin, destination, when, arrive_by, profile, contact,
                                   return_at, cambio, google_key)).options
