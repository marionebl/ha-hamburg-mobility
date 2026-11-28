"""Household members and the travel Profile built from who travels."""
from __future__ import annotations

from .models import PROFILES, Profile

KINDS = ("adult", "booster", "seat")  # seat: needs an own child seat; booster: uses the car's booster


def parse_party_members(raw: str | None) -> list[tuple[str, str]]:
    """'Name=kind, Name=kind' to [(name, kind)]. Raises ValueError whose text is an error code."""
    members: list[tuple[str, str]] = []
    for part in (raw or "").split(","):
        if not part.strip():
            continue
        name, sep, kind = (x.strip() for x in part.partition("="))
        if not sep:
            raise ValueError("invalid_party_format")
        if not name:
            raise ValueError("empty_party_name")
        if kind not in KINDS:
            raise ValueError("invalid_party_kind")
        if name.lower() in (n.lower() for n, _ in members):
            raise ValueError("duplicate_party_name")
        members.append((name, kind))
    return members


def profile_for(adults: int, booster_children: int, seat_children: int) -> Profile:
    """Reuse a named profile when the counts match, so its bike settings stay as they are."""
    if adults < 1:
        raise ValueError("a child cannot travel without an adult")
    counts = (adults, booster_children, seat_children)
    for p in PROFILES.values():
        if (p.adults, p.booster_children, p.seat_children) == counts:
            return p
    children = booster_children + seat_children
    bike = "cargo_bike" if adults >= 2 and children else "bike"
    return Profile("custom", adults, booster_children, seat_children, bike, 1 if children else adults)
