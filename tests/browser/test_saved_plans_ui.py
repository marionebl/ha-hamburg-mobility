"""Saving plans: Save button, the Saved list, Open and Delete (hass.callService is mocked, names invented)."""
import json
import os

from test_book import _calls, _panel, _q
from test_gm_style import DATA, PLAN, _texts, browser  # noqa: F401

PLAN_LEGS = [{"category": "walk", "duration_s": 420}, {"category": "u_bahn", "mode": "SUBWAY", "line": "U1", "route_color": "0067b0",
             "route_text_color": "ffffff", "duration_s": 1200}, {"category": "car", "duration_s": 1500, "label": "Pickup", "edited": True}]


def _saved(i, name, sel="transit-0"):
    return {"id": f"s{i}", "name": name, "created_at": f"2026-12-0{i}T09:30:00+00:00", "origin": "Start", "destination": "Ziel",
            "when": "2026-12-05T07:30:00+01:00", "selected_option_id": sel,
            "selected": {"id": sel, "strategy": "transit", "summary": "x", "start": "", "end": "", "duration_s": 3120, "edited": True, "legs": PLAN_LEGS}}


def _setup(page, saved=(), open_sel="bike_transit-1"):
    page.evaluate("""([saved, data]) => { window.saved = saved; window.openData = data; }""",
                  [list(saved), dict(DATA, plan=dict(PLAN, saved_id="s2", selected_option_id=open_sel), map_provider="osm")])


def _open_list(page):
    _q(page, "details.saved > summary").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('details.saved').open")


def test_save_sends_the_selected_option_id_and_no_id_for_a_fresh_plan(browser):
    page = _panel(browser, plan=PLAN)
    assert _q(page, ".list-head button").count() == 0  # not in the options header any more
    _q(page, ".opt >> nth=1").click(position={"x": 20, "y": 10})
    _q(page, ".opt >> nth=1 >> button.save-plan").click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page) == [["hamburg_mobility", "plan_save", {"option_id": "bike_transit-1"}, None, False, True]]
    assert _q(page, ".opt >> nth=1 >> button.save-plan").inner_text() == "Saved"
    assert _q(page, ".opt >> nth=1").evaluate("(e) => e.classList.contains('open')")  # saving does not fold the card
    assert _q(page, "button.save-plan").count() == len(PLAN["options"])  # one per card


def test_saved_list_is_collapsed_and_renders_name_date_and_chips(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_saved(3, "Weekend away"), _saved(2, "Pickup trip")])
    assert _q(page, "details.saved").get_attribute("open") is None and _q(page, ".saved-item").count() == 0
    _open_list(page)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.saved-item').length === 2")
    first = _q(page, ".saved-item >> nth=0").inner_text()
    assert first.startswith("Weekend away") and "03.12." in first and "Open" in first and "Discard" in first
    assert _q(page, ".saved-item >> nth=0 >> .chips .chip").count() == 3 and "U1" in first
    assert _calls(page) == []  # listing does not call anything but the list


def test_open_calls_plan_open_and_redraws_with_the_saved_selection(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_saved(2, "Pickup trip")])
    assert _q(page, ".opt.sel").evaluate("(e) => [...e.parentNode.children].filter((c) => c.classList.contains('opt')).indexOf(e)") == 0
    _open_list(page)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.saved-open')")
    _q(page, "button.saved-open").click()
    page.wait_for_function("window.calls.length === 1")
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt')[1].classList.contains('sel')")
    assert _calls(page) == [["hamburg_mobility", "plan_open", {"id": "s2"}, None, False, True]]
    assert _q(page, ".opt.sel").count() == 1
    _q(page, ".opt >> nth=1").click(position={"x": 20, "y": 10})
    _q(page, ".opt >> nth=1 >> button.save-plan").click()  # an opened trip is saved over its own record
    page.wait_for_function("window.calls.length === 2")
    assert _calls(page)[1][2] == {"option_id": "bike_transit-1", "id": "s2"}


def test_delete_asks_first_and_no_cancels(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_saved(3, "Weekend away"), _saved(2, "Pickup trip")])
    _open_list(page)
    page.wait_for_function("document.querySelectorAll && document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.saved-item').length === 2")
    _q(page, ".saved-item >> nth=0 >> button.saved-delete").click()
    assert "Discard?" in _q(page, ".saved-item >> nth=0").inner_text() and _calls(page) == []
    _q(page, ".saved-item >> nth=0 >> button.saved-delete-no").click()
    assert _q(page, ".saved-item >> nth=0 >> button.saved-delete").count() == 1 and _calls(page) == []
    _q(page, ".saved-item >> nth=0 >> button.saved-delete").click()
    _q(page, ".saved-item >> nth=0 >> button.saved-delete-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.saved-item').length === 1")
    assert _calls(page) == [["hamburg_mobility", "plan_discard", {"id": "s3"}, None, False, True]]
    assert "Pickup trip" in _q(page, ".saved-item").inner_text()


def test_opening_a_saved_plan_books_nothing(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_saved(2, "Pickup trip")])
    _open_list(page)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.saved-open')")
    _q(page, "button.saved-open").click()
    page.wait_for_function("window.calls.length === 1")
    assert not [c for c in _calls(page) if c[1] == "cambio_book"]


def test_screenshot_saved_list(browser):
    page = _panel(browser, plan=PLAN)
    _setup(page, [_saved(3, "Weekend away"), _saved(2, "Pickup trip", "bike_transit-1")])
    page.evaluate("""() => { const hm = document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.hm');
      hm.classList.add('dark'); hm.style.setProperty('--card-background-color', '#1c1c1c');
      hm.style.setProperty('--primary-text-color', '#e1e1e1'); hm.style.setProperty('--primary-background-color', '#111'); }""")
    _open_list(page)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.saved-item').length === 2")
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_saved_plans.png")


def _calendar(page, rec):
    _open_list(page)
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.saved-calendar')")
    _q(page, ".saved-item >> nth=0 >> button.saved-calendar").click()
    return page.evaluate("window.opened")


def test_add_to_calendar_opens_claude_with_the_id_name_and_the_other_adult(browser):
    from urllib.parse import parse_qs, urlparse
    members = [{"name": "Test", "kind": "adult"}, {"name": "Ada", "kind": "adult"}, {"name": "Cleo", "kind": "child"}]
    page = _panel(browser, plan=PLAN, members=members)
    _setup(page, [_saved(2, "Pickup trip")])
    opened = _calendar(page, None)
    assert len(opened) == 1 and opened[0][1] == "_blank"
    url = urlparse(opened[0][0])
    assert (url.scheme, url.netloc, url.path) == ("https", "claude.ai", "/new")
    prompt = parse_qs(url.query)["q"][0]
    assert prompt == ("Add my saved Hamburg Mobility trip s2 (Pickup trip) to my Google Calendar: travel there with a 15 min buffer, "
                      "the stay at the destination, and the trip back. Invite Ada. Show me the events before creating them.")
    assert _calls(page) == []  # nothing is called in Home Assistant


def test_calendar_prompt_omits_the_invite_without_another_adult(browser):
    from urllib.parse import parse_qs, urlparse
    page = _panel(browser, plan=PLAN, members=[{"name": "Test", "kind": "adult"}, {"name": "Cleo", "kind": "child"}])
    _setup(page, [_saved(2, "Pickup trip")])
    prompt = parse_qs(urlparse(_calendar(page, None)[0][0]).query)["q"][0]
    assert "Invite" not in prompt and prompt.endswith("the trip back. Show me the events before creating them.")


def test_save_names_the_draft_the_panel_shows(browser):
    # Chat may have replaced the server's open plan; the panel saves the route it shows.
    page = _panel(browser, plan=dict(PLAN, draft_id="d-panel"))
    _q(page, ".opt >> nth=1").click(position={"x": 20, "y": 10})
    _q(page, ".opt >> nth=1 >> button.save-plan").click()
    page.wait_for_function("window.calls.length === 1")
    assert _calls(page)[0][2] == {"option_id": "bike_transit-1", "draft_id": "d-panel"}
