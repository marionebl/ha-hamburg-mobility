"""Google server key in the HA layer: options, outdoor air quality sensor, plan_trip wiring, secrecy."""
import logging

from aioresponses import CallbackResult
from homeassistant.data_entry_flow import FlowResultType

from conftest import fixture

KEY = "AIza-SERVER-SECRET"
AIR = "https://airquality.googleapis.com/v1/currentConditions:lookup"
ROUTES = "https://routes.googleapis.com/directions/v2:computeRoutes"
PLACES = "https://places.googleapis.com/v1/places:searchText"
SENSOR = "sensor.hamburg_mobility_outdoor_air_quality"


def _posts(m, url):
    return [c.kwargs for (meth, u), calls in m.requests.items() if meth == "POST" and str(u) == url
            for c in calls]


async def test_options_store_the_server_key_and_clearing_removes_the_sensor(hass, setup, api):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    entry = await setup()
    assert hass.states.get(SENSOR) is None and not _posts(api, AIR)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"google_server_api_key": KEY})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["google_server_api_key"] == KEY
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR) is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert hass.states.get(SENSOR) is None  # removed from the registry too


async def test_air_quality_sensor_state_and_attributes(hass, setup, api):
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    await setup({"google_server_api_key": KEY})
    state = hass.states.get(SENSOR)
    assert state.state == "78"
    a = state.attributes
    assert a["category"] == "Good air quality" and a["dominant_pollutant"] == "pm25"
    assert a["local_index"]["code"] == "deu_uba" and a["local_index"]["aqi"] == 2
    assert a["pollutants"]["pm10"] == {"value": 14.2, "units": "MICROGRAMS_PER_CUBIC_METER"}
    assert a["time"] == "2026-11-28T10:00:00Z" and a["error"] is None
    (req,) = _posts(api, AIR)
    assert req["json"]["location"] == {"latitude": 53.5776, "longitude": 9.9763}  # zone.home


async def test_failed_poll_keeps_last_value_and_records_error(hass, setup, api, caplog):
    ok = {"on": True}

    def cb(url, **kw):
        if ok["on"]:
            return CallbackResult(payload=fixture("google_air_quality.json"))
        return CallbackResult(status=403, payload={"error": {"status": "PERMISSION_DENIED"}})

    api.post(AIR, callback=cb, repeat=True)
    entry = await setup({"google_server_api_key": KEY})
    ok["on"] = False
    caplog.set_level(logging.DEBUG)
    await entry.runtime_data.air_quality.async_refresh()
    await hass.async_block_till_done()
    state = hass.states.get(SENSOR)
    assert state.state == "78" and "403" in state.attributes["error"]
    assert KEY not in caplog.text


async def test_server_key_never_in_map_json_or_logs(hass, setup, api, hass_client, call, caplog):
    caplog.set_level(logging.DEBUG)
    api.post(AIR, payload=fixture("google_air_quality.json"), repeat=True)
    api.post(PLACES, status=500, payload={}, repeat=True)
    api.post(ROUTES, status=500, payload={}, repeat=True)
    await setup({"google_server_api_key": KEY, "google_maps_api_key": "AIzaBROWSER"})
    await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese", when="2026-12-05T07:30:00",
               profile="family", include_geometry=True)
    resp = await (await hass_client()).get("/api/hamburg_mobility/map")
    text = await resp.text()
    assert resp.status == 200 and KEY not in text and "google_server_api_key" not in text
    assert "AIzaBROWSER" in text  # the browser key is unchanged
    assert KEY not in caplog.text


async def test_plan_trip_uses_google_when_the_key_is_set(hass, setup, api, call):
    api.post(PLACES, payload=fixture("google_places_text_search.json"), repeat=True)
    api.post(ROUTES, payload=fixture("google_routes_drive.json"), repeat=True)
    await setup({"google_server_api_key": KEY})
    res = await call("plan_trip", origin="zone.home", destination="Forty's Farm", when="2026-12-05T07:30:00")
    assert res["destination"]["name"] == "Forty's Farm"
    assert _posts(api, PLACES) and _posts(api, ROUTES)


async def test_plan_trip_without_key_makes_no_google_call(hass, setup, api, call):
    await setup()
    await call("plan_trip", origin="zone.home", destination="Blankenese", when="2026-12-05T07:30:00")
    assert not [u for (_, u) in api.requests if "googleapis.com" in str(u)]
