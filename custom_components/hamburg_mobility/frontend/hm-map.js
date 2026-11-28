/* Map rendering shared by the HA panel and tools/render_preview.py.
 * Classic script (sets globalThis.HmMap) so it can be inlined into a standalone page. */
(function (root) {
  const COLORS = ["#d81b60", "#1e88e5", "#43a047", "#fb8c00", "#8e24aa", "#00897b", "#6d4c41", "#546e7a"];
  const STRATEGY = { transit: "Transit", bike: "Bike", bike_transit: "Bike + transit", car_share: "Car share" };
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
  .hm .opt { border: 2px solid transparent; border-left: 6px solid var(--c); border-radius: 8px; padding: 8px 10px;
             margin-bottom: 8px; cursor: pointer; background: rgba(128,128,128,.1); }
  .hm .opt.sel { border-color: var(--c); background: rgba(128,128,128,.2); }
  .hm .opt .t { font-weight: 600; }
  .hm .opt .s { margin: 2px 0 4px; font-size: 13px; }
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
  const dur = (s) => (s >= 3600 ? `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min` : `${Math.round(s / 60)} min`);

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
      line(opt, pts, color, dashed, tip) {
        L.polyline(pts, { color, weight: 3, opacity: 0.35, dashArray: dashed ? "2 8" : null }).bindTooltip(tip).addTo(groups[opt]);
      },
      resetOptions() { groups.length = 0; },
      style(opt, on) {
        groups[opt].eachLayer((l) => l.setStyle({ weight: on ? 7 : 3, opacity: on ? 0.95 : 0.35 }));
        if (on) groups[opt].bringToFront();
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
      for (const l of lines) l.getPath().forEach((p) => b.extend(p));
      return b;
    };
    // Keep the route clear of the floating panel on the right.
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
      line(opt, pts, color, dashed, tip) {
        const base = { strokeColor: color, strokeWeight: 3, strokeOpacity: 0.35 };
        const l = add("Trip options", new gm.Polyline({
          path: pts.map(([a, b]) => ll(a, b)),
          ...(dashed ? { strokeOpacity: 0, icons: [{ icon: { path: "M 0,-1 0,1", strokeColor: color, strokeOpacity: 0.35, scale: 3 }, offset: "0", repeat: "10px" }] } : base),
        }));
        l.hmDashed = dashed; l.hmColor = color;
        popup(l, tip, true);
        optionLines[opt].push(l);
      },
      resetOptions() { optionLines.length = 0; },
      style(opt, on) {
        for (const l of optionLines[opt]) {
          const w = on ? 7 : 3, o = on ? 0.95 : 0.35;
          if (l.hmDashed) l.setOptions({ icons: [{ icon: { path: "M 0,-1 0,1", strokeColor: l.hmColor, strokeOpacity: o, scale: w }, offset: "0", repeat: "10px" }] });
          else l.setOptions({ strokeWeight: w, strokeOpacity: o });
          l.setOptions({ zIndex: on ? 2 : 1 });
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
    const returnAt = h("input", { type: "datetime-local", name: "return_at", value: saved.return_at || "" });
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
          arrive_by: arriveBy, profile: party.value, return_at: returnAt.value }));
      } catch (e) { /* storage may be blocked */ }
    }

    const form = h("form", { class: "trip" },
      h("div", { class: "row" }, lab("From", from), lab("To", to)),
      h("div", { class: "seg" }, depart, arrive),
      lab("Date and time", when), lab("Travel party", party),
      lab("Return at (optional)", returnAt, "For Cambio availability"), go, err, notes);
    form.addEventListener("input", save);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!to.value.trim()) return;
      save();
      const data = { destination: to.value.trim(), when: serviceTime(when.value), arrive_by: arriveBy, profile: party.value };
      if (from.value.trim()) data.origin = from.value.trim();
      if (returnAt.value) data.return_at = serviceTime(returnAt.value);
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

    function select(i) {
      selected = i;
      const n = (planOptions || []).length;
      for (let j = 0; j < n; j++) view.style(j, j === i);
      list.querySelectorAll(".opt").forEach((el, j) => el.classList.toggle("sel", j === i));
      if (i != null && i < n) view.fitOption(i);
    }

    let planOptions = [];
    function drawPlan(plan) {
      view.clear("Trip options");
      view.resetOptions();
      planOptions = plan ? plan.options : [];
      if (!plan) return;
      plan.options.forEach((opt, i) => {
        const color = COLORS[i % COLORS.length];
        const g = view.option();
        for (const leg of opt.legs) {
          view.line(g, legLine(leg), color, leg.category === "walk",
            `${leg.line || leg.category}: ${leg.from_place.name} to ${leg.to_place.name}`);
        }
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
      box.append(open, form, notes);
      return box;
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
        const color = COLORS[i % COLORS.length];
        const el = h("div", { class: "opt", style: `--c:${color}` },
          h("div", { class: "t" }, `${STRATEGY[opt.strategy] || opt.strategy}: ${dateShort(opt.start)} ${time(opt.start)}-${time(opt.end)} (${dur(opt.duration_s)})`),
          h("div", { class: "s" }, opt.summary),
          (opt.violations || []).map((r) => h("span", { class: "badge v" }, r.message)),
          (opt.warnings || []).map((r) => h("span", { class: "badge w" }, r.message)),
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
        if (data.plan) view.fitTrip();
      },
    };
  }

  root.HmMap = { mount, COLORS };
})(globalThis);
