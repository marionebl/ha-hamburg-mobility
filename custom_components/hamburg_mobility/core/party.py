"""Household members and the travel Profile built from who travels."""
from __future__ import annotations

import re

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


_ZONE_KEY = re.compile(r"zone\.[a-z0-9_]+")
_TYPE_KEY = re.compile(r"type:[a-z0-9_]+")


def parse_party_rules(raw: str | None, names: list[str]) -> list[tuple[str, list[str]]]:
    """'key=Name+Name, key=Name' to [(key, [names])]. key is a zone entity id or 'type:<google place type>'; the names must be
    party members (matched ignoring case, returned as configured). Raises ValueError whose text is an error code."""
    known = {n.lower(): n for n in names}
    rules: list[tuple[str, list[str]]] = []
    for part in (raw or "").split(","):
        if not part.strip():
            continue
        key, sep, rest = (x.strip() for x in part.partition("="))
        if not sep:
            raise ValueError("invalid_rule_format")
        key = key.lower()
        if not (_ZONE_KEY.fullmatch(key) or _TYPE_KEY.fullmatch(key)):
            raise ValueError("invalid_rule_key")
        who = [w.strip() for w in rest.split("+") if w.strip()]
        if not who:
            raise ValueError("invalid_rule_format")
        if any(w.lower() not in known for w in who):
            raise ValueError("unknown_rule_member")
        if key in (k for k, _ in rules):
            raise ValueError("duplicate_rule_key")
        rules.append((key, list(dict.fromkeys(known[w.lower()] for w in who))))
    return rules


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
    # A seat child rides in the cargo bike; a booster child fits the normal bike. A second adult brings the normal bike.
    bike = "cargo_bike" if seat_children else "bike"
    count = adults
    return Profile("custom", adults, booster_children, seat_children, bike, count)
