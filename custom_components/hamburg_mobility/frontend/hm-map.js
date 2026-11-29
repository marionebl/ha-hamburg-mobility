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
  // Material "person" and "face" (a child's face) for the travel party buttons.
  ICONS.person = "M12 12c2.21 0 4-1.79 4-4s-1.79-4-4-4-4 1.79-4 4 1.79 4 4 4zm0 2c-2.67 0-8 1.34-8 4v2h16v-2c0-2.66-5.33-4-8-4z";
  ICONS.lock = "M18 8h-1V6c0-2.76-2.24-5-5-5S7 3.24 7 6v2H6c-1.1 0-2 .9-2 2v10c0 1.1.9 2 2 2h12c1.1 0 2-.9 2-2V10c0-1.1-.9-2-2-2zm-6 9c-1.1 0-2-.9-2-2s.9-2 2-2 2 .9 2 2-.9 2-2 2zM9 8V6c0-1.66 1.34-3 3-3s3 1.34 3 3v2H9z";
  ICONS.child = "M9 11.75c-.69 0-1.25.56-1.25 1.25s.56 1.25 1.25 1.25 1.25-.56 1.25-1.25S9.69 11.75 9 11.75zm6 0c-.69 0-1.25.56-1.25 1.25s.56 1.25 1.25 1.25 1.25-.56 1.25-1.25-.56-1.25-1.25-1.25zM12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm0 18c-4.41 0-8-3.59-8-8 0-.29.02-.58.05-.86 2.36-1.05 4.23-2.98 5.21-5.37C11.07 8.33 14.05 10 17.43 10c.78 0 1.53-.09 2.25-.26.21.71.32 1.47.32 2.26 0 4.41-3.59 8-8 8z";
  ICONS.more = "M6 10c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm12 0c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm-6 0c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2z";
  const PENCIL = "M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04c.39-.39.39-1.02 0-1.41l-2.34-2.34c-.39-.39-1.02-.39-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z";
  ICONS.pause = "M6 19h4V5H6v14zm8-14v14h4V5h-4z";
  ICONS.swap = "M16 17.01V10h-2v7.01h-3L15 21l4-3.99h-3zM9 3L5 6.99h3V14h2V6.99h3L9 3z";
  // Cargo bike (long-john): a box in front of a small wheel, a long frame to the rear wheel. Original drawing, not a brand mark.
  const CARGO = `<path d="M1 5.5h9.5v6.5H1z"/><path fill-rule="evenodd" d="M20 12.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9zm0 1.6a2.9 2.9 0 1 1 0 5.8 2.9 2.9 0 0 1 0-5.8zM5 15.5a3 3 0 1 0 0 6 3 3 0 0 0 0-6zm0 1.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3z"/>`
    + `<path d="M8 19.2h12v-1.4H8zM13.2 18.6l2.6-7.6H19V9.6h-4.2l-3 8.4z"/>`;
  const ICON_OF = { walk: "walk", bike: "bike", car: "car", other: "more", stay: "pause", u_bahn: "subway", bus: "bus", ferry: "ferry" }; // other categories: train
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
  .hm .chip.walk, .hm .chip.bike, .hm .chip.car, .hm .chip.other { color: var(--secondary-text-color, #757575); }
  .hm .chip.transit { border-radius: 5px; padding: 1px 6px 1px 4px; font-weight: 600; }
  .hm .chip.transit svg { width: 16px; height: 16px; }
  .hm .pbadge { display: inline-block; margin-left: 6px; padding: 0 5px; border-radius: 4px; background: #1565c0; color: #fff; font-size: 11px; font-weight: 700; line-height: 16px; }
  .hm .pencil { flex: none; display: inline-flex; color: var(--secondary-text-color, #757575); }
  .hm .pencil svg { width: 12px; height: 12px; fill: currentColor; }
  .hm .conn.selectable { cursor: pointer; }
  .hm .conn.sel .what, .hm .step.sel .where { background: rgba(30,136,229,.22); border-radius: 4px; }
  .hm .edit-bar { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0; }
  .hm .edit-bar button, .hm .edit-form button { min-height: 36px; }
  .hm .edit-form { margin: 6px 0; }
  .hm .edit-form .modes { display: flex; gap: 4px; margin-bottom: 6px; }
  .hm .mode-chip { flex: 1; padding: 0 4px; }
  .hm .mode-chip svg { width: 20px; height: 20px; fill: currentColor; }
  .hm .mode-chip.on { background: var(--primary-color, #1e88e5); border-color: var(--primary-color, #1e88e5); color: #fff; }
  .hm .edit-form input { box-sizing: border-box; width: 100%; min-height: 40px; margin-bottom: 6px; padding: 0 8px; font: inherit; font-size: 16px;
        color: inherit; background: var(--card-background-color, #fff); border: 1px solid rgba(128,128,128,.6); border-radius: 8px; }
  .hm .edit-err { color: #c62828; font-size: 12px; margin-top: 4px; }
  .hm .sep { opacity: .5; font-size: 12px; }
  .hm .from { font-size: 12px; color: var(--secondary-text-color, #757575); }
  .hm .legs { list-style: none; margin: 6px 0 2px; padding: 0; font-size: 13px; }
  .hm .legs li { min-height: 24px; }
  .hm .lrow { display: flex; align-items: center; gap: 6px; min-height: 24px; flex-wrap: nowrap; }
  .hm .lrow .chip { flex: none; }
  .hm .ltext { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .hm .ldur { flex: none; white-space: nowrap; margin-left: auto; }
  .hm .legs .bikenote { margin-left: 24px; }
  .hm .bikenote { display: flex; align-items: center; gap: 4px; font-size: 12px; font-weight: 600; }
  .hm .bikenote svg { width: 14px; height: 14px; fill: currentColor; }
  .hm .bikenote.along { color: #2e9e5b; }
  .hm .modeicon { display: inline-flex; vertical-align: middle; margin-right: 4px; color: var(--secondary-text-color, #757575); }
  .hm .modeicon svg { width: 18px; height: 18px; fill: currentColor; }
  .hm .conn .what > .bikenote { margin-bottom: 4px; }
  .hm .opt.open .legs { display: none; } /* the timeline says the same with more detail */
  .hm .detail { display: none; }
  .hm .opt.open .detail { display: block; }
  .hm .opt:not(.open) .fb-controls { display: none; }
  .hm .steps { margin: 10px 0; }
  .hm .step, .hm .conn { display: grid; grid-template-columns: 44px 12px minmax(0, 1fr); column-gap: 8px; }
  .hm .step .where, .hm .conn .what { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .hm .step .when { text-align: right; font-size: 12px; font-variant-numeric: tabular-nums; padding-top: 1px; }
  .hm .step .dot { box-sizing: border-box; width: 12px; height: 12px; margin-top: 3px; border-radius: 50%; border: 3px solid var(--lc);
                   background: var(--card-background-color, #fff); }
  .hm .step .where { font-weight: 600; }
  .hm .conn .rail { margin-left: 4px; width: 0; border-left: 4px solid var(--lc); }
  .hm .conn.walk .rail { border-left: 4px dotted var(--lc); }
  .hm .conn .what { padding: 6px 0 8px; font-size: 13px; }
  .hm .conn .note { font-size: 12px; color: var(--secondary-text-color, #757575); }  /* stop count and duration of a ride */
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
  .hm .trip .fld { display: block; margin-bottom: 4px; }
  .hm .trip .lbl { display: block; font-size: 12px; opacity: .85; }
  .hm .trip .inp { position: relative; }
  .hm .trip .inp input { padding-right: 44px; }
  .hm .pin-btn { position: absolute; right: 2px; top: 2px; min-height: 40px; width: 40px; padding: 0; border: 0; background: transparent; color: inherit; }
  .hm .pin-btn svg { width: 22px; height: 22px; fill: currentColor; }
  .hm .sugg { position: absolute; left: 0; right: 0; top: 100%; z-index: 1100; margin-top: 2px; overflow: hidden; border-radius: 8px;
              background: var(--card-background-color, #fff); color: var(--primary-text-color, inherit); border: 1px solid rgba(128,128,128,.6);
              box-shadow: 0 4px 14px rgba(0,0,0,.4); }
  .hm .sugg[hidden], .hm .pick-banner[hidden], .hm .add-stop[hidden] { display: none; }
  .hm .sugg-item { padding: 8px 10px; cursor: pointer; display: flex; flex-direction: column; min-height: 36px; justify-content: center; }
  .hm .sugg-item.on, .hm .sugg-item:hover { background: rgba(128,128,128,.25); }
  .hm .s-main { font-size: 14px; }
  .hm .s-sec { font-size: 12px; opacity: .7; }
  .hm .swaprow { display: flex; justify-content: flex-end; height: 20px; margin: -2px 0 -2px; }
  .hm .swap { min-height: 28px; height: 28px; min-width: 40px; padding: 0; border-radius: 14px; }
  .hm .swap svg, .hm .stop-remove svg { width: 18px; height: 18px; fill: currentColor; }
  .hm .stop-extra { display: flex; justify-content: flex-end; align-items: center; gap: 8px; font-size: 12px; margin-bottom: 6px; }
  .hm .trip .stop-extra label { display: flex; align-items: center; gap: 4px; margin: 0; }
  .hm .trip .stop-extra input.stay { width: 64px; min-height: 32px; margin: 0; padding: 0 6px; }
  .hm .stop-remove { min-height: 32px; min-width: 32px; padding: 0; font-size: 18px; line-height: 1; }
  .hm .add-stop { border: 0; background: transparent; color: var(--c, #1e88e5); min-height: 32px; padding: 0; }
  .hm .addrow { margin-bottom: 8px; }
  .hm .map.picking, .hm .map.picking .leaflet-interactive, .hm .map.picking .leaflet-grab { cursor: crosshair !important; }
  .hm .pick-banner { position: absolute; top: 10px; left: 56px; z-index: 1200; display: flex; align-items: center; gap: 10px; padding: 4px 6px 4px 12px;
                     border-radius: 18px; background: var(--card-background-color, #fff); color: var(--primary-text-color, #202124);
                     box-shadow: 0 2px 8px rgba(0,0,0,.4); font-size: 13px; }
  .hm .pick-banner button { min-height: 32px; }
  .hm .spinner { width: 14px; height: 14px; margin-left: 8px; border: 2px solid rgba(128,128,128,.5); border-top-color: var(--c, #1e88e5); border-radius: 50%; animation: hmspin .8s linear infinite; }
  .hm .spinner[hidden] { display: none; }
  .hm .list-head h2 { flex: 1; }
  @keyframes hmspin { to { transform: rotate(360deg); } }
  .hm .chip.stay { color: #78909c; }
  .hm .trip .seg { display: flex; margin-bottom: 8px; }
  .hm .trip .seg button { flex: 1; border-radius: 0; }
  .hm .trip .seg button:first-child { border-radius: 8px 0 0 8px; }
  .hm .trip .seg button:last-child { border-radius: 0 8px 8px 0; }
  .hm .trip .seg button.on { background: var(--c, #1e88e5); border-color: var(--c, #1e88e5); color: #fff; }
  .hm button.danger { background: #c62828; border-color: #c62828; color: #fff; }
  .hm .list-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
  .hm .list-head h2 { margin: 0; }
  .hm .list-head button { min-height: 36px; }
  .hm details.saved { margin-bottom: 12px; }
  .hm details.saved > summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; font-weight: 600; }
  .hm .saved-item { border: 1px solid rgba(128,128,128,.35); border-radius: 10px; padding: 8px 10px; margin-bottom: 6px; }
  .hm .saved-item .name { font-weight: 600; }
  .hm .saved-item .when { font-size: 12px; opacity: .75; }
  .hm .saved-item .chips { margin: 4px 0; }
  .hm .saved-item .fb-actions button { min-height: 36px; }
  .hm .book-row { margin: 6px 0 2px; }
  .hm .book-row .confirm-book { margin: 4px 0 6px; }
  .hm .book-err { color: #c62828; font-size: 12px; margin-top: 4px; }
  .hm .booked { font-weight: 600; color: #2e9e5b; }
  .hm .modepick { display: inline-flex; margin-left: 6px; flex: none; }
  .hm .modepick button { min-height: 28px; min-width: 34px; padding: 0 6px; border-radius: 0; }
  .hm .modepick button:first-child { border-radius: 8px 0 0 8px; }
  .hm .modepick button:last-child { border-radius: 0 8px 8px 0; }
  .hm .modepick button.on { background: var(--primary-color, #1e88e5); border-color: var(--primary-color, #1e88e5); color: #fff; }
  .hm .modepick svg { width: 18px; height: 18px; fill: currentColor; }
  .hm .party { margin-bottom: 8px; }
  .hm .party .members { display: flex; gap: 6px; margin-top: 2px; }
  .hm .member { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
                padding: 4px 2px; font-size: 12px; }
  .hm .member svg { width: 24px; height: 24px; fill: currentColor; }
  .hm .member .nm { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .hm .member.on { background: var(--c, #1e88e5); border-color: var(--c, #1e88e5); color: #fff; }
  .hm .party-hint { color: #c62828; font-size: 12px; margin-bottom: 6px; }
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
  const dayKey = (iso) => new Date(iso).toLocaleDateString("en-CA", { timeZone: "Europe/Berlin" });
  const dayLabel = (iso) => `${new Date(iso).toLocaleDateString("en-GB", { weekday: "short", timeZone: "Europe/Berlin" })} ${new Date(iso).toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", timeZone: "Europe/Berlin" })}`;
  // The date is only written when a time is not on the day the trip starts.
  const timeOn = (iso, tripStart) => `${dayKey(iso) === dayKey(tripStart) ? "" : `${dayLabel(iso)} `}${time(iso)}`;
  const km = (m) => (m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1)} km`);
  const isTransit = (leg) => !["walk", "bike", "car", "other", "stay"].includes(leg.category); // "other": an edited leg (taxi, pickup, ...)
  const mins = (leg) => Math.round(leg.duration_s / 60);
  const chipMins = (leg) => (mins(leg) >= 60 ? `${Math.floor(mins(leg) / 60)} h${mins(leg) % 60 ? ` ${mins(leg) % 60}` : ""}` : mins(leg) > 1 ? String(mins(leg)) : "");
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
  const isCargo = (leg) => leg.category === "bike" && leg.bike_kind === "cargo_bike";
  const isStadtrad = (leg) => leg.category === "bike" && leg.bike_kind === "stadtrad";
  // Inner SVG (24x24) of a leg's mode icon. A StadtRAD ride is a bike inside a rounded square (a dock tile), clearly not the
  // own bike; an own bike that stays behind gets a small lock (only in the panel, which has the card colour for its halo).
  function glyph(leg, locked) {
    const bike = ICONS.bike;
    if (isStadtrad(leg)) {
      return `<path fill-rule="evenodd" d="M4 2h16a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm1.5 2A1.5 1.5 0 0 0 4 5.5v13A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5v-13A1.5 1.5 0 0 0 18.5 4h-13z"/>`
        + `<g transform="translate(4.8,5.3) scale(.6)"><path d="${bike}"/></g>`;
    }
    const d = ICONS[leg.mode === "TAXI" ? "car" : ICON_OF[leg.category] || "train"];
    const body = isCargo(leg) ? CARGO : `<path d="${d}"/>`;
    if (!locked) return body;
    return `${body}<g transform="translate(11.5,11.5) scale(.55)"><path d="${ICONS.lock}" style="stroke:var(--card-background-color,#fff);stroke-width:3;paint-order:stroke"/></g>`;
  }
  function icon(leg, locked) {
    const svg = svgFrom(glyph(leg, locked));
    svg.dataset.icon = isCargo(leg) ? (locked ? "cargo-bike-locked" : "cargo-bike") : locked ? "bike-locked" : isStadtrad(leg) ? "stadtrad" : leg.category === "bike" ? "bike" : leg.category;
    return svg;
  }
  function svgFrom(markup) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = markup;
    return svg;
  }
  const svgIcon = (d) => svgFrom(`<path d="${d}"/>`);
  // Marker image for a change of mode: from-icon, arrow, to-icon (line badges in their colour), as an SVG data URI
  // so the classic Google Marker and Leaflet's L.icon can both show it.
  function changeIcon(a, b, locked) {
    const esc = (t) => t.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
    let x = 6, body = "";
    const part = (leg) => {
      if (!isTransit(leg)) { body += `<g transform="translate(${x},5) scale(.83)" fill="#616161">${glyph(leg)}</g>`; x += 22; return; }
      const name = leg.line || "", w = 24 + 8 * name.length;
      body += `<rect x="${x}" y="5" width="${w}" height="20" rx="5" fill="${legColor(leg)}"/>`
        + `<g transform="translate(${x + 3},7) scale(.67)" fill="${legTextColor(leg)}">${glyph(leg)}</g>`
        + `<text x="${x + 20}" y="20" font-family="sans-serif" font-size="12" font-weight="bold" fill="${legTextColor(leg)}">${esc(name)}</text>`;
      x += w;
    };
    part(a);
    body += `<text x="${x + 3}" y="21" font-family="sans-serif" font-size="14" fill="#444">&#8594;</text>`;
    x += 22;
    part(b);
    if (locked) { // the bike stays behind
      body += `<g transform="translate(${x + 2},8) scale(.58)" fill="#c62828"><path d="${ICONS.lock}"/></g>`;
      x += 18;
    }
    const w = x + 6;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="30" viewBox="0 0 ${w} 30"><rect x="1" y="1" width="${w - 2}" height="28" rx="14" fill="#fff" stroke="#444" stroke-width="2"/>${body}</svg>`;
    return { url: `data:image/svg+xml,${encodeURIComponent(svg)}`, w, h: 30 };
  }
  // A short bike ride can be walked instead when the bike is not needed later (display only, no replan).
  const WALK_BELOW_S = 900;
  function walkableLeg(opt) {
    const k = opt.legs.map((l) => l.category).lastIndexOf("bike");
    if (k < 0 || opt.legs[k].duration_s >= WALK_BELOW_S || isStadtrad(opt.legs[k])) return -1;
    return opt.legs.slice(k + 1).some((l) => l.carries_bike || l.category === "bike") ? -1 : k;
  }
  // The option as if leg k were walked (4.5 km/h): an opening leg starts earlier so it still ends when the next one starts,
  // otherwise the rest shifts later.
  function asWalk(opt, k) {
    const leg = opt.legs[k];
    const secs = Math.ceil(leg.distance_m / 1.25 / 60) * 60;
    const delta = secs - leg.duration_s;
    const shift = (iso, d) => new Date(new Date(iso).getTime() + d * 1000).toISOString();
    const early = k === 0 && opt.legs.length > 1;
    const legs = opt.legs.map((l, i) => {
      if (i === k) {
        return { ...l, mode: "WALK", category: "walk", duration_s: secs, carries_bike: false, bike_kind: null,
          start: early ? shift(l.end, -secs) : l.start, end: early ? l.end : shift(l.end, delta) };
      }
      return !early && i > k ? { ...l, start: shift(l.start, delta), end: shift(l.end, delta) } : l;
    });
    const start = early ? legs[0].start : opt.start, end = early ? opt.end : shift(opt.end, delta);
    return { ...opt, legs, start, end, duration_s: early ? Math.round((new Date(end) - new Date(start)) / 1000) : opt.duration_s + delta };
  }
  // For the leg after a bike ride: does the bike come along or stay locked where the ride ended? Only carries_bike counts.
  function bikeFate(opt) {
    const fate = new Map();
    opt.legs.forEach((leg, i) => {
      if (leg.category !== "bike" || isStadtrad(leg)) return; // a StadtRAD bike goes back to a dock, it is never locked
      const next = opt.legs.slice(i + 1).find((l) => !shortWalk(l));
      if (next && next.category !== "bike") fate.set(next, { comes: !!next.carries_bike, at: leg.to_place.name, from: leg });
    });
    return fate;
  }
  const bikeText = (f) => (f.comes ? "Bike comes along" : `Bike locked at ${f.at}`);
  // Own bikes that stay behind: the ride's icon gets a lock (tooltip says where). "Bike comes along" stays a plain line.
  const lockedBikes = (opt) => new Map([...bikeFate(opt).values()].filter((f) => !f.comes).map((f) => [f.from, f]));
  const bikeNote = (f) => (f.comes ? h("span", { class: "bikenote along" }, svgIcon(ICONS.bike), bikeText(f)) : null);
  const PIN = "M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7zm0 9.5a2.5 2.5 0 0 1 0-5 2.5 2.5 0 0 1 0 5z";
  const pinUrl = (color) => `data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24"><path d="${PIN}" fill="${color}" stroke="#fff" stroke-width="1"/></svg>`)}`;
  const PIN_COLOR = { start: "#2e9e5b", end: "#d32f2f", via: "#f9a825" };
  const pinColor = (kind) => PIN_COLOR[kind] || PIN_COLOR.via; // stops have their own kinds
  // The one leg that counts in a single-leg journey gets a label on the map: its colour, the white mode icon.
  const countedLegs = (opt) => opt.legs.filter((l) => !shortWalk(l));
  function labelIcon(leg) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="36" height="28" viewBox="0 0 36 28"><rect x="1" y="1" width="34" height="26" rx="13" fill="${legColor(leg)}" stroke="#fff" stroke-width="2"/>`
      + `<g transform="translate(8,4) scale(.83)" fill="#fff">${glyph(leg)}</g></svg>`;
    return { url: `data:image/svg+xml,${encodeURIComponent(svg)}`, w: 36, h: 28 };
  }
  // Point halfway along the route's length (flat approximation, fine at city scale).
  function routeMid(pts) {
    const k = Math.cos((pts[0][0] * Math.PI) / 180);
    const d = (a, b) => Math.hypot(b[0] - a[0], (b[1] - a[1]) * k);
    const total = pts.slice(1).reduce((t, p, i) => t + d(pts[i], p), 0);
    let left = total / 2;
    for (let i = 1; i < pts.length; i++) {
      const seg = d(pts[i - 1], pts[i]);
      if (left <= seg && seg > 0) {
        const f = left / seg;
        return [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f];
      }
      left -= seg;
    }
    return pts[pts.length - 1];
  }
  function badge(leg) {
    return h("span", { class: "chip transit", style: `background:${legColor(leg)};color:${legTextColor(leg)}` }, icon(leg), leg.line || "");
  }

  function legLine(leg) {
    const pts = leg.geometry && leg.geometry.length > 1 ? leg.geometry
      : [[leg.from_place.lat, leg.from_place.lon], [leg.to_place.lat, leg.to_place.lon]];
    return pts;
  }

  // The two adapters are the only code that knows a map library. Items are opaque handles.
  function leafletAdapter(L, mapEl, rightPad) {
    const map = L.map(mapEl).setView([53.5511, 9.9937], 11);
    const pad = () => ({ paddingTopLeft: [30, 30], paddingBottomRight: [30 + rightPad(), 30] });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: "&copy; OpenStreetMap contributors",
      // OSM blocks tile requests without a Referer; the HA frontend's policy strips it.
      referrerPolicy: "strict-origin-when-cross-origin",
    }).addTo(map);
    const trips = L.featureGroup().addTo(map);
    const picks = L.layerGroup().addTo(map); // start and destination chosen on the map
    const pins = {};
    let pickFn = null;
    map.on("click", (e) => { if (pickFn) pickFn(e.latlng.lat, e.latlng.lng); });
    // The panel container may get its size after mount.
    setTimeout(() => map.invalidateSize(), 0);
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => map.invalidateSize()).observe(mapEl);
    const groups = [];
    const specs = [], live = []; // transfer marker specs and the markers on the map, per option
    return {
      map,
      clear() { trips.clearLayers(); },
      // While picking, a click on the map, a route or an endpoint marker sets the point (fn); otherwise map clicks do nothing.
      setPick(fn) { pickFn = fn; },
      setPin(kind, lat, lon) {
        if (pins[kind]) picks.removeLayer(pins[kind]);
        pins[kind] = L.marker([lat, lon], { interactive: false, hmPin: kind,
          icon: L.icon({ iconUrl: pinUrl(pinColor(kind)), iconSize: [28, 28], iconAnchor: [14, 28] }) }).addTo(picks);
      },
      clearPin(kind) { if (pins[kind]) { picks.removeLayer(pins[kind]); delete pins[kind]; } },
      pin(lat, lon, title, text) {
        L.marker([lat, lon], { title }).bindPopup(text).on("click", (e) => { if (pickFn) { map.closePopup(); pickFn(e.latlng.lat, e.latlng.lng); } }).addTo(trips);
      },
      // Starts a new option; its lines are added with line() and styled together.
      option() {
        const g = L.featureGroup().addTo(trips);
        groups.push(g);
        return groups.length - 1;
      },
      line(opt, pts, color, dotted, tip, pick) {
        const l = L.polyline(pts, { color: GREY, weight: 4, opacity: 0.9, lineCap: "round", lineJoin: "round", dashArray: dotted ? "1 9" : null,
          bubblingMouseEvents: false }); // a click on a route selects it, it is not a click on the map
        l.hmColor = color; l.hmDotted = dotted;
        l.bindTooltip(tip).on("click", (e) => (pickFn ? pickFn(e.latlng.lat, e.latlng.lng) : pick(opt)));
        l.addTo(groups[opt]);
      },
      // Transfer markers (white dot, mode-change bubble, label) are only drawn while their option is selected.
      junction(opt, lat, lon, change) { (specs[opt] ||= []).push({ lat, lon, change }); },
      resetOptions() { groups.length = 0; specs.length = 0; live.length = 0; },
      style(opt, on) {
        for (const m of live[opt] || []) groups[opt].removeLayer(m);
        live[opt] = [];
        groups[opt].eachLayer((l) => l.setStyle({ color: on ? l.hmColor : GREY, weight: on ? (l.hmDotted ? 6 : 7) : 4, opacity: on ? 1 : 0.9 }));
        if (!on) return;
        for (const { lat, lon, change } of specs[opt] || []) {
          const m = change
            ? L.marker([lat, lon], { interactive: false, keyboard: false,
              icon: L.icon({ iconUrl: change.url, iconSize: [change.w, change.h], iconAnchor: [change.w / 2, change.h / 2] }) })
            : L.circleMarker([lat, lon], { radius: 5, color: "#444", weight: 2, fillColor: "#fff", fillOpacity: 1, interactive: false });
          m.addTo(groups[opt]);
          live[opt].push(m);
        }
        groups[opt].eachLayer((l) => { if (l.bringToFront && !live[opt].includes(l)) l.bringToFront(); });
        for (const m of live[opt]) if (m.bringToFront) m.bringToFront();
      },
      fitOption(opt) { map.fitBounds(groups[opt].getBounds(), pad()); },
      fitTrip() {
        const b = trips.getBounds();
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
    const items = [];
    const pins = {};
    const optionLines = [];
    const specs = [], live = []; // transfer marker specs and the markers on the map, per option
    const ll = (lat, lon) => ({ lat, lng: lon });
    let pickFn = null;
    map.addListener("click", (e) => { if (pickFn) pickFn(e.latLng.lat(), e.latLng.lng()); });
    const pickAt = (e) => { if (pickFn && e && e.latLng) { pickFn(e.latLng.lat(), e.latLng.lng()); return true; } return false; };
    // Strings become text nodes: InfoWindow would parse a string as HTML.
    const popup = (overlay, content, atClick) => overlay.addListener("click", (e) => {
      if (pickAt(e)) return;
      info.setContent(typeof content === "string" ? document.createTextNode(content) : content);
      if (atClick) { info.setPosition(e.latLng); info.open({ map }); } else info.open({ map, anchor: overlay });
    });
    const add = (o) => { items.push(o); o.setMap(map); return o; };
    const bounds = (lines) => {
      const b = new gm.LatLngBounds();
      for (const l of lines) l.getPath().forEach((p) => b.extend(p));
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
      clear() {
        for (const o of items) o.setMap(null);
        items.length = 0;
      },
      setPick(fn) { pickFn = fn; if (map.setOptions) map.setOptions({ draggableCursor: fn ? "crosshair" : null }); },
      setPin(kind, lat, lon) {
        if (pins[kind]) pins[kind].setMap(null);
        pins[kind] = new gm.Marker({ position: ll(lat, lon), hmPin: kind,
          icon: { url: pinUrl(pinColor(kind)), scaledSize: new gm.Size(28, 28), anchor: new gm.Point(14, 28) } });
        pins[kind].setMap(map);
      },
      clearPin(kind) { if (pins[kind]) { pins[kind].setMap(null); delete pins[kind]; } },
      pin(lat, lon, title, text) {
        const m = add(new gm.Marker({ position: ll(lat, lon), title }));
        popup(m, text, false);
      },
      option() { optionLines.push([]); return optionLines.length - 1; },
      line(opt, pts, color, dotted, tip, pick) {
        const l = add(new gm.Polyline({ path: pts.map(([a, b]) => ll(a, b)) }));
        l.hmDotted = dotted; l.hmColor = color; l.hmOn = false;
        // A grey route selects its option; the selected one shows its description.
        l.addListener("click", (e) => {
          if (pickAt(e)) return;
          if (!l.hmOn) { pick(opt); return; }
          info.setContent(document.createTextNode(tip)); info.setPosition(e.latLng); info.open({ map });
        });
        optionLines[opt].push(l);
        paint(l, false);
      },
      // Transfer markers are only on the map while their option is selected.
      junction(opt, lat, lon, change) { (specs[opt] ||= []).push({ lat, lon, change }); },
      resetOptions() { optionLines.length = 0; specs.length = 0; live.length = 0; },
      style(opt, on) {
        for (const m of live[opt] || []) { m.setMap(null); items.splice(items.indexOf(m), 1); }
        live[opt] = [];
        for (const l of optionLines[opt]) { l.hmOn = on; paint(l, on); }
        if (!on) return;
        for (const { lat, lon, change } of specs[opt] || []) {
          const icon = change
            ? { url: change.url, scaledSize: new gm.Size(change.w, change.h), anchor: new gm.Point(change.w / 2, change.h / 2) }
            : { path: gm.SymbolPath.CIRCLE, scale: 5, fillColor: "#fff", fillOpacity: 1, strokeColor: "#444", strokeWeight: 2 };
          live[opt].push(add(new gm.Marker({ position: ll(lat, lon), zIndex: 3, icon })));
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

  const setAttrs = (el, attrs) => { for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v); return el; };
  const newToken = () => (globalThis.crypto && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}${Math.random()}`.replace(/\D/g, ""));
  const SUGGEST_MIN = 3, SUGGEST_DELAY_MS = 300, MAX_STOPS = 2;

  // Trip form: persistent (the option list is redrawn, the form is not). planTrip(service_data) returns the service response.
  // map: {setPin, clearPin}; suggest(q, token) returns [{label, secondary, value}]; startPick(kind) enters pick mode on the map.
  function tripForm(planTrip, map, suggest, startPick) {
    const saved = loadSaved();
    const fields = saved.fields || {};
    const legacy = (v) => (typeof v === "string" ? { t: v, v: null } : null);
    const restore = (f, r) => { if (r && typeof r.t === "string") { f.input.value = r.t; f.coords = r.v || null; } };

    // One place field: input, pin button (choose on map) and the typeahead list.
    let stopSeq = 0;
    function makeField(kind, label, what, attrs) {
      const f = { kind, what, coords: null, pinned: false, token: null, seq: 0, items: [], active: -1, timer: null };
      const input = f.input = setAttrs(h("input", { type: "text", autocomplete: "off", ...attrs }),
        { role: "combobox", "aria-autocomplete": "list", "aria-label": label });
      const pin = setAttrs(h("button", { type: "button", class: "pin-btn", title: "Choose on map" }, svgIcon(PIN)), { "aria-label": "Choose on map" });
      const box = setAttrs(h("div", { class: "sugg", hidden: true }), { role: "listbox" });
      const close = () => { box.hidden = true; box.replaceChildren(); f.items = []; f.active = -1; };
      const paint = () => box.replaceChildren(...f.items.map((it, i) => {
        const row = setAttrs(h("div", { class: `sugg-item${i === f.active ? " on" : ""}` }, h("span", { class: "s-main" }, it.label),
          it.secondary ? h("span", { class: "s-sec" }, it.secondary) : null), { role: "option" });
        row.addEventListener("mousedown", (e) => { e.preventDefault(); choose(i); }); // before the input loses focus
        return row;
      }));
      function choose(i) {
        const it = f.items[i];
        if (!it) return;
        f.seq++; input.value = it.label; f.committed = it.label; f.coords = it.value; f.pinned = false;
        map.clearPin(f.kind);
        close(); save();
      }
      f.close = close;
      input.addEventListener("focus", () => { f.token = newToken(); }); // one session per focus
      input.addEventListener("input", () => {
        f.coords = null; f.pinned = false; map.clearPin(f.kind); // typing replaces a chosen value
        f.seq++; clearTimeout(f.timer);
        const q = input.value.trim();
        if (!suggest || q.length < SUGGEST_MIN) { close(); return; }
        f.timer = setTimeout(async () => {
          const mine = ++f.seq;
          let items = [];
          try { items = (await suggest(q, f.token ||= newToken())) || []; } catch (e) { items = []; }
          if (mine !== f.seq) return; // a newer keystroke or a chosen item wins
          f.items = items.slice(0, 5); f.active = -1; box.hidden = !f.items.length; paint();
        }, SUGGEST_DELAY_MS);
      });
      input.addEventListener("keydown", (e) => {
        const open = !box.hidden && f.items.length;
        if (e.key === "Escape" && open) { e.preventDefault(); e.stopPropagation(); close(); return; }
        if (!open) return;
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          f.active = (f.active + (e.key === "ArrowDown" ? 1 : -1) + f.items.length) % f.items.length;
          paint();
        } else if (e.key === "Enter" && f.active >= 0) { e.preventDefault(); choose(f.active); }
      });
      input.addEventListener("blur", close);
      pin.addEventListener("click", () => { close(); startPick(f.kind); });
      f.el = h("div", { class: "fld" }, h("span", { class: "lbl" }, label), h("div", { class: "inp" }, input, pin, box));
      return f;
    }
    const from = makeField("start", "From", "start", { name: "origin", placeholder: "Home" });
    const to = makeField("end", "To", "destination", { name: "destination", required: true });
    restore(from, fields.origin || legacy(saved.origin)); restore(to, fields.destination || legacy(saved.destination));
    const val = (f) => f.coords || f.input.value.trim();
    from.committed = from.input.value; to.committed = to.input.value;

    // Up to two stops between From and To, each with the same typeahead, pin button and a stay time.
    const stops = [];
    const stopsBox = h("div", { class: "stops" });
    const addStop = h("button", { type: "button", class: "add-stop", textContent: "+ Add stop" });
    function paintStops() {
      stopsBox.replaceChildren(...stops.map((st) => st.el));
      addStop.hidden = stops.length >= MAX_STOPS;
    }
    function newStop(r) {
      if (stops.length >= MAX_STOPS) return null;
      const f = makeField(`via${++stopSeq}`, "Stop", "stop", { name: "stop" });
      f.committed = "";
      const stay = setAttrs(h("input", { type: "number", class: "stay", min: 0, max: 1440, value: String((r && r.stay) || 0) }), { "aria-label": "Stay in minutes", title: "Stay in minutes" });
      stay.addEventListener("input", () => save());
      const rm = setAttrs(h("button", { type: "button", class: "stop-remove", title: "Remove stop", textContent: "×" }), { "aria-label": "Remove stop" });
      const st = { f, stay, el: h("div", { class: "stop-row" }, f.el, h("div", { class: "stop-extra" }, h("label", {}, "Stay ", stay, " min"), rm)) };
      rm.addEventListener("click", () => { map.clearPin(f.kind); stops.splice(stops.indexOf(st), 1); paintStops(); save(); });
      restore(f, r); f.committed = f.input.value;
      stops.push(st);
      return st;
    }
    addStop.addEventListener("click", () => { newStop(); paintStops(); save(); });
    for (const r of Array.isArray(fields.stops) ? fields.stops.slice(0, MAX_STOPS) : []) newStop(r);
    paintStops();

    // Swap start and destination (the stops run the other way too): text, sent values and the pins trade places.
    const snap = (f, stay) => ({ text: f.input.value, coords: f.coords, pinned: f.pinned, stay });
    function apply(f, sn, st) {
      f.close(); f.input.value = sn.text; f.coords = sn.coords; f.pinned = sn.pinned;
      if (st) st.stay.value = sn.stay;
      map.clearPin(f.kind);
      if (f.pinned && f.coords) { const [la, lo] = f.coords.split(",").map(Number); map.setPin(f.kind, la, lo); }
    }
    const swap = setAttrs(h("button", { type: "button", class: "swap", title: "Swap start and destination" }, svgIcon(ICONS.swap)), { "aria-label": "Swap start and destination" });
    swap.addEventListener("click", () => {
      const sa = snap(from), sb = snap(to);
      const ss = stops.map((st) => snap(st.f, st.stay.value));
      apply(from, sb); apply(to, sa);
      stops.forEach((st, i) => apply(st.f, ss[stops.length - 1 - i], st));
      save();
    });

    const when = h("input", { type: "datetime-local", name: "when", required: true,
      value: saved.when && saved.when >= nextFive() ? saved.when : nextFive() });
    // Fallback when no party_members are configured.
    const profile = h("select", { name: "profile" }, PROFILES.map(([id, label]) => h("option", { value: id, textContent: label })));
    profile.value = PROFILES.some(([id]) => id === saved.profile) ? saved.profile : "alone";
    const partyBox = h("div", { class: "party" });
    const hint = h("div", { class: "party-hint", hidden: true }, "Select at least one adult");
    let members = [];
    const chosen = new Set(Array.isArray(saved.party) ? saved.party : []);
    const returnAt = h("input", { type: "datetime-local", name: "return_leave_at", value: saved.return_leave_at || "" });
    let arriveBy = !!saved.arrive_by;
    const depart = h("button", { type: "button", textContent: "Depart" });
    const arrive = h("button", { type: "button", textContent: "Arrive by" });
    const syncSeg = () => { depart.classList.toggle("on", !arriveBy); arrive.classList.toggle("on", arriveBy); };
    depart.addEventListener("click", () => { arriveBy = false; syncSeg(); save(); });
    arrive.addEventListener("click", () => { arriveBy = true; syncSeg(); save(); });
    syncSeg();
    const go = h("button", { type: "submit", class: "primary", textContent: "Plan", style: "width:100%" });
    let busy = false;
    const noAdult = () => members.length > 0 && !members.some((m) => m.kind === "adult" && chosen.has(m.name));
    function syncGo() {
      go.disabled = busy || noAdult();
      hint.hidden = !noAdult();
    }

    // One toggle per member (or the profile select without members). Defaults to the signed-in user, else the first adult.
    function setMembers(list, userName) {
      if (JSON.stringify(list) === JSON.stringify(members) && partyBox.firstChild) return;
      members = list;
      if (!members.length) {
        partyBox.replaceChildren(h("label", {}, "Travel party", profile));
        syncGo();
        return;
      }
      const names = members.map((m) => m.name);
      for (const n of [...chosen]) if (!names.includes(n)) chosen.delete(n);
      if (!chosen.size) {
        const first = (userName || "").trim().split(/\s+/)[0].toLowerCase();
        const me = members.find((m) => m.name.toLowerCase() === first) || members.find((m) => m.kind === "adult") || members[0];
        chosen.add(me.name);
      }
      const buttons = members.map((m) => {
        const b = h("button", { type: "button", class: "member", "aria-pressed": "false" },
          svgIcon(ICONS[m.kind === "adult" ? "person" : "child"]), h("span", { class: "nm" }, m.name));
        const paint = () => { b.classList.toggle("on", chosen.has(m.name)); b.setAttribute("aria-pressed", String(chosen.has(m.name))); };
        b.addEventListener("click", () => { if (chosen.has(m.name)) chosen.delete(m.name); else chosen.add(m.name); paint(); syncGo(); save(); });
        paint();
        return b;
      });
      partyBox.replaceChildren(h("div", {}, "Travel party"), h("div", { class: "members" }, buttons));
      partyBox.firstChild.style.cssText = "font-size:12px;opacity:.85";
      syncGo();
      save();
    }
    const err = h("div", { class: "trip-err", role: "alert" });
    const notes = h("div", { class: "trip-notes" });
    const lab = (text, input) => h("label", {}, text, input);

    function store() {
      const one = (f) => ({ t: f.input.value, v: f.coords });
      try {
        localStorage.setItem(FORM_KEY, JSON.stringify({ fields: { origin: one(from), destination: one(to),
          stops: stops.map((st) => ({ ...one(st.f), stay: Number(st.stay.value) || 0 })) }, when: when.value,
          arrive_by: arriveBy, profile: profile.value, party: [...chosen], return_leave_at: returnAt.value }));
      } catch (e) { /* storage may be blocked */ }
    }
    // Once a plan is shown, any change to the query plans again after a pause; a newer request supersedes an older one.
    let hasPlan = false, replanTimer = null, seq = 0, onReplan = () => {};
    const REPLAN_DELAY_MS = 600;
    function save() {
      store();
      clearTimeout(replanTimer);
      if (hasPlan) replanTimer = setTimeout(() => run(true), REPLAN_DELAY_MS);
    }

    const form = h("form", { class: "trip" },
      from.el, h("div", { class: "swaprow" }, swap), stopsBox, to.el, h("div", { class: "addrow" }, addStop),
      h("div", { class: "seg" }, depart, arrive),
      lab("Date and time", when), partyBox, hint,
      lab("Return trip: leave at", returnAt), go, err, notes);
    // Place fields do not replan while typing (a half-typed place costs geocoding calls): only a chosen suggestion, a picked map
    // point, swap, or a committed (Enter or blur) text that changed since the last plan does.
    const placeField = (target) => [from, to, ...stops.map((st) => st.f)].find((f) => f.input === target);
    form.addEventListener("input", (e) => { if (placeField(e.target)) store(); else save(); });
    form.addEventListener("change", (e) => {
      const f = placeField(e.target);
      if (f && f.input.value === f.committed) store(); else save();
    });
    function serviceData(auto) {
      if (!val(to) || (auto && noAdult())) return null; // an empty From means home
      const data = { destination: val(to), when: serviceTime(when.value), arrive_by: arriveBy };
      if (members.length) data.party = members.map((m) => m.name).filter((n) => chosen.has(n)); else data.profile = profile.value;
      if (val(from)) data.origin = val(from);
      const via = stops.filter((st) => val(st.f));
      if (via.length) { data.via = via.map((st) => val(st.f)); data.stay_min = via.map((st) => Number(st.stay.value) || 0); }
      if (returnAt.value) data.return_leave_at = serviceTime(returnAt.value);
      return data;
    }
    async function run(auto) {
      const data = serviceData(auto);
      if (!data) return;
      for (const f of [from, to, ...stops.map((st) => st.f)]) f.committed = f.input.value;
      const mine = ++seq;
      if (auto) onReplan(true); else { busy = true; syncGo(); go.textContent = "Planning..."; }
      err.textContent = "";
      try {
        const res = await planTrip(data);
        if (mine === seq) notes.replaceChildren(...((res && res.notes) || []).map((n) => h("div", {}, n)));
      } catch (ex) {
        if (mine === seq) err.textContent = (ex && ex.message) || String(ex); // the inputs stay as they are
      } finally {
        if (mine === seq) { busy = false; syncGo(); go.textContent = "Plan"; onReplan(false); }
      }
    }
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      clearTimeout(replanTimer);
      store();
      run(false);
    });

    // On a phone the form folds away once a plan is shown.
    const details = h("details", { class: "trip", open: true }, h("summary", {}, "New trip"), form);
    return {
      el: details,
      setMembers,
      // A point picked on the map shows as "Map point" but sends its coordinates; typing replaces it.
      setPoint(kind, lat, lon) {
        const f = [from, to, ...stops.map((st) => st.f)].find((x) => x.kind === kind);
        if (!f) return false;
        f.coords = `${lat.toFixed(5)},${lon.toFixed(5)}`; f.pinned = true;
        f.input.value = "Map point";
        save();
        return true;
      },
      whatIs(kind) { return ([from, to, ...stops.map((st) => st.f)].find((x) => x.kind === kind) || {}).what || "point"; },
      onReplan(fn) { onReplan = fn; },
      show(plan) {
        hasPlan = !!plan;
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
    let startPick = () => {};
    const trip = opts.planTrip ? tripForm(opts.planTrip, { setPin: (k, a, o) => view.setPin(k, a, o), clearPin: (k) => view.clearPin(k) },
      opts.suggest, (kind) => startPick(kind)) : null;
    if (trip) trip.setMembers([], null); // the select until map data says otherwise
    const list = h("div", {});
    const savedBox = opts.listSaved ? h("details", { class: "saved" }, h("summary", {}, "Saved")) : null;
    const savedList = h("div", {});
    if (savedBox) savedBox.append(savedList);
    side.append(...(trip ? [trip.el] : []), ...(savedBox ? [savedBox] : []), list);
    const banner = h("div", { class: "pick-banner", hidden: true }, h("span", { class: "pb-text" }),
      h("button", { type: "button", class: "pick-cancel", textContent: "Cancel" }));
    host.append(h("div", { class: opts.dark ? "hm dark" : "hm" }, mapEl, banner, side));

    // Width the floating panel covers; 0 when it is stacked below the map on narrow screens.
    const rightPad = () => (getComputedStyle(side).position === "absolute" ? side.offsetWidth + 12 : 0);
    const view = opts.provider === "google" ? googleAdapter(lib, mapEl, !!opts.dark, rightPad)
                                            : leafletAdapter(lib, mapEl, rightPad);
    let selected = null;
    const walkChoice = new Map(); // option id -> walk the short bike leg; only while this plan is shown
    const cardPaint = new Map(); // option id -> repaint of its card
    const booked = new Map(); // proposal id -> text of the booking made here
    let currentPlan = null, planSig = "";
    const spinner = h("span", { class: "spinner", hidden: true, title: "Planning" });
    if (trip) trip.onReplan((on) => { spinner.hidden = !on; });
    let freshOpen = false; // the next update() shows a plan opened from the saved list: take its selection
    let editing = null; // {id, a, b, form, mode, label, minutes, err, busy}: the option whose legs are being edited
    const effective = (raw) => {
      const k = walkableLeg(raw);
      return { ...(k >= 0 && walkChoice.get(raw.id) ? asWalk(raw, k) : raw), hmPick: k };
    };
    function choose(id, walking) {
      if (walking) walkChoice.set(id, true); else walkChoice.delete(id);
      cardPaint.get(id)();
      drawPlan(currentPlan);
      (currentPlan.options || []).forEach((_, j) => view.style(j, j === selected));
    }
    // Start, destination or a stop chosen on the map: only after its pin button was pressed (Esc or Cancel leaves).
    let picking = null;
    function endPick() {
      picking = null; banner.hidden = true; mapEl.classList.remove("picking"); view.setPick(null);
    }
    if (trip) {
      startPick = (kind) => {
        picking = kind;
        banner.firstChild.textContent = `Click the map to set the ${trip.whatIs(kind)}`;
        banner.hidden = false; mapEl.classList.add("picking");
        view.setPick((lat, lon) => {
          const k = picking;
          endPick();
          if (trip.setPoint(k, lat, lon)) view.setPin(k, lat, lon);
        });
      };
      banner.querySelector("button").addEventListener("click", endPick);
      document.addEventListener("keydown", (e) => { if (e.key === "Escape" && picking) endPick(); });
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
      view.clear();
      view.resetOptions();
      planOptions = plan ? plan.options : [];
      if (!plan) return;
      plan.options.map(effective).forEach((opt, i) => {
        const g = view.option();
        const fate = bikeFate(opt);
        let prev = null; // previous leg that counts (short walks do not)
        opt.legs.forEach((leg, k) => {
          if (leg.category !== "stay") { // a stay is a point, not a route
            view.line(g, legLine(leg), legColor(leg), leg.category === "walk",
              `${leg.line || leg.category}: ${leg.from_place.name} to ${leg.to_place.name}`, pick);
          }
          const f = fate.get(leg);
          const change = prev && !shortWalk(leg) && prev.category !== leg.category ? changeIcon(prev, leg, f && !f.comes) : null;
          if (k > 0) view.junction(g, leg.from_place.lat, leg.from_place.lon, change);
          if (!shortWalk(leg)) prev = leg;
        });
        const only = countedLegs(opt);
        if (only.length === 1) { // a single-leg journey: label on the route
          const [lat, lon] = routeMid(legLine(only[0]));
          view.junction(g, lat, lon, labelIcon(only[0]));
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
      box.append(h("div", { class: "fb-controls" }, open, form), notes); // saved comments stay visible when folded
      return box;
    }

    // Mode icons and line badges; Google leaves out walks under 2 minutes.
    function chipRow(opt) {
      const row = h("div", { class: "chips" });
      const single = countedLegs(opt).length === 1;
      const fate = bikeFate(opt), locked = lockedBikes(opt);
      let first = true;
      for (const leg of opt.legs) {
        if (shortWalk(leg)) continue;
        if (leg.category === "stay" && leg.duration_s < 60) continue; // a stop without a stay has no chip
        if (!first) row.append(h("span", { class: "sep" }, "›"));
        first = false;
        const chip = isTransit(leg) ? badge(leg)
          : h("span", { class: `chip ${leg.category}` }, icon(leg, locked.has(leg)), chipMins(leg));
        if (fate.has(leg) && fate.get(leg).comes) chip.title = bikeText(fate.get(leg));
        if (locked.has(leg)) chip.title = bikeText(locked.get(leg)); // tooltip only, the icon says it
        if (isStadtrad(leg)) chip.title = "StadtRAD";
        if (single && !isTransit(leg)) chip.style.color = legColor(leg); // same colour as the label on the map
        row.append(chip);
      }
      return row;
    }

    function fromLine(opt) {
      const ride = opt.legs.find(isTransit);
      if (ride) return `${time(ride.start)} from ${ride.from_place.name}`;
      const main = opt.legs.reduce((a, b) => (b.duration_s > a.duration_s ? b : a));
      return main.edited ? editedName(main) : `${main.category === "car" ? "Drive" : bikeName(main)} · ${km(main.distance_m)}`;
    }

    // One bullet per leg instead of a comma-separated sentence: mode icon (line badge for transit), then the text.
    function legList(opt) {
      const ul = h("ul", { class: "legs" });
      const fate = bikeFate(opt), locked = lockedBikes(opt);
      opt.legs.forEach((leg, idx) => {
        if (shortWalk(leg)) return;
        const to = `to ${leg.to_place.name}`;
        // One row per leg: icon, text (cut with an ellipsis when long), duration. The title keeps the full text.
        const [main, took] = isTransit(leg) ? [to, `${dur(leg.duration_s)}`]
          : leg.category === "stay" ? [`Stop at ${leg.from_place.name}`, leg.duration_s >= 60 ? dur(leg.duration_s) : ""]
          : leg.edited ? [editedName(leg), `${dur(leg.duration_s)}`]
          : leg.category === "walk" ? [`Walk ${km(leg.distance_m)}`, `${dur(leg.duration_s)}`]
          : isStadtrad(leg) ? [`StadtRAD ${leg.from_place.name} → ${leg.to_place.name}`, `${dur(leg.duration_s)}`] // both docks; distance in the tooltip
          : [`${leg.category === "car" ? "Drive" : bikeName(leg)} ${km(leg.distance_m)} ${to}`, `${dur(leg.duration_s)}`];
        const mark = isTransit(leg) ? badge(leg)
          : h("span", { class: `chip ${leg.category}`, title: locked.has(leg) ? bikeText(locked.get(leg)) : "" }, icon(leg, locked.has(leg)));
        ul.append(h("li", {},
          h("div", { class: "lrow" }, mark, " ", h("span", { class: "ltext", title: isStadtrad(leg) ? `${main} · ${km(leg.distance_m)} · ${took}` : `${main} · ${took}` }, main),
            h("span", { hidden: true }, " · "), h("span", { class: "ldur" }, took), leg.edited ? h("span", { class: "pencil" }, svgIcon(PENCIL)) : null, idx === opt.hmPick ? modePick(opt) : null),
          fate.has(leg) ? bikeNote(fate.get(leg)) : null));
      });
      return ul;
    }

    // Bike or walk for a short ride that leaves the bike behind.
    function modePick(opt) {
      const walking = !!walkChoice.get(opt.id);
      const btn = (cls, path, label, on, w) => {
        const b = h("button", { type: "button", class: `${cls}${on ? " on" : ""}`, title: label, "aria-label": label }, svgIcon(path));
        b.addEventListener("click", (e) => { e.stopPropagation(); choose(opt.id, w); });
        return b;
      };
      return h("span", { class: "modepick" }, btn("pick-bike", ICONS.bike, "Bike", !walking, false), btn("pick-walk", ICONS.walk, "Walk", walking, true));
    }

    const MODE_NAME = { CAR: "Drive", WALK: "Walk", BIKE: "Bike", TAXI: "Taxi", OTHER: "Other" };
    const editedName = (leg) => leg.label || MODE_NAME[leg.mode] || "Other";
    const bikeName = (leg) => ({ cargo_bike: "Cargo bike", stadtrad: "StadtRAD" }[leg.bike_kind] || "Bike");

    // Vertical timeline: a row per leg start, a connector per leg, and the arrival.
    function stepList(opt) {
      const steps = h("div", { class: "steps" });
      const place = (when, name, leg, cls) => h("div", { class: `step ${cls || ""}`, style: `--lc:${legColor(leg)}` },
        h("span", { class: "when" }, time(when)), h("span", { class: "dot" }), h("span", { class: "where", title: name }, name));
      const fate = bikeFate(opt), locked = lockedBikes(opt);
      opt.legs.forEach((leg, idx) => {
        const inRange = editing && editing.id === opt.id && editing.a != null && idx >= editing.a && idx <= editing.b;
        steps.append(place(leg.start, leg.from_place.name, leg, inRange ? "sel" : ""));
        let what;
        if (isTransit(leg)) {
          const n = leg.stops != null ? `${leg.stops} stop${leg.stops === 1 ? "" : "s"} · ` : "";
          what = [badge(leg), leg.headsign ? ` → ${leg.headsign}` : "", h("div", { class: "note" }, `${n}${dur(leg.duration_s)}`)];
        } else if (leg.category === "stay") {
          what = [`Stop at ${leg.from_place.name}${leg.duration_s >= 60 ? ` · ${dur(leg.duration_s)}` : ""}`];
        } else if (leg.edited) {
          what = [`${editedName(leg)} · ${dur(leg.duration_s)} `, h("span", { class: "pencil" }, svgIcon(PENCIL))];
        } else {
          const label = leg.category === "walk" ? "Walk" : leg.category === "car" ? "Drive" : bikeName(leg);
          what = [isStadtrad(leg) ? `StadtRAD ${leg.from_place.name} → ${leg.to_place.name} · ${dur(leg.duration_s)}` : `${label} ${km(leg.distance_m)} · ${dur(leg.duration_s)}`];
        }
        if (locked.has(leg) || isStadtrad(leg) || isCargo(leg) || leg.category === "stay") { // the ride's own icon in the timeline too
          what.unshift(h("span", { class: "modeicon", title: locked.has(leg) ? bikeText(locked.get(leg)) : isStadtrad(leg) ? "StadtRAD" : "" }, icon(leg, locked.has(leg))), " ");
        }
        if (idx === opt.hmPick) what.push(modePick(opt));
        if (fate.has(leg)) what.unshift(bikeNote(fate.get(leg)));
        const conn = h("div", { class: `conn ${leg.category === "walk" ? "walk" : ""}${editing && editing.id === opt.id ? " selectable" : ""}${inRange ? " sel" : ""}`, style: `--lc:${legColor(leg)}` },
          h("span", {}), h("span", { class: "rail" }), h("div", { class: "what", title: isStadtrad(leg) ? `${km(leg.distance_m)}` : "" }, what));
        if (editing && editing.id === opt.id) conn.addEventListener("click", (e) => { e.stopPropagation(); tapLeg(opt.id, idx); });
        steps.append(conn);
      });
      const last = opt.legs[opt.legs.length - 1];
      steps.append(place(last.end, last.to_place.name, last, "end"));
      return steps;
    }

    function drawList(data) {
      list.replaceChildren();
      const head = h("div", { class: "list-head" }, h("h2", {}, "Trip options"), spinner);
      list.append(head);
      if (opts.notice) list.append(h("div", { class: "err" }, opts.notice));
      const errs = Object.entries(data.errors || {}).filter(([, v]) => v);
      for (const [k, v] of errs) list.append(h("div", { class: "err" }, `${k}: ${v}`));
      const plan = data.plan;
      if (!plan) {
        list.append(h("div", { class: "meta" }, trip ? "No trip planned yet." : "No trip planned yet. Ask Claude to plan a trip."));
        return;
      }
      list.append(h("div", { class: "meta" },
        `${plan.origin.name} to ${plan.destination.name}` + (plan.party ? ` (${plan.party.join(", ")})` : plan.profile ? ` (${plan.profile})` : "")));
      if (!trip) for (const n of plan.notes || []) list.append(h("div", { class: "meta" }, n)); // the form shows them otherwise
      cardPaint.clear();
      plan.options.forEach((raw, i) => {
        const fb = opts.postFeedback ? feedbackUi(raw, (data.feedback || []).filter((f) => f.option_id === raw.id).reverse()) : null;
        const book = bookingUi(raw);
        const el = h("div", { class: "opt" });
        const paint = () => { // classes (selected, open) stay on the card
          const opt = effective(raw);
          el.replaceChildren(...[
            h("div", { class: "head" }, h("span", { class: "times" }, `${time(opt.start)} – ${time(opt.end)}`), h("span", { class: "total" }, dur(opt.duration_s))),
            chipRow(opt),
            h("div", { class: "from" }, fromLine(opt),
              opt.bike_parking && opt.bike_parking.bookable_daily ? h("span", { class: "pbadge", title: "Secured bike parking, bookable daily" }, "P") : null),
            opt.strategy === "car_share" && plan.cambio_return_at ? h("div", { class: "from booking" }, `Cambio booking until ${timeOn(plan.cambio_return_at, opt.start)}`) : null,
            book,
            legList(opt),
            (opt.violations || []).map((r) => h("span", { class: "badge v" }, r.message)),
            (opt.warnings || []).map((r) => h("span", { class: "badge w" }, r.message)),
            h("div", { class: "detail" }, stepList(opt), editUi(raw), saveTrip(raw, plan)),
            fb].flat().filter((x) => x != null)); // replaceChildren would print null and arrays as text
        };
        cardPaint.set(raw.id, paint);
        paint();
        el.addEventListener("click", () => select(i));
        list.append(el);
      });
    }

    // Save this one trip (the option and its query); an opened saved trip is overwritten under its own id.
    function saveTrip(raw, plan) {
      if (!opts.savePlan) return null;
      const b = h("button", { type: "button", class: "save-plan", textContent: "Save trip" });
      const err = h("div", { class: "fb-err" });
      b.addEventListener("click", async (e) => {
        e.stopPropagation();
        if (b.disabled) return;
        b.disabled = true; err.textContent = "";
        try {
          await opts.savePlan({ option_id: raw.id, ...(plan.saved_id ? { id: plan.saved_id } : {}) });
          b.textContent = "Saved";
          setTimeout(() => { b.textContent = "Save trip"; }, 1500);
          if (savedBox && savedBox.open) refreshSaved();
        } catch (x) { err.textContent = (x && x.message) || String(x); }
        finally { b.disabled = false; }
      });
      return h("div", { class: "save-row" }, b, err);
    }

    // Saved plans: collapsed under the form, loaded when it is opened.
    async function refreshSaved() {
      let plans;
      try { plans = await opts.listSaved(); } catch (x) { savedList.replaceChildren(h("div", { class: "fb-err" }, (x && x.message) || String(x))); return; }
      savedList.replaceChildren(...plans.map(savedItem));
    }
    // Ask Claude to put a saved trip in the calendar; the invitee is the first other adult of the configured party.
    let partyMembers = [];
    function calendarUrl(rec) {
      const me = (opts.userName || "").trim().split(/\s+/)[0].toLowerCase();
      const other = partyMembers.find((m) => m.kind === "adult" && m.name.toLowerCase() !== me);
      const prompt = `Add my saved Hamburg Mobility trip ${rec.id} (${rec.name}) to my Google Calendar: travel there with a 15 min buffer, the stay at the destination, and the trip back.`
        + `${other ? ` Invite ${other.name}.` : ""} Show me the events before creating them.`;
      return `https://claude.ai/new?q=${encodeURIComponent(prompt)}`;
    }
    function savedItem(rec) {
      const item = h("div", { class: "saved-item" });
      item.dataset.id = rec.id;
      const err = h("div", { class: "fb-err" });
      const chips = h("div", { class: "chips" });
      let firstChip = true;
      for (const leg of (rec.selected ? rec.selected.legs : [])) {
        if (shortWalk(leg)) continue;
        if (!firstChip) chips.append(h("span", { class: "sep" }, "›"));
        firstChip = false;
        chips.append(isTransit(leg) ? badge(leg) : h("span", { class: `chip ${leg.category}` }, icon(leg, false), chipMins(leg)));
      }
      const actions = h("div", { class: "fb-actions" });
      const run = async (fn) => { try { await fn(); } catch (x) { err.textContent = (x && x.message) || String(x); paint(); } };
      const paint = () => actions.replaceChildren(
        h("button", { type: "button", class: "saved-open", textContent: "Open", onclick: () => run(async () => {
          freshOpen = true;
          try { await opts.openPlan({ id: rec.id }); } finally { freshOpen = false; }
        }) }),
        h("button", { type: "button", class: "saved-calendar", textContent: "Add to calendar", onclick: () => window.open(calendarUrl(rec), "_blank", "noopener") }),
        h("button", { type: "button", class: "saved-delete", textContent: "Delete", onclick: () => { err.textContent = ""; ask(); } }));
      const ask = () => actions.replaceChildren(
        h("span", { class: "saved-ask" }, "Delete?"),
        h("button", { type: "button", class: "saved-delete-yes danger", textContent: "Yes", onclick: () => run(async () => { await opts.deletePlan({ id: rec.id }); await refreshSaved(); }) }),
        h("button", { type: "button", class: "saved-delete-no", textContent: "No", onclick: paint }));
      paint();
      item.append(h("div", { class: "name" }, rec.name), h("div", { class: "when" }, `${dateShort(rec.created_at)} ${time(rec.created_at)}`), chips, actions, err);
      return item;
    }
    if (savedBox) savedBox.addEventListener("toggle", () => { if (savedBox.open) refreshSaved(); });

    // Tap a leg, tap another to extend the range (contiguous by construction); tap inside the range to start over.
    function tapLeg(id, i) {
      const e = editing;
      if (e.a == null || (i >= e.a && i <= e.b)) { e.a = i; e.b = i; } else { e.a = Math.min(e.a, i); e.b = Math.max(e.b, i); }
      e.form = false; e.err = "";
      cardPaint.get(id)();
    }

    // Per-trip leg edits: replace a range by one leg, remove legs at the start or the end, reset. Nothing is saved as a rule.
    function editUi(raw) {
      if (!opts.editLegs) return null;
      const box = h("div", { class: "edit-ui" });
      box.addEventListener("click", (e) => e.stopPropagation());
      const repaint = () => { const p = cardPaint.get(raw.id); if (p) p(); };
      const run = async (fn) => {
        const e = editing;
        if (e) { if (e.busy) return; e.busy = true; }
        try { await fn(); editing = null; } catch (x) { if (editing) editing.err = (x && x.message) || String(x); else err.textContent = (x && x.message) || String(x); }
        finally { if (editing) editing.busy = false; repaint(); }
      };
      const err = h("div", { class: "edit-err" });
      const n = raw.legs.length;
      if (!editing || editing.id !== raw.id) {
        const bar = h("div", { class: "edit-bar" }, h("button", { type: "button", class: "edit-legs", textContent: "Edit", onclick: () => {
          editing = { id: raw.id, a: null, b: null, form: false, mode: "car", label: "", minutes: "", err: "", busy: false };
          repaint();
        } }));
        if (raw.edited && opts.resetLegs) {
          bar.append(h("button", { type: "button", class: "reset-legs", textContent: "Reset", onclick: () => run(() => opts.resetLegs({ option_id: raw.id })) }));
        }
        box.append(bar, err);
        return box;
      }
      const e = editing, has = e.a != null;
      const atEdge = has && (e.a === 0 || e.b === n - 1) && !(e.a === 0 && e.b === n - 1);
      const span = has ? Math.max(1, Math.round((new Date(raw.legs[e.b].end) - new Date(raw.legs[e.a].start)) / 60000)) : 1;
      const btn = (cls, text, onclick, disabled) => h("button", { type: "button", class: cls, textContent: text, onclick, disabled: !!disabled || e.busy });
      box.append(h("div", { class: "edit-bar" },
        btn("edit-replace", "Replace…", () => { e.form = true; e.minutes = String(span); repaint(); }, !has),
        btn("edit-remove", "Remove", () => run(() => opts.editLegs({ option_id: raw.id, first_leg: e.a, last_leg: e.b, action: "remove" })), !atEdge),
        btn("edit-done", "Done", () => { editing = null; repaint(); })));
      if (e.form && has) {
        const modes = [["car", "Car", "car"], ["walk", "Walk", "walk"], ["bike", "Bike", "bike"], ["taxi", "Taxi", "car"], ["other", "Other", "more"]];
        const chips = modes.map(([m, text, ic]) => {
          const b = h("button", { type: "button", class: `mode-chip${e.mode === m ? " on" : ""}`, title: text, "aria-label": text }, svgIcon(ICONS[ic]));
          b.dataset.mode = m;
          b.addEventListener("click", () => { e.mode = m; repaint(); });
          return b;
        });
        const label = h("input", { type: "text", class: "edit-label", placeholder: "Label", maxLength: 60, value: e.label });
        label.addEventListener("input", () => { e.label = label.value; });
        const minutes = h("input", { type: "number", class: "edit-minutes", min: 1, max: 1440, value: e.minutes });
        minutes.addEventListener("input", () => { e.minutes = minutes.value; });
        const save = () => run(() => opts.editLegs({ option_id: raw.id, first_leg: e.a, last_leg: e.b, action: "replace", mode: e.mode,
          ...(e.label.trim() ? { label: e.label.trim() } : {}), duration_min: Number(e.minutes) || span }));
        box.append(h("div", { class: "edit-form" }, h("div", { class: "modes" }, chips), label, minutes,
          h("div", { class: "fb-actions" }, btn("edit-save", "Save", save), btn("edit-cancel", "Cancel", () => { e.form = false; repaint(); }))));
      }
      if (e.err) err.textContent = e.err;
      box.append(err);
      return box;
    }

    // Booking a Cambio car: only "Confirm booking" calls the service, after showing exactly what is booked.
    function bookingUi(raw) {
      if (raw.strategy !== "car_share" || !opts.bookCambio) return null;
      const a = raw.availability || {};
      const box = h("div", { class: "book-row" });
      box.addEventListener("click", (e) => e.stopPropagation());
      const span = (begin, end) => `${timeOn(begin, raw.start)}–${timeOn(end, raw.start)}`;
      let busy = false;
      function show(error) {
        if (!a.checked) { box.replaceChildren(h("div", { class: "from" }, "Set a return time to book")); return; }
        if (!a.proposal_id) { box.replaceChildren(); return; }
        if (booked.has(a.proposal_id)) { box.replaceChildren(h("div", { class: "booked" }, booked.get(a.proposal_id))); return; }
        const book = h("button", { type: "button", class: "book", textContent: "Book" });
        book.addEventListener("click", confirmStep);
        box.replaceChildren(...[book, error ? h("div", { class: "book-err" }, error) : null].filter((x) => x != null)); // null would print as text
      }
      function confirmStep() {
        const yes = h("button", { type: "button", class: "confirm-book-yes danger", textContent: "Confirm booking" });
        const no = h("button", { type: "button", class: "confirm-book-no", textContent: "Cancel" });
        no.addEventListener("click", () => show());
        yes.addEventListener("click", async () => {
          if (busy) return; // no double booking
          busy = true; yes.disabled = true; no.disabled = true;
          try {
            const res = await opts.bookCambio(a.proposal_id);
            const b = (res && res.response && res.response.booking) || {};
            booked.set(a.proposal_id, `Booked: ${b.station || a.station} ${span(b.begin || a.begin, b.end || a.end)}${b.id ? ` (booking ${b.id})` : ""}`);
            show();
          } catch (e) {
            show(`Could not book: ${(e && e.message) || e}. Plan again, the proposal may have expired.`);
          } finally { busy = false; }
        });
        box.replaceChildren(
          h("div", { class: "confirm-book" }, h("b", {}, a.station || ""), h("div", {}, a.class || ""), h("div", {}, span(a.begin, a.end))),
          h("div", { class: "fb-actions" }, yes, no));
      }
      show();
      return box;
    }

    return {
      map: view.map,
      select,
      update(data) {
        currentPlan = data.plan;
        partyMembers = data.party_members || [];
        const sig = data.plan ? data.plan.options.map((o) => o.id).join("|") : "";
        if (sig !== planSig) { walkChoice.clear(); planSig = sig; }
        const keep = !freshOpen && selected != null && planOptions[selected] ? { id: planOptions[selected].id, open: !!list.querySelector(".opt.open") } : null;
        if (editing && !(data.plan && data.plan.options.some((o) => o.id === editing.id))) editing = null;
        drawPlan(data.plan);
        drawList(data);
        if (trip) { trip.setMembers(data.party_members || [], opts.userName); trip.show(data.plan); }
        selected = null;
        if (data.plan) { // the first option is shown in colour, folded; after an edit the same option stays selected and open
          const want = freshOpen ? data.plan.selected_option_id : keep && keep.id;
          const at = want ? data.plan.options.findIndex((o) => o.id === want) : -1;
          select(at >= 0 ? at : 0, false);
          if (at >= 0 && keep && keep.open) list.querySelectorAll(".opt")[at].classList.add("open");
          view.fitTrip();
        }
      },
    };
  }

  root.HmMap = { mount };
})(globalThis);
