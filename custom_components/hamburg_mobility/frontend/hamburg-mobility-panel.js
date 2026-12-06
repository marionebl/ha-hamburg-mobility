// Sidebar panel: plain web component, no build step. Leaflet (OSM) or Google Maps is loaded at runtime.
const BASE = new URL(".", import.meta.url);
const VERSION = new URL(import.meta.url).search; // cache-busting query set by the integration
// The map script owns the readable error text; before it is loaded the plain message is the fallback.
const errorText = (e) => (globalThis.HmMap && globalThis.HmMap.errorText ? globalThis.HmMap.errorText(e) : (e && e.message) || "Something went wrong");
const LEAFLET = "https://unpkg.com/leaflet@1.9.4/dist";

function loadScript(src, referrerPolicy) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    if (referrerPolicy) s.referrerPolicy = referrerPolicy;
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error(`Failed to load ${src}`));
    document.head.append(s);
  });
}

let libs;
function loadLibs() {
  libs ||= (async () => {
    if (!globalThis.L) await loadScript(`${LEAFLET}/leaflet.js`);
    await loadHmMap();
  })();
  return libs;
}
async function loadHmMap() {
  if (!globalThis.HmMap) await loadScript(new URL(`hm-map.js${VERSION}`, BASE).href);
}

// Google checks the key's HTTP referrer restriction; HA's frontend strips the Referer by default,
// so this script request asks for the origin explicitly.
let googleLib;
function loadGoogle(key) {
  googleLib ||= new Promise((resolve, reject) => {
    globalThis.__hmGoogleReady = async () => {
      try {
        await Promise.all([globalThis.google.maps.importLibrary("maps"), globalThis.google.maps.importLibrary("marker")]);
        resolve(globalThis.google.maps);
      } catch (err) { reject(err); }
    };
    loadScript(`https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&loading=async&callback=__hmGoogleReady`,
      "strict-origin-when-cross-origin").catch(() => reject(new Error("script blocked or offline"))); // the URL holds the key
  });
  return googleLib;
}

class HamburgMobilityPanel extends HTMLElement {
  constructor() {
    super();
    this._root = this.attachShadow({ mode: "open" });
    this._unsub = null;
  }

  // An element created by document.createElement must not get attributes in its constructor.
  connectedCallback() {
    this.style.cssText = "display:block;height:100%";
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._init(); else this._syncZones();
  }

  // Home Assistant zones (passive ones too: they are places that take no part in HA's zone matching) are drawn on the map as round icon markers; re-read when they change.
  _syncZones() {
    if (!this._view || !this._hass.states) return;
    if (this._view.setHass) this._view.setHass(this._hass); // shortcuts to the other people's positions
    const zones = Object.entries(this._hass.states)
      .filter(([id, st]) => id.startsWith("zone.") && st.attributes && st.attributes.latitude != null && st.attributes.longitude != null)
      .map(([id, st]) => ({ id, name: st.attributes.friendly_name || id.slice(5), lat: Number(st.attributes.latitude), lon: Number(st.attributes.longitude),
        icon: st.attributes.icon || (id === "zone.home" ? "mdi:home" : "mdi:map-marker") }));
    const sig = JSON.stringify(zones);
    if (sig === this._zonesSig) return;
    this._zonesSig = sig;
    this._view.setZones(zones);
  }

  set narrow(_v) {}
  set panel(_v) {}
  set route(_v) {}

  async _init() {
    this._host = document.createElement("div");
    this._host.className = "hm-root";
    this._host.style.height = "100%";
    this._root.append(this._host);
    // The first response says which map to use.
    let data;
    try {
      data = await this._hass.callApi("GET", "hamburg_mobility/map");
    } catch (err) {
      this._host.textContent = `Could not load the map data: ${errorText(err)}`;
      return;
    }
    let notice;
    if (data.map_provider === "google" && data.google_maps_api_key) {
      try {
        const [gm] = await Promise.all([loadGoogle(data.google_maps_api_key), loadHmMap()]);
        // Google reports a rejected key or referrer here, after the map was created.
        globalThis.gm_authFailure = async () => {
          await this._useOsm("Google Maps rejected the API key or referrer; showing OpenStreetMap.");
          if (this._view) this._view.update(this._data);
        };
        this._mount(gm, "google");
      } catch (err) {
        notice = `Google Maps did not load (${errorText(err)}); showing OpenStreetMap.`;
      }
    }
    this._data = data = { ...data, plan: null }; // a fresh start: the plan the server holds is not shown unless a route is opened
    if (!this._view) await this._useOsm(notice);
    if (!this._view) return; // no map library at all; the host shows why
    this._view.update(data);
    this._syncZones();
    // The service stores a new plan, then fires this event. A plan made elsewhere (chat) only refreshes the Routes list;
    // the panel shows what it planned or opened itself.
    this._unsub = await this._hass.connection.subscribeEvents(() => this._planning || (this._view.refreshRoutes && this._view.refreshRoutes()), "hamburg_mobility_plan_updated");
    this._onNav = () => this._openFromUrl();
    window.addEventListener("popstate", this._onNav);
    window.addEventListener("location-changed", this._onNav);
    await this._openFromUrl();
  }

  _mount(lib, provider, notice) {
    this._zonesSig = null; // a new map view draws the zones again
    this._host.replaceChildren();
    this._view = globalThis.HmMap.mount(this._host, lib, {
      provider, notice, dark: !!this._hass.themes?.darkMode,
      userName: this._hass.user?.name,
      editLegs: async (data) => { await this._hass.callService("hamburg_mobility", "edit_legs", data, undefined, false, true); await this._reload(); },
      resetLegs: async (data) => { await this._hass.callService("hamburg_mobility", "reset_legs", data, undefined, false, true); await this._reload(); },
      suggest: async (q, session) => this._hass.callApi("GET", `hamburg_mobility/suggest?q=${encodeURIComponent(q)}&session=${encodeURIComponent(session || "")}`),
      placeLabel: (id) => this._hass.callApi("GET", `hamburg_mobility/place?id=${encodeURIComponent(id)}`),
      savePlan: (data) => this._svc("plan_save", data),
      listSaved: async () => ((await this._svc("plans_saved", { limit: 100 })).plans || []),
      openPlan: async (data) => { await this._svc("plan_open", data); this._routeParam(data.id); this._openedRoute = data.id; await this._reload(); },
      // A route the service no longer has is already discarded: not an error for the user.
      deletePlan: async (data) => {
        const res = await this._discard(data);
        if (this._routeParam() === data.id) this._routeParam(null);
        return res;
      },
      discardPlan: async (data) => {
        const res = await this._discard(data);
        this._routeParam(null);
        this._openedRoute = null;
        if (!res.already_gone) await this._reload();
        return res;
      },
      bookCambio: (proposal_id) => this._hass.callService("hamburg_mobility", "cambio_book", { proposal_id, confirm: true }, undefined, false, true),
      cambioAvailability: (data) => this._svc("cambio_availability", data),
      cambioBookings: async () => (await this._svc("cambio_bookings", {})).bookings || [],
      cancelCambio: (booking_id) => this._svc("cambio_cancel", { booking_id, confirm: true }),
      planTrip: (data) => this._plan(data),
      postFeedback: (body) => this._hass.callApi("POST", "hamburg_mobility/feedback", body),
    });
  }

  async _discard(data) {
    try {
      return await this._svc("plan_discard", data);
    } catch (err) {
      if (/unknown (route|saved plan) id/i.test(errorText(err))) return { already_gone: true };
      throw err;
    }
  }

  // The ?route=<id> parameter names the open route. Reading gives the id; passing an id or null sets or clears it (no history entry).
  _routeParam(id) {
    const url = new URL(location.href);
    if (id === undefined) return url.searchParams.get("route");
    if (id) url.searchParams.set("route", id); else url.searchParams.delete("route");
    if (url.href !== location.href) history.replaceState(history.state, "", url);
    return id;
  }

  // Open the route the URL names; also when the address changes while the panel is open (HA navigation or the back button).
  async _openFromUrl() {
    const id = this._routeParam();
    if (!id || !this._view || id === this._openedRoute) return;
    this._openedRoute = id;
    if (!(await this._view.openRoute(id))) this._openedRoute = null;
  }

  async _svc(service, data) {
    const res = await this._hass.callService("hamburg_mobility", service, data, undefined, false, true);
    return (res && res.response) || {};
  }

  async _useOsm(notice) {
    try {
      await loadLibs();
    } catch (err) {
      this._host.textContent = `Could not load the map library (needs internet access in the browser): ${errorText(err)}`;
      return;
    }
    if (!this._leafletCss) {
      this._leafletCss = Object.assign(document.createElement("link"), { rel: "stylesheet", href: `${LEAFLET}/leaflet.css` });
      this._root.append(this._leafletCss);
    }
    this._mount(globalThis.L, "osm", notice);
  }

  // The explicit reload after a plan replaces the event reload (skipped while planning), so the list renders once.
  async _plan(service_data) {
    this._routeParam(null); // a new plan is a different route than the one the address names
    this._openedRoute = null;
    const mine = (this._planSeq = (this._planSeq || 0) + 1);
    this._planning = (this._planning || 0) + 1;
    let res;
    try {
      res = await this._hass.callWS({ type: "call_service", domain: "hamburg_mobility", service: "plan_trip", service_data, return_response: true });
    } finally {
      this._planning -= 1;
    }
    if (mine === this._planSeq) await this._reload(); // a superseded request must not overwrite the newer plan
    return (res && res.response) || {};
  }

  async _reload() {
    try {
      this._data = await this._hass.callApi("GET", "hamburg_mobility/map");
      this._view.update(this._data);
    } catch (err) {
      console.error("hamburg_mobility: map load failed", err);
    }
  }

  disconnectedCallback() {
    if (this._unsub) this._unsub();
    this._unsub = null;
    window.removeEventListener("popstate", this._onNav);
    window.removeEventListener("location-changed", this._onNav);
  }
}

// A tab that stays open across an update loads the module again under a new cache key.
if (!customElements.get("hamburg-mobility-panel")) {
  customElements.define("hamburg-mobility-panel", HamburgMobilityPanel);
}
