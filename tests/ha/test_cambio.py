"""Cambio account: config/options flow, services and the confirm guards."""
import functools
import re

import pytest
from yarl import URL
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.hamburg_mobility import services
from custom_components.hamburg_mobility.core import planner

from custom_components.hamburg_mobility.const import DOMAIN

BASE = "https://my.cambio-carsharing.de/cwapi"
TOKEN = f"{BASE}/cwLogin/login/oauth/token"
RELATIONS = f"{BASE}/cwLogin/login/login/self/relation"
REQUEST = re.compile(rf"{re.escape(BASE)}/be/driver/4711/bookingRequest.*")
CONFIRM = f"{BASE}/be/driver/4711/bookingProposal/p1/confirm"
CHANGE_REQUEST = f"{BASE}/be/driver/4711/bookingChangeRequest"
CHANGE_CONFIRM = f"{BASE}/be/driver/4711/bookingChangeProposal/c9/confirm"
BOOKINGS = re.compile(rf"{re.escape(BASE)}/be/driver/4711/booking\?.*")
CREDS = {"cambio_username": "me@example.com", "cambio_password": "pw", "cambio_pin": "1234"}
BOOKING = {"data": {"id": 99, "bookingPeriod": {"begin": "2026-12-05T08:00", "end": "2026-12-05T18:00"},
                    "bookingObject": {"station": {"displayName": "Falkenried"},
                                      "vehicleClass": {"displayName": "M Kombi"}}}}


def proposal(pid="p1", lat=53.5826, lon=9.9766):
    return {"id": pid, "requestedStation": False, "requestedVehicleClass": True, "requestedBookingPeriod": True,
            "bookingPeriod": {"begin": "2026-12-05T08:00", "end": "2026-12-05T18:00"},
            "bookingObject": {"station": {"id": "31-1911", "displayName": "Falkenried",
                                          "geoposition": {"latitude": lat, "longitude": lon}},
                              "vehicleClass": {"id": "31-514", "displayName": "M Hochdachkombi"}}}


def mock_login(m):
    m.post(TOKEN, payload={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
    m.get(RELATIONS, payload={"data": {"items": [{"relationID": 4711, "relationMode": "DRIVER"}]}})
    m.put(TOKEN, payload={"access_token": "a2", "refresh_token": "r2", "expires_in": 3600})


def account_calls(m):
    return [k for k in m.requests if "my.cambio-carsharing.de" in str(k[1])]


async def test_config_flow_bad_credentials_show_invalid_auth_and_create_nothing(hass, api):
    api.post(TOKEN, status=401, payload={"error": "invalid_grant"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(CREDS))
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "invalid_auth"}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_config_flow_shows_cambio_error_text_when_login_step_fails(hass, api):
    api.post(TOKEN, payload={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
    api.get(RELATIONS, status=403, payload={"error": "tfa_required"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(CREDS))
    assert result["errors"] == {"base": "cannot_connect"}
    assert "HTTP 403: tfa_required" in result["description_placeholders"]["error_detail"]


async def test_config_flow_stores_credentials_after_a_successful_login(hass, api):
    mock_login(api)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], dict(CREDS))
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"] == CREDS
    await hass.async_block_till_done()


@pytest.mark.parametrize("data,errors", [
    ({"cambio_username": "me@example.com"}, {"base": "cambio_incomplete"}),
    ({**CREDS, "cambio_pin": "12ab"}, {"cambio_pin": "invalid_pin"}),
])
async def test_config_flow_rejects_incomplete_input_without_calling_cambio(hass, api, data, errors):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    assert result["errors"] == errors and not account_calls(api)


async def test_options_flow_validates_and_can_remove_the_account(hass, setup, api):
    entry = await setup(dict(CREDS))
    api.post(TOKEN, status=401, payload={"error": "invalid_grant"})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**CREDS, "cambio_password": "bad"})
    assert result["errors"] == {"base": "invalid_auth"}

    result = await hass.config_entries.options.async_configure(result["flow_id"], {"contact": "x@example.org"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.cambio_account is None  # emptied fields override the setup data


@pytest.mark.parametrize("service,data", [
    ("cambio_availability", {"begin": "2026-12-05T08:00:00", "end": "2026-12-05T18:00:00", "profile": "alone"}),
    ("cambio_book", {"proposal_id": "p1", "confirm": True}),
    ("cambio_bookings", {}),
    ("cambio_cancel", {"booking_id": "99", "confirm": True}),
])
async def test_services_without_account_raise_a_clear_error(hass, setup, call, api, service, data):
    await setup()
    with pytest.raises(ServiceValidationError, match="No Cambio account is configured"):
        await call(service, **data)
    assert not account_calls(api)


async def test_book_without_confirm_is_refused_and_makes_no_http_call(hass, setup, call, api):
    await setup(dict(CREDS))
    for confirm in (False, "no"):
        with pytest.raises(ServiceValidationError, match="costs money"):
            await call("cambio_book", proposal_id="p1", confirm=confirm)
    assert not account_calls(api)


async def test_book_with_confirm_calls_confirm_endpoint_once(hass, setup, call, api):
    await setup(dict(CREDS))
    mock_login(api)
    api.post(CONFIRM, payload=BOOKING)
    res = await call("cambio_book", proposal_id="p1", confirm=True)
    assert res["booked"] is True and res["booking"]["id"] == "99" and res["booking"]["station"] == "Falkenried"
    assert len(api.requests[("POST", URL(CONFIRM))]) == 1
    assert api.requests[("POST", URL(CONFIRM))][0].kwargs["json"] == {"data": {"pin": "1234"}}


async def test_book_without_pin_is_refused_before_any_call(hass, setup, call, api):
    await setup({k: v for k, v in CREDS.items() if k != "cambio_pin"})
    with pytest.raises(ServiceValidationError, match="No Cambio PIN"):
        await call("cambio_book", proposal_id="p1", confirm=True)
    assert not account_calls(api)


async def test_cancel_without_confirm_is_refused_and_with_confirm_cancels(hass, setup, call, api):
    await setup(dict(CREDS))
    with pytest.raises(ServiceValidationError, match="Not executed"):
        await call("cambio_cancel", booking_id="99", confirm=False)
    assert not account_calls(api)

    mock_login(api)
    api.post(CHANGE_REQUEST, payload={"data": {"bookingChangeProposals": [{"id": "c9"}]}})
    api.post(CHANGE_CONFIRM, payload={"data": {}})
    res = await call("cambio_cancel", booking_id="99", confirm=True)
    assert res == {"booking_id": "99", "cancelled": True}
    assert len(api.requests[("POST", URL(CHANGE_CONFIRM))]) == 1


async def test_availability_by_profile_returns_proposals_and_books_nothing(hass, setup, call, api):
    await setup(dict(CREDS))
    mock_login(api)
    api.post(REQUEST, payload={"data": {"bookingProposals": [proposal()]}})
    res = await call("cambio_availability", location="53.5776,9.9763", profile="alone",
                     begin="2026-12-05T08:00:00", end="2026-12-05T18:00:00")
    assert res["query"]["vehicle_class_id"] == "31-514"  # estate carries the bike; from the cached stations
    (p,) = res["proposals"]
    assert p["id"] == "p1" and p["station_name"] == "Falkenried" and p["requested_period"] is True
    assert "cambio_book" in res["note"]
    (req,) = [c for (meth, u), calls in api.requests.items() if REQUEST.match(str(u)) for c in calls]
    assert req.kwargs["json"]["data"]["centerPosition"] == {"latitude": 53.5776, "longitude": 9.9763}
    assert not any("proposal" in str(u) and "confirm" in str(u) for _, u in account_calls(api))


async def test_availability_sorts_nearest_first_and_limits(hass, setup, call, api):
    await setup(dict(CREDS))
    mock_login(api)
    far, near, mid = proposal("far", 53.60, 10.10), proposal("near", 53.5777, 9.9764), proposal("mid", 53.59, 9.99)
    api.post(REQUEST, payload={"data": {"bookingProposals": [far, near, mid]}})
    res = await call("cambio_availability", location="53.5776,9.9763", profile="alone",
                     begin="2026-12-05T08:00:00", end="2026-12-05T18:00:00", limit=2)
    assert [p["id"] for p in res["proposals"]] == ["near", "mid"] and res["total_proposals"] == 3
    assert res["proposals"][0]["distance_m"] < res["proposals"][1]["distance_m"]


async def test_availability_unknown_class_and_bad_window(hass, setup, call, api):
    await setup(dict(CREDS))
    with pytest.raises(ServiceValidationError, match="Unknown vehicle class"):
        await call("cambio_availability", vehicle_class="Ferrari", begin="2026-12-05T08:00:00",
                   end="2026-12-05T18:00:00")
    with pytest.raises(ServiceValidationError, match="end must be after begin"):
        await call("cambio_availability", profile="alone", begin="2026-12-05T18:00:00", end="2026-12-05T08:00:00")


async def test_cambio_login_failure_surfaces_as_error_without_credentials(hass, setup, call, api):
    await setup(dict(CREDS))
    api.post(TOKEN, status=401, payload={"error": "invalid_grant"})
    with pytest.raises(HomeAssistantError, match="Cambio login failed") as err:
        await call("cambio_bookings")
    assert "pw" not in str(err.value)


async def test_plan_trip_with_return_at_checks_availability(hass, setup, call, api, monkeypatch):
    # The car is not in the top four for this trip, so this test sees every option.
    monkeypatch.setattr(services, "plan_trip_result", functools.partial(planner.plan_trip_result, max_options=None))
    await setup(dict(CREDS))
    mock_login(api)
    api.post(REQUEST, payload={"data": {"bookingProposals": [proposal()]}})
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
                     when="2026-12-05T07:30:00", profile="alone", return_at="2026-12-05T17:30:00")
    (car,) = [o for o in res["options"] if o["strategy"] == "car_share"]
    assert car["availability"]["checked"] is True and car["availability"]["proposal_id"] == "p1"

    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
                     when="2026-12-05T07:30:00", profile="alone")
    (car,) = [o for o in res["options"] if o["strategy"] == "car_share"]
    assert car["availability"] == {"checked": False, "reason": "give return_at to check Cambio availability"}


async def test_plan_trip_return_leave_at_gives_cambio_return_at(hass, setup, call, api):
    await setup(dict(CREDS))
    mock_login(api)
    api.post(REQUEST, payload={"data": {"bookingProposals": [proposal()]}})
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
                     when="2026-12-05T07:30:00", profile="alone", return_leave_at="2026-12-05T17:00:00")
    assert res["cambio_return_at"] == "2026-12-05T17:45:00+01:00"
