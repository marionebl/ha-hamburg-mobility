"""Changing the query after a plan is shown plans again (debounced, newest wins)."""
from test_book import _panel, _q
from test_gm_style import PLAN, _page, browser  # noqa: F401


def _ready(page):
    page.fill("input[name=origin]", "Hauptbahnhof")
    page.fill("input[name=destination]", "Blankenese")
    page.keyboard.press("Tab")  # commit: the text changed since the last plan
    page.wait_for_function("window.sentAll && window.sentAll.length >= 1")
    page.wait_for_timeout(300)
    page.evaluate("window.sentAll = []")


def test_changing_the_time_plans_once_after_the_debounce(browser):
    page = _page(browser, PLAN)
    _ready(page)
    page.fill("input[name=when]", "2031-03-05T08:30")
    page.wait_for_timeout(300)
    assert page.evaluate("window.sentAll.length") == 0  # still debouncing
    page.wait_for_function("(window.sentAll || []).length === 1")
    page.wait_for_timeout(800)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["when"] == "2031-03-05 08:30:00"


def test_two_quick_changes_give_one_call_with_the_last_value(browser):
    page = _page(browser, PLAN)
    _ready(page)
    page.fill("input[name=when]", "2031-03-05T08:30")
    page.wait_for_timeout(200)
    page.click("button:has-text('Arrive by')")
    page.wait_for_function("(window.sentAll || []).length >= 1")
    page.wait_for_timeout(900)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["arrive_by"] is True and sent[0]["when"].startswith("2031-03-05 08:30")


def test_no_replan_before_the_first_plan_and_swap_plans_again_once(browser):
    page = _page(browser, None)
    page.fill("input[name=origin]", "Hauptbahnhof"); page.fill("input[name=destination]", "Blankenese")
    page.keyboard.press("Tab")
    page.fill("input[name=when]", "2031-03-05T08:30")
    page.wait_for_timeout(1000)
    assert page.evaluate("(window.sentAll || []).length") == 0  # the Plan button stays for the first plan
    page = _page(browser, PLAN)
    _ready(page)
    page.click("button.swap")
    page.wait_for_function("(window.sentAll || []).length === 1")
    page.wait_for_timeout(800)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["origin"] == "Blankenese" and sent[0]["destination"] == "Hauptbahnhof"


def test_typing_in_a_place_field_does_not_replan(browser):
    page = _page(browser, PLAN)
    _ready(page)  # From and To are set and planned
    page.click("input[name=destination]")
    page.keyboard.press("End")
    page.keyboard.type("xyz", delay=30)  # still focused: nothing is committed
    page.wait_for_timeout(1000)
    assert page.evaluate("(window.sentAll || []).length") == 0


def test_choosing_a_suggestion_replans_once_and_the_later_blur_adds_nothing(browser):
    page = _page(browser, PLAN)
    page.evaluate("window.suggestions = [{label: 'Cafe Muster', secondary: 'Beispielweg 1', value: 'place:abc'}]")
    page.click("input[name=destination]")
    page.keyboard.type("cafe", delay=30)
    page.wait_for_selector(".sugg-item")
    page.locator(".sugg-item").first.click()
    page.wait_for_function("(window.sentAll || []).length === 1")
    assert page.evaluate("window.sentAll[0].destination") == "place:abc"
    page.keyboard.press("Tab")
    page.wait_for_timeout(1200)
    assert page.evaluate("window.sentAll.length") == 1


def test_blur_with_changed_text_replans_once(browser):
    page = _page(browser, PLAN)
    page.click("input[name=destination]")
    page.keyboard.type("Blankenese", delay=10)
    page.keyboard.press("Tab")
    page.wait_for_function("(window.sentAll || []).length === 1")
    page.wait_for_timeout(1000)
    assert page.evaluate("window.sentAll.length") == 1 and page.evaluate("window.sentAll[0].destination") == "Blankenese"
    page.click("input[name=destination]"); page.keyboard.press("Tab")  # blur without a change
    page.wait_for_timeout(1000)
    assert page.evaluate("window.sentAll.length") == 1


def test_an_empty_from_means_home_and_replans_on_a_time_change(browser):
    page = _page(browser, PLAN)
    page.fill("input[name=destination]", "Blankenese")
    page.keyboard.press("Tab")
    page.wait_for_function("(window.sentAll || []).length === 1")
    page.wait_for_timeout(300)
    page.evaluate("window.sentAll = []")
    assert page.input_value("input[name=origin]") == ""
    page.fill("input[name=when]", "2031-03-05T08:30")
    page.wait_for_function("(window.sentAll || []).length === 1")
    assert "origin" not in page.evaluate("window.sentAll[0]")  # no origin: the service uses home


def test_spinner_while_replanning_and_a_late_answer_does_not_overwrite(browser):
    page = _panel(browser, plan=PLAN)
    page.evaluate("""() => { window.gates = []; window.planGate = (msg) => new Promise((r) => { window.gates.push(r); }); window.reloads = 0; }""")
    page.fill("hamburg-mobility-panel >> input[name=origin]", "Hauptbahnhof")
    page.fill("hamburg-mobility-panel >> input[name=destination]", "Blankenese")
    page.keyboard.press("Tab")
    page.wait_for_function("window.gates.length === 1")  # call A is in flight
    assert _q(page, ".spinner").is_visible()
    page.fill("hamburg-mobility-panel >> input[name=when]", "2031-03-05T08:30")
    page.wait_for_function("window.gates.length === 2")  # call B supersedes A
    page.evaluate("window.gates[1]()")  # B answers first
    page.wait_for_function("window.reloads === 1")
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.spinner').hidden")
    page.evaluate("window.gates[0]()")  # A answers late
    page.wait_for_timeout(500)
    assert page.evaluate("window.reloads") == 1  # the late answer did not reload over the newer result
    assert page.evaluate("window.wsCalls[1].service_data.when") == "2031-03-05 08:30:00"


def _add_return(page):
    if page.locator(".return-box").is_hidden():
        page.click("button.add-return")


def _times(page, when, back):
    _add_return(page)
    page.fill("input[name=when]", when)
    page.fill("input[name=return_time]", back)
    page.wait_for_timeout(100)


def test_moving_the_trip_time_moves_the_return_by_the_same_delta_with_one_plan(browser):
    page = _page(browser, PLAN)
    _ready(page)
    _times(page, "2031-03-05T08:00", "2031-03-05T20:00")
    page.wait_for_timeout(1000)
    page.evaluate("window.sentAll = []")
    page.fill("input[name=when]", "2031-03-05T09:00")
    assert page.input_value("input[name=return_time]") == "2031-03-05T21:00"
    page.wait_for_function("window.sentAll.length >= 1")
    page.wait_for_timeout(1000)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["when"] == "2031-03-05 09:00:00" and sent[0]["return_leave_at"] == "2031-03-05 21:00:00"


def test_a_return_before_the_trip_is_corrected_to_two_hours_after_rounded_up(browser):
    page = _page(browser, PLAN)
    _ready(page)
    _add_return(page)
    page.fill("input[name=when]", "2031-03-05T08:07")
    page.wait_for_timeout(1000)
    page.evaluate("window.sentAll = []")
    page.fill("input[name=return_time]", "2031-03-05T07:00")
    assert page.input_value("input[name=return_time]") == "2031-03-05T10:15"
    page.wait_for_function("window.sentAll.length >= 1")
    page.wait_for_timeout(1000)
    sent = page.evaluate("window.sentAll")
    assert len(sent) == 1 and sent[0]["return_leave_at"] == "2031-03-05 10:15:00"
    page.fill("input[name=return_time]", "2031-03-05T12:00")  # a later return stays as typed
    assert page.input_value("input[name=return_time]") == "2031-03-05T12:00"


def test_moving_the_trip_past_the_return_corrects_it_and_an_empty_return_stays_empty(browser):
    page = _page(browser, PLAN)
    page.fill("input[name=when]", "2031-03-05T08:00")
    page.fill("input[name=when]", "2031-03-05T09:30")
    assert page.input_value("input[name=return_time]") == ""
    _add_return(page)
    page.fill("input[name=return_time]", "2031-03-05T10:00")
    page.fill("input[name=when]", "2031-03-05T10:00")  # same delta rule: the return moves with it, and stays after the trip
    assert page.input_value("input[name=return_time]") == "2031-03-05T10:30"
