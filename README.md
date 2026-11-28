# Hamburg Mobility for Home Assistant

Plan multimodal trips in Hamburg and see car- and bike-sharing on a map.

- Services that return data, so an assistant (for example Claude through an MCP server that can call Home Assistant services) can plan trips: public transport (HVV and others), own bike, bike plus transit, and Cambio car sharing, with the HVV bike rules applied.
- A "Mobility" sidebar panel: Cambio stations, Getaround cars, StadtRAD (with a key) and the last planned trip, one colour per option, with rule violations (red) and warnings (amber).
- Optional departure sensors per stop.

## Install (HACS)

1. HACS, Custom repositories, add `https://github.com/marionebl/ha-hamburg-mobility` as type Integration.
2. Install "Hamburg Mobility", restart Home Assistant.
3. Settings, Devices & services, Add integration, "Hamburg Mobility". All fields are optional:
   - `contact`: added to the Transitous User-Agent (an email address, so the operators can reach you).
   - `stops`: comma-separated stop names, one departure sensor each.
   - `stadtrad_client_id`, `stadtrad_api_key`: DB API Marketplace credentials for StadtRAD.

The home location is the `zone.home` zone. Only one instance can be added. The panel loads Leaflet from unpkg and map tiles from OpenStreetMap in your browser, so the browser needs internet access.

## Data sources and their terms

| Source | Used for | Terms |
| --- | --- | --- |
| [Transitous](https://transitous.org) (MOTIS 2) | routing, geocoding, departures | Free public service. Credit Transitous, send a User-Agent with contact details (set `contact`), keep the request volume low. Sensors poll every 2 minutes; a trip plan costs 4 plan requests plus geocoding. |
| Cambio Hamburg | car-share stations and vehicle classes | Unofficial public endpoint. Cambio asks for at most 1 request per day, so stations are cached for 24 hours. No live availability. |
| Getaround (GBFS v3) | free cars with live position | Public GBFS feed, refreshed every 10 minutes. |
| StadtRAD Hamburg (GBFS v2 via DB API Marketplace) | bike stations and bikes | Needs your own DB API Marketplace key. Only queried when both StadtRAD fields are set, every 2 minutes. |
| MILES | | Not supported yet. |

Map data: OpenStreetMap contributors.

## HVV bike rules applied

Source: HVV Gemeinschaftstarif Teil A, section 11, valid from 2026-01-01.

- Bikes are not allowed on U-Bahn, S-Bahn and A-Bahn Mon-Fri 06:00-09:00 and 16:00-18:00, including waiting on the platform. Exempt: weekends, public holidays in Hamburg, 24 and 31 December, Hamburg summer school holidays (known for 2026 to 2028).
- Cargo bikes and trailers are excluded from all HVV vehicles.
- Warnings: bus bike capacity (2), hvv Fahrradkarte on regional trains, marked spots on ferries, reservation on long-distance trains, child seat in cars.

Travel parties (`profile`): `alone` (1 adult, bike), `adult_child` (1 adult, 1 child, bike), `two_adults` (2 adults, 2 bikes), `family` (2 adults, 2 children, cargo bike).

## Services

All services return data (`SupportsResponse.ONLY`), so call them with a response, for example in Developer tools, Actions.

### `hamburg_mobility.plan_trip`

```yaml
action: hamburg_mobility.plan_trip
data:
  origin: zone.home            # optional: text, "lat,lon" or an entity with coordinates
  destination: Hamburg Hauptbahnhof
  when: "2026-12-05 08:00:00"  # optional, default now; naive = Europe/Berlin
  arrive_by: false
  profile: adult_child
  include_geometry: false      # route polylines are large; the map always has them
```

Response: `origin`, `destination` (`name`, `lat`, `lon`), `notes` (why a strategy gave nothing), `options` (id, strategy `transit|bike|bike_transit|car_share`, `legs`, `start`, `end`, `duration_s`, `transfers`, `violations`, `warnings`, `summary`, `score`; best first, options with violations last), `bike_rule` (`restricted`, `reason`, `at`), `map_path` (`/hamburg-mobility`). The full result is kept for the map and the event `hamburg_mobility_plan_updated` is fired.

### `hamburg_mobility.sharing_nearby`

```yaml
action: hamburg_mobility.sharing_nearby
data:
  location: zone.home
  radius_m: 1000
  kinds: [cambio, getaround]
```

Response: `results` (nearest first: `provider`, `name`, `distance_m`, `lat`, `lon`, `classes`, `count`, `live`; Cambio has `live: false`), `errors` per source. Uses the cached source data, no extra requests.

### `hamburg_mobility.departures`

```yaml
action: hamburg_mobility.departures
data:
  stop: Hoheluftbrücke
  count: 5
```

Response: `stop` (`id`, `name`, `lat`, `lon`), `departures` (`line`, `headsign`, `category`, `planned`, `departure`, `realtime`, `track`).

### `hamburg_mobility.bike_rules`

```yaml
action: hamburg_mobility.bike_rules
data:
  when: "2026-12-01 07:30:00"
```

Response: `restricted`, `reason`, `at`.

## Map endpoint

`GET /api/hamburg_mobility/map` (needs a Home Assistant token) returns `cambio`, `getaround`, `stadtrad`, `plan` (with geometry), `errors` and `generated_at`.

## Known limits

- Transitous has limited HVV real-time data; many times are timetable times (the `realtime` flag says which).
- Cambio availability is not live; the car count is the fleet of the station.
- Car-share access legs (walk or bike to the Cambio station) are estimated from the straight-line distance times 1.3, not routed.
- Seat counts and load sizes of Cambio vehicle classes are assumptions.
- The last plan is kept in memory only and is empty after a restart.
- A trip over a long distance returns many similar options.

## Development

```
python3 -m pytest tests/core -q                 # core, no Home Assistant needed
python3 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest tests -q             # also the Home Assistant tests
python3 tools/render_preview.py plan.json out.html   # standalone map preview of a plan
```

`plan.json` is the `to_dict()` of a `TripResult` from `custom_components/hamburg_mobility/core`.
