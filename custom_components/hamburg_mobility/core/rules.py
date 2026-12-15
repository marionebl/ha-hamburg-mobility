"""HVV bike rules (Gemeinschaftstarif Teil A, section 11, valid from 2026-01-01)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import holidays

from .models import TRANSIT_CATEGORIES, BikeBattery, Leg, Option, Profile, RuleResult

BERLIN = ZoneInfo("Europe/Berlin")

# Hamburg summer school holidays, inclusive dates.
# Source: kalenderpedia.de, quoting Behoerde fuer Schule und Berufsbildung.
# Years after 2028 are unknown, so they are treated as not exempt.
SUMMER_HOLIDAYS_HH = (
    (date(2026, 7, 9), date(2026, 8, 19)),
    (date(2027, 7, 1), date(2027, 8, 11)),
    (date(2028, 7, 3), date(2028, 8, 11)),
)

# Restricted windows on U-/S-/A-Bahn, Mon-Fri. Start inclusive, end exclusive.
RESTRICTED_WINDOWS = ((time(6, 0), time(9, 0)), (time(16, 0), time(18, 0)))
WINDOW_TEXT = "Mon-Fri 06:00-09:00 and 16:00-18:00"
RESTRICTED_CATEGORIES = frozenset({"u_bahn", "s_bahn", "a_bahn"})
CATEGORY_LABEL = {"u_bahn": "U-Bahn", "s_bahn": "S-Bahn", "a_bahn": "A-Bahn (AKN)"}


@lru_cache(maxsize=8)
def _hh_holidays(year: int):
    return holidays.country_holidays("DE", subdiv="HH", years=year)


def _exempt_reason(d: date) -> str | None:
    if d.weekday() >= 5:
        return "weekend"
    if (d.month, d.day) in ((12, 24), (12, 31)):
        return "24 Dec / 31 Dec are exempt"
    name = _hh_holidays(d.year).get(d)
    if name:
        return f"public holiday in Hamburg ({name})"
    for first, last in SUMMER_HOLIDAYS_HH:
        if first <= d <= last:
            return "Hamburg summer school holidays"
    return None


def _as_berlin(dt: datetime) -> datetime:
    return dt.replace(tzinfo=BERLIN) if dt.tzinfo is None else dt.astimezone(BERLIN)


def _overlap(start: datetime, end: datetime) -> tuple[bool, str]:
    """Does [start, end) overlap a restricted window? Returns (hit, reason)."""
    start, end = _as_berlin(start), _as_berlin(end)
    end = max(end, start + timedelta(microseconds=1))  # a point in time still counts
    reasons: list[str] = []
    d = start.date()
    while d <= end.date():
        exempt = _exempt_reason(d)
        if exempt:
            reasons.append(f"{d.isoformat()}: {exempt}")
        else:
            for w_start, w_end in RESTRICTED_WINDOWS:
                ws = datetime.combine(d, w_start, BERLIN)
                we = datetime.combine(d, w_end, BERLIN)
                if start < we and end > ws:
                    return True, f"{WINDOW_TEXT} applies on {d.isoformat()}"
            reasons.append(f"{d.isoformat()}: outside the restricted hours")
        d += timedelta(days=1)
    return False, "; ".join(reasons)


def is_bike_restricted(dt: datetime) -> tuple[bool, str]:
    """Are bikes banned on U-/S-/A-Bahn at this instant? Returns (restricted, reason)."""
    return _overlap(dt, dt)


def check_option(option: Option, profile: Profile) -> tuple[list[RuleResult], list[RuleResult]]:
    violations: list[RuleResult] = []
    warnings: list[RuleResult] = []

    def add(severity: str, rule_id: str, i: int, msg: str) -> None:
        (violations if severity == "violation" else warnings).append(
            RuleResult(rule_id, severity, i, msg)  # type: ignore[arg-type]
        )

    for i, leg in enumerate(option.legs):
        if leg.category not in TRANSIT_CATEGORIES or not leg.carries_bike:
            continue
        label = f"{leg.line or leg.category}"
        kind = leg.bike_kind or profile.bike

        cargo = kind == "cargo_bike"
        if cargo:
            add(
                "violation", "cargo_bike_excluded", i,
                f"Cargo bikes and trailers cannot board trains, buses or ferries ({label}).",
            )

        if leg.category in RESTRICTED_CATEGORIES and not cargo:
            # Waiting on the platform counts, so the window starts when the previous leg ends.
            wait_from = option.legs[i - 1].end if i > 0 else leg.start
            hit, _ = _overlap(min(wait_from, leg.start), leg.end)
            if hit:
                s, e = _as_berlin(leg.start), _as_berlin(leg.end)
                add(
                    "violation", "bike_peak_hours", i,
                    f"Bikes are not allowed on {CATEGORY_LABEL[leg.category]} {label} "
                    f"({WINDOW_TEXT}, incl. waiting on the platform); "
                    f"this leg runs {s:%a %H:%M}-{e:%H:%M}.",
                )
        elif leg.category == "bus" and not cargo:  # cargo already excluded above
            add("violation", "bike_on_bus", i, f"No bikes on buses (user setting); {label} would carry one.")
        elif leg.category == "regional_rail":
            add("warning", "regional_rail_fahrradkarte", i,
                f"A hvv Fahrradkarte may be needed on {label}.")
        elif leg.category == "ferry":
            add("warning", "ferry_marked_spots", i,
                f"Bikes only at marked spots on the ferry {label}.")
        elif leg.category == "long_distance":
            add("warning", "long_distance_reservation", i,
                f"Bike needs a reservation on long-distance trains ({label}).")
    return violations, warnings


BATTERY_RESERVE_PCT = 20  # less than this left at the end counts as cutting it close


def _ago(age_s: int) -> str:
    return f"{round(age_s / 60)} min ago" if age_s < 7200 else f"{round(age_s / 3600)} h ago"


def check_battery(option: Option, battery: BikeBattery | None) -> list[RuleResult]:
    """Warn when the charge may not carry the cargo bike through the rides of this option (one way)."""
    if battery is None:
        return []
    ridden = [(i, l) for i, l in enumerate(option.legs) if l.category == "bike" and l.bike_kind == "cargo_bike"]
    km = sum(l.distance_m for _, l in ridden) / 1000
    if not ridden or km <= 0:
        return []
    need = km / battery.range_km * 100
    left = battery.soc - need
    seen = f"Maki battery {battery.soc:.0f} % (seen {_ago(battery.age_s)})"
    if left < 0:
        msg = f"{seen} may not last {km:.1f} km: it needs about {need:.0f} %."
        rule = "cargo_battery_insufficient"
    elif left < BATTERY_RESERVE_PCT:
        msg = f"{seen} is cutting it close for {km:.1f} km: about {left:.0f} % left on arrival."
        rule = "cargo_battery_tight"
    else:
        return []
    return [RuleResult(rule, "warning", ridden[0][0], msg)]
