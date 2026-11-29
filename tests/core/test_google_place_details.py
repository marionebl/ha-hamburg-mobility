"""GoogleClient.place_details and autocomplete (documented response shapes, invented place)."""
import pytest

from hm_core import Place
from hm_core.google import GoogleClient, GoogleError
from test_planner import api, session  # noqa: F401  (fixtures)

KEY = "AIza-SERVER-SECRET"
DETAILS = "https://places.googleapis.com/v1/places/ChIJ-abc_1"


def _calls(m, method):
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == method and "places.googleapis" in str(u) for c in calls]


async def test_place_details_returns_the_place_and_caches_for_a_day(api, session):
    from hm_core import google
    google._PLACE_CACHE.clear(); google._PLACE_TYPES.clear()
    api.get(DETAILS, payload={"displayName": {"text": "Cafe Muster"}, "location": {"latitude": 53.559, "longitude": 9.806}}, repeat=True)
    client = GoogleClient(session, KEY)
    assert await client.place_details("ChIJ-abc_1") == Place("Cafe Muster", 53.559, 9.806)
    assert await client.place_details("ChIJ-abc_1", "tok") == Place("Cafe Muster", 53.559, 9.806)
    calls = _calls(api, "GET")
    assert len(calls) == 1 and calls[0]["headers"]["X-Goog-FieldMask"] == "displayName,location,types" and calls[0]["headers"]["X-Goog-Api-Key"] == KEY


async def test_place_details_errors_never_contain_the_key_and_bad_ids_are_refused(api, session):
    from hm_core import google
    google._PLACE_CACHE.clear(); google._PLACE_TYPES.clear()
    api.get(DETAILS, status=403, payload={}, repeat=True)
    client = GoogleClient(session, KEY)
    with pytest.raises(GoogleError) as err:
        await client.place_details("ChIJ-abc_1")
    assert KEY not in str(err.value) and "403" in str(err.value)
    with pytest.raises(GoogleError):
        await client.place_details("../x?key=1")
    api.get(DETAILS, status=404, payload={}, repeat=True)
