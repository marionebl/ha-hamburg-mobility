"""Booking a Cambio car from a card: only an explicit confirmation calls cambio_book. hass.callService is mocked."""
import json
import pathlib

import pytest

from test_gm_style import DATA, PLAN, _leg, _option, P, browser  # noqa: F401

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "custom_components/hamburg_mobility/frontend"
AVAIL = {"checked": True, "proposal_id": "p-42", "station": "Falkenried", "class": "M Kombi",
         "begin": "2026-12-05T10:15:00+01:00", "end": "2026-12-05T18:00:00+01:00"}


def _plan(availability):
    car = _leg("car", 56, P[1], P[4], "Station", "Ziel", 601, distance_m=82400)
    cs = _option(2, "car_share", [car], "Cambio")
    cs["availability"] = availability
    transit = _option(0, "transit", [_leg("u_bahn", 20, P[0], P[4], "A", "B", 600, line="U1")], "x")
    transit["availability"] = None
    return dict(PLAN, options=[transit, cs])


def _panel(browser, availability=AVAIL, mode="ok", plan=None, members=None, pre=None, states=None, folded=False, rules=None, opened=None, query="", fresh=False, saved=()):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.set_default_timeout(5000)
    page.route("https://tile.openstreetmap.org/**", lambda r: r.abort())
    page.route("https://unpkg.com/leaflet@1.9.4/dist/leaflet.js", lambda r: r.fulfill(path="/tmp/leaflet.js", content_type="text/javascript"))
    page.route("https://unpkg.com/leaflet@1.9.4/dist/leaflet.css", lambda r: r.fulfill(path="/tmp/leaflet.css", content_type="text/css"))
    page.route("https://hm.test/**", lambda r: r.fulfill(
        path=str(FRONTEND / r.request.url.split("/")[-1].split("?")[0]), content_type="text/javascript; charset=utf-8")
        if r.request.url.split("/")[-1].split("?")[0].endswith(".js") else r.fulfill(body="<body></body>", content_type="text/html"))
    if pre:
        pre(page)  # extra routes, registered last so they win
    page.goto(f"https://hm.test/index.html{query}")
    data = dict(DATA, plan=plan or _plan(availability), map_provider="osm", party_members=members or [], party_rules=rules or [])
    page.evaluate("""async ([data, mode, states, opened, saved]) => {
      await import('/hamburg-mobility-panel.js?v=t');
      window.opened = []; window.open = (...a) => { window.opened.push(a); return null; }; window.calls = []; window.saved = saved; window.cur = null; window.openData = opened; window.mode = mode; window.release = null;
      const el = document.createElement('hamburg-mobility-panel');
      document.body.style.margin = '0'; document.body.append(el);
      el.hass = {
        user: { name: 'Test User' }, states,
        callApi: async (method, path) => { if (String(path).includes('suggest')) return []; window.reloads = (window.reloads || 0) + 1; return window.cur || data; },
        connection: { subscribeEvents: async (cb) => { window.planUpdated = cb; return () => {}; } },
        callWS: async (msg) => { (window.wsCalls ||= []).push(msg); if (window.planGate) await window.planGate(msg); return { response: { notes: [] } }; },
        callService: async (...args) => {
          const svc = args[1];
          if (window.failSvc === svc && window.failWith !== undefined) { const f = window.failWith; if (window.failOnce) { window.failWith = undefined; } throw f; }
          if (svc === 'plans_saved') return { response: { plans: window.saved } };
          window.calls.push(args);
          if (svc === 'plan_open') { window.cur = window.openData; return { response: {} }; }
          if (svc === 'plan_save') return { response: {} };
          if (svc === 'plan_discard') { window.saved = window.saved.filter((p) => p.id !== args[2].id); window.discarded = args[2]; if (args[2].draft_id || args[2].id === (window.cur && window.cur.plan && (window.cur.plan.saved_id || window.cur.plan.draft_id))) window.cur = { ...(window.cur || {}), plan: null }; return { response: { discarded: 'x' } }; }
          if (svc === 'plan_delete') { window.saved = window.saved.filter((p) => p.id !== args[2].id); return { response: { deleted: args[2].id } }; }
          if (window.mode === 'slow') await new Promise((r) => { window.release = r; });
          if (window.mode === 'error') throw new Error('Proposal expired');
          return { response: { booked: true, booking: { id: '9001', station: 'Falkenried', class: 'M Kombi',
                                                        begin: '2026-12-05T10:15:00+01:00', end: '2026-12-05T18:00:00+01:00' } } };
        },
      };
    }""", [data, mode, states or {}, opened, list(saved)])
    if fresh:  # the panel starts empty even though the server holds a plan; the saved list is the start screen
        page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('details.saved')")
        return page
    if not query:  # tests of the plan cards work with a plan that was just planned from the form (the panel does not show the server's last plan)
        page.evaluate("async () => { const el = document.querySelector('hamburg-mobility-panel'); while (!el._unsub) await new Promise((r) => setTimeout(r, 10)); await el._reload(); }")
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.opt').length >= 1")
    if not folded:  # party and modes are folded by default; most tests work with them open
        page.evaluate("() => { const r = document.querySelector('hamburg-mobility-panel').shadowRoot; const b = r.querySelector('.pm-sum'); if (b && r.querySelector('.pm-body').hidden) b.click(); }")
    return page


def _q(page, sel):
    return page.locator(f"hamburg-mobility-panel {sel}")


def _calls(page):
    return page.evaluate("window.calls")


def test_book_button_only_on_checked_car_share(browser):
    page = _panel(browser)
    assert _q(page, ".opt >> nth=1 >> button.book").count() == 1
    assert _q(page, ".opt >> nth=0 >> .book-row").count() == 0  # a transit card has nothing to book
    page = _panel(browser, availability={"checked": False, "reason": "x"})
    assert _q(page, "button.book").count() == 0
    assert "Set a return time to book" in _q(page, ".opt >> nth=1").inner_text()


def test_book_and_cancel_do_not_call_the_service(browser):
    page = _panel(browser)
    _q(page, "button.book").click()
    box = _q(page, ".confirm-book")
    text = box.inner_text()
    assert "Falkenried" in text and "M Kombi" in text and "10:15" in text and "18:00" in text
    assert _q(page, "button.confirm-book-yes").inner_text() == "Confirm booking"
    assert _calls(page) == []  # opening the confirmation books nothing
    _q(page, "button.confirm-book-no").click()
    assert _calls(page) == [] and _q(page, ".confirm-book").count() == 0 and _q(page, "button.book").count() == 1


def test_confirm_calls_cambio_book_once_even_on_double_click(browser):
    page = _panel(browser, mode="slow")
    _q(page, "button.book").click()
    yes = _q(page, "button.confirm-book-yes")
    yes.dblclick()
    assert page.evaluate("window.calls.length") == 1
    assert _q(page, "button.confirm-book-yes").is_disabled() and _q(page, "button.confirm-book-no").is_disabled()
    page.evaluate("window.release()")
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.booked')")
    assert _calls(page) == [["hamburg_mobility", "cambio_book", {"proposal_id": "p-42", "confirm": True}, None, False, True]]
    booked = _q(page, ".booked").inner_text()
    assert booked.startswith("Booked: Falkenried") and "10:15–18:00" in booked and "9001" in booked and "05.12." not in booked  # the trip is on that day
    assert _q(page, "button.book").count() == 0 and _q(page, "button.confirm-book-yes").count() == 0


def test_booking_error_is_shown_on_the_card(browser):
    page = _panel(browser, mode="error")
    _q(page, "button.book").click()
    _q(page, "button.confirm-book-yes").click()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.book-err')")
    msg = _q(page, ".book-err").inner_text()
    assert "Proposal expired" in msg and "Plan again" in msg
    assert len(_calls(page)) == 1 and _q(page, ".booked").count() == 0


def test_screenshot_confirmation(browser):
    import os
    page = _panel(browser)
    page.evaluate("""() => { const hm = document.querySelector('hamburg-mobility-panel').shadowRoot.querySelector('.hm');
      hm.classList.add('dark'); hm.style.setProperty('--card-background-color', '#1c1c1c');
      hm.style.setProperty('--primary-text-color', '#e1e1e1'); hm.style.setProperty('--primary-background-color', '#111'); }""")
    _q(page, "button.book").scroll_into_view_if_needed()
    _q(page, "button.book").click()
    _q(page, ".confirm-book").scroll_into_view_if_needed()
    if os.environ.get("HM_SHOT_DIR"):
        page.screenshot(path=f"{os.environ['HM_SHOT_DIR']}/gm_style_book_confirm.png")
