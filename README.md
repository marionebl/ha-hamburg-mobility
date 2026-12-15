# Hamburg Mobility for Home Assistant

Plan multimodal trips in Hamburg and see car- and bike-sharing on a map.

- Services that return data, so an assistant (for example Claude through an MCP server that can call Home Assistant services) can plan trips: public transport (HVV and others), own bike, bike plus transit, and Cambio car sharing, with the HVV bike rules applied.
- A "Mobility" sidebar panel: Cambio stations, Getaround cars, StadtRAD (with a key) and the last planned trip laid out like Google Maps directions: each option is a card with its time range, duration and a chain of leg chips (mode icons, line badges in the feed's line colours), rule violations (red) and warnings (amber). Click a card for the step timeline (stops, headsign, walking distance). On the map the selected option is drawn in colour and the others in grey; click a grey route to select it. Where the mode changes (for example bike to train), the selected option shows a marker with both mode icons. A single-leg journey gets a coloured label with its mode icon. After a bike leg the card says whether the bike comes along or stays locked. A short bike ride that leaves the bike behind can be switched to walking in the card (display only). Click the map to set the start or destination. A car-share card with a checked Cambio proposal has a Book button; it shows the proposal and calls `cambio_book` only after "Confirm booking".
- A trip form above the option list in the panel (from, to, date and time, depart or arrive by, travel party, optional return time for Cambio availability). "Plan" calls `plan_trip`; the options and map update, errors show under the form, and the last inputs are remembered in the browser. On a phone it folds into "New trip" once a plan is shown.
- Optional departure sensors per stop.

## Install (HACS)

1. HACS, Custom repositories, add `https://github.com/marionebl/ha-hamburg-mobility` as type Integration.
2. Install "Hamburg Mobility", restart Home Assistant.
3. Settings, Devices & services, Add integration, "Hamburg Mobility". All fields are optional:
   - `contact`: added to the Transitous User-Agent (an email address, so the operators can reach you).
   - `stops`: comma-separated stop names, one departure sensor each.
   - `party_members`: who can travel, `Name=kind` separated by commas, kind `adult`, `booster` (child using the car's booster seat) or `seat` (child needing an own seat), e.g. `Ada=adult, Ben=adult, Cleo=booster, Dov=seat`. An optional `@icon` after the kind (`adult-tall`, `adult-small`, `child` or `toddler`, default by kind) picks the standing figure on the member's button; the map endpoint returns it as `icon`. The panel then shows a Family shortcut and one toggle button per member (preselected: the member named like the signed-in user's first name, else the first adult) instead of the travel party select.
   - `party_rules`: optional, who travels to certain destinations, `key=Name+Name` separated by commas. The key is a zone entity id (`zone.school`) or a Google place type with the prefix `type:` (`type:swimming_pool`); the names must be party members, e.g. `zone.school=Cleo, type:swimming_pool=Cleo+Dov`. When the panel's destination is a matching zone or place, the party becomes the signed-in user plus these members (an adult is always included), with a short "Party set by destination · undo" hint; a hand change wins until the next destination change. The map endpoint returns the parsed rules as `party_rules`; the place endpoint and the suggestions return Google `types`. The party and the modes are folded into one summary row in the panel.
   - `bike_battery`, `bike_range_km`: optional, a battery sensor in percent (e.g. `sensor.maki_battery`) and how far one full charge lasts with the family on board (default 40). `plan_trip` then adds a warning to options that ride the cargo bike when the charge may not last (`cargo_battery_insufficient`) or leaves under 20 % (`cargo_battery_tight`), one way. While the sensor is unknown (bike away) the last recorded value is used and the warning says how old it is.
   - `stadtrad_client_id`, `stadtrad_api_key`: DB API Marketplace credentials for StadtRAD.
   - `cambio_username`, `cambio_password`, `cambio_pin`: your own Cambio account, see [Cambio account](#cambio-account).

The home location is the `zone.home` zone. Only one instance can be added. The panel loads its map in your browser, so the browser needs internet access: Leaflet from unpkg with OpenStreetMap tiles by default, or Google Maps if you set a key (see [Google Maps](#google-maps)).

## Data sources and their terms

| Source | Used for | Terms |
| --- | --- | --- |
| [Transitous](https://transitous.org) (MOTIS 2) | routing, geocoding, departures | Free public service. Credit Transitous, send a User-Agent with contact details (set `contact`), keep the request volume low. Sensors poll every 2 minutes; a trip plan costs 4 plan requests plus geocoding. |
| Cambio Hamburg | car-share stations and vehicle classes | Unofficial public endpoint. Cambio asks for at most 1 request per day, so stations are cached for 24 hours. No live availability without an account. |
| Cambio customer account (my.cambio-carsharing.de) | live availability and booking | Your own login, optional, see [Cambio account](#cambio-account). Unofficial. |
| Getaround (GBFS v3) | free cars with live position | Public GBFS feed, refreshed every 10 minutes. |
| StadtRAD Hamburg (GBFS v2 via DB API Marketplace) | bike stations with bike counts | Needs your own DB API Marketplace key ("Shared Mobility GBFS", Free-Plan: 1,000 calls per day). Only queried when both StadtRAD fields are set: station status every 5 minutes, discovery and station list once a day (about 290 calls per day). |
| MILES | | Not supported yet. |
| Station table (trainline-eu/stations) | bahn.de booking links: EVA numbers for German stations, matched by coordinates, no bahn.de API call | Bundled offline in `core/data/db_stations.csv.gz`, derived from [trainline-eu/stations](https://github.com/trainline-eu/stations) under the Open Database License (ODbL) 1.0. The derived table is shared under the same licence, see `core/data/NOTICE`; regenerate with `tools/build_db_stations.py`. |

Station data: contains data from trainline-eu/stations (ODbL 1.0), (c) its contributors.

Map data: OpenStreetMap contributors (default), or Google Maps when a key is set (Google's terms apply).

## HVV bike rules applied

Source: HVV Gemeinschaftstarif Teil A, section 11, valid from 2026-01-01.

- Bikes are not allowed on U-Bahn, S-Bahn and A-Bahn Mon-Fri 06:00-09:00 and 16:00-18:00, including waiting on the platform. Exempt: weekends, public holidays in Hamburg, 24 and 31 December, Hamburg summer school holidays (known for 2026 to 2028).
- Cargo bikes and trailers cannot board trains, buses or ferries (HVV and DB). A party with children rides the cargo bike.
- Warnings: bus bike capacity (2), hvv Fahrradkarte on regional trains, marked spots on ferries, reservation on long-distance trains.

Travel parties (`profile`): `alone` (1 adult, bike), `adult_child` (1 adult, 1 booster child, bike), `adult_two_children` (1 adult, 1 booster child, 1 child needing an own seat, bike), `two_adults` (2 adults, 2 bikes), `family` (2 adults, 1 booster child, 1 child needing an own seat, cargo bike).

Child seats in car share: every Cambio car has one booster seat. A child who needs an own seat (or a second booster child) needs the family's seat in the car, so `car_share` options carry a `variant`: `seat_by_bike` (cargo bike takes the seat to the station), `pickup` (one adult fetches the car alone, drives home, loads the family and the seat; the drive home is estimated, 5 min home stop) or `direct` (no own seat needed).

## Services

All services return data (`SupportsResponse.ONLY`, `trip_feedback` optional), so call them with a response, for example in Developer tools, Actions.

### `hamburg_mobility.plan_trip`

```yaml
action: hamburg_mobility.plan_trip
data:
  origin: zone.home            # optional: text, "lat,lon" or an entity with coordinates
  destination: Hamburg Hauptbahnhof
  when: "2026-12-05 08:00:00"  # optional, default now; naive = Europe/Berlin
  arrive_by: false
  profile: adult_child
  party: [Ada, Cleo]           # optional, overrides profile: names from party_members; needs an adult
  include_geometry: false      # false | polyline (encoded string per leg, compact) | true (raw lists, large)
  return_leave_at: "2026-12-05 18:00:00"  # optional: when you leave the destination; sets the Cambio booking end (the panel form sends this)
  return_at: "2026-12-05 18:00:00"  # optional: when the Cambio car comes back; see Cambio account
```

Response: `origin`, `destination` (`name`, `lat`, `lon`), `notes` (why a strategy gave nothing), `options` (id, strategy `transit|bike|bike_transit|stadtrad_transit|bike_park|car_share`, `legs`, `start`, `end`, `duration_s`, `transfers`, `violations`, `warnings`, `summary`, `score`; the best four: always the fastest, a bike-only trip if it takes at most 90 min, the rest by preference bike > train/bus > car with fewer legs first; options that break a rule are left out and counted in `notes`), `cambio_return_at` (end of the checked Cambio window), `party` (the resolved member names, or null), `bike_rule` (`restricted`, `reason`, `at`), `past_feedback` (see below), `map_path` (`/hamburg-mobility`). The full result is kept for the map and the event `hamburg_mobility_plan_updated` is fired.

Strategies built from the bike plan: `stadtrad_transit` swaps the own bike around the rail ride for StadtRAD (walk, ride, walk) and `bike_park` locks the own bike at the first rail stop and takes the train without it; a car-share trip that has to leave the own bike at the station also gets a `stadtrad` variant. Both need StadtRAD stations except `bike_park` with a short last leg (under 1.2 km, walked). `bike_park` options carry `bike_parking` (`stop`, `secured`, `bookable_daily`): Hauptbahnhof, Kellinghusenstraße and Altona are known secured, day-bookable Radstationen and rank slightly ahead; every other stop counts as free racks. Own bike only, no children, no cargo bike.

### `hamburg_mobility.trip_feedback` and `feedback_list`

Comments on planned options, stored in Home Assistant (`.storage/hamburg_mobility.feedback`, newest 500 kept). Write one from the option card in the map panel ("Comment"), through the service, or with `POST /api/hamburg_mobility/feedback`.

```yaml
action: hamburg_mobility.trip_feedback   # response optional
data:
  option_id: car_share-1   # id from the last plan_trip
  comment: Too far to walk to the station with the kids
  verdict: reject          # or like; default reject
```

The record has the comment, a snapshot of the option (query, strategy, variant, summary, duration, transfers, leg categories, lines, rule ids; no geometry), `id` and `created_at`. `feedback_list` (`limit`, `strategy`) returns records newest first. `plan_trip` adds `past_feedback`: up to 10 recent comments on the same strategies or the same destination, for the caller to weigh when ranking.

### Routes: `plan_save`, `plans_saved`, `plan_open`, `plan_discard`, `plan_delete`

Every `plan_trip` is kept as a **draft** (the whole plan with all options; the response and the open plan carry `draft_id`; pass `draft_id` to update the same draft, the newest 20 are kept). `plan_save` makes a **planned** trip and replaces its draft; a successful `cambio_book` of a car-share option in a draft does the same for that option. `plans_saved` takes `status` (`draft` or `planned`, both by default) and returns `status` per route; `plan_open` opens either kind; `plan_discard` (`id` or `draft_id`) deletes either kind and empties the map if it is the open plan. The panel's "Routes" section lists Planned and Drafts, with Discard on the current route and on each item.


Save one trip: one option of the last plan, with its map geometry, any leg edits and the query (origin, destination, when, arrive_by, party or profile, via and stay if present, `cambio_return_at`), in `.storage/hamburg_mobility.saved_plans` (newest 50 kept). `plan_save` takes `option_id` (required), optional `name` (default: destination, weekday, date and time) and optional `id` (overwrite that saved trip, for example one opened earlier). `plans_saved` (`limit`) lists saved trips newest first without geometry. `plan_open` (`id`) makes the saved trip the current plan (a plan with that single option, selected) and fires `hamburg_mobility_plan_updated`, so the map, `edit_legs`, `reset_legs`, `trip_feedback` and the Cambio booking button work on it like on a fresh plan; it never books anything. Edits to an opened trip change only the open plan until it is saved again. `plan_delete` (`id`) removes one. In the panel: "Save trip" on each expanded option card, and a collapsed "Saved" section under the form with Open, "Add to calendar" (opens a Claude chat with a prompt that asks for the calendar events, shown before anything is created) and Delete.

### Trip form and typeahead

From and To are full-width fields with a pin button (choose on the map: press the pin, then click the map; Esc or Cancel leaves), a swap button, up to two stops ("+ Add stop", with a stay time) and typeahead. `GET /api/hamburg_mobility/suggest?q=<text>&session=<token>` (needs login) returns up to 5 `{label, secondary, value}`: with the Google server key from Places API (New) Autocomplete (`value` is `place:<id>`), otherwise from the Transitous geocoder (`value` is `lat,lon`). Queries under 3 characters return `[]`; identical queries are cached for 10 minutes. The panel waits 300 ms after typing and uses one session token per field focus, so about one autocomplete request per pause in typing. Right-click or long-press the map for "Directions from here", "Directions to here" and "Add as stop"; with Google Maps a click on a base-map place fills the next free field (`GET /api/hamburg_mobility/place?id=` gives its name from the cached Place Details). A row of mode boxes switches transport modes off (sent as `exclude`), the return time follows the trip time, and once a plan is shown changing a field plans again after 600 ms (text fields when a suggestion is chosen or the text is committed).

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

### `hamburg_mobility.track_trip`

```yaml
action: hamburg_mobility.track_trip
data:
  entity_id: device_tracker.phone
  # since / until replay an earlier window
```

Reads the location reports that a tracker has stored since it was last home and says how its owner travels: `phase` (`at_home`, `outbound`, `at_place` after 90 minutes within 1.5 km, `leaving_place`, `returning`), `mode` (`walk`, `bike`, `car`, `u_bahn`, `s_bahn`, `regional_rail`, `long_distance`, `bus`, `tram`, `ferry`, `plane` or `stationary`), `vehicle` when one fits (`line`, `trip_id`, `from`, `to`, `headsign`, `delay_min`, `real_time`), `legs` so far, a rough `area` name and `eta` (arrival at the home zone: from the vehicle's next stop while on a vehicle, else from the position, `if_leaving_now` while she is still at a place).

A report is matched to a vehicle when it lies on the vehicle's line at the time the vehicle passes there (Transitous `map/trips`, which carries DB real-time delays). One vehicle is kept over many reports, and a vehicle that runs the other way is rejected. Reports come from the recorder, so the tracker must be recorded. The service keeps no location history of its own.

## Cambio account

Optional. With your Cambio username and password (the login of my.cambio-carsharing.de) the planner knows whether a car is actually free, and an assistant can book it for you.

**What is stored.** `cambio_username`, `cambio_password` and the optional `cambio_pin` are stored in the Home Assistant config entry (`.storage/core.config_entries`), like any integration credential. They are never logged and only sent to `my.cambio-carsharing.de`. Saving the options form tries a real login and shows an error if Cambio rejects it. The PIN is the 4-digit PIN Cambio asks for when you confirm or cancel a booking in its web app; it can only be checked for format, not against Cambio. Tokens live in memory only; after a restart the integration logs in again.

**Planner.** `plan_trip` gets an optional `return_at`. With an account and `return_at`, the `car_share` option is built from Cambio's best proposal for a car of the right class from pickup until `return_at`: requested period first, then the nearest station within 3 km. `option.availability` is `{checked: true, proposal_id, station, class, begin, end}`; if Cambio shifts the time, `notes` says so. If no car is free there is no `car_share` option and a note says why. Without `return_at` or without an account, `availability` is `{checked: false, reason}` and the option is the station's fleet as before.

**Services.**

| Service | What it does | Costs money |
| --- | --- | --- |
| `cambio_availability` | `station_id` or `location`, `vehicle_class` (id or name) or `profile`, `begin`, `end`, `max_deviation_minutes`. Returns `proposals` (`id`, `station_id`, `station_name`, `lat`, `lon`, `class_id`, `class_name`, `begin`, `end`, `requested_station`, `requested_class`, `requested_period`, `vehicle`, `range_required`, `message`). | No, books nothing |
| `cambio_book` | `proposal_id`, `confirm: true`, optional `projected_range` (km, electric cars). Returns `{booked, booking}`. | **Yes** |
| `cambio_bookings` | Lists your bookings (`id`, `station`, `class`, `vehicle`, `begin`, `end`, `cancelled`). | No |
| `cambio_cancel` | `booking_id`, `confirm: true`. Cancels the booking, fees can apply. | Possibly |

**Booking confirmation rule.** `cambio_book` and `cambio_cancel` refuse without `confirm: true` and make no request to Cambio. An assistant must call them only after you explicitly agreed to that exact proposal or booking. Both also need the PIN in the options. Without a configured account every `cambio_*` service raises an error that says so.

**Unofficial.** Cambio publishes no API for this. The endpoints and field names were read from Cambio's own web app (my.cambio-carsharing.de, version 1.0.102) and can change without notice. The OAuth client id and secret in the code are the public ones shipped in that web app. Use it only with your own account.

## Google Maps

Optional. Without a key the panel uses OpenStreetMap. With one it shows the same content (stations, cars, StadtRAD, trip options, comments) on a Google map.

1. In the [Google Cloud console](https://console.cloud.google.com/) create or pick a project and link a billing account (Google requires one, also for the free tier).
2. Enable the **Maps JavaScript API** (APIs & Services, Library).
3. Create an API key (APIs & Services, Credentials).
4. Restrict it: application restriction **Websites** (HTTP referrers) with `https://<your-home-assistant-host>/*`, and API restriction **Maps JavaScript API** only.
5. Paste the key into Settings, Devices & services, Hamburg Mobility, Configure, **Google Maps API key**. Clear the field to go back to OpenStreetMap.

Cost: each panel load is one "Dynamic Maps" map load; Google includes 10,000 per month at no charge (check Google's current pricing), far above normal use of one panel.

**The key is not secret.** Maps JavaScript keys run in the browser, so the map endpoint returns it to every logged-in Home Assistant user (the panel is admin-only, and admins can read the options anyway). The referrer and API restrictions are what protect it.

**Referrer.** The panel loads the Google script with `referrerPolicy="strict-origin-when-cross-origin"` because Home Assistant's frontend strips the Referer by default and the referrer restriction needs it. Google's own follow-up requests are made by Google's loader and follow the page's policy; if Google rejects them, the panel falls back to OpenStreetMap and shows a notice (Google calls `gm_authFailure`). If you see that notice with a correct key, check the restriction first, then see this as a possible limit of the Home Assistant referrer policy.

## Google server key

Optional, separate from the browser key above. One server-side key (`google_server_api_key` in the options) switches on three things; without it nothing changes and no Google request is made.

| Feature | API | What it does | Requests |
| --- | --- | --- | --- |
| Place search | Places API (New), Text Search | `plan_trip` resolves free-text origins and destinations (shops, farms, beaches) biased to Hamburg (50 km). Departure stops stay on Transitous. Results are cached 24 h; errors or no hit fall back to the Transitous geocoder. | at most 2 per trip, only for free text (not for `lat,lon` or entities) |
| Car legs | Routes API, Compute Routes (DRIVE, `TRAFFIC_AWARE`) | The car leg of `car_share` options uses Google's traffic-aware duration, distance and polyline at the leg's departure time. The pickup variant's station-to-home leg is routed too instead of estimated. When Google answers, the Transitous CAR call is skipped. Errors fall back to Transitous (main leg) or the estimate (home leg). | 1 per trip, 2 with the family `pickup` variant (never more than 3) |
| Outdoor air quality | Air Quality API, Current Conditions | Sensor `sensor.hamburg_mobility_outdoor_air_quality` at `zone.home`: state is the Universal AQI; attributes `category`, `dominant_pollutant`, `local_index` (German UBA index when Google offers it), `pollutants`, `time`, `error`. A failed poll keeps the last value. | every 30 min, about 1,440 a month |

Setup: in the Google Cloud console enable **Places API (New)**, **Routes API** and **Air Quality API**, create an API key and restrict it by **API** to exactly those three. Do not use a referrer restriction (requests come from your Home Assistant server). Paste it into Configure, **Google server API key**. The key is stored in the config entry, sent only to `places.googleapis.com`, `routes.googleapis.com` and `airquality.googleapis.com` in a header, never logged and never part of the map endpoint.

Cost, as far as I know it (check the SKU pages before relying on this): Text Search with the `displayName` and `location` fields is the **Text Search Pro** SKU, Compute Routes with `TRAFFIC_AWARE` is **Compute Routes Pro**, and the free monthly caps are 10,000 (Essentials) and 5,000 (Pro) per SKU. Air Quality Current Conditions has its own SKU and cap. Polling alone is about 1,440 requests a month; normal trip planning is a few dozen. Set a budget alert in the Cloud console anyway.

## Map endpoint

`GET /api/hamburg_mobility/map` (needs a Home Assistant token) returns `cambio`, `getaround`, `stadtrad`, `plan` (with geometry), `errors`, `map_provider` (`google` or `osm`), `google_maps_api_key` (only with provider `google`) and `generated_at`.

## Known limits

- Transitous has limited HVV real-time data; many times are timetable times (the `realtime` flag says which).
- Without a Cambio account, availability is not live; the car count is the fleet of the station.
- Car-share access legs (walk or bike to the Cambio station) are estimated from the straight-line distance times 1.3, not routed. The drive legs are routed by Transitous, or by Google with a server key (arrive-by trips depart one estimated drive earlier, because Routes has no arrival time for driving).
- Seat counts of Cambio vehicle classes come from Cambio's open data descriptions where they state them (M Kombi, M Hochdachkombi, L Transporter L, M Transporter M); the other seat counts and all load sizes are assumptions.
- The last plan is kept in memory only and is empty after a restart.
- A trip over a long distance returns many similar options.
- `track_trip` matches HVV vehicles on their timetable only. A phone reports a location every few minutes at best, so a short ride or a change of train can be missed, and two trains on the same line a few minutes apart can be confused.

## Development

```
python3 -m pytest tests/core -q                 # core, no Home Assistant needed
python3 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest tests -q             # also the Home Assistant tests
python3 tools/render_preview.py plan.json out.html   # standalone map preview of a plan
```

`plan.json` is the `to_dict()` of a `TripResult` from `custom_components/hamburg_mobility/core`.
