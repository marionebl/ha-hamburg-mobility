"""Typeahead view: Google Places autocomplete with a server key, Transitous without (invented names)."""
import pytest
from aioresponses import CallbackResult

from conftest import fixture
from custom_components.hamburg_mobility import http

KEY = "AIza-SERVER-SECRET"
AUTO = "https://places.googleapis.com/v1/places:autocomplete"
AIR = "https://airquality.googleapis.com/v1/currentConditions:lookup"
SUGGEST = "/api/hamburg_mobility/suggest"
GOOGLE_REPLY = {"suggestions": [
    {"placePrediction": {"placeId": "ChIJ-abc_1", "types": ["cafe", "food"], "text": {"text": "Cafe Muster, Beispielweg 1, Hamburg"},
                         "structuredFormat": {"mainText": {"text": "Cafe Muster"}, "secondaryText": {"text": "Beispielweg 1, Hamburg"}}}},
    {"queryPrediction": {"text": {"text": "cafe"}}},
    {"placePrediction": {"placeId": "ChIJ-def", "text": {"text": "Cafe Probe, Hamburg"}}},
]}


@pytest.fixture(autouse=True)
def _clear():
    http._SUGGEST_CACHE.clear()


def _posts(m):
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == "POST" and str(u) == AUTO for c in calls]


async def _get(hass_client, q, session=None):
    client = await hass_client()
    url = f"{SUGGEST}?q={q}" + (f"&session={session}" if session else "")
    resp = await client.get(url)
    assert resp.status == 200
    return await resp.json()


async def test_google_path_returns_label_secondary_and_place_value(hass, setup, api, hass_client):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    api.post(AUTO, payload=GOOGLE_REPLY, repeat=True)
    await setup({"google_server_api_key": KEY})
    items = await _get(hass_client, "cafe", "tok-1")
    assert items == [{"label": "Cafe Muster", "secondary": "Beispielweg 1, Hamburg", "value": "place:ChIJ-abc_1", "types": ["cafe", "food"]},
                     {"label": "Cafe Probe, Hamburg", "secondary": "", "value": "place:ChIJ-def", "types": []}]
    body = _posts(api)[0]
    assert body["json"]["input"] == "cafe" and body["json"]["sessionToken"] == "tok-1" and body["json"]["languageCode"] == "de"
    circle = body["json"]["locationBias"]["circle"]
    assert circle["radius"] == 50000.0 and abs(circle["center"]["latitude"] - 53.5776) < 0.01
    assert body["headers"]["X-Goog-Api-Key"] == KEY


async def test_without_a_key_transitous_gives_coordinates(hass, setup, api, hass_client):
    await setup()
    items = await _get(hass_client, "Blankenese")
    assert 1 <= len(items) <= 5 and all(i["value"].count(",") == 1 and i["label"] for i in items)
    assert not _posts(api)


async def test_google_error_falls_back_to_transitous_and_is_not_cached(hass, setup, api, hass_client):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    api.post(AUTO, status=500, payload={}, repeat=True)
    await setup({"google_server_api_key": KEY})
    items = await _get(hass_client, "Blankenese")
    assert items and "," in items[0]["value"] and not items[0]["value"].startswith("place:")
    await _get(hass_client, "Blankenese")
    assert len(_posts(api)) == 2  # asked Google again, the fallback was not cached


async def test_short_query_returns_nothing_and_calls_nothing(hass, setup, api, hass_client):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    api.post(AUTO, payload=GOOGLE_REPLY, repeat=True)
    await setup({"google_server_api_key": KEY})
    assert await _get(hass_client, "ca") == [] and await _get(hass_client, "%20%20c%20") == [] and await _get(hass_client, "") == []
    assert not _posts(api)


async def test_identical_queries_are_cached(hass, setup, api, hass_client):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    api.post(AUTO, payload=GOOGLE_REPLY, repeat=True)
    await setup({"google_server_api_key": KEY})
    a = await _get(hass_client, "Cafe")
    b = await _get(hass_client, "cafe", "other-token")
    assert a == b and len(_posts(api)) == 1
    await _get(hass_client, "cafes")
    assert len(_posts(api)) == 2


async def test_the_view_requires_authentication(hass, setup, aiohttp_client, hass_client_no_auth):
    await setup()
    client = await hass_client_no_auth()
    assert (await client.get(f"{SUGGEST}?q=cafe")).status == 401
