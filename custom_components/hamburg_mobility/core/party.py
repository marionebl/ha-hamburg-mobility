"""Household members and the travel Profile built from who travels."""
from __future__ import annotations

from .models import PROFILES, Profile

KINDS = ("adult", "booster", "seat")  # seat: needs an own child seat; booster: uses the car's booster


ICONS = ("adult-tall", "adult-small", "child", "toddler")  # the panel's standing figures
DEFAULT_ICON = {"adult": "adult-tall", "booster": "child", "seat": "toddler"}


def parse_party(raw: str | None) -> list[tuple[str, str, str]]:
    """'Name=kind[@icon], ...' to [(name, kind, icon)]. Raises ValueError whose text is an error code."""
    members: list[tuple[str, str, str]] = []
    for part in (raw or "").split(","):
        if not part.strip():
            continue
        name, sep, rest = (x.strip() for x in part.partition("="))
        if not sep:
            raise ValueError("invalid_party_format")
        if not name:
            raise ValueError("empty_party_name")
        kind, at, icon = (x.strip() for x in rest.partition("@"))
        if kind not in KINDS:
            raise ValueError("invalid_party_kind")
        if at and icon not in ICONS:
            raise ValueError("invalid_party_icon")
        if name.lower() in (n.lower() for n, _, _ in members):
            raise ValueError("duplicate_party_name")
        members.append((name, kind, icon if at else DEFAULT_ICON[kind]))
    return members


def parse_party_members(raw: str | None) -> list[tuple[str, str]]:
    """'Name=kind[@icon], ...' to [(name, kind)]; the icon only matters for the panel."""
    return [(n, k) for n, k, _ in parse_party(raw)]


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
