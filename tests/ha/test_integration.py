from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
import pytest

from custom_components.hamburg_mobility.const import DOMAIN


async def test_config_flow_creates_entry_and_is_single_instance(hass, api):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"contact": "me@example.org"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"contact": "me@example.org"}
    await hass.async_block_till_done()

    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert again["type"] is FlowResultType.ABORT
    assert again["reason"] == "single_instance_allowed"


async def test_options_flow_edits_stops(hass, setup):
    entry = await setup()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"stops": "Hoheluftbrücke"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert hass.states.get("sensor.departures_hoheluftbrucke") is not None


async def test_plan_trip_summaries_no_geometry_by_default_and_map_view(hass, setup, call, hass_client):
    await setup()
    res = await call("plan_trip", origin="zone.home", destination="Blankenese",
                     when="2026-12-05T07:30:00", profile="alone")
    assert res["options"] and all(o["summary"] for o in res["options"])
    assert all("geometry" not in leg for o in res["options"] for leg in o["legs"])
    assert res["map_path"] == "/hamburg-mobility"
    assert res["bike_rule"]["restricted"] is False
    assert res["origin"]["name"] == hass.states.get("zone.home").name  # entities keep their name

    res = await call("plan_trip", origin="zone.home", destination="Blankenese",
                     when="2026-12-05T07:30:00", include_geometry=True)
    assert any(leg["geometry"] for o in res["options"] for leg in o["legs"])

    client = await hass_client()
    resp = await client.get("/api/hamburg_mobility/map")
    assert resp.status == 200
    body = await resp.json()
    assert any(leg["geometry"] for o in body["plan"]["options"] for leg in o["legs"])
    assert len(body["cambio"]) == 77 and body["getaround"] and body["errors"] == {"cambio": None, "getaround": None}


async def test_tuesday_peak_hours_violation_and_saturday_none(hass, setup, call, api):
    await setup()
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
                     when="2026-12-01T07:30:00", profile="alone")
    # The top four leave out options that break a rule and say so in the notes.
    assert not [o for o in res["options"] if o["violations"]]
    assert any("bike_peak_hours" in n for n in res["notes"])
    assert len(res["options"]) <= 4
    assert res["bike_rule"]["restricted"] is True

    api.state["date"] = "2026-12-05"
    res = await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
                     when="2026-12-05T07:30:00", profile="alone")
    bt = [o for o in res["options"] if o["strategy"] == "bike_transit"]
    assert bt and all(o["violations"] == [] for o in bt)


async def test_plan_trip_fires_event(hass, setup, call):
    await setup()
    events = []
    hass.bus.async_listen("hamburg_mobility_plan_updated", events.append)
    await call("plan_trip", destination="Blankenese", when="2026-12-05T07:30:00")
    await hass.async_block_till_done()
    assert len(events) == 1


async def test_sharing_nearby_sorted_by_distance(hass, setup, call):
    await setup()
    res = await call("sharing_nearby", radius_m=3000, kinds=["cambio"])
    items = res["results"]
    assert len(items) > 1
    assert [i["distance_m"] for i in items] == sorted(i["distance_m"] for i in items)
    assert all(i["provider"] == "cambio" and i["live"] is False for i in items)
    assert res["errors"] == {}


async def test_sharing_nearby_reports_unconfigured_stadtrad(hass, setup, call):
    await setup()
    res = await call("sharing_nearby", kinds=["stadtrad"])
    assert "stadtrad" in res["errors"] and res["results"] == []


async def test_departures_service_and_sensor(hass, setup, call):
    await setup({"stops": "Hoheluftbrücke, hoheluftbrücke"})  # duplicates collapse
    res = await call("departures", stop="Hoheluftbrücke", count=3)
    assert res["stop"]["id"] == "de-DELFI_de:02000:90908:1:909018"
    assert res["departures"] and {"line", "headsign", "planned", "realtime"} <= set(res["departures"][0])
    state = hass.states.get("sensor.departures_hoheluftbrucke")
    assert state.state != "unknown" and len(state.attributes["departures"]) == 3
    assert hass.states.get("sensor.departures_hoheluftbrucke_2") is None


async def test_bike_rules(setup, call):
    await setup()
    res = await call("bike_rules", when="2026-12-01T07:30:00")
    assert res["restricted"] is True
    res = await call("bike_rules", when="2026-12-05T07:30:00")
    assert res["restricted"] is False and "weekend" in res["reason"]


async def test_services_error_without_entry(hass, setup, call):
    from homeassistant.setup import async_setup_component
    assert await async_setup_component(hass, DOMAIN, {})
    with pytest.raises(ServiceValidationError):
        await call("sharing_nearby")


async def test_map_view_requires_auth(hass, setup, hass_client_no_auth):
    await setup()
    client = await hass_client_no_auth()
    resp = await client.get("/api/hamburg_mobility/map")
    assert resp.status == 401


async def test_panel_registered_and_js_served(hass, setup, hass_client):
    await setup()
    panel = hass.data["frontend_panels"]["hamburg-mobility"]
    assert panel.component_name == "custom"
    assert panel.sidebar_icon == "mdi:map-marker-path" and panel.sidebar_title == "Mobility"
    module_url = panel.config["_panel_custom"]["module_url"]
    client = await hass_client()
    for path in (module_url.split("?")[0], "/hamburg_mobility_static/hm-map.js"):
        resp = await client.get(path)
        assert resp.status == 200, path
    assert "customElements.define" in await (await client.get(module_url.split("?")[0])).text()


async def test_failing_source_keeps_the_others_and_records_error(hass, setup, api, hass_client):
    api.state["getaround"] = 500
    entry = await setup()
    d = entry.runtime_data
    assert len(d.cambio.data) == 77 and d.cambio.error is None
    assert d.getaround.data == [] and "500" in d.getaround.error
    body = await (await (await hass_client()).get("/api/hamburg_mobility/map")).json()
    assert len(body["cambio"]) == 77 and "500" in body["errors"]["getaround"]

    # recovery, then another failure keeps the last good data
    api.state["getaround"] = 200
    await d.getaround.async_refresh()
    assert d.getaround.data and d.getaround.error is None
    good = list(d.getaround.data)
    api.state["getaround"] = 500
    await d.getaround.async_refresh()
    assert d.getaround.data == good and d.getaround.error


async def test_options_store_google_key_and_map_view_picks_provider(hass, setup, hass_client):
    entry = await setup()
    body = await (await (await hass_client()).get("/api/hamburg_mobility/map")).json()
    assert body["map_provider"] == "osm" and "google_maps_api_key" not in body

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"google_maps_api_key": "AIzaTEST"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["google_maps_api_key"] == "AIzaTEST"
    await hass.async_block_till_done()
    body = await (await (await hass_client()).get("/api/hamburg_mobility/map")).json()
    assert body["map_provider"] == "google" and body["google_maps_api_key"] == "AIzaTEST"

    # clearing the field goes back to OSM
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    body = await (await (await hass_client()).get("/api/hamburg_mobility/map")).json()
    assert body["map_provider"] == "osm"


async def test_plan_trip_passes_live_stadtrad_stations(hass, setup, call, monkeypatch):
    import types
    from custom_components.hamburg_mobility import services
    from custom_components.hamburg_mobility.core.gbfs import GbfsStation
    await setup()
    entry = hass.config_entries.async_entries("hamburg_mobility")[0]
    entry.runtime_data.stadtrad = types.SimpleNamespace(data={"stations": [
        {"id": "s1", "name": "Rack", "lat": 53.58, "lon": 9.97, "vehicles_available": 3, "docks_available": 5}],
        "vehicles": []})
    seen = {}
    real = services.plan_trip_result

    async def spy(*a, **kw):
        seen.update(kw)
        return await real(*a, **kw)
    monkeypatch.setattr(services, "plan_trip_result", spy)
    await call("plan_trip", origin="Hoheluftbrücke", destination="Blankenese",
               when="2026-12-05T07:30:00", profile="alone")
    assert seen["stadtrad"] == [GbfsStation("s1", "Rack", 53.58, 9.97, 3, 5)]
