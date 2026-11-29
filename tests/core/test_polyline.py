"""Compact geometry for chat: dedupe, Douglas-Peucker, Google polyline encoding."""
import math

from hm_core.geo import compact_geometry, decode_polyline, encode_polyline, haversine_m, simplify


def test_encoder_matches_google_example():
    pts = [[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]
    assert encode_polyline(pts) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"


def test_encode_decode_roundtrip_with_negative_and_small_deltas():
    pts = [[53.58123, 9.98765], [53.58124, 9.98760], [53.5700, 9.9000]]
    assert decode_polyline(encode_polyline(pts), 5) == pts


def test_simplify_drops_duplicates_and_collinear_but_keeps_endpoints():
    line = [[53.5, 10.0], [53.5, 10.0], [53.5005, 10.0], [53.501, 10.0], [53.501, 10.0], [53.502, 10.0]]
    assert compact_geometry(line) == [[53.5, 10.0], [53.502, 10.0]]


def test_simplify_keeps_a_real_corner_and_drops_sub_tolerance_wiggle():
    # ~0.5 m sideways wiggle is noise, a 100 m turn is not
    pts = [[53.5, 10.0], [53.50045, 10.000005], [53.5009, 10.0], [53.5009, 10.0015]]
    out = simplify(pts, 8)
    assert out[0] == pts[0] and out[-1] == pts[-1]
    assert [53.5009, 10.0] in out and [53.50045, 10.000005] not in out


def test_endpoints_survive_for_tiny_inputs():
    assert compact_geometry([]) == []
    assert compact_geometry([[53.5, 10.0]]) == [[53.5, 10.0]]
    assert compact_geometry([[53.5, 10.0], [53.5, 10.0]]) == [[53.5, 10.0], [53.5, 10.0]]
    assert compact_geometry([[53.5, 10.0], [53.6, 10.1]]) == [[53.5, 10.0], [53.6, 10.1]]


def test_simplified_line_stays_within_tolerance_of_original():
    pts = [[53.55 + i * 1e-4, 10.0 + 0.002 * math.sin(i / 20)] for i in range(400)]
    out = compact_geometry(pts)
    assert len(out) < len(pts)
    # every dropped point is within ~tolerance (+ rounding) of the kept polyline vertices' hull
    kept = [tuple(p) for p in out]
    for p in pts:
        d = min(_seg_dist(p, a, b) for a, b in zip(kept, kept[1:]))
        assert d < 8 + 2


def _seg_dist(p, a, b):
    k = math.cos(math.radians(p[0])) * 111320
    ax, ay, bx, by, px, py = a[1] * k, a[0] * 110540, b[1] * k, b[0] * 110540, p[1] * k, p[0] * 110540
    dx, dy = bx - ax, by - ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)
