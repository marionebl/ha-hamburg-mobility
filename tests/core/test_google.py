"""Google Maps Platform (server key): Places text search, Routes car legs, Air Quality.

Response fixtures are shaped after Google's documented responses (see tests/fixtures/google_*.json).
"""
import json
import re
from datetime import datetime, timedelta, timezone

import pytest
from aioresponses import CallbackResult
import functools

from hm_core import Place, plan_trip_result as _plan_trip_result
from hm_core.geo import decode_polyline
from hm_core.google import GoogleClient, GoogleError
from hm_core.rules import BERLIN

# These tests check the strategies and rules, so they see every option, not the top four.
plan_trip_result = functools.partial(_plan_trip_result, max_options=None)
from test_planner import SAT, api, session  # noqa: F401  (fixtures)

KEY = "AIza-SERVER-SECRET"
PLACES = "https://places.googleapis.com/v1/places:searchText"
ROUTES = "https://routes.googleapis.com/directions/v2:computeRoutes"
AIR = "https://airquality.googleapis.com/v1/currentConditions:lookup"
HOHELUFT = (53.5776, 9.9763)
BLANKENESE = (53.559, 9.806)
GEO = re.compile(r"https://api\.transitous\.org/api/v1/geocode.*")


def sent(m, url):
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == "POST" and str(u) == url
            for c in calls]


def sent_geocodes(m):
    return [c for (meth, u), calls in m.requests.items() if GEO.match(str(u)) for c in calls]


def google_hosts(m):
    return [str(u) for (_, u) in m.requests if "googleapis.com" in str(u)]


@pytest.fixture
def places(api, fixture):
    api.post(PLACES, payload=fixture("google_places_text_search.json"), repeat=True)
    return api


@pytest.fixture
def routes(api, fixture):
    api.post(ROUTES, payload=fixture("google_routes_drive.json"), repeat=True)
    return api


# --- Places ---------------------------------------------------------------------------------

async def test_places_resolves_free_text_with_mask_and_hamburg_bias(session, places):
    res = await plan_trip_result(session, "Forty's Farm", BLANKENESE, SAT, False, "alone", google_key=KEY)
    assert res.origin == Place("Forty's Farm", 53.5611, 9.7905)
    (req,) = sent(places, PLACES)
    assert req["headers"]["X-Goog-Api-Key"] == KEY
    assert req["headers"]["X-Goog-FieldMask"] == "places.displayName,places.location"
    assert req["json"] == {
        "textQuery": "Forty's Farm", "languageCode": "de", "regionCode": "DE", "pageSize": 1,
        "locationBias": {"circle": {"center": {"latitude": 53.55, "longitude": 10.0}, "radius": 50000.0}},
    }
    assert not sent_geocodes(places)  # Transitous geocoder not needed


@pytest.mark.parametrize("failure", [
    {"status": 500, "payload": {"error": {"code": 500, "status": "INTERNAL"}}},
    {"status": 403, "payload": {"error": {"code": 403, "status": "PERMISSION_DENIED"}}},
    {"payload": {}},  # documented: no match gives an empty object
])
async def test_places_error_or_no_result_falls_back_to_transitous(session, api, failure):
    api.post(PLACES, repeat=True, **failure)
    res = await plan_trip_result(session, "Hoheluftbrücke", BLANKENESE, SAT, False, "alone", google_key=KEY)
    assert res.origin.name == "Hoheluftbrücke"
    assert len(sent_geocodes(api)) == 1


async def test_places_results_are_cached_for_a_day(session, places):
    for _ in range(2):
        await plan_trip_result(session, "Forty's Farm", BLANKENESE, SAT, False, "alone", google_key=KEY)
    assert len(sent(places, PLACES)) == 1


async def test_coordinates_and_places_do_not_call_places_api(session, places):
    await plan_trip_result(session, HOHELUFT, BLANKENESE, SAT, False, "alone", google_key=KEY)
    assert not sent(places, PLACES)


# --- Routes ---------------------------------------------------------------------------------

def _car(res, variant="direct"):
    return next(o for o in res.options if o.strategy == "car_share" and o.variant == variant)


async def test_routes_car_leg_uses_google_duration_polyline_and_departure_time(session, routes, fixture):
    res = await plan_trip_result(session, HOHELUFT, BLANKENESE, SAT, False, "alone", google_key=KEY)
    car = _car(res).legs[-1]
    assert car.duration_s == 1320 and car.distance_m == 14250
    assert car.geometry == decode_polyline(
        fixture("google_routes_drive.json")["routes"][0]["polyline"]["encodedPolyline"], 5)
    assert car.provider_note.startswith("Cambio is station-based") and "Google Routes, with traffic" in car.provider_note
    assert (car.end - car.start).total_seconds() == 1320
    (req,) = sent(routes, ROUTES)
    assert req["headers"]["X-Goog-Api-Key"] == KEY
    assert req["headers"]["X-Goog-FieldMask"] == "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline"
    body = req["json"]
    assert body["travelMode"] == "DRIVE" and body["routingPreference"] == "TRAFFIC_AWARE"
    assert "arrivalTime" not in body
    depart = datetime.fromisoformat(body["departureTime"].replace("Z", "+00:00"))
    assert depart == car.start.astimezone(timezone.utc)
    # the Transitous CAR call is dropped when Google answers
    assert not any(c.get("directModes") == "CAR" for c in routes.calls) and len(routes.calls) == 4


async def test_routes_arrive_by_pins_the_drive_to_the_arrival_time(session, routes):
    res = await plan_trip_result(session, HOHELUFT, BLANKENESE, SAT, True, "alone", google_key=KEY)
    car = _car(res).legs[-1]
    assert car.end == SAT and car.duration_s == 1320
    (req,) = sent(routes, ROUTES)
    assert "arrivalTime" not in req["json"]  # not supported for DRIVE: departure is estimated instead
    assert datetime.fromisoformat(req["json"]["departureTime"].replace("Z", "+00:00")) < SAT


@pytest.mark.parametrize("failure", [{"status": 500, "payload": {}}, {"payload": {}}])
async def test_routes_error_or_empty_falls_back_to_transitous_car_leg(session, api, failure):
    api.post(ROUTES, repeat=True, **failure)
    res = await plan_trip_result(session, HOHELUFT, BLANKENESE, SAT, False, "alone", google_key=KEY)
    car = _car(res).legs[-1]
    assert car.duration_s == 1074 and "Google" not in car.provider_note  # recorded Transitous car route
    assert len(api.calls) == 5


async def test_pickup_variant_uses_routes_for_station_to_home_leg(session, api, fixture):
    short = {"routes": [{"duration": "300s", "distanceMeters": 1900,
                         "polyline": fixture("google_routes_drive.json")["routes"][0]["polyline"]}]}

    def cb(url, **kw):
        dest = kw["json"]["destination"]["location"]["latLng"]
        home = (dest["latitude"], dest["longitude"]) == HOHELUFT
        return CallbackResult(payload=short if home else fixture("google_routes_drive.json"))

    api.post(ROUTES, callback=cb, repeat=True)
    res = await plan_trip_result(session, HOHELUFT, BLANKENESE, SAT, False, "family", google_key=KEY)
    access, home, main = _car(res, "pickup").legs
    assert home.duration_s == 300 and home.distance_m == 1900
    assert home.provider_note.startswith("Google Routes, with traffic")
    assert main.duration_s == 1320
    assert (main.start - home.end).total_seconds() == 300  # home stop unchanged
    assert len(sent(api, ROUTES)) <= 3 and len(api.calls) <= 5
    assert len(api.calls) == 4  # no Transitous car call
    # seat_by_bike shares the origin -> destination drive
    assert _car(res, "seat_by_bike").legs[-1].duration_s == 1320


async def test_home_leg_falls_back_to_estimate_when_only_that_call_fails(session, api, fixture):
    def cb(url, **kw):
        dest = kw["json"]["destination"]["location"]["latLng"]
        if (dest["latitude"], dest["longitude"]) == HOHELUFT:
            return CallbackResult(status=503, payload={})
        return CallbackResult(payload=fixture("google_routes_drive.json"))

    api.post(ROUTES, callback=cb, repeat=True)
    res = await plan_trip_result(session, HOHELUFT, BLANKENESE, SAT, False, "family", google_key=KEY)
    _, home, main = _car(res, "pickup").legs
    assert home.provider_note.startswith("Estimated") and main.duration_s == 1320


async def test_no_key_means_no_google_call(session, api):
    await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "family")
    assert google_hosts(api) == []
    await plan_trip_result(session, "Hoheluftbrücke", "Blankenese", SAT, False, "family", google_key="")
    assert google_hosts(api) == []


# --- Air quality ------------------------------------------------------------------------------

async def test_air_quality_parses_uaqi_local_index_and_pollutants(session, api, fixture):
    api.post(AIR, payload=fixture("google_air_quality.json"))
    data = await GoogleClient(session, KEY).air_quality(53.5776, 9.9763)
    assert data == {
        "uaqi": 78, "category": "Good air quality", "dominant_pollutant": "pm25",
        "local_index": {"code": "deu_uba", "name": "UBA", "aqi": 2, "category": "Good air quality",
                        "dominant_pollutant": "pm10"},
        "pollutants": {"no2": {"value": 12.3, "units": "PARTS_PER_BILLION"},
                       "o3": {"value": 21.0, "units": "PARTS_PER_BILLION"},
                       "pm10": {"value": 14.2, "units": "MICROGRAMS_PER_CUBIC_METER"},
                       "pm25": {"value": 8.1, "units": "MICROGRAMS_PER_CUBIC_METER"}},
        "time": "2026-11-28T10:00:00Z",
    }
    (req,) = sent(api, AIR)
    assert req["headers"]["X-Goog-Api-Key"] == KEY and KEY not in str(req.get("params") or "")
    assert req["json"]["location"] == {"latitude": 53.5776, "longitude": 9.9763}
    assert set(req["json"]["extraComputations"]) == {
        "LOCAL_AQI", "POLLUTANT_CONCENTRATION", "DOMINANT_POLLUTANT_CONCENTRATION"}


async def test_air_quality_without_local_index_still_works(session, api, fixture):
    raw = fixture("google_air_quality.json")
    raw["indexes"] = [i for i in raw["indexes"] if i["code"] == "uaqi"]
    api.post(AIR, payload=raw)
    data = await GoogleClient(session, KEY).air_quality(53.5, 10.0)
    assert data["uaqi"] == 78 and data["local_index"] is None


@pytest.mark.parametrize("status,payload", [(403, {"error": {"message": "denied"}}), (200, {"indexes": []})])
async def test_air_quality_errors_raise_google_error_without_the_key(session, api, status, payload):
    api.post(AIR, status=status, payload=payload)
    with pytest.raises(GoogleError) as err:
        await GoogleClient(session, KEY).air_quality(53.5, 10.0)
    assert KEY not in str(err.value)
