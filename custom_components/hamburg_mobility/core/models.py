"""Plain dataclasses shared by all core modules. No homeassistant imports."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

# Leg categories used by the rule engine (derived from MOTIS modes, see transitous.py).
TRANSIT_CATEGORIES = frozenset(
    {"u_bahn", "s_bahn", "a_bahn", "bus", "ferry", "regional_rail", "long_distance", "other_transit"}
)

Severity = Literal["violation", "warning"]
BikeKind = Literal["bike", "cargo_bike", "stadtrad"]


def _plain(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


class _Serializable:
    def to_dict(self) -> dict[str, Any]:
        return _plain(dataclasses.asdict(self))  # type: ignore[call-overload]


@dataclass
class Place(_Serializable):
    name: str
    lat: float
    lon: float


@dataclass
class Leg(_Serializable):
    mode: str  # MOTIS mode, e.g. WALK, BIKE, CAR, SUBURBAN
    category: str  # walk|bike|car|u_bahn|s_bahn|a_bahn|bus|ferry|regional_rail|long_distance|other_transit
    start: datetime
    end: datetime
    duration_s: int
    distance_m: float
    from_place: Place
    to_place: Place
    line: str | None = None
    headsign: str | None = None
    carries_bike: bool = False
    bike_kind: str | None = None  # bike | cargo_bike | stadtrad, set when carries_bike
    geometry: list[list[float]] = field(default_factory=list)  # [[lat, lon], ...]
    provider_note: str | None = None
    route_color: str | None = None  # hex without '#', from the feed; None when the agency gives none
    route_text_color: str | None = None
    stops: int | None = None  # stops ridden, excluding the boarding stop (transit only)


@dataclass
class RuleResult(_Serializable):
    rule_id: str
    severity: Severity
    leg_index: int | None
    message: str


@dataclass
class Option(_Serializable):
    id: str
    strategy: str  # transit | bike | bike_transit | car_share
    legs: list[Leg]
    start: datetime
    end: datetime
    duration_s: int
    transfers: int
    violations: list[RuleResult] = field(default_factory=list)
    warnings: list[RuleResult] = field(default_factory=list)
    summary: str = ""
    score: float = 0.0  # lower is better
    availability: dict[str, Any] | None = None  # car_share only: Cambio availability check
    variant: str | None = None  # car_share only: direct | seat_by_bike | pickup
    bike_parking: dict[str, Any] | None = None  # bike_park only: stop, secured spaces, bookable_daily
    bikes: list[str] | None = None  # cargo-bike parties: the bikes that ride, e.g. [cargo_bike, bike]
    stadtrad_for_second_adult: dict[str, str] | None = None  # {"from": station, "to": station}
    speculative: bool = False  # the tail after the last long-distance train is replaced by a pick-up car
    rental: dict[str, str] | None = None  # {"station": ..., "name": ...}: a rental car near a train stop
    db_booking: dict[str, str] | None = None  # {"url", "from", "to", "departure"}: bahn.de search for the DB train part


@dataclass
class BikeBattery(_Serializable):
    """Last known charge of the cargo bike, with its age: the sensor is unknown while the bike is away."""
    soc: float  # percent
    age_s: int
    range_km: float  # distance one full charge lasts when loaded


@dataclass
class Departure(_Serializable):
    line: str | None
    headsign: str | None
    mode: str
    category: str
    departure: datetime
    scheduled_departure: datetime
    real_time: bool
    track: str | None


@dataclass
class Profile(_Serializable):
    name: str
    adults: int
    booster_children: int  # old enough for a booster seat
    seat_children: int  # need a child seat of their own
    bike: Literal["none", "bike", "cargo_bike", "stadtrad"]
    bikes_count: int

    @property
    def children(self) -> int:
        return self.booster_children + self.seat_children

    @property
    def party_size(self) -> int:
        return self.adults + self.children

    @property
    def own_seats_needed(self) -> int:
        # Every Cambio car brings one booster seat; any further child needs the family's own seat.
        return self.seat_children + max(0, self.booster_children - 1)


PROFILES: dict[str, Profile] = {
    "alone": Profile("alone", 1, 0, 0, "bike", 1),
    "adult_child": Profile("adult_child", 1, 1, 0, "bike", 1),
    "adult_two_children": Profile("adult_two_children", 1, 1, 1, "cargo_bike", 1),
    "two_adults": Profile("two_adults", 2, 0, 0, "bike", 2),
    "family": Profile("family", 2, 1, 1, "cargo_bike", 2)  # cargo bike and the normal bike,
}
