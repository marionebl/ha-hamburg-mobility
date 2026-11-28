// Sidebar panel: plain web component, no build step. Leaflet is loaded from unpkg at runtime.
const BASE = new URL(".", import.meta.url);
const VERSION = new URL(import.meta.url).search; // cache-busting query set by the integration
const LEAFLET = "https://unpkg.com/leaflet@1.9.4/dist";

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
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
    if (!globalThis.HmMap) await loadScript(new URL(`hm-map.js${VERSION}`, BASE).href);
  })();
  return libs;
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
    if (first) this._init();
  }

  set narrow(_v) {}
  set panel(_v) {}
  set route(_v) {}

  async _init() {
    this._root.append(Object.assign(document.createElement("link"), { rel: "stylesheet", href: `${LEAFLET}/leaflet.css` }));
    const host = document.createElement("div");
    host.className = "hm-root";
    host.style.height = "100%";
    this._root.append(host);
    try {
      await loadLibs();
    } catch (err) {
      host.textContent = `Could not load the map library (needs internet access in the browser): ${err.message}`;
      return;
    }
    this._view = globalThis.HmMap.mount(host, globalThis.L, {
      postFeedback: (body) => this._hass.callApi("POST", "hamburg_mobility/feedback", body),
    });
    await this._reload();
    // The service stores a new plan, then fires this event.
    this._unsub = await this._hass.connection.subscribeEvents(() => this._reload(), "hamburg_mobility_plan_updated");
  }

  async _reload() {
    try {
      this._view.update(await this._hass.callApi("GET", "hamburg_mobility/map"));
    } catch (err) {
      console.error("hamburg_mobility: map load failed", err);
    }
  }

  disconnectedCallback() {
    if (this._unsub) this._unsub();
    this._unsub = null;
  }
}

customElements.define("hamburg-mobility-panel", HamburgMobilityPanel);
