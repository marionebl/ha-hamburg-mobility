"""Cambio account client against mocked responses shaped like the web app's (see cambio_account.py)."""
import json
import re
from datetime import datetime

import aiohttp
import pytest
from aioresponses import CallbackResult, aioresponses
from hm_core import CambioAccount, CambioAuthError, CambioError
from hm_core.rules import BERLIN
from yarl import URL

BASE = "https://my.cambio-carsharing.de/cwapi"
TOKEN = f"{BASE}/cwLogin/login/oauth/token"
RELATIONS = f"{BASE}/cwLogin/login/login/self/relation"
REQUEST = re.compile(rf"{re.escape(BASE)}/be/driver/4711/bookingRequest.*")
CONFIRM = f"{BASE}/be/driver/4711/bookingProposal/p1/confirm"
CHANGE_REQUEST = f"{BASE}/be/driver/4711/bookingChangeRequest"
CHANGE_CONFIRM = f"{BASE}/be/driver/4711/bookingChangeProposal/c9/confirm"
BOOKINGS = re.compile(rf"{re.escape(BASE)}/be/driver/4711/booking\?.*")


def proposal(pid="p1", requested_period=True, lat=53.5826, lon=9.9766, cls="31-455"):
    """A proposal as the web app's templates read it."""
    return {
        "id": pid, "requestedStation": False, "requestedVehicleClass": True,
        "requestedBookingPeriod": requested_period,
        "bookingPeriod": {"begin": "2026-12-05T08:00", "end": "2026-12-05T18:00"},
        "bookingObject": {
            "station": {"id": "31-1911", "displayName": "Falkenried", "geoposition":
                        {"latitude": lat, "longitude": lon}},
            "vehicleClass": {"id": cls, "displayName": "M Kombi"},
            "vehicle": {"displayName": "Golf Variant"}, "bookingObjectRestrictions": []},
    }


def mock_login(m, tokens=1, expires_in=3600):
    def tok(n):
        return {"access_token": f"access{n}", "refresh_token": f"refresh{n}", "expires_in": expires_in,
                "token_type": "Bearer"}
    for n in range(tokens):
        m.post(TOKEN, payload=tok(n))  # password login, or refresh
    m.get(RELATIONS, payload={"data": {"items": [{"relationID": 4711, "relationMode": "DRIVER"}]}})
    m.put(TOKEN, payload=tok("rel"))  # relation selected


@pytest.fixture
async def session():
    async with aiohttp.ClientSession() as s:
        yield s


@pytest.fixture
def m():
    with aioresponses() as m:
        yield m


def sent(m, method, url):
    """kwargs of every call made to this URL."""
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == method and u == URL(url)
            for c in calls]


def sent_re(m, method, pattern):
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == method and pattern.match(str(u))
            for c in calls]


async def test_bad_credentials_raise_auth_error(session, m):
    m.post(TOKEN, status=401, payload={"error": "invalid_grant",
                                       "error_description": "Invalid resource owner password credential."})
    acc = CambioAccount(session, "nobody@example.com", "secret-pw")
    with pytest.raises(CambioAuthError) as err:
        await acc.login()
    assert "Invalid resource owner password credential" in str(err.value)
    assert "secret-pw" not in str(err.value)


async def test_login_sends_the_web_apps_form_then_selects_relation(session, m):
    mock_login(m)
    m.post(REQUEST, payload={"data": {"bookingProposals": []}})
    acc = CambioAccount(session, "me@example.com", "pw")
    await acc.check_availability("31-455", datetime(2026, 12, 5, 8, 0, tzinfo=BERLIN),
                                 datetime(2026, 12, 5, 18, 0, tzinfo=BERLIN), station_id="31-1911")
    (login,) = sent(m, "POST", TOKEN)
    assert login["data"] == {
        "client_id": "cwMobil", "client_secret": "2D587FCE-8146-4DE4-92E1-B1F7D630E267",
        "username": "me@example.com", "password": "pw", "culture": "de-DE",
        "grant_type": "password", "scope": "foo"}
    (rel,) = sent(m, "PUT", TOKEN)
    assert rel["data"] == {"relationID": "4711"} and rel["headers"]["Authorization"] == "Bearer access0"
    assert acc.driver_id == "4711"


async def test_token_is_reused_across_calls(session, m):
    mock_login(m)
    for _ in range(2):
        m.post(REQUEST, payload={"data": {"bookingProposals": [proposal()]}})
    acc = CambioAccount(session, "me@example.com", "pw")
    t = datetime(2026, 12, 5, 8, 0, tzinfo=BERLIN)
    await acc.check_availability("31-455", t, t.replace(hour=18), station_id="31-1911")
    await acc.check_availability("31-455", t, t.replace(hour=18), station_id="31-1911")
    assert len(sent(m, "POST", TOKEN)) == 1  # one login, no refresh
    calls = sent_re(m, "POST", REQUEST)
    assert len(calls) == 2 and calls[1]["headers"]["Authorization"] == "Bearer accessrel"


async def test_401_on_a_booking_call_refreshes_once_and_retries(session, m):
    mock_login(m, tokens=2)  # second POST on the token URL is the refresh
    m.post(REQUEST, status=401, payload={})
    m.post(REQUEST, payload={"data": {"bookingProposals": [proposal()]}})
    acc = CambioAccount(session, "me@example.com", "pw")
    t = datetime(2026, 12, 5, 8, 0, tzinfo=BERLIN)
    found = await acc.check_availability("31-455", t, t.replace(hour=18), station_id="31-1911")
    assert [p.id for p in found] == ["p1"]
    login, refresh = sent(m, "POST", TOKEN)
    assert refresh["data"] == {"grant_type": "refresh_token", "client_id": "cwMobil",
                               "client_secret": "2D587FCE-8146-4DE4-92E1-B1F7D630E267",
                               "refresh_token": "refreshrel"}  # from the relation token
    first, retry = sent_re(m, "POST", REQUEST)
    assert first["headers"]["Authorization"] == "Bearer accessrel"
    assert retry["headers"]["Authorization"] == "Bearer access1"


async def test_second_401_after_refresh_is_an_auth_error(session, m):
    mock_login(m, tokens=2)
    m.post(REQUEST, status=401, payload={})
    m.post(REQUEST, status=401, payload={})
    acc = CambioAccount(session, "me@example.com", "pw")
    t = datetime(2026, 12, 5, 8, 0, tzinfo=BERLIN)
    with pytest.raises(CambioAuthError):
        await acc.check_availability("31-455", t, t.replace(hour=18), station_id="31-1911")
    assert len(sent_re(m, "POST", REQUEST)) == 2  # one retry only


async def test_booking_request_body_station_and_center(session, m):
    mock_login(m)
    m.post(REQUEST, payload={"data": {"bookingProposals": []}}, repeat=True)
    acc = CambioAccount(session, "me@example.com", "pw")
    # 07:30:20 Berlin = 06:30:20 UTC: the format is local, minutes, no seconds; the end rounds up
    begin = datetime(2026, 12, 5, 7, 30, 20, tzinfo=BERLIN)
    end = datetime(2026, 12, 5, 17, 45, 1, tzinfo=BERLIN)
    await acc.check_availability("31-455", begin, end, center=(53.5776, 9.9763), max_deviation="PT30M")
    await acc.check_availability("31-455", begin, end, station_id="31-1911", max_deviation="PT0M")
    by_center, by_station = sent_re(m, "POST", REQUEST)
    assert by_center["json"] == {"data": {
        "vehicleClassID": "31-455",
        "bookingPeriod": {"begin": "2026-12-05T07:30", "end": "2026-12-05T17:46"},
        "requestedStationOnly": False, "requestedVehicleClassOnly": False,
        "requestedBookingPeriodOnly": False, "maxTimeDeviation": "PT30M",
        "centerPosition": {"latitude": 53.5776, "longitude": 9.9763}}}
    assert by_station["json"]["data"]["stationID"] == "31-1911"
    assert by_station["json"]["data"]["requestedBookingPeriodOnly"] is True
    assert by_station["json"]["data"]["maxTimeDeviation"] == "PT0M"
    assert "centerPosition" not in by_station["json"]["data"]
    assert by_center["params"] == {"usePartners": "false"}
    assert by_center["headers"]["Accept-Language"] == "de-DE"


async def test_proposals_are_parsed_from_the_bundle_fields(session, m):
    mock_login(m)
    m.post(REQUEST, payload={"data": {"bookingProposals": [proposal(requested_period=False), {"id": 7}]}})
    acc = CambioAccount(session, "me@example.com", "pw")
    t = datetime(2026, 12, 5, 8, 0, tzinfo=BERLIN)
    (p,) = await acc.check_availability("31-455", t, t.replace(hour=18), center=(53.57, 9.97))
    assert (p.id, p.station_id, p.station_name, p.class_id, p.class_name) == (
        "p1", "31-1911", "Falkenried", "31-455", "M Kombi")
    assert (p.lat, p.lon) == (53.5826, 9.9766) and not p.requested_period and p.requested_class
    assert p.begin == datetime(2026, 12, 5, 8, 0, tzinfo=BERLIN)
    json.dumps(p.to_dict())


async def test_book_sends_pin_to_confirm_endpoint(session, m):
    mock_login(m)
    m.post(CONFIRM, payload={"data": {"id": 99, "bookingPeriod": {"begin": "b", "end": "e"},
                                      "bookingObject": {"station": {"displayName": "Falkenried"},
                                                        "vehicleClass": {"displayName": "M Kombi"}}}})
    acc = CambioAccount(session, "me@example.com", "pw", pin="1234")
    booking = await acc.book("p1")
    assert booking["id"] == "99" and booking["station"] == "Falkenried" and booking["class"] == "M Kombi"
    (call,) = sent(m, "POST", CONFIRM)
    assert call["json"] == {"data": {"pin": "1234"}}


async def test_book_without_pin_makes_no_call(session, m):
    acc = CambioAccount(session, "me@example.com", "pw")
    with pytest.raises(CambioError, match="PIN"):
        await acc.book("p1")
    assert not m.requests


async def test_cancel_requests_change_then_confirms_it(session, m):
    mock_login(m)
    m.post(CHANGE_REQUEST, payload={"data": {"bookingChangeProposals": [{"id": "c9"}]}})
    m.post(CHANGE_CONFIRM, payload={"data": {}})
    acc = CambioAccount(session, "me@example.com", "pw", pin="1234")
    assert await acc.cancel("99") == {"booking_id": "99", "cancelled": True}
    assert sent(m, "POST", CHANGE_REQUEST)[0]["json"] == {"data": {"bookingID": "99", "changeType": "CANCEL"}}
    assert sent(m, "POST", CHANGE_CONFIRM)[0]["json"] == {"data": {"pin": "1234"}}


async def test_bookings_list(session, m):
    mock_login(m)
    m.get(BOOKINGS, payload={"data": {"items": [{"id": 5, "bookingPeriod": {"begin": "b", "end": "e"},
                                                 "bookingObject": {"station": {"displayName": "X"}}}]}})
    acc = CambioAccount(session, "me@example.com", "pw")
    (b,) = await acc.bookings()
    assert b["id"] == "5" and b["station"] == "X" and b["cancelled"] is False


async def test_server_error_becomes_cambio_error_without_secrets(session, m):
    mock_login(m)
    m.post(REQUEST, status=422, payload={"header": {"notifications": [{"code": "40.13.010", "message": "Zu spaet"}]}})
    acc = CambioAccount(session, "me@example.com", "pw")
    t = datetime(2026, 12, 5, 8, 0, tzinfo=BERLIN)
    with pytest.raises(CambioError, match="Zu spaet") as err:
        await acc.check_availability("31-455", t, t.replace(hour=18), station_id="31-1911")
    assert not isinstance(err.value, CambioAuthError) and "access" not in str(err.value)
