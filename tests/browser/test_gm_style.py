"""Google Maps-style option cards and map, in a headless Chrome (skipped without Playwright or Chrome).

HM_MAP_JS overrides the script under test; HM_PLAN adds a real plan JSON as a second case.
"""
import json
import os
import pathlib
from datetime import datetime

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
MAP_JS = os.environ.get("HM_MAP_JS") or str(ROOT / "custom_components/hamburg_mobility/frontend/hm-map.js")
LEAFLET = pathlib.Path("/tmp/leaflet.js")  # fetched once: curl https://unpkg.com/leaflet@1.9.4/dist/leaflet.{js,css}
CHROME = "/usr/bin/google-chrome"
GREY = "#9e9e9e"

pytestmark = pytest.mark.skipif(not (pathlib.Path(CHROME).exists() and LEAFLET.exists()), reason="needs Chrome and /tmp/leaflet.js")


def _leg(cat, mins, a, b, from_name, to_name, start, **kw):
    mode = {"walk": "WALK", "bike": "BIKE", "car": "CAR", "u_bahn": "SUBWAY", "s_bahn": "SUBURBAN", "bus": "BUS", "regional_rail": "REGIONAL_RAIL"}[cat]
    h, m = divmod(start, 60)
    eh, em = divmod(start + mins, 60)
    leg = {"mode": mode, "category": cat, "start": f"2026-12-05T{h:02d}:{m:02d}:00+01:00", "end": f"2026-12-05T{eh:02d}:{em:02d}:00+01:00",
           "duration_s": mins * 60, "distance_m": kw.pop("distance_m", 500.0), "line": None, "headsign": None, "geometry": [],
           "from_place": {"name": from_name, "lat": a[0], "lon": a[1]}, "to_place": {"name": to_name, "lat": b[0], "lon": b[1]},
           "route_color": None, "route_text_color": None, "stops": None, "provider_note": None, "carries_bike": False}
    leg.update(kw)
    return leg


def _option(i, strategy, legs, summary):
    return {"id": f"{strategy}-{i}", "strategy": strategy, "legs": legs, "start": legs[0]["start"], "end": legs[-1]["end"],
            "duration_s": int((datetime.fromisoformat(legs[-1]["end"]) - datetime.fromisoformat(legs[0]["start"])).total_seconds()), "transfers": 1, "violations": [], "warnings": [], "summary": summary}


P = [(53.58, 9.97), (53.59, 9.98), (53.60, 9.99), (53.62, 10.0), (53.65, 10.05)]
PLAN = {
    "origin": {"name": "Start", "lat": P[0][0], "lon": P[0][1]}, "destination": {"name": "Ziel", "lat": P[4][0], "lon": P[4][1]},
    "profile": "alone", "notes": [], "options": [
        _option(0, "transit", [
            _leg("walk", 7, P[0], P[1], "Start", "Kellinghusenstraße", 603, distance_m=500),
            _leg("u_bahn", 20, P[1], P[2], "Kellinghusenstraße", "Ohlsdorf", 608, line="U1", headsign="Norderstedt Mitte",
                 route_color="0067b0", route_text_color="ffffff", stops=6),
            _leg("walk", 1, P[2], P[2], "Ohlsdorf", "Ohlsdorf Bus", 628, distance_m=60),
            _leg("bus", 39, P[2], P[4], "Ohlsdorf Bus", "Ziel", 629, line="192", headsign="Ziel"),
        ], "U1, bus 192"),
        _option(1, "bike_transit", [
            _leg("bike", 16, P[0], P[3], "Start", "Hbf", 600, distance_m=3800),
            _leg("regional_rail", 46, P[3], P[4], "Hbf", "Ziel Bahnhof", 620, line="RE8", route_color="a3d9f0", route_text_color="000000", stops=4, carries_bike=True),
        ], "Bike, RE8"),
        _option(2, "car_share", [
            _leg("bike", 1, P[0], P[1], "Start", "Station", 600, distance_m=280),
            _leg("car", 56, P[1], P[4], "Station", "Ziel", 601, distance_m=82400, provider_note="Google Routes, with traffic"),
        ], "Cambio"),
        _option(3, "transit", [
            _leg("walk", 5, P[0], P[1], "Start", "Bahnhof A", 600, distance_m=400),
            _leg("s_bahn", 10, P[1], P[2], "Bahnhof A", "Bahnhof B", 605, line="S1", route_color="00a650", route_text_color="ffffff", stops=3),
            _leg("s_bahn", 12, P[2], P[4], "Bahnhof B", "Ziel", 615, line="S3", route_color="9b4fa0", route_text_color="ffffff", stops=4),
        ], "S1, S3"),
    ], "cambio_return_at": "2026-12-05T18:00:00+01:00"}
DATA = {"cambio": [], "getaround": [], "stadtrad": {"stations": [], "vehicles": []}, "errors": {}, "feedback": []}
SIZES = {"mobile": (400, 900), "desktop": (1280, 800)}


def _plans():
    plans = [("synthetic", PLAN)]
    if os.environ.get("HM_PLAN"):
        plans.append(("real", json.loads(pathlib.Path(os.environ["HM_PLAN"]).read_text())))
    return plans


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        yield b
        b.close()


def _page(browser, plan, google=False, dark=False, size="desktop", data=None, user=None):
    page = browser.new_page(viewport=dict(zip(("width", "height"), SIZES[size])))
    page.set_default_timeout(5000)
    page.route("https://tile.openstreetmap.org/**", lambda r: r.abort())
    page.set_content('<body style="margin:0"><div id="app"></div></body>')
    page.add_style_tag(path="/tmp/leaflet.css")
    page.add_script_tag(path=str(LEAFLET))
    if google:
        page.add_script_tag(path=str(pathlib.Path(__file__).with_name("google_stub.js")))
    page.add_script_tag(path=MAP_JS)
    page.evaluate("""([data, google, dark, userName]) => {
      const opts = { dark, userName, postFeedback: async (b) => ({ ...b, verdict: b.verdict }),
        planTrip: async (d) => { window.sent = d; (window.sentAll ||= []).push(d); return { notes: [] }; },
        placeLabel: async (id) => { (window.placeCalls ||= []).push(id); return { label: 'Museum ' + id }; },
        suggest: async (q, token) => { (window.suggestCalls ||= []).push([q, token]); return window.suggestions || []; } };
      if (google) opts.provider = "google";
      window.view = HmMap.mount(document.getElementById("app"), google ? window.google.maps : window.L, opts);
      window.view.update(data);
    }""", [dict(data or DATA, plan=plan), google, dark, user])
    return page


def _texts(page, sel):
    return page.eval_on_selector_all(sel, "els => els.map(e => e.textContent.trim().replace(/\\s+/g, ' '))")


def _leg_texts(page, i):
    """Bullet texts without the bike notes (those are checked on their own)."""
    return page.locator(".opt").nth(i).locator(".legs li").evaluate_all(
        "els => els.map(e => { const c = e.cloneNode(true); c.querySelectorAll('.bikenote').forEach((n) => n.remove()); return c.textContent.trim().replace(/\\s+/g, ' '); })")


def _card(page, i):
    return page.locator(".opt").nth(i)


@pytest.mark.parametrize("name,plan", _plans())
def test_collapsed_card_reads_like_google_maps(browser, name, plan):
    page = _page(browser, plan)
    assert page.locator(".opt .times").count() == len(plan["options"])  # real plans: every card has a time range and a duration
    assert all(t for t in _texts(page, ".opt .total"))
    if name != "synthetic":
        return
    card = page.locator(".opt").first.inner_text()
    assert "null" not in card and "[object" not in card  # no stray values in the card
    assert _texts(page, ".opt >> nth=0 >> .times") == ["10:03 – 11:08"]
    assert _texts(page, ".opt >> nth=0 >> .total") == ["1 h 5 min"]
    # walk 7 min, U1, (1 min walk skipped), 192: separators between the three chips only
    chips = page.locator(".opt").first.locator(".chips > *")
    assert [c.get_attribute("class").split()[-1] if "sep" not in c.get_attribute("class") else "sep"
            for c in chips.all()] == ["walk", "sep", "transit", "sep", "transit"]
    assert _texts(page, ".opt >> nth=0 >> .chips .chip") == ["7", "U1", "192"]
    u1 = page.locator(".opt").first.locator(".chips .chip.transit").first
    assert u1.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(0, 103, 176)"
    assert u1.evaluate("e => getComputedStyle(e).color") == "rgb(255, 255, 255)"
    assert page.locator(".opt").first.locator(".chips .chip.transit").last.evaluate("e => getComputedStyle(e).backgroundColor") != "rgba(0, 0, 0, 0)"
    assert _texts(page, ".opt >> nth=0 >> .from") == ["10:08 from Kellinghusenstraße"]
    # one bullet per leg (1 min walk skipped), mode icon or line badge in front, no comma-separated summary sentence
    assert _texts(page, ".opt >> nth=0 >> .legs li") == ["Walk 500 m · 7 min", "U1 to Ohlsdorf · 20 min", "192 to Ziel · 39 min"]
    assert _leg_texts(page, 2) == ["Bike 280 m to Station · 1 min",
                                                         "Drive 82.4 km to Ziel · 56 min"]
    assert page.locator(".opt").first.locator(".legs li svg").count() == 3
    assert page.locator(".opt").first.locator(".legs li .chip.transit").count() == 2
    assert page.locator(".opt").first.locator(".legs").is_visible() and page.locator(".summary").count() == 0
    # option 1: bike chip with minutes, then the RE8 badge in the feed colour
    assert _texts(page, ".opt >> nth=1 >> .chips .chip") == ["16", "RE8"]
    assert _leg_texts(page, 1) == ["Bike 3.8 km to Hbf · 16 min", "RE8 to Ziel Bahnhof · 46 min"]
    assert page.locator(".opt").nth(1).locator(".chips .chip.transit").evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(163, 217, 240)"
    # option 2: bike leg of 1 minute keeps its icon without minutes; non-transit line shows mode and distance
    assert _texts(page, ".opt >> nth=2 >> .chips .chip") == ["", "56"]
    assert "82.4 km" in _texts(page, ".opt >> nth=2 >> .from")[0]
    assert page.locator(".opt").first.locator(".steps").is_hidden()  # collapsed until clicked


def test_expanded_card_is_a_timeline(browser):
    page = _page(browser, PLAN)
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert "open" in _card(page, 0).get_attribute("class")
    assert page.locator(".opt").first.locator(".step").count() == 5  # four legs and the arrival
    assert _texts(page, ".opt >> nth=0 >> .step .when") == ["10:03", "10:08", "10:28", "10:29", "11:08"]
    assert _texts(page, ".opt >> nth=0 >> .step .where")[-2:] == ["Ohlsdorf Bus", "Ziel"]
    conn = _texts(page, ".opt >> nth=0 >> .conn")
    assert "Walk 500 m · 7 min" in conn[0]
    assert "→ Norderstedt Mitte" in conn[1] and "6 stops · 20 min" in conn[1] and "U1" in conn[1]
    assert page.locator(".opt").first.locator(".steps").is_visible()
    assert page.locator(".opt").nth(1).locator(".steps").is_hidden()
    assert page.locator(".opt").first.get_by_role("button", name="Comment").is_visible()
    _card(page, 2).click(position={"x": 20, "y": 10})
    assert "Google Routes" not in page.locator(".opt").nth(2).inner_text()  # provider notes stay in the API, not the panel
    assert page.locator(".opt").first.locator(".steps").is_hidden()


def _leaflet_strokes(page):
    """Stroke colour per route leg, grouped per option (3 options with 4, 2 and 2 legs)."""
    flat = page.evaluate("""() => { const out = []; window.view.map.eachLayer((l) => {
        if (l instanceof L.Polyline && !(l instanceof L.Polygon)) out.push(l._path.getAttribute("stroke")); }); return out; }""")
    return flat[:4], flat[4:6], flat[6:8]


def test_leaflet_only_selected_option_is_coloured(browser):
    page = _page(browser, PLAN)
    a, b, c = _leaflet_strokes(page)
    assert "#0067b0" in a and "#a3d9f0" not in b  # option 0 selected by default
    assert set(b) == {GREY} and set(c) == {GREY}
    assert page.evaluate("""() => { let n = 0; window.view.map.eachLayer((l) => { if (l instanceof L.CircleMarker && l.options.fillColor === "#fff"
        && l._path.getAttribute("fill-opacity") === "1") n++; }); return n; }""") == 1  # plain transfer (after the skipped 1 min walk); the 2 mode changes get icon markers
    page.evaluate("""() => { let k = 0; window.view.map.eachLayer((l) => { if (l instanceof L.Polyline && !(l instanceof L.Polygon) && ++k === 5)
        l._path.dispatchEvent(new MouseEvent("click", { bubbles: true })); }); }""")
    a, b, c = _leaflet_strokes(page)
    assert set(a) == {GREY} and "#a3d9f0" in b and "sel" in _card(page, 1).get_attribute("class")


def test_google_adapter_same_rules(browser):
    page = _page(browser, PLAN, google=True)
    colors = lambda: page.evaluate("""() => __g.lines.map((l) => l.o.strokeColor || l.o.icons[0].icon.fillColor)""")
    c = colors()
    assert "#0067b0" in c[:4] and set(c[4:]) == {GREY}
    assert page.evaluate("__g.markers.filter((m) => m.o.icon && m.o.icon.fillColor === '#fff' && m.m).length") == 1
    page.evaluate("__g.lines[4].h.click()")
    c = colors()
    assert set(c[:4]) == {GREY} and "#a3d9f0" in c[4:6] and "sel" in _card(page, 1).get_attribute("class")


@pytest.mark.parametrize("size", ["desktop", "mobile"])
def test_screenshots(browser, size):
    page = _page(browser, PLAN, dark=True, size=size)
    page.evaluate("document.querySelector('.hm').style.setProperty('--card-background-color', '#1c1c1c');"
                  "document.querySelector('.hm').style.setProperty('--primary-text-color', '#e1e1e1');"
                  "document.querySelector('.hm').style.setProperty('--primary-background-color', '#111')")
    _card(page, 0).click(position={"x": 20, "y": 10})
    shot = os.environ.get("HM_SHOT_DIR")
    if shot:
        page.locator(".opt").first.scroll_into_view_if_needed()
        page.screenshot(path=f"{shot}/gm_style_{"phone" if size == "mobile" else size}.png")


def test_return_trip_field_sends_return_leave_at(browser):
    page = _page(browser, PLAN)
    assert "Return trip: leave at" in page.locator("form.trip").inner_text()
    assert "sets the Cambio booking end" not in page.locator("form.trip").inner_text() and page.locator(".hint").count() == 0
    page.fill("input[name=destination]", "Ziel")
    page.fill("input[name=return_leave_at]", "2026-12-05T18:00")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    sent = page.evaluate("window.sent")
    assert sent["return_leave_at"] == "2026-12-05 18:00:00" and "return_at" not in sent
    page.evaluate("window.sent = null")
    page.fill("input[name=return_leave_at]", "")
    page.click("button[type=submit]")
    page.wait_for_function("window.sent")
    assert "return_leave_at" not in page.evaluate("window.sent")


def test_car_share_card_shows_cambio_booking_end(browser):
    page = _page(browser, PLAN)
    assert _texts(page, ".opt >> nth=2 >> .booking") == ["Cambio booking until 18:00"]
    assert page.locator(".opt .booking").count() == 1
    page = _page(browser, dict(PLAN, cambio_return_at=None))
    assert page.locator(".opt .booking").count() == 0


BIKE_D, TRAIN_D = "M15.5 5.5c1.1", "M4 15.5C4"  # start of the bike and train icon paths


def _svg(data_uri):
    from urllib.parse import unquote
    return unquote(data_uri.split(",", 1)[1])


def _leaflet_marks(page):
    return page.evaluate("""() => { const out = { change: [], plain: [] }; window.view.map.eachLayer((l) => {
        if (l instanceof L.Marker && l.options.icon && l.options.icon.options.iconUrl && l.options.icon.options.iconUrl.startsWith("data:image/svg")
            && l.options.opacity === 1) out.change.push({ at: [l.getLatLng().lat, l.getLatLng().lng], src: l.options.icon.options.iconUrl });
        if (l instanceof L.CircleMarker && l.options.fillColor === "#fff" && l.options.fillOpacity === 1) out.plain.push([l.getLatLng().lat, l.getLatLng().lng]);
      }); return out; }""")


def test_leaflet_mode_change_markers(browser):
    page = _page(browser, PLAN)
    _card(page, 1).click(position={"x": 20, "y": 10})  # bike -> RE8
    marks = _leaflet_marks(page)
    assert len(marks["change"]) == 1 and marks["plain"] == []
    svg = _svg(marks["change"][0]["src"])
    assert svg.count("<path") == 2 and BIKE_D in svg and TRAIN_D in svg and svg.index(BIKE_D) < svg.index(TRAIN_D) and "RE8" in svg
    assert marks["change"][0]["at"] == [P[3][0], P[3][1]]
    _card(page, 3).click(position={"x": 20, "y": 10})  # walk -> S1 changes, S1 -> S3 does not
    marks = _leaflet_marks(page)
    assert [m["at"] for m in marks["change"]] == [[P[1][0], P[1][1]]]
    assert marks["plain"] == [[P[2][0], P[2][1]]]


def test_google_mode_change_markers(browser):
    page = _page(browser, PLAN, google=True)
    marks = lambda: page.evaluate("""() => __g.markers.filter((m) => m.m && m.o.icon && m.o.icon.url).map((m) => ({
        at: [m.o.position.lat, m.o.position.lng], src: m.o.icon.url }))""")
    plain = lambda: page.evaluate("__g.markers.filter((m) => m.m && m.o.icon && m.o.icon.fillColor === '#fff').map((m) => [m.o.position.lat, m.o.position.lng])")
    page.evaluate("__g.lines[4].h.click()")  # grey route of option 1 selects it
    m = marks()
    assert len(m) == 1 and plain() == []
    svg = _svg(m[0]["src"])
    assert svg.count("<path") == 2 and BIKE_D in svg and TRAIN_D in svg and svg.index(BIKE_D) < svg.index(TRAIN_D)
    page.evaluate("__g.lines[8].h.click()")  # option 3
    assert [x["at"] for x in marks()] == [[P[1][0], P[1][1]]] and plain() == [[P[2][0], P[2][1]]]


def test_screenshot_bike_to_train_change(browser):
    page = _page(browser, PLAN, size="desktop")
    _card(page, 1).click(position={"x": 20, "y": 10})
    page.evaluate("window.view.map.setView([53.62, 10.0], 11)")
    shot = os.environ.get("HM_SHOT_DIR")
    if shot:
        page.wait_for_timeout(300)
        page.screenshot(path=f"{shot}/gm_style_mode_change.png")


SHARING = {
    "cambio": [{"name": "Cambio X", "lat": 53.58, "lon": 9.97, "vehicle_count": 3, "classes": [{"name": "M"}]}],
    "getaround": [{"lat": 53.57, "lon": 9.98, "type_name": "Golf"}],
    "stadtrad": {"stations": [{"name": "SR", "lat": 53.59, "lon": 9.99, "vehicles_available": 2}], "vehicles": [{"lat": 53.6, "lon": 9.9}]},
    "errors": {}, "feedback": [],
}
SHARING_COLORS = ["#e53935", "#039be5", "#c62828"]


def test_leaflet_has_no_layer_control_or_sharing_markers(browser):
    page = _page(browser, PLAN, data=SHARING)
    assert page.locator(".leaflet-control-layers").count() == 0
    assert page.evaluate("""(colors) => { let n = 0; window.view.map.eachLayer((l) => {
        if (l instanceof L.CircleMarker && colors.includes(l.options.fillColor)) n++; }); return n; }""", SHARING_COLORS) == 0


def test_google_has_no_layer_control_or_sharing_markers(browser):
    page = _page(browser, PLAN, google=True, data=SHARING)
    assert page.locator("input[type=checkbox]").count() == 0
    assert page.evaluate("(c) => __g.markers.filter((m) => m.o.icon && c.includes(m.o.icon.fillColor)).length", SHARING_COLORS) == 0


def test_no_plan_keeps_home_view_and_does_not_throw(browser):
    errors = []
    for google in (False, True):
        page = _page(browser, None, google=google, data=SHARING)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.evaluate("window.view.update({ ...%s, plan: null })" % json.dumps(SHARING))
        assert page.locator(".opt").count() == 0
    page = _page(browser, None, data=SHARING)
    c = page.evaluate("[window.view.map.getCenter().lat, window.view.map.getCenter().lng, window.view.map.getZoom()]")
    assert abs(c[0] - 53.5511) < 0.01 and abs(c[1] - 9.9937) < 0.01 and c[2] == 11
    assert errors == []


def _bike_plan():
    short = _leg("bike", 3, P[0], P[1], "Start", "Falkenried", 600, distance_m=608, duration_s=151)
    long = _leg("bike", 58, P[0], P[4], "Start", "Ziel", 600, distance_m=12000, duration_s=3479)
    car = _leg("car", 56, P[1], P[4], "Falkenried", "Ziel", 603, distance_m=82400)
    return dict(PLAN, options=[_option(0, "car_share", [short, car], "Cambio"), _option(1, "bike", [long], "Bike")])


def test_short_bike_leg_has_no_side_detail_about_walking(browser):
    page = _page(browser, _bike_plan())
    assert _texts(page, ".opt >> nth=0 >> .legs li")[0] == "Bike 610 m to Falkenried · 3 min"
    assert _texts(page, ".opt >> nth=0 >> .chips .chip")[0] == "3"
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert "walk" not in _texts(page, ".opt >> nth=0 >> .conn")[0].lower()


def test_screenshot_short_bike_leg(browser):
    page = _page(browser, _bike_plan(), dark=True)
    page.evaluate("document.querySelector('.hm').style.setProperty('--card-background-color', '#1c1c1c');"
                  "document.querySelector('.hm').style.setProperty('--primary-text-color', '#e1e1e1');"
                  "document.querySelector('.hm').style.setProperty('--primary-background-color', '#111')")
    _card(page, 0).click(position={"x": 20, "y": 10})
    shot = os.environ.get("HM_SHOT_DIR")
    if shot:
        page.screenshot(path=f"{shot}/gm_style_short_bike.png")


LOCK_D = "M18 8h-1V6c0-2.76"  # start of the lock icon path


def _bike_then(next_leg):
    bike = _leg("bike", 10, P[0], P[1], "Start", "Lenhartz", 600, distance_m=2500, carries_bike=True)
    return dict(PLAN, options=[_option(0, "bike_transit", [bike, next_leg], "x")])


def _u3(**kw):
    return _leg("u_bahn", 20, P[1], P[4], "Lenhartz", "Ziel", 610, line="U3", route_color="ffdc01", route_text_color="000000", stops=5, **kw)


def test_bike_that_comes_along_is_said_so_and_has_no_lock(browser):
    page = _page(browser, _bike_then(_u3(carries_bike=True)))
    assert _texts(page, ".opt >> nth=0 >> .legs li .bikenote") == ["Bike comes along"]
    assert page.locator(".legs li .bikenote svg").count() == 1
    assert page.locator(".opt .chips .chip.transit").get_attribute("title") == "Bike comes along"
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert _texts(page, ".opt >> nth=0 >> .conn .bikenote") == ["Bike comes along"]
    assert LOCK_D not in "".join(page.eval_on_selector_all(".bikenote svg path", "els => els.map(e => e.getAttribute('d'))"))
    from urllib.parse import unquote
    src = page.evaluate("""() => { let u = null; window.view.map.eachLayer((l) => { if (l.options && l.options.icon && l.options.icon.options.iconUrl) u = l.options.icon.options.iconUrl; }); return u; }""")
    assert LOCK_D not in unquote(src)


LOCKED = "svg[data-icon=bike-locked]"


def test_locked_bike_has_a_lock_bike_icon_not_a_text_line_or_warning(browser):
    car = _leg("car", 30, P[1], P[4], "Lenhartz", "Ziel", 612, distance_m=40000, carries_bike=False, provider_note="lock it at the station")
    plan = _bike_then(car)
    page = _page(browser, plan)
    assert page.locator(f".opt >> nth=0 >> .legs li {LOCKED}").count() == 1  # bullet
    assert page.locator(f".opt >> nth=0 >> .chips {LOCKED}").count() == 1  # chip
    assert page.locator(".opt >> nth=0 >> [title='Bike locked at Lenhartz']").count() >= 1  # tooltip only
    card = page.locator(".opt").first.inner_text()
    assert "Bike locked" not in card and "lock it at the station" not in card
    assert page.locator(".opt >> nth=0 >> .bikenote").count() == 0 and page.locator(".opt .locked, .opt .badge.w").count() == 0
    _card(page, 0).click(position={"x": 20, "y": 10})
    assert page.locator(f".opt >> nth=0 >> .conn {LOCKED}").count() == 1  # timeline
    marks = _leaflet_marks(page)
    assert len(marks["change"]) == 1 and _svg(marks["change"][0]["src"]).count(LOCK_D) == 1
    page = _page(browser, plan, google=True)
    m = page.evaluate("__g.markers.filter((m) => m.m && m.o.icon && m.o.icon.url).map((m) => m.o.icon.url)")
    assert len(m) == 1 and _svg(m[0]).count(LOCK_D) == 1


def test_no_note_after_the_last_bike_leg_or_a_skipped_walk_gap(browser):
    bike = _leg("bike", 10, P[0], P[1], "Start", "Lenhartz", 600, distance_m=2500, carries_bike=True)
    walk = _leg("walk", 1, P[1], P[1], "Lenhartz", "Gleis", 610, distance_m=50)
    page = _page(browser, dict(PLAN, options=[_option(0, "bike_transit", [bike, walk, _u3(carries_bike=True)], "x"),
                                              _option(1, "bike", [bike], "y")]))
    assert _texts(page, ".opt >> nth=0 >> .legs li .bikenote") == ["Bike comes along"]  # the 1 min walk is skipped
    assert page.locator(".opt >> nth=1 >> .bikenote").count() == 0  # the bike arrives with the rider
