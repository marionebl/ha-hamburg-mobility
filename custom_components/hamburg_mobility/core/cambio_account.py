"""Cambio customer account: availability check and booking.

UNOFFICIAL. The endpoints and field names come from the Cambio web app
(my.cambio-carsharing.de/cwgui/myc, v1.0.102), not from a published API, and can change.
The OAuth client id/secret below are shipped in that public web app.
"""
from __future__ import annotations

import asyncio
import time as _time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

import aiohttp

from .models import _Serializable
from .rules import BERLIN
from .transitous import USER_AGENT

BASE = "https://my.cambio-carsharing.de/cwapi"
TOKEN_URL = f"{BASE}/cwLogin/login/oauth/token"
# The app builds {loginAPIURL}/login/self/relation with loginAPIURL=/cwapi/cwLogin/login: "login" twice.
RELATIONS_URL = f"{BASE}/cwLogin/login/login/self/relation"
BOOKING_API = f"{BASE}/be"
CLIENT_ID = "cwMobil"
CLIENT_SECRET = "2D587FCE-8146-4DE4-92E1-B1F7D630E267"  # public, in the web app's config
_TIMEOUT = aiohttp.ClientTimeout(total=30)
_RANGE_REQUIRED = "RANGE_REQUIRED"  # BookingObjectRestrictionsEnum in the web app


class CambioError(Exception):
    """Any failure talking to Cambio. Messages never contain credentials or tokens."""


class CambioAuthError(CambioError):
    """Cambio rejected the username/password."""


@dataclass
class Proposal(_Serializable):
    id: str
    station_id: str | None
    station_name: str | None
    lat: float | None
    lon: float | None
    class_id: str | None
    class_name: str | None
    begin: datetime
    end: datetime
    requested_station: bool  # flags: does the proposal match what was asked for?
    requested_class: bool
    requested_period: bool
    vehicle: str | None = None
    range_required: bool = False  # e-car: booking needs a projected range in km
    message: str | None = None  # messageToUser


def _minute(value: datetime, ceil: bool = False) -> str:
    """Cambio wants local time (Europe/Berlin), minute precision, no zone."""
    value = value.replace(tzinfo=BERLIN) if value.tzinfo is None else value.astimezone(BERLIN)
    if ceil and (value.second or value.microsecond):
        value += timedelta(minutes=1)
    return value.strftime("%Y-%m-%dT%H:%M")


def _dt(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    return value.replace(tzinfo=BERLIN) if value.tzinfo is None else value


def _parse_proposal(raw: dict[str, Any]) -> Proposal | None:
    """Field names from the web app's proposal templates (chunk-HXXOS27V.js)."""
    obj = raw.get("bookingObject") or {}
    station, cls = obj.get("station") or {}, obj.get("vehicleClass") or {}
    pos = station.get("geoposition") or raw.get("geoposition") or {}
    period = raw.get("bookingPeriod") or {}
    begin, end = _dt(period.get("begin")), _dt(period.get("end"))
    if raw.get("id") is None or not begin or not end:
        return None
    vehicle = obj.get("vehicle") or {}
    return Proposal(
        id=str(raw["id"]), station_id=_str(station.get("id")), station_name=station.get("displayName"),
        lat=pos.get("latitude"), lon=pos.get("longitude"),
        class_id=_str(cls.get("id")), class_name=cls.get("displayName"), begin=begin, end=end,
        requested_station=bool(raw.get("requestedStation")),
        requested_class=bool(raw.get("requestedVehicleClass")),
        requested_period=bool(raw.get("requestedBookingPeriod")),
        vehicle=vehicle.get("displayName"),
        range_required=_RANGE_REQUIRED in (obj.get("bookingObjectRestrictions") or []),
        message=raw.get("messageToUser"),
    )


def _str(value: Any) -> str | None:
    return None if value is None else str(value)


def _booking(raw: dict[str, Any]) -> dict[str, Any]:
    obj = raw.get("bookingObject") or {}
    period = raw.get("bookingPeriod") or {}
    return {
        "id": _str(raw.get("id")),
        "station": (obj.get("station") or {}).get("displayName"),
        "class": (obj.get("vehicleClass") or {}).get("displayName"),
        "vehicle": (obj.get("vehicle") or {}).get("displayName"),
        "begin": period.get("begin"), "end": period.get("end"),
        "cancelled": bool(raw.get("cancelled")),
    }


def _error_text(status: int, payload: Any) -> str:
    """Short server message for the user; the bodies carry no secrets."""
    detail = ""
    if isinstance(payload, dict):
        detail = payload.get("error_description") or payload.get("error") or ""
        if not detail:
            header = payload.get("header") or payload
            notes = header.get("notifications") if isinstance(header, dict) else None
            if isinstance(notes, list) and notes:
                detail = "; ".join(str(n.get("message") or n.get("code") or n)
                                   for n in notes[:3] if isinstance(n, dict))
    elif isinstance(payload, str):
        detail = payload
    return f"HTTP {status}" + (f": {str(detail)[:300]}" if detail else "")


class CambioAccount:
    def __init__(self, session: aiohttp.ClientSession, username: str, password: str,
                 pin: str | None = None, contact: str | None = None) -> None:
        self._session, self._username, self._password, self._pin = session, username, password, pin
        self._headers = {"User-Agent": f"{USER_AGENT} {contact}" if contact else USER_AGENT,
                         "Accept": "application/json", "Accept-Language": "de-DE"}
        self._access: str | None = None
        self._refresh: str | None = None
        self._expires_at: float | None = None
        self.driver_id: str | None = None
        self._lock = asyncio.Lock()

    # --- transport -------------------------------------------------------------------------

    async def _send(self, method: str, url: str, *, auth: bool = True, **kw: Any) -> tuple[int, Any]:
        headers = dict(self._headers)
        if auth:
            headers["Authorization"] = f"Bearer {self._access}"
        try:
            async with self._session.request(method, url, headers=headers, timeout=_TIMEOUT, **kw) as resp:
                try:
                    payload = await resp.json(content_type=None)
                except (ValueError, aiohttp.ClientError):
                    payload = None
                return resp.status, payload
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CambioError(f"Cambio request failed: {type(err).__name__}") from err

    async def _token(self, form: dict[str, str], method: str = "POST") -> None:
        status, payload = await self._send(method, TOKEN_URL, auth=method == "PUT", data=form)
        if status in (400, 401) and method == "POST":
            raise CambioAuthError(_error_text(status, payload))
        if status != 200 or not isinstance(payload, dict) or not payload.get("access_token"):
            raise CambioError(f"Cambio token request failed ({_error_text(status, payload)})")
        self._access = payload["access_token"]
        self._refresh = payload.get("refresh_token") or self._refresh
        ttl = payload.get("expires_in")
        self._expires_at = _time.monotonic() + float(ttl) - 60 if ttl else None

    # --- session ---------------------------------------------------------------------------

    async def login(self) -> None:
        """Password login, then pick the customer relation (the app does the same)."""
        await self._token({
            "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET, "username": self._username,
            "password": self._password, "culture": "de-DE", "grant_type": "password", "scope": "foo"})
        status, payload = await self._send("GET", RELATIONS_URL)
        items = ((payload or {}).get("data") or {}).get("items") if isinstance(payload, dict) else None
        if status != 200 or not items:
            raise CambioError(f"Cambio account has no usable relation ({_error_text(status, payload)})")
        # UNVERIFIED choice: skip secretary/prospect relations, then take the newest like the app's
        # getNewestRelation(). Most customers have exactly one.
        usable = [i for i in items if i.get("relationMode") not in ("SECRETARY", "PROSPECT")] or items
        relation = max(usable, key=lambda i: int(i["relationID"]))
        await self._token({"relationID": str(relation["relationID"])}, method="PUT")
        self.driver_id = str(relation["relationID"])  # the app's driverIDForUser

    async def _refresh_session(self) -> None:
        if self._refresh:
            try:
                await self._token({"grant_type": "refresh_token", "client_id": CLIENT_ID,
                                   "client_secret": CLIENT_SECRET, "refresh_token": self._refresh})
                return
            except CambioAuthError:
                pass  # refresh token expired or revoked: fall through to a full login
        await self.login()

    async def _ensure(self) -> None:
        async with self._lock:
            if self._access is None or self.driver_id is None:
                await self.login()
            elif self._expires_at is not None and _time.monotonic() >= self._expires_at:
                await self._refresh_session()

    async def _call(self, method: str, path: str, **kw: Any) -> Any:
        await self._ensure()
        url = f"{BOOKING_API}{path.replace('{driver}', str(self.driver_id))}"
        status, payload = await self._send(method, url, **kw)
        if status == 401:  # token expired early or revoked: refresh once and retry once
            async with self._lock:
                await self._refresh_session()
            status, payload = await self._send(method, url, **kw)
        if status == 401:
            raise CambioAuthError(_error_text(status, payload))
        if status >= 400:
            raise CambioError(f"Cambio request failed ({_error_text(status, payload)})")
        return payload

    # --- API -------------------------------------------------------------------------------

    async def check_availability(
        self, class_id: str, begin: datetime, end: datetime, station_id: str | None = None,
        center: tuple[float, float] | None = None, max_deviation: str | None = "PT30M",
    ) -> list[Proposal]:
        """Ask for booking proposals. This books nothing."""
        if (station_id is None) == (center is None):
            raise ValueError("give exactly one of station_id and center")
        data: dict[str, Any] = {
            "vehicleClassID": class_id,
            "bookingPeriod": {"begin": _minute(begin), "end": _minute(end, ceil=True)},
            # Same flags as the web app: the filters only apply to a chosen station.
            "requestedStationOnly": station_id is not None,
            "requestedVehicleClassOnly": station_id is not None,
            "requestedBookingPeriodOnly": max_deviation == "PT0M",
        }
        if max_deviation:
            data["maxTimeDeviation"] = max_deviation
        if station_id is not None:
            data["stationID"] = station_id
        else:
            data["centerPosition"] = {"latitude": center[0], "longitude": center[1]}
        payload = await self._call("POST", "/driver/{driver}/bookingRequest", json={"data": data},
                                   params={"usePartners": "false"})
        raw = (((payload or {}).get("data") or {}).get("bookingProposals")) or []
        return [p for r in raw if (p := _parse_proposal(r))]

    def _need_pin(self) -> str:
        if not self._pin:
            raise CambioError("A Cambio PIN is required to confirm; set it in the integration options")
        return self._pin

    async def book(self, proposal_id: str, projected_range: int | None = None) -> dict[str, Any]:
        """Confirm a proposal. This creates a booking that costs money."""
        body: dict[str, Any] = {"pin": self._need_pin()}
        if projected_range is not None:
            body["projectedRange"] = projected_range
        path = f"/driver/{{driver}}/bookingProposal/{quote(str(proposal_id), safe='')}/confirm"
        payload = await self._call("POST", path, json={"data": body})
        return _booking((payload or {}).get("data") or {})

    async def bookings(self) -> list[dict[str, Any]]:
        since = (datetime.now(BERLIN) - timedelta(days=1)).date().isoformat()  # as the web app does
        payload = await self._call("GET", "/driver/{driver}/booking",
                                   params={"endAfter": since, "usePartners": "false"})
        return [_booking(b) for b in (((payload or {}).get("data") or {}).get("items")) or []]

    async def cancel(self, booking_id: str) -> dict[str, Any]:
        """Cancel like the web app: request a CANCEL change, then confirm that proposal."""
        pin = self._need_pin()
        payload = await self._call("POST", "/driver/{driver}/bookingChangeRequest", json={
            "data": {"bookingID": booking_id, "changeType": "CANCEL"}})
        proposals = (((payload or {}).get("data") or {}).get("bookingChangeProposals")) or []
        if not proposals:
            raise CambioError("Cambio offered no cancellation for this booking")
        path = f"/driver/{{driver}}/bookingChangeProposal/{quote(str(proposals[0]['id']), safe='')}/confirm"
        await self._call("POST", path, json={"data": {"pin": pin}})
        return {"booking_id": booking_id, "cancelled": True}
