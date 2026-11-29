import json, sys
import importlib.util
spec = importlib.util.spec_from_file_location("geo", str(__import__("pathlib").Path(__file__).parents[1] / "custom_components/hamburg_mobility/core/geo.py"))
geo = importlib.util.module_from_spec(spec); spec.loader.exec_module(geo)
W, S, E, N = 5.3, 47.0, 15.8, 55.3
inb = lambda x, y: W <= x <= E and S <= y <= N
def lines(geom):
    t, c = geom["type"], geom["coordinates"]
    if t == "LineString": return [c]
    if t == "MultiLineString": return c
    if t == "Polygon": return c
    if t == "MultiPolygon": return [r for p in c for r in p]
    return []
def clip(line):
    out, cur = [], []
    for x, y in line:
        if inb(x, y): cur.append((x, y))
        elif cur: out.append(cur); cur = []
    if cur: out.append(cur)
    return [l for l in out if len(l) > 1]
def simp(l, tol):
    pts = geo.simplify([[y, x] for x, y in l], tol)
    return [[round(p[1], 3), round(p[0], 3)] for p in pts]
def layer(fn, keep, tol, kind):
    feats = []
    for f in json.load(open(f"/tmp/ne/{fn}.geojson"))["features"]:
        if not f.get("geometry") or not keep(f["properties"]): continue
        segs = [simp(s, tol) for l in lines(f["geometry"]) for s in clip(l)]
        segs = [s for s in segs if len(s) > 1]
        if segs: feats.append({"type": "Feature", "properties": {"k": kind}, "geometry": {"type": "MultiLineString", "coordinates": segs}})
    return feats
F = []
F += layer("ne_10m_admin_0_boundary_lines_land", lambda p: True, 300, "border")
F += layer("ne_10m_admin_1_states_provinces_lines", lambda p: p.get("ADM0_A3") == "DEU", 400, "state")
F += layer("ne_10m_lakes", lambda p: True, 150, "lake")
F += layer("ne_10m_lakes_europe", lambda p: True, 150, "lake")
F += layer("ne_10m_rivers_lake_centerlines", lambda p: (p.get("scalerank") or 99) <= 9, 200, "river")
F += layer("ne_10m_rivers_europe", lambda p: True, 200, "river")
F += layer("ne_10m_roads", lambda p: p.get("type") in ("Major Highway", "Beltway"), 250, "motorway")
for f in json.load(open("/tmp/ne/ne_10m_populated_places_simple.geojson"))["features"]:
    p = f["properties"]; x, y = f["geometry"]["coordinates"]
    if inb(x, y) and p.get("adm0_a3") == "DEU" and (p.get("pop_max") or 0) >= 90000:
        F.append({"type": "Feature", "properties": {"k": "city", "n": p["name"], "r": 1 if p["pop_max"] >= 500000 else 2}, "geometry": {"type": "Point", "coordinates": [round(x, 3), round(y, 3)]}})
out = {"type": "FeatureCollection", "attribution": "Natural Earth (public domain)", "features": F}
json.dump(out, open(sys.argv[1], "w"), separators=(",", ":"))
from collections import Counter; print(Counter(f["properties"]["k"] for f in F))
