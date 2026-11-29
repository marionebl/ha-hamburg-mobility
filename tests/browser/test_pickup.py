"""Pick up button after long-distance or regional rail rides that have legs after them (invented trip, edit_legs is mocked)."""
import os

from test_book import _calls, _panel, _q
from test_gm_style import DATA, P, PLAN, _leg, _option, browser  # noqa: F401


def _trip():
    long = _option(0, "bike_transit", [
        _leg("bike", 12, P[0], P[1], "Start", "Hbf", 600, distance_m=3000),
        _leg("long_distance", 80, P[1], P[2], "Hbf", "Essen Hbf", 620, line="ICE 1", route_color="eb0000", route_text_color="ffffff", stops=2),
        _leg("s_bahn", 20, P[2], P[3], "Essen Hbf", "Heiligenhaus Bahnhof", 705, line="S6", route_color="9b4fa0", route_text_color="ffffff", stops=5),
        _leg("bus", 10, P[3], P[4], "Heiligenhaus Bahnhof", "Ziel", 728, line="774")], "ICE, S6, bus")
    ends = _option(1, "transit", [
        _leg("walk", 5, P[0], P[1], "Start", "Hbf", 600, distance_m=300),
        _leg("long_distance", 80, P[1], P[4], "Hbf", "Ziel", 610, line="ICE 2", route_color="eb0000", route_text_color="ffffff", stops=2)], "ICE")
    regional = _option(2, "transit", [
        _leg("walk", 5, P[0], P[1], "Start", "Bahnhof", 600, distance_m=300),
        _leg("regional_rail", 40, P[1], P[3], "Bahnhof", "Mitte", 610, line="RE8", route_color="a3d9f0", route_text_color="000000", stops=3),
        _leg("walk", 8, P[3], P[4], "Mitte", "Ziel", 650, distance_m=600)], "RE8")
    local = _option(3, "transit", [
        _leg("u_bahn", 20, P[0], P[1], "Start", "Mitte", 600, line="U1", route_color="0067b0", route_text_color="ffffff", stops=6),
        _leg("bus", 10, P[1], P[4], "Mitte", "Ziel", 625, line="192")], "U1, bus")
    return dict(PLAN, options=[long, ends, regional, local])


def _open(page, i):
    _q(page, f".opt >> nth={i}").click(position={"x": 20, "y": 10})
    page.wait_for_function(f"document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt')[{i}].classList.contains('open')")


def test_the_button_shows_only_after_a_long_distance_or_regional_ride_with_legs_after_it(browser):
    page = _panel(browser, plan=_trip())
    counts = []
    for i in range(4):
        _open(page, i)
        counts.append((_q(page, f".opt >> nth={i} >> .steps .pickup").count(), _q(page, f".opt >> nth={i} >> .legs .pickup").count()))
    assert counts == [(1, 1), (0, 0), (1, 1), (0, 0)]  # ICE then more legs; ICE last; RE then a walk; no rail at all
    _open(page, 0)
    assert _q(page, ".opt >> nth=0 >> .steps .pickup").inner_text() == "Pick up" and _q(page, ".opt >> nth=0 >> .steps .pickup").is_visible()
    # in the timeline the button sits between the ICE ride and the S6 start (the arrival stop)
    order = _q(page, ".opt >> nth=0 >> .steps").evaluate("""(e) => [...e.children].map((c) => c.className.includes('pickup-row') ? 'PICKUP' : c.className.includes('step') ? c.textContent.trim().slice(5) : 'conn')""")
    assert order.count("PICKUP") == 1 and order[order.index("PICKUP") - 1] == "conn" and order[order.index("PICKUP") + 1].startswith("")


def test_click_sends_edit_legs_for_the_rest_of_the_trip_as_a_car_pick_up_without_duration(browser):
    page = _panel(browser, plan=_trip())
    _open(page, 0)
    _q(page, ".opt >> nth=0 >> .steps .pickup").click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page) == [["hamburg_mobility", "edit_legs", {"option_id": "bike_transit-0", "first_leg": 2, "last_leg": 3, "action": "replace", "mode": "car", "label": "Pick up"}, None, False, True]]
    page.evaluate("window.calls.length = 0")
    _open(page, 2)
    _q(page, ".opt >> nth=2 >> .steps .pickup").click()
    page.wait_for_function("window.calls.length === 1")
    sent = _calls(page)[0][2]
    assert sent["first_leg"] == 2 and sent["last_leg"] == 2 and sent["option_id"] == "transit-2" and "duration_min" not in sent


def test_after_the_edit_the_pick_up_leg_shows_and_the_button_is_gone(browser):
    page = _panel(browser, plan=_trip())
    edited = _trip()
    opt = edited["options"][0]
    first = opt["legs"][:2]
    car = _leg("car", 25, P[2], P[4], "Essen Hbf", "Ziel", 705, label="Pick up", edited=True)
    opt["legs"] = first + [car]
    opt["edited"] = True
    page.evaluate("(d) => { window.cur = d; }", dict(DATA, plan=edited, map_provider="osm", party_members=[], party_rules=[]))
    _open(page, 0)
    _q(page, ".opt >> nth=0 >> .steps .pickup").click()  # (the mock reloads the edited plan)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt')[0].querySelectorAll('.pickup').length === 0")
    assert _q(page, ".opt >> nth=0 >> .pickup").count() == 0
    assert "Pick up" in _q(page, ".opt >> nth=0 >> .legs").inner_text() and "25 min" in _q(page, ".opt >> nth=0 >> .legs").inner_text()
    assert _q(page, ".opt >> nth=0 >> .legs svg[data-icon=car]").count() == 1 and _q(page, ".opt >> nth=0 >> .legs .pencil").count() == 1
    assert _q(page, ".opt >> nth=0 >> button.reset-legs").count() == 1


def test_screenshot_pick_up_dark(browser):
    page = _panel(browser, plan=_trip())
    page.evaluate("""() => { const hm = document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.hm');
      hm.classList.add('dark'); hm.style.setProperty('--card-background-color', '#1c1c1c');
      hm.style.setProperty('--primary-text-color', '#e1e1e1'); hm.style.setProperty('--primary-background-color', '#111'); }""")
    _open(page, 0)
    if os.environ.get("HM_SHOT_DIR"):
        _q(page, ".opt >> nth=0").screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_pickup.png")


def _six():
    base = _trip()["options"]
    spec = _option(4, "speculative", [
        _leg("bike", 12, P[0], P[1], "Start", "Hbf", 600, distance_m=3000),
        _leg("long_distance", 80, P[1], P[2], "Hbf", "Essen Hbf", 620, line="ICE 1", route_color="eb0000", route_text_color="ffffff", stops=2),
        _leg("car", 45, P[2], P[4], "Essen Hbf", "Ziel", 705, distance_m=30000, label="Pick up?")], "ICE, pick up?")
    spec["speculative"] = True
    rental = _option(5, "rental", [
        _leg("walk", 6, P[0], P[1], "Start", "Muster Autovermietung", 600, distance_m=450),
        _leg("car", 50, P[1], P[4], "Muster Autovermietung", "Ziel", 606, distance_m=40000, label="Rental car · Muster Autovermietung")], "Rental car")
    rental["rental"] = {"station": "rental-1", "name": "Muster Autovermietung"}
    rental["warnings"] = [{"rule_id": "rental_child_seats", "severity": "warning", "leg_index": 1, "message": "Check the child seats at the rental"}]
    return dict(PLAN, options=[*base, spec, rental])


def test_speculative_and_rental_options_sit_under_also_possible_with_their_car_labels(browser):
    page = _panel(browser, plan=_six())
    assert _q(page, ".also-possible").count() == 1 and _q(page, ".also-possible").inner_text() == "Also possible"
    order = _q(page, ".opt, .also-possible").evaluate_all("els => els.map((e) => e.className.includes('also') ? 'DIV' : 'opt')")
    assert order == ["opt"] * 4 + ["DIV", "opt", "opt"]  # the divider after the top four
    spec, rental = _q(page, ".opt >> nth=4"), _q(page, ".opt >> nth=5")
    assert "Pick up?" in spec.locator(".legs").inner_text() and spec.locator(".legs svg[data-icon=car]").count() == 1 and spec.locator(".legs .pencil").count() == 0
    assert "Rental car · Muster Autovermietung" in rental.locator(".legs").inner_text() and rental.locator(".legs svg[data-icon=car]").count() == 1
    assert "Check the child seats at the rental" in rental.inner_text()  # the warning shows as before
    assert _q(page, ".opt >> nth=0 >> .legs").inner_text().count("Pick up?") == 0


def test_the_manual_pick_up_button_never_shows_on_a_speculative_option(browser):
    page = _panel(browser, plan=_six())
    _open(page, 4)
    assert _q(page, ".opt >> nth=4 >> .pickup").count() == 0 and "Pick up? · 45 min" in _q(page, ".opt >> nth=4 >> .steps").inner_text()
    _open(page, 5)
    assert _q(page, ".opt >> nth=5 >> .pickup").count() == 0
    assert _q(page, ".opt >> nth=2 >> .pickup").count() == 2  # the real trips still have it


def test_no_divider_without_extra_options(browser):
    assert _q(_panel(browser, plan=_trip()), ".also-possible").count() == 0


def test_extras_keep_the_server_order_divider_only_before_the_trailing_run_badge_on_early_ones(browser):
    plan = _six()
    base, spec, rental = plan["options"][:4], plan["options"][4], plan["options"][5]
    page = _panel(browser, plan=dict(plan, options=[rental, *base, spec]))
    order = _q(page, ".opt, .also-possible").evaluate_all("els => els.map((e) => e.className.includes('also') ? 'DIV' : 'opt')")
    assert order == ["opt"] * 5 + ["DIV", "opt"]  # divider only before the last card
    first = _q(page, ".opt >> nth=0")
    assert first.locator(".extra-badge").text_content() == "Extra" and "Rental car · Muster Autovermietung" in first.locator(".legs").inner_text()
    assert "Check the child seats at the rental" in first.inner_text()
    head = first.locator(".head")
    assert head.locator(".total .extra-badge").count() == 1  # next to the duration
    assert _q(page, ".extra-badge").count() == 1 and _q(page, ".opt >> nth=5 >> .extra-badge").count() == 0  # the trailing extra needs none
    assert "Pick up?" in _q(page, ".opt >> nth=5 >> .legs").inner_text()


def test_an_extra_before_a_normal_option_gets_a_badge_and_no_divider(browser):
    plan = _six()
    base, spec = plan["options"][:4], plan["options"][4]
    page = _panel(browser, plan=dict(plan, options=[base[0], spec, *base[1:]]))
    assert _q(page, ".also-possible").count() == 0 and _q(page, ".opt >> nth=1 >> .extra-badge").count() == 1 and _q(page, ".extra-badge").count() == 1
    assert "Pick up?" in _q(page, ".opt >> nth=1 >> .legs").inner_text()


def test_without_extras_there_is_no_divider_and_no_badge(browser):
    page = _panel(browser, plan=_trip())
    assert _q(page, ".also-possible").count() == 0 and _q(page, ".extra-badge").count() == 0
