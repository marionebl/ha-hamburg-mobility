"""Small geometry helpers."""
from __future__ import annotations

import math


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def decode_polyline(encoded: str, precision: int) -> list[list[float]]:
    """Decode a Google-encoded polyline into [[lat, lon], ...].

    MOTIS states the precision per leg (6 for v2+ endpoints), so it is a
    parameter rather than a constant.
    """
    factor = 10**precision
    coords: list[list[float]] = []
    index = lat = lon = 0
    while index < len(encoded):
        for axis in (0, 1):
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == 0:
                lat += delta
            else:
                lon += delta
        coords.append([lat / factor, lon / factor])
    return coords


def encode_polyline(points: list[list[float]], precision: int = 5) -> str:
    """Google encoded polyline; the inverse of decode_polyline."""
    factor = 10**precision
    out: list[str] = []
    prev = [0, 0]
    for pt in points:
        for axis in (0, 1):
            cur = round(pt[axis] * factor)
            delta, prev[axis] = cur - prev[axis], cur
            v = ~(delta << 1) if delta < 0 else delta << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
    return "".join(out)


def _xy(p: list[float], lat0: float) -> tuple[float, float]:
    # local equirectangular metres: accurate enough for a few-km leg
    return p[1] * 111320.0 * math.cos(math.radians(lat0)), p[0] * 110540.0


def simplify(points: list[list[float]], tolerance_m: float) -> list[list[float]]:
    """Douglas-Peucker (iterative, so long legs cannot hit the recursion limit); first and last point are kept."""
    n = len(points)
    if n < 3:
        return [list(p) for p in points]
    lat0 = points[0][0]
    xy = [_xy(p, lat0) for p in points]
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        ax, ay = xy[lo]
        dx, dy = xy[hi][0] - ax, xy[hi][1] - ay
        seg2 = dx * dx + dy * dy
        far, far_d = -1, tolerance_m
        for i in range(lo + 1, hi):
            px, py = xy[i][0] - ax, xy[i][1] - ay
            t = 0.0 if seg2 == 0 else max(0.0, min(1.0, (px * dx + py * dy) / seg2))
            d = math.hypot(px - t * dx, py - t * dy)
            if d > far_d:
                far, far_d = i, d
        if far >= 0:
            keep[far] = True
            stack += [(lo, far), (far, hi)]
    return [list(p) for p, k in zip(points, keep) if k]


def compact_geometry(points: list[list[float]], tolerance_m: float = 8.0) -> list[list[float]]:
    """Drop consecutive duplicates, then simplify; a leg that is only duplicates keeps both ends."""
    dedup = [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]
    if len(dedup) == 1 and len(points) > 1:
        dedup.append(dedup[0])
    return simplify(dedup, tolerance_m)
