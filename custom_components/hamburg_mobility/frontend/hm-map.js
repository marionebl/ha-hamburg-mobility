/* Map rendering shared by the HA panel and tools/render_preview.py.
 * Classic script (sets globalThis.HmMap) so it can be inlined into a standalone page. */
(function (root) {
  // Google shows alternatives in grey; only the selected option gets its leg colours.
  const GREY = "#9e9e9e", WALK = "#757575", BIKE = "#2e9e5b", CAR = "#1e88e5";
  const FALLBACK = { u_bahn: "#0067b0", s_bahn: "#00a650", a_bahn: "#f57c00", bus: "#c4161c", ferry: "#0098d4" };
  const FALLBACK_OTHER = "#5d6770"; // regional and long-distance rail, unknown transit
  // Material icons (24x24 paths).
  const ICONS = {
    walk: "M13.5 5.5c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2zM9.8 8.9L7 23h2.1l1.8-8 2.1 2v6h2v-7.5l-2.1-2 .6-3C14.8 12 16.8 13 19 13v-2c-1.9 0-3.5-1-4.3-2.4l-1-1.6c-.4-.6-1-1-1.7-1-.3 0-.5.1-.8.1L6 8.3V13h2V9.6l1.8-.7",
    bike: "M15.5 5.5c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2zM5 12c-2.8 0-5 2.2-5 5s2.2 5 5 5 5-2.2 5-5-2.2-5-5-5zm0 8.5c-1.9 0-3.5-1.6-3.5-3.5s1.6-3.5 3.5-3.5 3.5 1.6 3.5 3.5-1.6 3.5-3.5 3.5zM10.8 10.5l2.4-2.4.8.8c1.3 1.3 3 2.1 5.1 2.1V9c-1.5 0-2.7-.6-3.6-1.5l-1.9-1.9c-.5-.4-1-.6-1.6-.6s-1.1.2-1.4.6L7.8 8.4c-.4.4-.6.9-.6 1.4 0 .6.2 1.1.6 1.4L11 14v5h2v-6.2l-2.2-2.3zM19 12c-2.8 0-5 2.2-5 5s2.2 5 5 5 5-2.2 5-5-2.2-5-5-5zm0 8.5c-1.9 0-3.5-1.6-3.5-3.5s1.6-3.5 3.5-3.5 3.5 1.6 3.5 3.5-1.6 3.5-3.5 3.5z",
    car: "M18.92 6.01C18.72 5.42 18.16 5 17.5 5h-11c-.66 0-1.21.42-1.42 1.01L3 12v8c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-1h12v1c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-8l-2.08-5.99zM6.5 16c-.83 0-1.5-.67-1.5-1.5S5.67 13 6.5 13s1.5.67 1.5 1.5S7.33 16 6.5 16zm11 0c-.83 0-1.5-.67-1.5-1.5s.67-1.5 1.5-1.5 1.5.67 1.5 1.5-.67 1.5-1.5 1.5zM5 11l1.5-4.5h11L19 11H5z",
    bus: "M4 16c0 .88.39 1.67 1 2.22V20c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-1h8v1c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-1.78c.61-.55 1-1.34 1-2.22V6c0-3.5-3.58-4-8-4s-8 .5-8 4v10zm3.5 1c-.83 0-1.5-.67-1.5-1.5S6.67 14 7.5 14s1.5.67 1.5 1.5S8.33 17 7.5 17zm9 0c-.83 0-1.5-.67-1.5-1.5s.67-1.5 1.5-1.5 1.5.67 1.5 1.5-.67 1.5-1.5 1.5zm1.5-6H6V6h12v5z",
    subway: "M12 2c-4.42 0-8 .5-8 4v9.5C4 17.43 5.57 19 7.5 19L6 20.5v.5h2.23l2-2H14l2 2h2v-.5L16.5 19c1.93 0 3.5-1.57 3.5-3.5V6c0-3.5-3.58-4-8-4zM7.5 17c-.83 0-1.5-.67-1.5-1.5S6.67 14 7.5 14s1.5.67 1.5 1.5S8.33 17 7.5 17zm3.5-7H6V6h5v4zm2 0V6h5v4h-5zm3.5 7c-.83 0-1.5-.67-1.5-1.5s.67-1.5 1.5-1.5 1.5.67 1.5 1.5-.67 1.5-1.5 1.5z",
    train: "M4 15.5C4 17.43 5.57 19 7.5 19L6 20.5v.5h12v-.5L16.5 19c1.93 0 3.5-1.57 3.5-3.5V5c0-3.5-3.58-4-8-4s-8 .5-8 4v10.5zm8 1.5c-.83 0-1.5-.67-1.5-1.5S11.17 14 12 14s1.5.67 1.5 1.5S12.83 17 12 17zm6-7H6V5h12v5z",
    ferry: "M20 21c-1.39 0-2.78-.47-4-1.32-2.44 1.71-5.56 1.71-8 0C6.78 20.53 5.39 21 4 21H2v2h2c1.38 0 2.74-.35 4-.99 2.52 1.29 5.48 1.29 8 0 1.26.65 2.62.99 4 .99h2v-2h-2zM3.95 19H4c1.6 0 3.02-.88 4-2 .98 1.12 2.4 2 4 2s3.02-.88 4-2c.98 1.12 2.4 2 4 2h.05l1.89-6.68c.08-.26.06-.54-.06-.78s-.34-.42-.6-.5L20 10.62V6c0-1.1-.9-2-2-2h-3V1H9v3H6c-1.1 0-2 .9-2 2v4.62l-1.29.42c-.26.08-.48.26-.6.5s-.14.52-.05.78L3.95 19zM6 6h12v3.97L12 8 6 9.97V6z",
  };
  const ICON_OF = { walk: "walk", bike: "bike", car: "car", u_bahn: "subway", bus: "bus", ferry: "ferry" }; // other categories: train
  const STRATEGY = { transit: "Transit", bike: "Bike", bike_transit: "Bike + transit", car_share: "Car share" };
  const hex = (c) => (c ? `#${c}` : null);
  const CSS = `
  :host, .hm-root { display: block; height: 100%; }
  /* HA gives custom panels no definite height, so 100% collapsed; fill the viewport instead. */
  .hm { position: relative; height: 100vh; height: 100dvh; min-height: 360px;
        font: 14px/1.4 system-ui, sans-serif; color: var(--primary-text-color, #212121);
        background: var(--primary-background-color, #fff); }
  .hm .map { position: absolute; inset: 0; z-index: 0; }
  /* The planning panel floats on the map. */
  .hm .side { position: absolute; top: 12px; right: 12px; bottom: 12px; width: 380px; box-sizing: border-box;
              overflow-y: auto; padding: 12px; z-index: 1000; border-radius: 12px;
              background: var(--card-background-color, var(--primary-background-color, #fff));
              box-shadow: 0 2px 12px rgba(0,0,0,.35); }
  /* Map popups have a white background; the theme's light text colour made them unreadable in dark mode. */
  .hm .gm-style-iw, .hm .gm-style-iw *, .hm .leaflet-popup-content, .hm .leaflet-popup-content * { color: #202124; }
  /* Dark map: force a dark info window, whatever Google's own styling does with it. */
  .hm.dark .gm-style-iw-c, .hm.dark .gm-style-iw-d, .hm.dark .gm-style-iw-ch { background: #2d2e30 !important; }
  .hm.dark .gm-style-iw-tc::after { background: #2d2e30 !important; }
  .hm.dark .gm-style-iw, .hm.dark .gm-style-iw * { color: #e8eaed; }
  .hm.dark .gm-style-iw button span { background-color: #e8eaed !important; }
  .hm h2 { margin: 0 0 8px; font-size: 16px; }
  .hm .meta { font-size: 12px; opacity: .75; margin-bottom: 8px; }
  .hm .err { background: #fff3e0; color: #7a4b00; border-radius: 6px; padding: 6px 8px; margin-bottom: 8px; font-size: 12px; }
  .hm .opt { border: 2px solid transparent; border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; cursor: pointer;
             background: rgba(128,128,128,.1); }
  .hm .opt.sel { border-color: var(--primary-color, #1e88e5); background: rgba(128,128,128,.16); }
  .hm .opt .head { display: flex; justify-content: space-between; gap: 8px; font-weight: 600; font-size: 15px; }
  .hm .chips { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 4px; margin: 6px 0 4px; }
  .hm .chip { display: inline-flex; align-items: center; gap: 2px; font-size: 13px; line-height: 20px; }
  .hm .chip svg { width: 18px; height: 18px; fill: currentColor; flex: none; }
  .hm .chip.walk, .hm .chip.bike, .hm .chip.car { color: var(--secondary-text-color, #757575); }
  .hm .chip.transit { border-radius: 5px; padding: 1px 6px 1px 4px; font-weight: 600; }
  .hm .chip.transit svg { width: 16px; height: 16px; }
  .hm .sep { opacity: .5; font-size: 12px; }
  .hm .from { font-size: 12px; color: var(--secondary-text-color, #757575); }
  .hm .legs { list-style: none; margin: 6px 0 2px; padding: 0; font-size: 13px; }
  .hm .legs li { display: flex; align-items: center; gap: 6px; min-height: 24px; }
  .hm .legs .chip.transit { flex: none; }
  .hm .opt.open .legs { display: none; } /* the timeline says the same with more detail */
  .hm .detail { display: none; }
  .hm .opt.open .detail { display: block; }
  .hm .opt:not(.open) .fb-controls { display: none; }
  .hm .steps { margin: 10px 0; }
  .hm .step, .hm .conn { display: grid; grid-template-columns: 44px 12px 1fr; column-gap: 8px; }
  .hm .step .when { text-align: right; font-size: 12px; font-variant-numeric: tabular-nums; padding-top: 1px; }
  .hm .step .dot { box-sizing: border-box; width: 12px; height: 12px; margin-top: 3px; border-radius: 50%; border: 3px solid var(--lc);
                   background: var(--card-background-color, #fff); }
  .hm .step .where { font-weight: 600; }
  .hm .conn .rail { margin-left: 4px; width: 0; border-left: 4px solid var(--lc); }
  .hm .conn.walk .rail { border-left: 4px dotted var(--lc); }
  .hm .conn .what { padding: 6px 0 8px; font-size: 13px; }
  .hm .conn .note { font-size: 12px; color: var(--secondary-text-color, #757575); }
  .hm .conn .chip.transit { margin-right: 4px; }
  .hm .summary { font-size: 12px; color: var(--secondary-text-color, #757575); margin-top: 8px; }
  .hm .badge { display: block; border-radius: 4px; padding: 2px 6px; margin-top: 3px; font-size: 12px; color: #fff; }
  .hm .badge.v { background: #c62828; }
  .hm .badge.w { background: #ef8f00; }
  .hm button { min-height: 44px; min-width: 44px; padding: 0 14px; border-radius: 8px; font: inherit; cursor: pointer;
               border: 1px solid rgba(128,128,128,.6); background: transparent; color: inherit; }
  .hm button.primary { background: var(--c, #1e88e5); border-color: var(--c, #1e88e5); color: #fff; }
  .hm button:disabled { opacity: .5; cursor: default; }
  .hm textarea { box-sizing: border-box; width: 100%; min-height: 80px; margin: 6px 0; padding: 8px; font-size: 16px; line-height: 1.4; font-family: inherit;
                 color: inherit; background: var(--card-background-color, #fff); border: 1px solid rgba(128,128,128,.6); border-radius: 8px; }
  .hm .fb-actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .hm .fb-err { color: #c62828; font-size: 12px; margin-top: 4px; }
  .hm .fb { margin-top: 6px; padding: 4px 8px; border-left: 3px solid #c62828; font-size: 13px; background: rgba(128,128,128,.12); }
  .hm .fb.like { border-left-color: #2e7d32; }
  .hm form.trip { margin-bottom: 12px; }
  .hm details.trip > summary { display: none; min-height: 44px; align-items: center; cursor: pointer; font-weight: 600; }
  .hm .trip label { display: block; margin-bottom: 8px; font-size: 12px; opacity: .85; }
  .hm .trip input, .hm .trip select { box-sizing: border-box; width: 100%; min-height: 44px; margin-top: 2px; padding: 0 8px; font: inherit;
        font-size: 16px; color: inherit; background: var(--card-background-color, #fff); border: 1px solid rgba(128,128,128,.6); border-radius: 8px; }
  .hm .trip .row { display: flex; gap: 8px; align-items: flex-end; }
  .hm .trip .row > label { flex: 1; min-width: 0; }
  .hm .trip .seg { display: flex; margin-bottom: 8px; }
  .hm .trip .seg button { flex: 1; border-radius: 0; }
  .hm .trip .seg button:first-child { border-radius: 8px 0 0 8px; }
  .hm .trip .seg button:last-child { border-radius: 0 8px 8px 0; }
  .hm .trip .seg button.on { background: var(--c, #1e88e5); border-color: var(--c, #1e88e5); color: #fff; }
  .hm .trip .hint { font-size: 11px; opacity: .7; }
  .hm .trip-err { color: #c62828; font-size: 13px; margin-top: 6px; }
  .hm .trip-notes { font-size: 12px; opacity: .75; margin-top: 6px; }
  @media (max-width: 800px) {
    .hm details.trip > summary { display: flex; }
    .hm { height: auto; }
    .hm .map { position: relative; height: 60vh; min-height: 280px; }
    .hm .side { position: static; width: auto; border-radius: 0; box-shadow: none; overflow: visible;
                border-top: 1px solid rgba(128,128,128,.3); }
  }`;

  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") el.className = v; else if (k === "style") el.setAttribute("style", v); else el[k] = v;
    }
    for (const kid of kids.flat()) if (kid != null) el.append(kid);
    return el;
  }
  const time = (iso) => new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });
  const dateShort = (iso) => new Date(iso).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit", timeZone: "Europe/Berlin" });
  const dur = (s) => {
    const m = Math.round(s / 60);
    return m >= 60 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}` : `${m} min`;
  };
  const km = (m) => (m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1)} km`);
  const isTransit = (leg) => !["walk", "bike", "car"].includes(leg.category);
  const mins = (leg) => Math.round(leg.duration_s / 60);
  const shortWalk = (leg) => leg.category === "walk" && leg.duration_s < 120; // Google leaves these out

  function legColor(leg) {
    if (leg.category === "walk") return WALK;
    if (leg.category === "bike") return BIKE;
    if (leg.category === "car") return CAR;
    return hex(leg.route_color) || FALLBACK[leg.category] || FALLBACK_OTHER;
  }
  // Text on a feed colour: the feed's own, else black or white by luminance.
  function legTextColor(leg) {
    if (leg.route_text_color) return hex(leg.route_text_color);
    const n = parseInt(legColor(leg).slice(1), 16);
    const lum = (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
    return lum > 0.6 ? "#000" : "#fff";
  }
  function icon(leg) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", ICONS[ICON_OF[leg.category] || "train"]);
    svg.append(path);
    return svg;
  }
  // Marker image for a change of mode: from-icon, arrow, to-icon (line badges in their colour), as an SVG data URI
  // so the classic Google Marker and Leaflet's L.icon can both show it.
  function changeIcon(a, b) {
    const esc = (t) => t.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
    let x = 6, body = "";
    const part = (leg) => {
      const d = ICONS[ICON_OF[leg.category] || "train"];
      if (!isTransit(leg)) { body += `<g transform="translate(${x},5) scale(.83)" fill="#616161"><path d="${d}"/></g>`; x += 22; return; }
      const name = leg.line || "", w = 24 + 8 * name.length;
      body += `<rect x="${x}" y="5" width="${w}" height="20" rx="5" fill="${legColor(leg)}"/>`
        + `<g transform="translate(${x + 3},7) scale(.67)" fill="${legTextColor(leg)}"><path d="${d}"/></g>`
        + `<text x="${x + 20}" y="20" font-family="sans-serif" font-size="12" font-weight="bold" fill="${legTextColor(leg)}">${esc(name)}</text>`;
      x += w;
    };
    part(a);
    body += `<text x="${x + 3}" y="21" font-family="sans-serif" font-size="14" fill="#444">&#8594;</text>`;
    x += 22;
    part(b);
    const w = x + 6;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="30" viewBox="0 0 ${w} 30"><rect x="1" y="1" width="${w - 2}" height="28" rx="14" fill="#fff" stroke="#444" stroke-width="2"/>${body}</svg>`;
    return { url: `data:image/svg+xml,${encodeURIComponent(svg)}`, w, h: 30 };
  }
  function badge(leg) {
    return h("span", { class: "chip transit", style: `background:${legColor(leg)};color:${legTextColor(leg)}` }, icon(leg), leg.line || "");
  }

  function legLine(leg) {
    const pts = leg.geometry && leg.geometry.length > 1 ? leg.geometry
      : [[leg.from_place.lat, leg.from_place.lon], [leg.to_place.lat, leg.to_place.lon]];
    return pts;
  }

  const LAYER_NAMES = ["Cambio stations", "Getaround cars", "StadtRAD", "Trip options"];

  // The two adapters are the only code that knows a map library. Items are opaque handles.
  function leafletAdapter(L, mapEl, rightPad) {
    const map = L.map(mapEl).setView([53.5511, 9.9937], 11);
    const pad = () => ({ paddingTopLeft: [30, 30], paddingBottomRight: [30 + rightPad(), 30] });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: "&copy; OpenStreetMap contributors",
      // OSM blocks tile requests without a Referer; the HA frontend's policy strips it.
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(map);
    const layers = {};
    for (const n of LAYER_NAMES) layers[n] = (n === "Trip options" ? L.featureGroup() : L.layerGroup()).addTo(map);
    L.control.layers(null, layers, { collapsed: true, position: "topleft" }).addTo(map);
    // The panel container may get its size after mount.
    setTimeout(() => map.invalidateSize(), 0);
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => map.invalidateSize()).observe(mapEl);
    const groups = [];
    return {
      map,
      clear(layer) { layers[layer].clearLayers(); },
      dot(layer, lat, lon, color, r, popup) {
        layers[layer].addLayer(L.circleMarker([lat, lon], { radius: r, color, weight: 1, fillColor: color, fillOpacity: 0.7 }).bindPopup(popup));
      },
      pin(lat, lon, title, text) {
        L.marker([lat, lon], { title }).bindPopup(text).addTo(layers["Trip options"]);
      },
      // Starts a new option; its lines are added with line() and styled together.
      option() {
        const g = L.featureGroup().addTo(layers["Trip options"]);
        groups.push(g);
        return groups.length - 1;
      },
      line(opt, pts, color, dotted, tip, pick) {
        const l = L.polyline(pts, { color: GREY, weight: 4, opacity: 0.9, lineCap: "round", lineJoin: "round", dashArray: dotted ? "1 9" : null });
        l.hmColor = color; l.hmDotted = dotted;
        l.bindTooltip(tip).on("click", () => pick(opt));
        l.addTo(groups[opt]);
      },
      // White circle at a change of leg; only visible while its option is selected.
      junction(opt, lat, lon, change) {
        if (change) {
          const m = L.marker([lat, lon], { opacity: 0, interactive: false, keyboard: false,
            icon: L.icon({ iconUrl: change.url, iconSize: [change.w, change.h], iconAnchor: [change.w / 2, change.h / 2] }) });
          m.hmJunction = true;
          m.addTo(groups[opt]);
          return;
        }
        const c = L.circleMarker([lat, lon], { radius: 5, color: "#444", weight: 2, fillColor: "#fff", fillOpacity: 0, opacity: 0, interactive: false });
        c.hmJunction = true;
        c.addTo(groups[opt]);
      },
      resetOptions() { groups.length = 0; },
      style(opt, on) {
        groups[opt].eachLayer((l) => {
          if (l.hmJunction && l.setOpacity) l.setOpacity(on ? 1 : 0);
          else if (l.hmJunction) l.setStyle({ opacity: on ? 1 : 0, fillOpacity: on ? 1 : 0 });
          else l.setStyle({ color: on ? l.hmColor : GREY, weight: on ? (l.hmDotted ? 6 : 7) : 4, opacity: on ? 1 : 0.9 });
        });
        if (on) groups[opt].bringToFront(); // junctions were added last, so they stay on top
      },
      fitOption(opt) { map.fitBounds(groups[opt].getBounds(), pad()); },
      fitTrip() {
        const b = layers["Trip options"].getBounds();
        if (b.isValid()) map.fitBounds(b, pad());
      },
    };
  }

  // Classic Marker/Polyline: no Map ID needed (AdvancedMarkerElement requires one).
  function googleAdapter(gm, mapEl, dark, rightPad) {
    const scheme = gm.ColorScheme ? { colorScheme: dark ? gm.ColorScheme.DARK : gm.ColorScheme.LIGHT } : {};
    const map = new gm.Map(mapEl, { center: { lat: 53.5511, lng: 9.9937 }, zoom: 11, streetViewControl: false,
                                    mapTypeControl: false, fullscreenControl: false, ...scheme,
                                    zoomControlOptions: { position: gm.ControlPosition.LEFT_BOTTOM },
                                    cameraControlOptions: { position: gm.ControlPosition.LEFT_BOTTOM } });
    const info = new gm.InfoWindow();
    const items = Object.fromEntries(LAYER_NAMES.map((n) => [n, []])); // overlays per toggle
    const optionLines = [];
    const ll = (lat, lon) => ({ lat, lng: lon });
    // Strings become text nodes: InfoWindow would parse a string as HTML.
    const popup = (overlay, content, atClick) => overlay.addListener("click", (e) => {
      info.setContent(typeof content === "string" ? document.createTextNode(content) : content);
      if (atClick) { info.setPosition(e.latLng); info.open({ map }); } else info.open({ map, anchor: overlay });
    });
    // One checkbox per layer, like Leaflet's layer control.
    const ctl = document.createElement("div");
    ctl.style.cssText = "background:#fff;color:#222;margin:10px;padding:6px 8px;border-radius:4px;box-shadow:0 1px 4px rgba(0,0,0,.3);font:12px system-ui,sans-serif";
    const visible = {};
    for (const n of LAYER_NAMES) {
      visible[n] = true;
      const cb = Object.assign(document.createElement("input"), { type: "checkbox", checked: true });
      cb.addEventListener("change", () => {
        visible[n] = cb.checked;
        for (const o of items[n]) o.setMap(cb.checked ? map : null);
      });
      const label = document.createElement("label");
      label.style.cssText = "display:block;cursor:pointer";
      label.append(cb, ` ${n}`);
      ctl.append(label);
    }
    map.controls[gm.ControlPosition.TOP_LEFT].push(ctl);
    const add = (layer, o) => { items[layer].push(o); o.setMap(visible[layer] ? map : null); return o; };
    const bounds = (lines) => {
      const b = new gm.LatLngBounds();
      for (const l of lines) if (!l.hmJunction) l.getPath().forEach((p) => b.extend(p));
      return b;
    };
    // Keep the route clear of the floating panel on the right.
    // Dotted lines are a row of circle symbols (the line itself is invisible).
    const paint = (l, on) => {
      const color = on ? l.hmColor : GREY, w = on ? 7 : 4;
      if (l.hmDotted) {
        l.setOptions({ strokeOpacity: 0, icons: [{ icon: { path: gm.SymbolPath.CIRCLE, fillColor: color, fillOpacity: 1, strokeWeight: 0, scale: w / 2 + 1 }, offset: "0", repeat: "12px" }] });
      } else l.setOptions({ strokeColor: color, strokeWeight: w, strokeOpacity: on ? 1 : 0.9 });
      l.setOptions({ zIndex: on ? 2 : 1 });
    };
    const fit = (b) => { if (!b.isEmpty()) map.fitBounds(b, { top: 30, bottom: 30, left: 30, right: 30 + rightPad() }); };
    return {
      map,
      clear(layer) {
        for (const o of items[layer]) o.setMap(null);
        items[layer].length = 0;
      },
      dot(layer, lat, lon, color, r, content) {
        // A symbol marker is sized in pixels like Leaflet's circleMarker; a Circle would be in metres.
        const m = add(layer, new gm.Marker({ position: ll(lat, lon), icon: { path: gm.SymbolPath.CIRCLE, scale: r,
          fillColor: color, fillOpacity: 0.7, strokeColor: color, strokeWeight: 1 } }));
        popup(m, content, false);
      },
      pin(lat, lon, title, text) {
        const m = add("Trip options", new gm.Marker({ position: ll(lat, lon), title }));
        popup(m, text, false);
      },
      option() { optionLines.push([]); return optionLines.length - 1; },
      line(opt, pts, color, dotted, tip, pick) {
        const l = add("Trip options", new gm.Polyline({ path: pts.map(([a, b]) => ll(a, b)) }));
        l.hmDotted = dotted; l.hmColor = color; l.hmOn = false;
        // A grey route selects its option; the selected one shows its description.
        l.addListener("click", (e) => {
          if (!l.hmOn) { pick(opt); return; }
          info.setContent(document.createTextNode(tip)); info.setPosition(e.latLng); info.open({ map });
        });
        optionLines[opt].push(l);
        paint(l, false);
      },
      junction(opt, lat, lon, change) {
        const icon = change
          ? { url: change.url, scaledSize: new gm.Size(change.w, change.h), anchor: new gm.Point(change.w / 2, change.h / 2) }
          : { path: gm.SymbolPath.CIRCLE, scale: 5, fillColor: "#fff", fillOpacity: 1, strokeColor: "#444", strokeWeight: 2 };
        const m = add("Trip options", new gm.Marker({ position: ll(lat, lon), visible: false, zIndex: 3, icon }));
        m.hmJunction = true;
        optionLines[opt].push(m);
      },
      resetOptions() { optionLines.length = 0; },
      style(opt, on) {
        for (const l of optionLines[opt]) {
          if (l.hmJunction) l.setVisible(on); else { l.hmOn = on; paint(l, on); }
        }
      },
      fitOption(opt) { fit(bounds(optionLines[opt])); },
      fitTrip() { fit(bounds(optionLines.flat())); },
    };
  }

  const PROFILES = [["alone", "Alone with bike"], ["adult_child", "Adult + child (booster)"], ["adult_two_children", "Adult + 2 children"],
    ["two_adults", "Two adults"], ["family", "Family with cargo bike"]];
  const FORM_KEY = "hamburg_mobility.trip_form";
  const pad = (n) => String(n).padStart(2, "0");
  // datetime-local value, in the browser's local time.
  const localInput = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const nextFive = () => localInput(new Date(Math.ceil(Date.now() / 300000) * 300000));
  // The service reads naive times as Europe/Berlin.
  const serviceTime = (v) => `${v.replace("T", " ")}:00`;

  function loadSaved() {
    try { return JSON.parse(localStorage.getItem(FORM_KEY)) || {}; } catch (e) { return {}; } // storage may be blocked
  }

  // Trip form: persistent (the option list is redrawn, the form is not). planTrip(service_data) returns the service response.
  function tripForm(planTrip) {
    const saved = loadSaved();
    const from = h("input", { type: "text", name: "origin", placeholder: "Home", value: saved.origin || "", autocomplete: "off" });
    const to = h("input", { type: "text", name: "destination", required: true, value: saved.destination || "", autocomplete: "off" });
    const when = h("input", { type: "datetime-local", name: "when", required: true,
      value: saved.when && saved.when >= nextFive() ? saved.when : nextFive() });
    const party = h("select", { name: "profile" }, PROFILES.map(([id, label]) => h("option", { value: id, textContent: label })));
    party.value = PROFILES.some(([id]) => id === saved.profile) ? saved.profile : "alone";
    const returnAt = h("input", { type: "datetime-local", name: "return_leave_at", value: saved.return_leave_at || "" });
    let arriveBy = !!saved.arrive_by;
    const depart = h("button", { type: "button", textContent: "Depart" });
    const arrive = h("button", { type: "button", textContent: "Arrive by" });
    const syncSeg = () => { depart.classList.toggle("on", !arriveBy); arrive.classList.toggle("on", arriveBy); };
    depart.addEventListener("click", () => { arriveBy = false; syncSeg(); save(); });
    arrive.addEventListener("click", () => { arriveBy = true; syncSeg(); save(); });
    syncSeg();
    const go = h("button", { type: "submit", class: "primary", textContent: "Plan", style: "width:100%" });
    const err = h("div", { class: "trip-err", role: "alert" });
    const notes = h("div", { class: "trip-notes" });
    const lab = (text, input, hint) => h("label", {}, text, input, hint ? h("div", { class: "hint" }, hint) : null);

    function save() {
      try {
        localStorage.setItem(FORM_KEY, JSON.stringify({ origin: from.value, destination: to.value, when: when.value,
          arrive_by: arriveBy, profile: party.value, return_leave_at: returnAt.value }));
      } catch (e) { /* storage may be blocked */ }
    }

    const form = h("form", { class: "trip" },
      h("div", { class: "row" }, lab("From", from), lab("To", to)),
      h("div", { class: "seg" }, depart, arrive),
      lab("Date and time", when), lab("Travel party", party),
      lab("Return trip: leave at", returnAt, "When you leave the destination; sets the Cambio booking end"), go, err, notes);
    form.addEventListener("input", save);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!to.value.trim()) return;
      save();
      const data = { destination: to.value.trim(), when: serviceTime(when.value), arrive_by: arriveBy, profile: party.value };
      if (from.value.trim()) data.origin = from.value.trim();
      if (returnAt.value) data.return_leave_at = serviceTime(returnAt.value);
      go.disabled = true; go.textContent = "Planning...";
      err.textContent = "";
      try {
        const res = await planTrip(data);
        notes.replaceChildren(...(res.notes || []).map((n) => h("div", {}, n)));
      } catch (ex) {
        err.textContent = (ex && ex.message) || String(ex); // the inputs stay as they are
      } finally {
        go.disabled = false; go.textContent = "Plan";
      }
    });

    // On a phone the form folds away once a plan is shown.
    const details = h("details", { class: "trip", open: true }, h("summary", {}, "New trip"), form);
    return {
      el: details,
      show(plan) {
        details.open = !(plan && matchMedia("(max-width: 800px)").matches);
        notes.replaceChildren(...((plan && plan.notes) || []).map((n) => h("div", {}, n)));
      },
    };
  }

  // lib is Leaflet's L (default) or google.maps with opts.provider === "google".
  function mount(host, lib, opts) {
    opts = opts || {};
    host.append(h("style", {}, CSS));
    const mapEl = h("div", { class: "map" });
    const side = h("div", { class: "side" });
    const trip = opts.planTrip ? tripForm(opts.planTrip) : null;
    const list = h("div", {});
    side.append(...(trip ? [trip.el] : []), list);
    host.append(h("div", { class: opts.dark ? "hm dark" : "hm" }, mapEl, side));

    // Width the floating panel covers; 0 when it is stacked below the map on narrow screens.
    const rightPad = () => (getComputedStyle(side).position === "absolute" ? side.offsetWidth + 12 : 0);
    const view = opts.provider === "google" ? googleAdapter(lib, mapEl, !!opts.dark, rightPad)
                                            : leafletAdapter(lib, mapEl, rightPad);
    let selected = null;

    function drawSharing(data) {
      for (const k of ["Cambio stations", "Getaround cars", "StadtRAD"]) view.clear(k);
      for (const s of data.cambio || []) {
        const classes = (s.classes || []).map((c) => c.name).join(", ") || "unknown";
        view.dot("Cambio stations", s.lat, s.lon, "#e53935", 7, h("div", {},
          h("b", {}, s.name), h("br"), `Classes: ${classes}`, h("br"), `Cars: ${s.vehicle_count}`, h("br"),
          h("i", {}, "Availability is not live")));
      }
      for (const v of data.getaround || []) {
        view.dot("Getaround cars", v.lat, v.lon, "#039be5", 4, h("div", {},
          h("b", {}, v.type_name || "Getaround car"), h("br"),
          v.seats ? `${v.seats} seats` : "", v.rent_url ? h("div", {}, h("a", { href: v.rent_url, target: "_blank", rel: "noopener" }, "Open")) : null));
      }
      const sr = data.stadtrad || {};
      for (const s of sr.stations || []) {
        view.dot("StadtRAD", s.lat, s.lon, "#c62828", 5, h("div", {},
          h("b", {}, s.name), h("br"), s.vehicles_available != null ? `${s.vehicles_available} bikes` : ""));
      }
      for (const v of sr.vehicles || []) {
        view.dot("StadtRAD", v.lat, v.lon, "#c62828", 4, h("div", {}, h("b", {}, "StadtRAD")));
      }
    }

    // Clicking the selected card again folds it; any other click selects and unfolds.
    function select(i, fit = true) {
      const reopen = i === selected && fit;
      selected = i;
      const n = (planOptions || []).length;
      for (let j = 0; j < n; j++) view.style(j, j === i);
      list.querySelectorAll(".opt").forEach((el, j) => {
        el.classList.toggle("sel", j === i);
        el.classList.toggle("open", j === i && fit && !(reopen && el.classList.contains("open")));
      });
      if (i != null && i < n && fit) view.fitOption(i);
    }

    const pick = (i) => select(i);
    let planOptions = [];
    function drawPlan(plan) {
      view.clear("Trip options");
      view.resetOptions();
      planOptions = plan ? plan.options : [];
      if (!plan) return;
      plan.options.forEach((opt, i) => {
        const g = view.option();
        let prev = null; // previous leg that counts (short walks do not)
        opt.legs.forEach((leg, k) => {
          view.line(g, legLine(leg), legColor(leg), leg.category === "walk",
            `${leg.line || leg.category}: ${leg.from_place.name} to ${leg.to_place.name}`, pick);
          const change = prev && !shortWalk(leg) && prev.category !== leg.category ? changeIcon(prev, leg) : null;
          if (k > 0) view.junction(g, leg.from_place.lat, leg.from_place.lon, change);
          if (!shortWalk(leg)) prev = leg;
        });
      });
      for (const [p, label] of [[plan.origin, "Start"], [plan.destination, "Destination"]]) {
        view.pin(p.lat, p.lon, label, `${label}: ${p.name}`);
      }
    }

    function feedbackNote(rec) {
      return h("div", { class: `fb ${rec.verdict}` }, `${rec.verdict === "like" ? "Good" : "Not for me"}: ${rec.comment}`);
    }

    // Comment button, inline form and saved comments for one option card.
    function feedbackUi(opt, saved) {
      const box = h("div", {});
      const notes = h("div", {}, saved.map(feedbackNote));
      const form = h("div", { class: "fb-form" });
      const stop = (e) => e.stopPropagation(); // do not select the option
      box.addEventListener("click", stop);
      const open = h("button", { type: "button", textContent: "Comment" });
      function submit(verdict, comment, buttons, err) {
        const text = comment.value.trim();
        if (!text) return;
        buttons.forEach((b) => { b.disabled = true; });
        opts.postFeedback({ option_id: opt.id, comment: text, verdict }).then((rec) => {
          notes.append(feedbackNote(rec));
          form.replaceChildren();
          open.hidden = false;
        }, (e) => {
          buttons.forEach((b) => { b.disabled = false; });
          err.textContent = `Could not save: ${e && e.message ? e.message : e}`;
        });
      }
      open.addEventListener("click", () => {
        open.hidden = true;
        const comment = h("textarea", { placeholder: "Why would you not take this one?", rows: 3 });
        const err = h("div", { class: "fb-err" });
        const no = h("button", { type: "button", class: "primary", textContent: "Not for me" });
        const yes = h("button", { type: "button", textContent: "Good" });
        const cancel = h("button", { type: "button", textContent: "Cancel" });
        const all = [no, yes, cancel];
        no.addEventListener("click", () => submit("reject", comment, all, err));
        yes.addEventListener("click", () => submit("like", comment, all, err));
        cancel.addEventListener("click", () => { form.replaceChildren(); open.hidden = false; });
        form.replaceChildren(comment, h("div", { class: "fb-actions" }, no, yes, cancel), err);
        comment.focus();
      });
      box.append(h("div", { class: "fb-controls" }, open, form), notes); // saved comments stay visible when folded
      return box;
    }

    // Mode icons and line badges; Google leaves out walks under 2 minutes.
    function chipRow(opt) {
      const row = h("div", { class: "chips" });
      let first = true;
      for (const leg of opt.legs) {
        if (shortWalk(leg)) continue;
        if (!first) row.append(h("span", { class: "sep" }, "›"));
        first = false;
        if (isTransit(leg)) row.append(badge(leg));
        else row.append(h("span", { class: `chip ${leg.category}` }, icon(leg), mins(leg) > 1 ? String(mins(leg)) : ""));
      }
      return row;
    }

    function fromLine(opt) {
      const ride = opt.legs.find(isTransit);
      if (ride) return `${time(ride.start)} from ${ride.from_place.name}`;
      const main = opt.legs.reduce((a, b) => (b.duration_s > a.duration_s ? b : a));
      return `${main.category === "car" ? "Drive" : bikeName(main)} · ${km(main.distance_m)}`;
    }

    // One bullet per leg instead of a comma-separated sentence: mode icon (line badge for transit), then the text.
    function legList(opt) {
      const ul = h("ul", { class: "legs" });
      for (const leg of opt.legs) {
        if (shortWalk(leg)) continue;
        const to = `to ${leg.to_place.name}`;
        const text = isTransit(leg) ? `${to} · ${mins(leg)} min`
          : leg.category === "walk" ? `Walk ${km(leg.distance_m)} · ${mins(leg)} min`
          : `${leg.category === "car" ? "Drive" : bikeName(leg)} ${km(leg.distance_m)} ${to} · ${mins(leg)} min`;
        ul.append(h("li", {}, isTransit(leg) ? badge(leg) : h("span", { class: `chip ${leg.category}` }, icon(leg)), ` ${text}`)); // space keeps textContent readable
      }
      return ul;
    }

    const bikeName = (leg) => ({ cargo_bike: "Cargo bike", stadtrad: "StadtRAD" }[leg.bike_kind] || "Bike");

    // Vertical timeline: a row per leg start, a connector per leg, and the arrival.
    function stepList(opt) {
      const steps = h("div", { class: "steps" });
      const place = (when, name, leg, cls) => h("div", { class: `step ${cls || ""}`, style: `--lc:${legColor(leg)}` },
        h("span", { class: "when" }, time(when)), h("span", { class: "dot" }), h("span", { class: "where" }, name));
      for (const leg of opt.legs) {
        steps.append(place(leg.start, leg.from_place.name, leg));
        let what;
        if (isTransit(leg)) {
          const n = leg.stops != null ? `${leg.stops} stop${leg.stops === 1 ? "" : "s"} · ` : "";
          what = [badge(leg), leg.headsign ? `→ ${leg.headsign}` : "", h("div", { class: "note" }, `${n}${mins(leg)} min`)];
        } else {
          const label = leg.category === "walk" ? "Walk" : leg.category === "car" ? "Drive" : bikeName(leg);
          what = [`${label} ${km(leg.distance_m)} · ${mins(leg)} min`];
        }
        if (leg.provider_note) what.push(h("div", { class: "note" }, leg.provider_note));
        steps.append(h("div", { class: `conn ${leg.category === "walk" ? "walk" : ""}`, style: `--lc:${legColor(leg)}` },
          h("span", {}), h("span", { class: "rail" }), h("div", { class: "what" }, what)));
      }
      const last = opt.legs[opt.legs.length - 1];
      steps.append(place(last.end, last.to_place.name, last, "end"));
      return steps;
    }

    function drawList(data) {
      list.replaceChildren();
      list.append(h("h2", {}, "Trip options"));
      if (opts.notice) list.append(h("div", { class: "err" }, opts.notice));
      const errs = Object.entries(data.errors || {}).filter(([, v]) => v);
      for (const [k, v] of errs) list.append(h("div", { class: "err" }, `${k}: ${v}`));
      const plan = data.plan;
      if (!plan) {
        list.append(h("div", { class: "meta" }, trip ? "No trip planned yet." : "No trip planned yet. Ask Claude to plan a trip."));
        return;
      }
      list.append(h("div", { class: "meta" },
        `${plan.origin.name} to ${plan.destination.name}` + (plan.profile ? ` (${plan.profile})` : "")));
      if (!trip) for (const n of plan.notes || []) list.append(h("div", { class: "meta" }, n)); // the form shows them otherwise
      plan.options.forEach((opt, i) => {
        const el = h("div", { class: "opt" },
          h("div", { class: "head" }, h("span", { class: "times" }, `${time(opt.start)} – ${time(opt.end)}`), h("span", { class: "total" }, dur(opt.duration_s))),
          chipRow(opt),
          h("div", { class: "from" }, fromLine(opt)),
          opt.strategy === "car_share" && plan.cambio_return_at ? h("div", { class: "from booking" }, `Cambio booking until ${time(plan.cambio_return_at)}`) : null,
          legList(opt),
          (opt.violations || []).map((r) => h("span", { class: "badge v" }, r.message)),
          (opt.warnings || []).map((r) => h("span", { class: "badge w" }, r.message)),
          h("div", { class: "detail" }, stepList(opt)),
          opts.postFeedback ? feedbackUi(opt, (data.feedback || []).filter((f) => f.option_id === opt.id).reverse()) : null);
        el.addEventListener("click", () => select(i));
        list.append(el);
      });
    }

    return {
      map: view.map,
      select,
      update(data) {
        drawSharing(data);
        drawPlan(data.plan);
        drawList(data);
        if (trip) trip.show(data.plan);
        selected = null;
        if (data.plan) { select(0, false); view.fitTrip(); } // the first option is shown in colour, folded
      },
    };
  }

  root.HmMap = { mount };
})(globalThis);
