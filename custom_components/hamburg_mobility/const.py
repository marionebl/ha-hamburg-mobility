"""Constants for hamburg_mobility."""
from datetime import timedelta

DOMAIN = "hamburg_mobility"

CONF_CONTACT = "contact"
CONF_STOPS = "stops"
CONF_STADTRAD_CLIENT_ID = "stadtrad_client_id"
CONF_STADTRAD_API_KEY = "stadtrad_api_key"
CONF_CAMBIO_USERNAME = "cambio_username"
CONF_CAMBIO_PASSWORD = "cambio_password"
CONF_CAMBIO_PIN = "cambio_pin"
CONF_GOOGLE_MAPS_API_KEY = "google_maps_api_key"
CONF_GOOGLE_SERVER_API_KEY = "google_server_api_key"
CONF_PARTY_MEMBERS = "party_members"
CONF_PARTY_RULES = "party_rules"
CONF_BIKE_BATTERY = "bike_battery"
CONF_BIKE_RANGE_KM = "bike_range_km"
DEFAULT_BIKE_RANGE_KM = 40

PANEL_PATH = "hamburg-mobility"
STATIC_URL = "/hamburg_mobility_static"
EVENT_PLAN_UPDATED = "hamburg_mobility_plan_updated"

CAMBIO_INTERVAL = timedelta(hours=24)  # Cambio asks for at most 1 request per day
CAMBIO_RETRY = timedelta(hours=1)  # only while there is no data at all
GETAROUND_INTERVAL = timedelta(minutes=10)
STADTRAD_INTERVAL = timedelta(minutes=5)  # DB API Free-Plan: 1,000 calls per day
DEPARTURES_INTERVAL = timedelta(minutes=2)  # Transitous asks for low load
AIR_QUALITY_INTERVAL = timedelta(minutes=30)  # about 1,440 Air Quality requests a month

KINDS = ("cambio", "getaround", "stadtrad")
