"""Standalone Cambio booking from the panel: check, book with a confirm step, cancel with a confirm step. hass.callService is mocked."""
from test_book import _panel, _q  # noqa: F401
from test_gm_style import browser  # noqa: F401

STATIONS = [
    {"id": "s-far", "name": "Altona Bahnhof", "lat": 53.55, "lon": 9.93, "vehicle_count": 2,
     "classes": [{"id": "c-m", "name": "M Kombi"}]},
    {"id": "s-grin", "name": "Grindelbg hvvswitch", "lat": 53.5675, "lon": 9.9855, "vehicle_count": 4,
     "classes": [{"id": "c-m", "name": "M Kombi"}, {"id": "c-s", "name": "S Kleinwagen"}]},
]
HOME = {"zone.home": {"state": "zoning", "attributes": {"latitude": 53.568, "longitude": 9.985, "friendly_name": "Home"}}}
PROPOSAL = {"id": "pr-1", "station_id": "s-grin", "station_name": "Grindelbg hvvswitch", "class_id": "c-s", "class_name": "S Kleinwagen",
            "begin": "2026-12-06T12:15:00+01:00", "end": "2026-12-06T18:00:00+01:00", "requested_station": True,
            "requested_class": True, "requested_period": True, "range_required": False}
SHIFTED = dict(PROPOSAL, id="pr-2", begin="2026-12-06T12:30:00+01:00", requested_period=False)
ECAR = dict(PROPOSAL, id="pr-3", range_required=True)
BOOKING = {"id": "b-7", "station": "Grindelbg hvvswitch", "class": "S Kleinwagen", "vehicle": "HH-CB 12",
           "begin": "2026-12-07T09:00:00+01:00", "end": "2026-12-07T12:00:00+01:00", "cancelled": False}


def _cambio(browser, proposals=(PROPOSAL,), bookings=(BOOKING,)):
    page = _panel(browser, states=HOME)
    page.evaluate("""async ([stations, proposals, bookings]) => {
      const el = document.querySelector('hamburg-mobility-panel');
      window.proposals = proposals; window.bookings = bookings; window.cambioCalls = [];
      const orig = el._hass.callService;
      el.hass = { ...el._hass, callService: async (...a) => {
        const svc = a[1];
        if (!svc.startsWith('cambio_')) return orig(...a);
        window.cambioCalls.push(a);
        if (svc === 'cambio_availability') return { response: { proposals: window.proposals } };
        if (svc === 'cambio_bookings') return { response: { bookings: window.bookings } };
        if (svc === 'cambio_book') {
          if (window.bookGate) await new Promise((r) => { window.release = r; });
          window.bookings = [...window.bookings, { id: 'b-new', station: 'Grindelbg hvvswitch', class: 'S Kleinwagen', begin: a[2].begin, end: a[2].end, cancelled: false }];
          return { response: { booked: true, booking: { id: 'b-new', station: 'Grindelbg hvvswitch' } } };
        }
        window.bookings = window.bookings.filter((b) => b.id !== a[2].booking_id);
        return { response: { booking_id: a[2].booking_id, cancelled: true } };
      } };
      window.cur = { ...(await el._hass.callApi('GET', 'map')), cambio: stations };
      await el._reload();
    }""", [STATIONS, list(proposals), list(bookings)])
    _q(page, "details.cambio > summary").click()
    return page


def _cc(page):
    return page.evaluate("window.cambioCalls")


def _check(page):
    _q(page, "button.cb-check").click()
    page.wait_for_selector("hamburg-mobility-panel .cb-prop")


def test_check_availability_sends_station_class_and_times(browser):
    page = _cambio(browser)
    assert _q(page, "select.cb-station").input_value() == "s-grin"  # the station nearest to home comes first
    _q(page, "select.cb-station").select_option("s-grin")
    _q(page, "select.cb-class").select_option(label="S Kleinwagen")
    _q(page, "input.cb-begin").fill("2026-12-06T12:15")
    _q(page, "input.cb-end").fill("2026-12-06T18:00")
    _check(page)
    avail = [c for c in _cc(page) if c[1] == "cambio_availability"]
    assert avail == [["hamburg_mobility", "cambio_availability", {
        "station_id": "s-grin", "vehicle_class": "c-s", "begin": "2026-12-06 12:15:00", "end": "2026-12-06 18:00:00"}, None, False, True]]
    text = _q(page, ".cb-prop").inner_text()
    assert "Grindelbg hvvswitch" in text and "S Kleinwagen" in text and "12:15" in text and "18:00" in text


def test_deviating_and_range_proposals(browser):
    page = _cambio(browser, proposals=(PROPOSAL, SHIFTED, ECAR))
    _check(page)
    props = _q(page, ".cb-prop")
    assert props.count() == 3
    assert "Differs" not in props.nth(0).inner_text() and "Differs" in props.nth(1).inner_text()
    assert props.nth(2).locator("button.cb-book").is_disabled() and "range" in props.nth(2).inner_text().lower()


def test_book_alone_does_not_call_cambio_book(browser):
    page = _cambio(browser)
    _check(page)
    _q(page, "button.cb-book").click()
    text = _q(page, ".cambio .confirm-book").inner_text()
    assert "Grindelbg hvvswitch" in text and "S Kleinwagen" in text and "12:15" in text and "18:00" in text
    assert _q(page, ".cambio button.confirm-book-yes").inner_text() == "Confirm booking"
    assert not [c for c in _cc(page) if c[1] == "cambio_book"]
    _q(page, ".cambio button.confirm-book-no").click()
    assert not [c for c in _cc(page) if c[1] == "cambio_book"] and _q(page, ".cambio .confirm-book").count() == 0


def test_confirm_books_once_even_on_double_click(browser):
    page = _cambio(browser)
    page.evaluate("window.bookGate = true")
    _check(page)
    _q(page, "button.cb-book").click()
    _q(page, ".cambio button.confirm-book-yes").dblclick()
    assert [c for c in _cc(page) if c[1] == "cambio_book"] == [["hamburg_mobility", "cambio_book", {"proposal_id": "pr-1", "confirm": True}, None, False, True]]
    page.evaluate("window.release()")
    page.wait_for_selector("hamburg-mobility-panel .cambio .booked")
    assert "b-new" in _q(page, ".cambio .booked").inner_text()
    assert len([c for c in _cc(page) if c[1] == "cambio_book"]) == 1
    assert _q(page, ".cb-booking").count() == 2  # the list was refreshed after the booking


def test_booking_error_is_shown(browser):
    page = _cambio(browser)
    _check(page)
    page.evaluate("""() => { const el = document.querySelector('hamburg-mobility-panel'); const f = el._hass.callService;
      el.hass = { ...el._hass, callService: async (...a) => { if (a[1] === 'cambio_book') throw new Error('gone'); return f(...a); } }; }""")
    _q(page, "button.cb-book").click()
    _q(page, ".cambio button.confirm-book-yes").click()
    page.wait_for_selector("hamburg-mobility-panel .cambio .book-err")
    assert "gone" in _q(page, ".cambio .book-err").inner_text() and "expired" in _q(page, ".cambio .book-err").inner_text()


def test_cancel_booking_needs_a_second_confirm(browser):
    page = _cambio(browser)
    page.wait_for_selector("hamburg-mobility-panel .cb-booking")
    assert "Grindelbg hvvswitch" in _q(page, ".cb-booking").inner_text()
    _q(page, "button.cb-cancel").click()
    assert not [c for c in _cc(page) if c[1] == "cambio_cancel"]  # the first click only asks
    _q(page, "button.cb-cancel-no").click()
    assert not [c for c in _cc(page) if c[1] == "cambio_cancel"] and _q(page, ".cb-booking").count() == 1
    _q(page, "button.cb-cancel").click()
    _q(page, "button.cb-cancel-yes").dblclick()
    page.wait_for_function("document.querySelector('hamburg-mobility-panel').shadowRoot.querySelectorAll('.cb-booking').length === 0")
    assert [c for c in _cc(page) if c[1] == "cambio_cancel"] == [["hamburg_mobility", "cambio_cancel", {"booking_id": "b-7", "confirm": True}, None, False, True]]
