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
  .hm .side { position: absolute; top: 12px; right: 12px; max-height: calc(100% - 24px); width: 380px; box-sizing: border-box;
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
  .hm .legs { list-style: none; margin: 8px 0 4px; padding: 0; font-size: 13px; --dur-w: 66px; --neutral: rgba(128,128,128,.55); }
  .hm .legs li { display: grid; grid-template-columns: 16px minmax(0, 1fr); column-gap: 8px; }
  .hm .lrail { position: relative; justify-self: center; width: 16px; }
  .hm .lleg .lrail::before { content: ""; position: absolute; top: 0; bottom: 0; left: 6px; border-left: 3px solid var(--lc); }
  .hm .lleg.walk .lrail::before { border-left: 3px dotted var(--lc); }
  .hm .lstop .lrail::before { content: ""; position: absolute; top: 0; bottom: 0; left: 6px; width: 3px; background: linear-gradient(to bottom, var(--up, transparent) 50%, var(--down, transparent) 50%); }
  .hm .lstop .lrail::after { content: ""; position: absolute; top: 50%; left: 3px; width: 10px; height: 10px; margin-top: -5px; box-sizing: border-box; border-radius: 50%;
        border: 3px solid var(--secondary-text-color, #757575); background: var(--card-background-color, #fff); }
  .hm .lstop { min-height: 28px; align-items: center; font-weight: 600; }
  .hm .lstop .lname { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .hm .lstop .lbody { display: flex; align-items: center; gap: 6px; }
  .hm .lstop .ltime { flex: none; width: var(--dur-w); text-align: right; font-weight: 400; font-size: 12px; font-variant-numeric: tabular-nums; color: var(--secondary-text-color, #757575); }
  .hm .lleg { padding: 5px 0; }
  .hm .lbody { min-width: 0; }
  .hm .lrow { display: flex; align-items: center; gap: 6px; min-height: 24px; flex-wrap: nowrap; }
  .hm .licon { flex: none; box-sizing: border-box; width: 24px; height: 24px; display: inline-flex; align-items: center; justify-content: center; color: var(--secondary-text-color, #757575); }
  .hm .licon svg { width: 18px; height: 18px; fill: currentColor; flex: none; }
  .hm .licon svg.second-bike { margin-left: -6px; }
  .hm .licon.two svg { width: 16px; height: 16px; }
  .hm .lline { flex: none; font-weight: 700; font-size: 12px; line-height: 16px; padding: 0 5px; border-radius: 4px; border: 1px solid var(--lc); white-space: nowrap; }
  .hm .lline.fill { color: var(--lt); background: var(--lc); }
  .hm .ltext { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .hm .ldur { flex: none; width: var(--dur-w); text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .hm .legs .bikenote { margin-left: 30px; }
  .hm .bikenote { display: flex; align-items: center; gap: 4px; font-size: 12px; font-weight: 600; }
  .hm .bikenote svg { width: 14px; height: 14px; fill: currentColor; }
  .hm .bikenote.along { color: #2e9e5b; }
  .hm a.nav-leg { display: inline-flex; vertical-align: middle; margin-left: 6px; color: var(--primary-color, #03a9f4); }
  .hm a.nav-leg svg { width: 16px; height: 16px; fill: currentColor; }
  .hm .modeicon { display: inline-flex; vertical-align: middle; margin-right: 4px; color: var(--secondary-text-color, #757575); }
  .hm .modeicon svg { width: 18px; height: 18px; fill: currentColor; }
  .hm .conn .what > .bikenote { margin-bottom: 4px; }
  .hm .opt.open .legs { display: none; } /* the timeline says the same with more detail */
  .hm .detail { display: none; }
  .hm .opt.open .detail { display: block; }
  .hm .opt:not(.open) .fb-controls { display: none; }
  /* Edit, Save trip and Comment share one row; they wrap only when the card is too narrow. Forms and errors take a full row. */
  .hm .opt-actions { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 6px; margin: 6px 0; }
  .hm .opt-actions .edit-bar button { min-height: 44px; }
  .hm .opt-actions .edit-ui, .hm .opt-actions .edit-bar, .hm .opt-actions .save-row, .hm .opt-actions .fb-controls { display: contents; }
  .hm .opt-actions .edit-bar { margin: 0; }
  .hm .opt-actions .edit-form, .hm .opt-actions .fb-form, .hm .opt-actions .edit-err, .hm .opt-actions .fb-err { flex: 1 0 100%; }
  .hm .opt-actions .edit-err:empty, .hm .opt-actions .fb-err:empty, .hm .opt-actions .fb-form:empty { display: none; }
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
  .hm form.trip { margin-bottom: 4px; }
  .hm .divider { display: flex; justify-content: center; margin: 22px 0; color: var(--secondary-text-color, #757575); opacity: .45; }
  .hm .divider svg { width: 120px; height: 10px; }
  .hm .fgroup { display: block; }
  .hm details.trip > summary { display: flex; min-height: 44px; align-items: center; gap: 8px; cursor: pointer; font-weight: 600; list-style: none; }
  .hm details.trip > summary::-webkit-details-marker { display: none; }
  .hm details.trip > summary .tsum-line { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; font-size: 14px; }
  .hm details.trip > summary svg { flex: none; width: 20px; height: 20px; transition: transform .15s; }
  .hm details.trip[open] > summary svg { transform: rotate(180deg); }
  .hm .trip label { display: block; margin-bottom: 8px; font-size: 12px; opacity: .85; }
  .hm .trip input, .hm .trip select { box-sizing: border-box; width: 100%; min-height: 44px; margin-top: 2px; padding: 0 8px; font: inherit;
        font-size: 16px; color: inherit; background: var(--card-background-color, #fff); border: 1px solid rgba(128,128,128,.6); border-radius: 8px; }
  .hm .trip .fld { display: block; margin-bottom: 8px; min-width: 0; }
  .hm .trip .inp { position: relative; }
  .hm .trip .inp input { margin: 0; padding: 0 40px 0 12px; text-overflow: ellipsis; border: 1px solid var(--divider-color, rgba(128,128,128,.6)); }
  .hm .trip .inp input:focus { outline: none; border-color: var(--c, #1e88e5); box-shadow: 0 0 0 1px var(--c, #1e88e5); }
  .hm .trip .inp .mag { display: none; position: absolute; right: 12px; top: 13px; width: 20px; height: 20px; pointer-events: none; color: var(--secondary-text-color, #757575); }
  .hm .trip .inp:focus-within .mag { display: block; }
  .hm .route { display: flex; align-items: stretch; margin-bottom: 0; }
  .hm .route .rcol { flex: 1; min-width: 0; }
  .hm .rrow { display: grid; grid-template-columns: 28px minmax(0, 1fr) 32px; position: relative; align-items: start; }
  .hm .rcol.dnd .rrow { grid-template-columns: 20px 28px minmax(0, 1fr) 32px; }
  .hm .drag-handle { display: none; align-self: center; width: 20px; min-width: 20px; height: 32px; min-height: 32px; padding: 0; margin: 0; border: 0; background: transparent;
                     color: var(--secondary-text-color, #757575); cursor: grab; touch-action: none; user-select: none; -webkit-user-select: none; }
  .hm .rcol.dnd .drag-handle { display: flex; align-items: center; justify-content: center; }
  .hm .drag-handle svg { width: 14px; height: 18px; pointer-events: none; }
  .hm .drag-handle:focus-visible { outline: 2px solid var(--c, #1e88e5); border-radius: 4px; }
  .hm .rcol { position: relative; }
  .hm .rcol .dragging { z-index: 5; position: relative; opacity: .95; background: var(--card-background-color, #fff); box-shadow: 0 4px 14px rgba(0,0,0,.45); border-radius: 8px; pointer-events: none; }
  .hm .rcol .shifting { transition: transform .12s ease; }
  .hm .drag-ph { position: absolute; left: 0; right: 0; border: 2px dashed var(--c, #1e88e5); border-radius: 8px; opacity: .55; pointer-events: none; box-sizing: border-box; }
  .hm .rail-cell { position: relative; height: 44px; display: flex; align-items: center; justify-content: center; color: var(--secondary-text-color, #757575); }
  .hm .rail-cell svg { width: 20px; height: 20px; }
  .hm .rail-cell svg.rail-end { color: #d93025; }
  .hm .rail-dots { position: absolute; left: 50%; top: -13px; transform: translateX(-50%); display: flex; flex-direction: column; gap: 3px; }
  .hm .rail-dots .d { width: 3px; height: 3px; border-radius: 50%; background: currentColor; opacity: .7; }
  .hm .swapcol { width: 36px; display: flex; align-items: center; justify-content: center; }
  .hm .swap { min-height: 32px; min-width: 32px; width: 32px; height: 32px; padding: 0; border: 0; border-radius: 16px; background: transparent; }
  .hm .swap svg { width: 20px; height: 20px; }
  .hm .sugg { position: absolute; left: 0; right: 0; top: 100%; z-index: 1100; margin-top: 2px; overflow-y: auto; overscroll-behavior: contain; max-height: 232px; border-radius: 8px;
              background: var(--card-background-color, #fff); color: var(--primary-text-color, inherit); border: 1px solid rgba(128,128,128,.6);
              box-shadow: 0 4px 14px rgba(0,0,0,.4); }
  .hm .sugg[hidden], .hm .map-menu[hidden], .hm .add-stop[hidden], .hm .add-return[hidden], .hm .return-box[hidden] { display: none; }
  .hm .return-head { display: flex; align-items: center; justify-content: space-between; }
  .hm .return-box { margin-bottom: 8px; }
  .hm .sugg-item { padding: 8px 10px; cursor: pointer; display: flex; flex-direction: column; min-height: 36px; justify-content: center; }
  .hm .sugg-item.on, .hm .sugg-item:hover { background: rgba(128,128,128,.25); }
  .hm .sugg-item { position: relative; }
  .hm .sugg-item.zone { padding-right: 38px; }
  .hm .sugg-item .s-text { display: flex; flex-direction: column; min-width: 0; }
  .hm .sugg-item ha-icon { --mdc-icon-size: 18px; width: 18px; height: 18px; display: flex; position: absolute; right: 10px; top: 50%; transform: translateY(-50%); color: var(--secondary-text-color, #757575); opacity: .8; }
  .hm .s-main { font-size: 14px; }
  .hm .s-sec { font-size: 12px; opacity: .7; }
  .hm .rrow .x-cell { height: 44px; display: flex; align-items: center; justify-content: center; }
  .hm .rrow .drag-handle { height: 44px; }
  .hm .stop-remove { min-height: 32px; min-width: 32px; padding: 0; border: 0; background: transparent; display: flex; align-items: center; justify-content: center; }
  .hm .stop-remove svg { width: 22px; height: 22px; }
  .hm .add-stop, .hm .add-return { border: 0; background: transparent; color: var(--c, #1e88e5); min-height: 32px; padding: 0; font-size: 13px; display: flex; align-items: center; gap: 6px; }
  .hm .add-stop svg, .hm .add-return svg { width: 18px; height: 18px; }
  .hm .addrow { display: flex; flex-wrap: wrap; align-items: center; column-gap: 14px; }
  .hm .person-chip { border: 0; background: transparent; color: var(--c, #1e88e5); min-height: 32px; padding: 0; font-size: 13px; display: flex; align-items: center; gap: 6px; cursor: pointer; }
  .hm .person-chip svg { width: 18px; height: 18px; }
  .hm .person-chip .where { color: #70757a; }
  .hm .addrow { margin: 0 0 8px 28px; }
  .hm .trip.dnd .addrow { margin-left: 48px; }
  .hm .zone-dot { width: 28px; height: 28px; margin: -14px 0 0 -14px; border-radius: 50%; display: flex; align-items: center; justify-content: center; cursor: pointer;
                  background: #5c7cfa; color: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.5); border: 2px solid #fff; box-sizing: border-box; }
  .hm .zone-dot.home { background: #e8710a; }
  .hm .zone-dot ha-icon { --mdc-icon-size: 16px; color: #fff; display: flex; width: 16px; height: 16px; }
  .hm .zone-dot.gm { position: absolute; margin: 0; transform: translate(-50%, -50%); }
  .hm .map-menu { position: absolute; z-index: 1300; min-width: 170px; padding: 4px 0; border-radius: 8px; overflow: hidden;
                  background: var(--card-background-color, #fff); color: var(--primary-text-color, #202124); box-shadow: 0 2px 10px rgba(0,0,0,.45); }
  .hm .map-menu button { display: block; width: 100%; min-height: 40px; border: 0; border-radius: 0; text-align: left; padding: 0 14px; background: transparent; color: inherit; }
  .hm .map-menu button:hover { background: rgba(128,128,128,.25); }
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
  .hm .saved-item { cursor: pointer; border: 1px solid rgba(128,128,128,.35); border-radius: 10px; padding: 8px 10px; margin-bottom: 6px; }
  .hm .saved-item .name { font-weight: 600; }
  .hm .route-group .group-title { font-size: 12px; opacity: .75; margin: 6px 0 4px; text-transform: none; }
  .hm .also-possible { font-size: 12px; opacity: .75; margin: 10px 0 6px; padding-top: 8px; border-top: 1px solid rgba(128,128,128,.35); }
  .hm .extra-badge { font-size: 10px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em; padding: 1px 6px; margin-right: 8px; border-radius: 8px; border: 1px solid currentColor; opacity: .75; vertical-align: middle; }
  .hm .pickup-row { margin: 2px 0 6px 0; }
  .hm .pickup { min-height: 32px; padding: 0 12px; border-radius: 16px; border: 1px solid var(--c, #1e88e5); background: transparent; color: var(--c, #1e88e5); font-size: 13px; }
  .hm .pickup:disabled { opacity: .5; }
  .hm .discard-row { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; }
  .hm .discard-row button { min-height: 32px; }
  .hm .saved-item .when { font-size: 12px; opacity: .75; }
  .hm .saved-item .chips { margin: 4px 0; }
  .hm .saved-item .fb-actions button { min-height: 36px; }
  .hm details.cambio { margin-bottom: 12px; }
  .hm details.cambio > summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; font-weight: 600; }
  .hm .cambio label { display: block; margin-bottom: 8px; font-size: 12px; opacity: .85; }
  .hm .cambio input, .hm .cambio select { box-sizing: border-box; width: 100%; min-height: 44px; margin-top: 2px; padding: 0 8px; font: inherit;
        font-size: 16px; color: inherit; background: var(--card-background-color, #fff); border: 1px solid rgba(128,128,128,.6); border-radius: 8px; }
  .hm .cambio .cb-item { border: 1px solid rgba(128,128,128,.35); border-radius: 10px; padding: 8px 10px; margin: 6px 0; }
  .hm .cambio .cb-item .cb-note { font-size: 12px; color: #7a4b00; }
  .hm .cambio h3 { margin: 12px 0 4px; font-size: 14px; }
  .hm .book-row { margin: 6px 0 2px; }
  .hm .book-row .confirm-book { margin: 4px 0 6px; }
  .hm .db-book { display: inline-block; margin: 6px 0 2px; padding: 8px 12px; border-radius: 6px; background: #c8102e; color: #fff; text-decoration: none; font-size: 13px; }
  .hm .db-book-hint { font-size: 12px; opacity: .8; margin-bottom: 4px; }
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
  .hm .member, .hm .family { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
                padding: 4px 2px; font-size: 12px; }
  .hm .member svg, .hm .family svg { width: 24px; height: 24px; fill: currentColor; }
  .hm .member .nm, .hm .family .nm { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  /* dimmed by mixing the colour toward the muted text colour; opacity would also wash out the face tone */
  .hm .member:not(.on), .hm .family:not(.on), .hm .mode-box:not(.on) { color: color-mix(in srgb, color-mix(in srgb, var(--primary-text-color, #202124) 35%, var(--secondary-text-color, #9aa0a6)) 70%, var(--card-background-color, #fff)); }
  .hm .member.on, .hm .family.on { border-color: var(--c, #1e88e5); box-shadow: inset 0 0 0 1px var(--c, #1e88e5); }
  .hm .member svg.figure { width: 24px; height: 40px; }  /* not smaller: the figures are drawn for 40 px */
  .hm .family svg { width: 36px; height: 36px; }
  .hm .member.on svg.figure { color: var(--c, #1e88e5); }
  .hm .modes { margin-bottom: 0; }
  .hm .modes-box { display: grid; grid-template-columns: repeat(auto-fill, minmax(72px, 1fr)); gap: 6px; margin-top: 2px; }
  .hm .mode-box { min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 4px 2px; font-size: 11px; line-height: 1.2; }
  .hm .mode-box .nm { white-space: nowrap; max-width: 100%; }
  .hm .mode-box svg { width: 22px; height: 22px; fill: currentColor; }
  .hm .mode-box.on { border-color: var(--c, #1e88e5); box-shadow: inset 0 0 0 1px var(--c, #1e88e5); }
  .hm .pm { margin-bottom: 8px; }
  .hm .pm[hidden], .hm .pm-body[hidden], .hm .party-chip[hidden] { display: none; }
  .hm .pm-sum { width: 100%; min-height: 44px; display: flex; align-items: center; gap: 8px; padding: 0 12px; text-align: left;
                border: 1px solid var(--divider-color, rgba(128,128,128,.6)); border-radius: 8px; background: transparent; color: inherit; font: inherit; font-size: 14px; }
  .hm .pm-sum .figs { display: flex; align-items: center; gap: 2px; }
  .hm .pm-sum .figs svg { width: 14px; height: 24px; color: var(--c, #1e88e5); }
  .hm .pm-sum .txt { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .hm .pm-sum .chev { width: 18px; height: 18px; transition: transform .15s; flex: none; }
  .hm .pm.open .pm-sum .chev { transform: rotate(180deg); }
  .hm .pm-body { margin-top: 8px; }
  .hm .party-chip { display: flex; align-items: center; gap: 8px; font-size: 12px; margin-top: 6px; opacity: .9; }
  .hm .party-chip button { border: 0; background: transparent; color: var(--c, #1e88e5); min-height: 32px; padding: 0 4px; font-size: 12px; text-decoration: underline; }
  .hm .party-hint { color: #c62828; font-size: 12px; margin-bottom: 6px; }
  .hm .trip-err { color: #c62828; font-size: 13px; margin-top: 6px; }
  .hm .trip-notes { font-size: 12px; opacity: .75; margin-top: 6px; }
  @media (max-width: 800px) {
    .hm .divider { margin: 16px 0; }
    .hm .divider svg { width: 96px; }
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
  const NAVIGATE = "M12 2L4.5 20.29l.71.71L12 18l6.79 3 .71-.71z";
  // Google Maps takes one mode per link, so every leg gets its own: a car leg starts turn-by-turn navigation (CarPlay shows it),
  // transit shows the trip list. A place without coordinates falls back to its name.
  function navigateUrl(leg) {
    const mode = leg.category === "car" || leg.mode === "CAR" || leg.mode === "TAXI" ? "driving" : leg.category === "bike" || leg.mode === "BIKE" ? "bicycling"
      : leg.category === "walk" || leg.mode === "WALK" ? "walking" : !["other", "stay"].includes(leg.category) ? "transit" : null;
    const at = (p) => (p && p.lat != null && p.lon != null ? `${p.lat},${p.lon}` : p && p.name || "");
    const [from, to] = [at(leg.from_place), at(leg.to_place)];
    if (!mode || !from || !to) return null;
    const q = new URLSearchParams({ api: "1", origin: from, destination: to, travelmode: mode });
    if (mode !== "transit") q.set("dir_action", "navigate");
    return `https://www.google.com/maps/dir/?${q}`;
  }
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
  // Family trips with two bikes (opt.bikes, e.g. cargo bike + bike or + StadtRAD): the ride shows both icons side by side.
  const twoBikes = (opt, leg) => leg.category === "bike" && !isStadtrad(leg) && Array.isArray(opt.bikes) && opt.bikes.length === 2
    && (leg.bike_kind || "bike") === opt.bikes[0];
  function icons(opt, leg, locked) {
    const first = icon(leg, locked);
    if (!twoBikes(opt, leg)) return [first];
    const second = icon({ category: "bike", bike_kind: opt.bikes[1] }, false);
    second.classList.add("second-bike");
    return [first, second];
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
    const zoneLayer = L.layerGroup().addTo(map);
    // The panel container may get its size after mount.
    setTimeout(() => map.invalidateSize(), 0);
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => map.invalidateSize()).observe(mapEl);
    const groups = [];
    const specs = [], live = []; // transfer marker specs and the markers on the map, per option
    return {
      map,
      clear() { trips.clearLayers(); },
      // Home Assistant zones: a round marker with the zone's icon at its centre (above the routes, below the start and destination pins).
      setZones(zones, onZone) {
        zoneLayer.clearLayers();
        for (const z of zones) {
          L.marker([z.lat, z.lon], { keyboard: false, zIndexOffset: -500, hmZone: z.id,
            icon: L.divIcon({ className: "hm-zone", html: zoneDot(z, onZone), iconSize: [0, 0] }) }).addTo(zoneLayer);
        }
      },
      // Right-click (and the long-press the panel detects) offers directions from or to a point.
      onContext(fn) { map.on("contextmenu", (e) => fn(e.latlng.lat, e.latlng.lng, e.originalEvent.clientX, e.originalEvent.clientY)); },
      at(x, y) { const r = mapEl.getBoundingClientRect(); const p = map.containerPointToLatLng([x - r.left, y - r.top]); return [p.lat, p.lng]; },
      setPin(kind, lat, lon) {
        if (pins[kind]) picks.removeLayer(pins[kind]);
        pins[kind] = L.marker([lat, lon], { interactive: false, hmPin: kind,
          icon: L.icon({ iconUrl: pinUrl(pinColor(kind)), iconSize: [28, 28], iconAnchor: [14, 28] }) }).addTo(picks);
      },
      clearPin(kind) { if (pins[kind]) { picks.removeLayer(pins[kind]); delete pins[kind]; } },
      pin(lat, lon, title, text) {
        L.marker([lat, lon], { title }).bindPopup(text).addTo(trips);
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
        l.bindTooltip(tip).on("click", () => pick(opt));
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
    const zoneItems = [];
    // A click on a base-map place (the event carries placeId): no Google info window, the panel takes the place.
    let poiFn = null;
    map.addListener("click", (e) => {
      if (!e || !e.placeId) return;
      if (e.stop) e.stop();
      if (poiFn) poiFn(e.placeId);
    });
    const overlay = gm.OverlayView ? new gm.OverlayView() : null; // gives the pixel to coordinate projection for a long-press
    if (overlay) { overlay.onAdd = () => {}; overlay.draw = () => {}; overlay.onRemove = () => {}; overlay.setMap(map); }
    // Strings become text nodes: InfoWindow would parse a string as HTML.
    const popup = (overlay, content, atClick) => overlay.addListener("click", (e) => {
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
      // The same round marker as a DOM overlay (the adapter's other markers are images).
      setZones(zones, onZone) {
        for (const o of zoneItems) o.setMap(null);
        zoneItems.length = 0;
        for (const z of zones) {
          const ov = new gm.OverlayView();
          let el = null;
          ov.onAdd = () => { el = zoneDot(z, onZone); el.classList.add("gm"); ov.getPanes().overlayMouseTarget.append(el); };
          ov.draw = () => {
            const proj = ov.getProjection(), p = proj && el && proj.fromLatLngToDivPixel(ll(z.lat, z.lon));
            if (p) { el.style.left = `${p.x}px`; el.style.top = `${p.y}px`; }
          };
          ov.onRemove = () => { if (el) el.remove(); el = null; };
          ov.hmZone = z.id;
          ov.setMap(map);
          zoneItems.push(ov);
        }
      },
      onPoi(fn) { poiFn = fn; },
      onContext(fn) { map.addListener("rightclick", (e) => { const d = e.domEvent || {}; fn(e.latLng.lat(), e.latLng.lng(), d.clientX, d.clientY); }); },
      at(x, y) {
        const proj = overlay && overlay.getProjection && overlay.getProjection();
        if (!proj) return null;
        const r = mapEl.getBoundingClientRect();
        const p = proj.fromContainerPixelToLatLng(new gm.Point(x - r.left, y - r.top));
        return p ? [p.lat(), p.lng()] : null;
      },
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
  const FOLD_KEY = "hamburg_mobility.party_fold";
  const pad = (n) => String(n).padStart(2, "0");
  // datetime-local value, in the browser's local time.
  const localInput = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const nextFive = () => localInput(new Date(Math.ceil(Date.now() / 300000) * 300000));
  // The service reads naive times as Europe/Berlin.
  const serviceTime = (v) => `${v.replace("T", " ")}:00`;

  function loadSaved() {
    try { return JSON.parse(localStorage.getItem(FORM_KEY)) || {}; } catch (e) { return {}; } // storage may be blocked
  }

  // Own simple drawings: rail markers of the route block, magnifier, swap arrows.
  const MAG = '<circle cx="10.5" cy="10.5" r="5.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M15 15l5 5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>';
  const SWAP = '<path d="M8 19V6M4.5 9.5L8 6l3.5 3.5M16 5v13M12.5 14.5L16 18l3.5-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>';
  const CIRCLE_X = '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8.5 8.5l7 7M15.5 8.5l-7 7" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>';
  const CIRCLE_PLUS = '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 7.5v9M7.5 12h9" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>';
  const GRIP = '<g fill="currentColor"><circle cx="9" cy="6" r="1.6"/><circle cx="15" cy="6" r="1.6"/><circle cx="9" cy="12" r="1.6"/><circle cx="15" cy="12" r="1.6"/><circle cx="9" cy="18" r="1.6"/><circle cx="15" cy="18" r="1.6"/></g>';
  const RAIL = {
    start: '<circle cx="12" cy="12" r="5.5" fill="none" stroke="currentColor" stroke-width="2.4"/>',
    stop: '<circle cx="12" cy="12" r="5.5" fill="none" stroke="currentColor" stroke-width="2.4"/>',
    end: '<path d="M12 3a6 6 0 0 0-6 6c0 4.5 6 11 6 11s6-6.5 6-11a6 6 0 0 0-6-6z" fill="currentColor"/><circle cx="12" cy="9" r="2.2" fill="#fff"/>',
  };
  const PERSON = '<circle cx="12" cy="8" r="3.6" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M5 20c.8-3.6 3.6-5.4 7-5.4s6.2 1.8 7 5.4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>';
  function haversineKm([a, b], [c, d]) {
    const r = Math.PI / 180, x = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(x));
  }
  function zoneIcon(name) {
    const ic = document.createElement("ha-icon");
    ic.setAttribute("icon", name);
    return ic;
  }
  // A zone on the map: a round marker with the zone's own icon (HA's <ha-icon>), its name as the tooltip.
  function zoneDot(z, onTap) {
    const el = document.createElement("div");
    el.className = `zone-dot${z.id === "zone.home" ? " home" : ""}`;
    el.title = z.name; el.dataset.zone = z.id;
    el.append(zoneIcon(z.icon || "mdi:map-marker"));
    el.addEventListener("click", (e) => { e.stopPropagation(); onTap(z, e.clientX, e.clientY); });
    return el;
  }
  function strokeIcon(markup, cls) { const svg = svgFrom(markup); svg.setAttribute("class", cls); return svg; }
  const GROUP = '<circle cx="6" cy="8" r="2.4"/><circle cx="12" cy="6" r="2.8"/><circle cx="18" cy="8" r="2.4"/>'
    + '<rect x="3.4" y="11.5" width="5.2" height="8" rx="2.4"/><rect x="9.2" y="10" width="5.6" height="10" rx="2.6"/><rect x="15.4" y="11.5" width="5.2" height="8" rx="2.4"/>';
  const setAttrs = (el, attrs) => { for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v); return el; };
  const newToken = () => (globalThis.crypto && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}${Math.random()}`.replace(/\D/g, ""));
  // Slim divider between the groups of the form and above the options: a short dotted route with a dot at each end.
  function divider() {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 120 10"); svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = '<circle cx="4" cy="5" r="2.2" fill="currentColor"/><circle cx="116" cy="5" r="2.2" fill="currentColor"/>'
      + '<path d="M13 5H107" fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round" stroke-dasharray="0.1 4.4"/>';
    const el = document.createElement("div");
    el.className = "divider"; el.setAttribute("role", "separator");
    el.append(svg);
    return el;
  }
  // One readable sentence for any rejection: HA websocket errors are {code, message} objects, a lost connection rejects with a
  // number (3) or an object with code 3, fetch errors carry a status. Never "[object Object]".
  const NOT_REACHABLE = "Home Assistant is not reachable. Try again in a moment.";
  function errorText(err) {
    const msg = err && typeof err === "object" ? (typeof err.message === "string" ? err.message : typeof err.error === "string" ? err.error : "") : typeof err === "string" ? err : "";
    const code = err && typeof err === "object" ? err.code : err;
    const status = err && typeof err === "object" ? Number(err.status) : NaN;
    if (code === 3 || code === 1 || code === "connection_lost" || [0, 502, 503, 504].includes(status)
        || /connection lost|websocket|socket (is )?closed|failed to fetch|networkerror|load failed|network request failed/i.test(msg)) return NOT_REACHABLE;
    if (msg.trim()) return msg;
    const text = err == null ? "" : String(err);
    return text && text !== "[object Object]" && typeof err !== "object" ? text : "Something went wrong";
  }
  // "<Adult> & Kids" when the party is exactly one adult plus every non-adult member (there is at least one); else the names as a list.
  function partyText(names, members) {
    const kind = (n) => (members.find((m) => m.name === n) || {}).kind;
    const adults = names.filter((n) => kind(n) === "adult");
    const kids = members.filter((m) => m.kind !== "adult");
    if (adults.length === 1 && kids.length && names.length === 1 + kids.length && kids.every((m) => names.includes(m.name))) return `${adults[0]} & Kids`;
    if (members.length > 1 && members.every((m) => names.includes(m.name))) return "Family";
    return names.join(", ");
  }
  const SUGGEST_MIN = 3, SUGGEST_DELAY_MS = 300, MAX_STOPS = 2;

  // Trip form: persistent (the option list is redrawn, the form is not). planTrip(service_data) returns the service response.
  // map: {setPin, clearPin}; suggest(q, token) returns [{label, secondary, value}].
  function tripForm(planTrip, map, suggest) {
    let zoneList = []; // Home Assistant zones take part in the typeahead, no request needed
    const fold = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    // Home first, then alphabetical; an empty query lists every zone.
    const zoneMatches = (q) => zoneList.filter((z) => fold(z.name).includes(fold(q)))
      .sort((a, b) => (b.id === "zone.home") - (a.id === "zone.home") || a.name.localeCompare(b.name))
      .map((z) => ({ label: z.name, secondary: "Zone", value: z.id, icon: z.icon || "mdi:map-marker" }));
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
      const box = setAttrs(h("div", { class: "sugg", hidden: true }), { role: "listbox" });
      const close = () => { box.hidden = true; box.replaceChildren(); f.items = []; f.active = -1; };
      const paint = () => box.replaceChildren(...f.items.map((it, i) => {
        const text = h("span", { class: "s-text" }, h("span", { class: "s-main" }, it.label), it.secondary ? h("span", { class: "s-sec" }, it.secondary) : null);
        const row = setAttrs(h("div", { class: `sugg-item${i === f.active ? " on" : ""}${it.icon ? " zone" : ""}` }, text, it.icon ? zoneIcon(it.icon) : null), { role: "option" });
        row.addEventListener("mousedown", (e) => { e.preventDefault(); choose(i); }); // before the input loses focus
        return row;
      }));
      function choose(i) {
        const it = f.items[i];
        if (!it) return;
        f.seq++; input.value = it.label; f.committed = it.label; f.coords = it.value; f.pinned = false; f.types = it.types || null;
        map.clearPin(f.kind);
        close(); if (f === to) onDest(); save();
      }
      f.close = close;
      input.addEventListener("focus", () => { // one session per focus; an empty field offers every zone at once
        f.token = newToken();
        if (!input.value.trim()) { const zs = zoneMatches(""); if (zs.length) { f.items = zs; f.active = -1; box.hidden = false; paint(); } }
      });
      input.addEventListener("input", () => {
        f.coords = null; f.pinned = false; f.types = null; map.clearPin(f.kind); // typing replaces a chosen value
        f.seq++; clearTimeout(f.timer);
        const q = input.value.trim();
        const zones = zoneMatches(q);
        if (zones.length) { f.items = zones; f.active = -1; box.hidden = false; paint(); } else close();
        if (!suggest || q.length < SUGGEST_MIN) return;
        f.timer = setTimeout(async () => {
          const mine = ++f.seq;
          let items = [];
          try { items = (await suggest(q, f.token ||= newToken())) || []; } catch (e) { items = []; }
          if (mine !== f.seq) return; // a newer keystroke or a chosen item wins
          f.items = [...zoneMatches(q), ...items.slice(0, 5)]; f.active = -1; box.hidden = !f.items.length; paint(); // zones first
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
      f.el = h("div", { class: "fld" }, h("div", { class: "inp" }, input, strokeIcon(MAG, "mag"), box)); // the magnifier shows while focused
      return f;
    }
    const from = makeField("start", "From", "start", { name: "origin", placeholder: "Home" });
    const to = makeField("end", "To", "destination", { name: "destination", required: true, placeholder: "Destination" });
    restore(from, fields.origin || legacy(saved.origin)); restore(to, fields.destination || legacy(saved.destination));
    const val = (f) => f.coords || f.input.value.trim();
    from.committed = from.input.value; to.committed = to.input.value;

    // A row of the route block: the rail marker (hollow circle, grey dot, red pin) with three dots to the row above, then the field.
    // The drag handle (six dots) sits left of the rail; it only shows when there is at least one stop.
    function railRow(kind, el, dots, handle, extra) {
      const cell = h("div", { class: "rail-cell" }, strokeIcon(RAIL[kind], `rail rail-${kind}`),
        dots ? h("span", { class: "rail-dots" }, h("span", { class: "d" }), h("span", { class: "d" }), h("span", { class: "d" })) : null);
      return h("div", { class: "rrow" }, handle, cell, el, h("div", { class: "x-cell" }, extra)); // the last column is reserved on every row for the remove button
    }
    const makeHandle = () => {
      const b = setAttrs(h("button", { type: "button", class: "drag-handle", title: "Drag to reorder (Alt+Up / Alt+Down)" }, strokeIcon(GRIP, "grip")), { "aria-label": "Reorder row" });
      return b;
    };
    // Up to two stops between From and To, each with the same typeahead and pin button.
    let formReady = false, stopWire = () => {};
    const stops = [];
    const stopsBox = h("div", { class: "stops" });
    const addStop = h("button", { type: "button", class: "add-stop" }, strokeIcon(CIRCLE_PLUS, "plus-icon"), "Add stop");
    function paintStops() {
      stopsBox.replaceChildren(...stops.map((st) => st.el));
      addStop.hidden = stops.length >= MAX_STOPS;
      if (formReady) { syncSeg(); rcol.classList.toggle("dnd", stops.length > 0); form.classList.toggle("dnd", stops.length > 0); }
    }
    function newStop(r) {
      if (stops.length >= MAX_STOPS) return null;
      const f = makeField(`via${++stopSeq}`, "Stop", "stop", { name: "stop", placeholder: "Stop" });
      f.committed = "";
      const rm = setAttrs(h("button", { type: "button", class: "stop-remove", title: "Remove stop" }, strokeIcon(CIRCLE_X, "x-icon")), { "aria-label": "Remove stop" });
      const handle = makeHandle();
      const st = { f, handle, el: h("div", { class: "stop-row" }, railRow("stop", f.el, true, handle, rm)) };
      rm.addEventListener("click", () => { map.clearPin(f.kind); stops.splice(stops.indexOf(st), 1); paintStops(); save(); });
      restore(f, r); f.committed = f.input.value;
      stops.push(st); stopWire(st);
      return st;
    }
    addStop.addEventListener("click", () => { newStop(); paintStops(); save(); });
    // Shortcuts to the other people's live positions (person.* entities): tapping one replaces the destination and plans.
    const peopleBox = h("span", { class: "people", style: "display:contents" });
    function setPeople(list) {
      peopleBox.replaceChildren(...list.map((p) => {
        const b = h("button", { type: "button", class: "person-chip", title: `Go to ${p.name}` }, strokeIcon(PERSON, "person-icon"), p.first, h("span", { class: "where" }, p.where));
        b.addEventListener("click", () => {
          to.close(); to.input.value = p.first; to.committed = p.first; to.coords = p.id; to.pinned = false; to.types = null;
          map.clearPin(to.kind); onDest();
          if (hasPlan) { save(); return; }
          store(); clearTimeout(replanTimer); run(false);
        });
        return b;
      }));
    }
    for (const r of Array.isArray(fields.stops) ? fields.stops.slice(0, MAX_STOPS) : []) newStop(r);
    paintStops();

    // Swap start and destination (the stops run the other way too): text, sent values and the pins trade places.
    const snap = (f) => ({ text: f.input.value, coords: f.coords, pinned: f.pinned, types: f.types || null });
    function apply(f, sn) {
      f.close(); f.input.value = sn.text; f.coords = sn.coords; f.pinned = sn.pinned; f.types = sn.types; f.committed = sn.text;
      map.clearPin(f.kind);
      if (f.pinned && f.coords) { const [la, lo] = f.coords.split(",").map(Number); map.setPin(f.kind, la, lo); }
    }
    const swap = setAttrs(h("button", { type: "button", class: "swap", title: "Swap start and destination" }, strokeIcon(SWAP, "swap-icon")), { "aria-label": "Swap start and destination" });
    swap.addEventListener("click", () => {
      const sa = snap(from), sb = snap(to);
      const ss = stops.map((st) => snap(st.f));
      apply(from, sb); apply(to, sa);
      stops.forEach((st, i) => apply(st.f, ss[stops.length - 1 - i]));
      onDest(); save();
    });

    const when = h("input", { type: "datetime-local", name: "when", required: true, ariaLabel: "Date and time",
      value: saved.when && saved.when >= nextFive() ? saved.when : nextFive() });
    // Fallback when no party_members are configured.
    const profile = h("select", { name: "profile" }, PROFILES.map(([id, label]) => h("option", { value: id, textContent: label })));
    profile.value = PROFILES.some(([id]) => id === saved.profile) ? saved.profile : "alone";
    const partyBox = h("div", { class: "party" });
    // Modes of transport that may be used; all on by default, at least one stays on. Off ones are sent as `exclude`.
    const path = (d) => `<path d="${d}"/>`;
    const MODES = [["bike", "Bike", path(ICONS.bike)], ["cargo_bike", "Cargo bike", CARGO], ["stadtrad", "StadtRAD", glyph({ category: "bike", bike_kind: "stadtrad" })],
      ["rapid", "U/S-Bahn", path(ICONS.subway)], ["bus", "Bus", path(ICONS.bus)], ["train", "Train", path(ICONS.train)], ["ferry", "Ferry", path(ICONS.ferry)],
      ["car_share", "Cambio", path(ICONS.car)]];
    const modesOff = new Set((Array.isArray(saved.modes_off) ? saved.modes_off : []).filter((id) => MODES.some(([m]) => m === id)));
    if (modesOff.size >= MODES.length) modesOff.clear();
    const modesBox = h("div", { class: "modes-box" }, MODES.map(([id, label, markup]) => {
      const b = setAttrs(h("button", { type: "button", class: "mode-box", title: label }, svgFrom(markup),
        h("span", { class: "nm" }, label)), { "aria-pressed": "true" });
      b.dataset.mode = id;
      const paint = () => { b.classList.toggle("on", !modesOff.has(id)); b.setAttribute("aria-pressed", String(!modesOff.has(id))); };
      b.addEventListener("click", () => {
        if (modesOff.has(id)) modesOff.delete(id);
        else if (modesOff.size < MODES.length - 1) modesOff.add(id); // the last active box cannot be switched off
        else return;
        modesBox.querySelectorAll(".mode-box").forEach((x) => x.dispatchEvent(new CustomEvent("paint")));
        save();
      });
      b.addEventListener("paint", paint);
      paint();
      return b;
    }));
    const modesWrap = h("div", { class: "modes" }, h("div", { style: "font-size:12px;opacity:.85" }, "Modes"), modesBox);
    const hint = h("div", { class: "party-hint", hidden: true }, "Select at least one adult");
    let members = [], meName = null, repaintParty = () => {};
    const chosen = new Set(Array.isArray(saved.party) ? saved.party : []);
    // The return trip is optional: "Add return" reveals a depart/arrive toggle and a time; × takes it away again.
    const ret = saved.ret || { on: !!saved.return_leave_at, arrive: false, t: saved.return_leave_at || "" };
    let retOn = !!ret.on, retArrive = !!ret.arrive;
    const returnAt = h("input", { type: "datetime-local", name: "return_time", value: ret.t || "" });
    // The return trip keeps its distance from the trip time and never ends up before it (else trip time + 2 h, to the quarter hour).
    // Set from code, so the form's own listener still sees one change and plans once.
    let lastWhen = when.value;
    const fixReturn = () => {
      if (!returnAt.value || !when.value || new Date(returnAt.value) > new Date(when.value)) return;
      const d = new Date(new Date(when.value).getTime() + 2 * 3600000);
      d.setMinutes(Math.ceil(d.getMinutes() / 15) * 15, 0, 0);
      returnAt.value = localInput(d);
    };
    when.addEventListener("input", () => {
      if (!when.value) return;
      if (returnAt.value && lastWhen) returnAt.value = localInput(new Date(new Date(returnAt.value).getTime() + (new Date(when.value) - new Date(lastWhen))));
      lastWhen = when.value;
      fixReturn();
    });
    returnAt.addEventListener("change", fixReturn);
    let arriveBy = !!saved.arrive_by;
    const depart = h("button", { type: "button", textContent: "Depart" });
    const arrive = h("button", { type: "button", textContent: "Arrive by" });
    const syncSeg = () => { depart.classList.toggle("on", !arriveBy); arrive.classList.toggle("on", arriveBy);
      arrive.textContent = stops.length ? "Arrive at 1st stop by" : "Arrive by"; }; // with stops the time applies to the first stop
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

    // Standing figures from the icon design (viewBox 24x40, one baseline at y=39, currentColor, the face in a second tone via fill-opacity):
    // tall adult, smaller adult, school child, toddler.
    const FIGURE = {
      "adult-tall": "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 24 40\" fill=\"currentColor\" aria-hidden=\"true\"><path fill-opacity=\".5\" d=\"M8.2 4.8a3.8 3.8 0 1 1 7.6 0a3.8 3.8 0 1 1 -7.6 0Z\"/><path d=\"M8.21 5.3A3.82 3.82 0 0 1 15.71 3.9Q14.09 0.43 8.21 5.3ZM7.8 23.1L6.8 12.9Q6.8 9.7 10 9.7H14Q17.2 9.7 17.2 12.9L16.2 23.1ZM9.03 12.04L5.23 22.74A1.3 1.3 0 0 1 2.77 21.86L6.57 11.16A1.3 1.3 0 0 1 9.03 12.04ZM17.43 11.16L21.23 21.86A1.3 1.3 0 0 1 18.77 22.74L14.97 12.04A1.3 1.3 0 0 1 17.43 11.16ZM7.85 21.6H11.55V38.1Q11.55 39 10.65 39H8.75Q7.85 39 7.85 38.1ZM12.45 21.6H16.15V38.1Q16.15 39 15.25 39H13.35Q12.45 39 12.45 38.1Z\"/></svg>",
      "adult-small": "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 24 40\" fill=\"currentColor\" aria-hidden=\"true\"><path fill-opacity=\".5\" d=\"M8.55 9.76a3.45 3.45 0 1 1 6.9 0a3.45 3.45 0 1 1 -6.9 0Z\"/><path d=\"M7.8 11.81V9.76A4.2 4.2 0 0 1 16.2 9.76V11.81Q16.2 14.01 14 14.01H10Q7.8 14.01 7.8 11.81ZM8.68 9.56A3.33 3.33 0 1 0 14.92 8.16Q11.5 7.17 8.68 9.56ZM8.1 26.91L8 17.51Q8 14.71 10.8 14.71H13.2Q16 14.71 16 17.51L15.9 26.91ZM9.95 16.87L6.05 25.77A1.15 1.15 0 0 1 3.95 24.85L7.85 15.95A1.15 1.15 0 0 1 9.95 16.87ZM16.15 15.95L20.05 24.85A1.15 1.15 0 0 1 17.95 25.77L14.05 16.87A1.15 1.15 0 0 1 16.15 15.95ZM8.2 25.41H11.6V38.1Q11.6 39 10.7 39H9.1Q8.2 39 8.2 38.1ZM12.4 25.41H15.8V38.1Q15.8 39 14.9 39H13.3Q12.4 39 12.4 38.1Z\"/></svg>",
      "child": "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 24 40\" fill=\"currentColor\" aria-hidden=\"true\"><path fill-opacity=\".5\" d=\"M8.7 18.74a3.3 3.3 0 1 1 6.6 0a3.3 3.3 0 1 1 -6.6 0Z\"/><path d=\"M8.73 19.34A3.32 3.32 0 0 1 15.27 18.14Q13.65 15.11 8.73 19.34ZM6.6 18.94a1.35 1.35 0 1 1 2.7 0a1.35 1.35 0 1 1 -2.7 0ZM8.6 30.54L8.4 25.44Q8.4 22.94 10.9 22.94H13.1Q15.6 22.94 15.6 25.44L15.4 30.54ZM10.26 25.08L7.36 30.28A1.1 1.1 0 0 1 5.44 29.2L8.34 24A1.1 1.1 0 0 1 10.26 25.08ZM14.01 24.09L17.11 19.89A1.1 1.1 0 0 1 18.89 21.19L15.79 25.39A1.1 1.1 0 0 1 14.01 24.09ZM8.75 29.04H11.65V38.2Q11.65 39 10.85 39H9.55Q8.75 39 8.75 38.2ZM12.35 29.04H15.25V38.2Q15.25 39 14.45 39H13.15Q12.35 39 12.35 38.2Z\"/></svg>",
      "toddler": "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 24 40\" fill=\"currentColor\" aria-hidden=\"true\"><path fill-opacity=\".5\" d=\"M8.5 26.5a3.5 3.5 0 1 1 7 0a3.5 3.5 0 1 1 -7 0Z\"/><path d=\"M8.92 24.8A3.52 3.52 0 0 1 15.08 24.8Q12 24.33 8.92 24.8ZM13.27 23L12.57 24A0.7 0.7 0 0 1 11.43 23.2L12.13 22.2A0.7 0.7 0 0 1 13.27 23ZM8.5 35.6L8.7 33.2Q8.7 30.6 11.3 30.6H12.7Q15.3 30.6 15.3 33.2L15.5 35.6ZM8.96 33.15L5.96 31.75A1.05 1.05 0 0 1 6.84 29.85L9.84 31.25A1.05 1.05 0 0 1 8.96 33.15ZM14.16 31.25L17.16 29.85A1.05 1.05 0 0 1 18.04 31.75L15.04 33.15A1.05 1.05 0 0 1 14.16 31.25ZM8.7 34.1H11.6V38.1Q11.6 39 10.7 39H9.6Q8.7 39 8.7 38.1ZM12.4 34.1H15.3V38.1Q15.3 39 14.4 39H13.3Q12.4 39 12.4 38.1Z\"/></svg>"
};
    const DEFAULT_FIGURE = { adult: "adult-tall", booster: "child", seat: "toddler" };
    function figure(m) {
      const name = FIGURE[m.icon] ? m.icon : DEFAULT_FIGURE[m.kind] || "adult-tall";
      const tpl = document.createElement("template");
      tpl.innerHTML = FIGURE[name];
      const svg = tpl.content.firstChild;
      svg.dataset.figure = name;
      svg.setAttribute("class", "figure");
      return svg;
    }
    // One toggle per member (or the profile select without members). Defaults to the signed-in user, else the first adult.
    function setMembers(list, userName) {
      if (JSON.stringify(list) === JSON.stringify(members) && partyBox.firstChild) return;
      members = list;
      if (!members.length) {
        partyBox.replaceChildren(h("label", {}, "Travel party", profile));
        syncGo(); syncSummary();
        return;
      }
      const names = members.map((m) => m.name);
      for (const n of [...chosen]) if (!names.includes(n)) chosen.delete(n);
      const first = (userName || "").trim().split(/\s+/)[0].toLowerCase();
      const me = members.find((m) => m.name.toLowerCase() === first) || members.find((m) => m.kind === "adult") || members[0];
      meName = me.name;
      if (!chosen.size) chosen.add(me.name);
      const paints = [];
      const paintAll = () => paints.forEach((f) => f());
      const buttons = members.map((m) => {
        const b = h("button", { type: "button", class: "member", "aria-pressed": "false" },
          figure(m), h("span", { class: "nm" }, m.name));
        paints.push(() => { b.classList.toggle("on", chosen.has(m.name)); b.setAttribute("aria-pressed", String(chosen.has(m.name))); });
        b.addEventListener("click", () => { if (chosen.has(m.name)) chosen.delete(m.name); else chosen.add(m.name); manual = true; hideChip(); paintAll(); syncGo(); save(); });
        return b;
      });
      // "Family": everyone in one tap; tapped again (all selected) it goes back to the signed-in user.
      const fam = h("button", { type: "button", class: "family", "aria-pressed": "false", title: "Everyone" }, svgFrom(GROUP), h("span", { class: "nm" }, "Family"));
      paints.push(() => { const all = members.every((m) => chosen.has(m.name)); fam.classList.toggle("on", all); fam.setAttribute("aria-pressed", String(all)); });
      fam.addEventListener("click", () => {
        const all = members.every((m) => chosen.has(m.name));
        chosen.clear();
        if (all) chosen.add(me.name); else names.forEach((n) => chosen.add(n));
        manual = true; hideChip(); paintAll(); syncGo(); save();
      });
      repaintParty = () => { paintAll(); syncGo(); };
      paintAll();
      partyBox.replaceChildren(h("div", {}, "Travel party"), h("div", { class: "members" }, fam, buttons));
      partyBox.firstChild.style.cssText = "font-size:12px;opacity:.85";
      syncGo();
      save();
    }
    // Destination rules (from the options): a zone or a Google place type picks who travels. Hand changes win until the next destination change.
    let rules = [], manual = false, destTouched = false, chipTimer = null, prevParty = null;
    const chip = h("div", { class: "party-chip", hidden: true }, h("span", {}, "Party set by destination"), h("button", { type: "button", class: "party-undo", textContent: "undo" }));
    function hideChip() { clearTimeout(chipTimer); chip.hidden = true; }
    chip.querySelector("button").addEventListener("click", () => {
      if (!prevParty) return;
      chosen.clear(); prevParty.forEach((n) => chosen.add(n)); prevParty = null; manual = true;
      hideChip(); repaintParty(); save(); // one change
    });
    function matchRule() {
      const c = to.coords || "";
      if (/^zone\./.test(c)) return rules.find((r) => r.key === c);
      return (to.types || []).length ? rules.find((r) => r.key.startsWith("type:") && to.types.includes(r.key.slice(5))) : undefined;
    }
    function applyRules() {
      if (!members.length || manual) return;
      const r = matchRule();
      if (!r) return;
      const target = new Set([meName, ...r.members].filter((n) => members.some((m) => m.name === n)));
      if (![...target].some((n) => members.find((m) => m.name === n).kind === "adult")) { const a = members.find((m) => m.kind === "adult"); if (a) target.add(a.name); }
      if (target.size === chosen.size && [...target].every((n) => chosen.has(n))) return;
      prevParty = new Set(chosen);
      chosen.clear(); target.forEach((n) => chosen.add(n));
      repaintParty();
      chip.hidden = false; clearTimeout(chipTimer); chipTimer = setTimeout(() => { chip.hidden = true; }, 5000);
      save(); // the one change for the auto re-plan
    }
    function onDest() { destTouched = true; manual = false; applyRules(); }
    const err = h("div", { class: "trip-err", role: "alert" });
    const notes = h("div", { class: "trip-notes" });
    const lab = (text, input) => h("label", {}, text, input);

    function store() {
      const one = (f) => ({ t: f.input.value, v: f.coords });
      try {
        localStorage.setItem(FORM_KEY, JSON.stringify({ fields: { origin: one(from), destination: one(to),
          stops: stops.map((st) => one(st.f)) }, when: when.value,
          arrive_by: arriveBy, profile: profile.value, party: [...chosen], ret: { on: retOn, arrive: retArrive, t: returnAt.value }, modes_off: [...modesOff] }));
      } catch (e) { /* storage may be blocked */ }
    }
    // Once a plan is shown, any change to the query plans again after a pause; a newer request supersedes an older one.
    let hasPlan = false, replanTimer = null, seq = 0, onReplan = () => {}, draftId = null; // draftId: the draft of this editing session
    const REPLAN_DELAY_MS = 600;
    function save() {
      store(); syncSummary();
      clearTimeout(replanTimer);
      if (hasPlan) replanTimer = setTimeout(() => run(true), REPLAN_DELAY_MS);
    }

    const addReturn = h("button", { type: "button", class: "add-return" }, strokeIcon(CIRCLE_PLUS, "plus-icon"), "Add return");
    const retDepart = h("button", { type: "button", class: "ret-depart", textContent: "Depart" });
    const retArr = h("button", { type: "button", class: "ret-arrive", textContent: "Arrive by" });
    const retRemove = setAttrs(h("button", { type: "button", class: "stop-remove return-remove", title: "Remove return" }, strokeIcon(CIRCLE_X, "x-icon")), { "aria-label": "Remove return" });
    const returnBox = h("div", { class: "return-box" }, h("div", { class: "return-head" }, h("span", { style: "font-size:12px;opacity:.85" }, "Return"), retRemove),
      h("div", { class: "seg" }, retDepart, retArr), returnAt);
    const syncReturn = () => {
      addReturn.hidden = retOn; returnBox.hidden = !retOn;
      retDepart.classList.toggle("on", !retArrive); retArr.classList.toggle("on", retArrive);
    };
    addReturn.addEventListener("click", () => { retOn = true; syncReturn(); returnAt.focus(); store(); });
    retDepart.addEventListener("click", () => { retArrive = false; syncReturn(); save(); });
    retArr.addEventListener("click", () => { retArrive = true; syncReturn(); save(); });
    retRemove.addEventListener("click", () => { retOn = false; returnAt.value = ""; syncReturn(); save(); }); // one re-plan
    syncReturn();

    const fromHandle = makeHandle(), toHandle = makeHandle();
    const fromRow = railRow("start", from.el, false, fromHandle), toRow = railRow("end", to.el, true, toHandle);
    const rcol = h("div", { class: "rcol" }, fromRow, stopsBox, toRow);
    // Party and modes share one folded row: the selected figures and the mode count; tapping it unfolds both (the state is remembered).
    const foldNow = () => { try { return localStorage.getItem(FOLD_KEY) === "open"; } catch (e) { return false; } };
    const chev = svgFrom('<path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>');
    chev.setAttribute("class", "chev");
    const figs = h("span", { class: "figs" }), sumTxt = h("span", { class: "txt" });
    const pmSum = setAttrs(h("button", { type: "button", class: "pm-sum" }, figs, sumTxt, chev), { "aria-expanded": "false" });
    const pmBody = h("div", { class: "pm-body", hidden: true }, partyBox, modesWrap);
    const pm = h("div", { class: "pm" }, pmSum, chip, pmBody);
    let syncSummaryHook = null;
    function syncSummary() {
      if (syncSummaryHook) syncSummaryHook();
      const on = members.filter((m) => chosen.has(m.name));
      figs.replaceChildren(...on.map(figure));
      const modes = modesOff.size ? `${MODES.length - modesOff.size} of ${MODES.length} modes` : "All modes";
      sumTxt.textContent = (members.length ? partyText(on.map((m) => m.name), members) : profile.selectedOptions[0].textContent) + ` · ${modes}`;
    }
    function setFold(open, remember) {
      pm.classList.toggle("open", open); pmBody.hidden = !open; pmSum.setAttribute("aria-expanded", String(open));
      if (remember) { try { localStorage.setItem(FOLD_KEY, open ? "open" : "closed"); } catch (e) { /* storage may be blocked */ } }
    }
    pmSum.addEventListener("click", () => setFold(pmBody.hidden, true));
    setFold(foldNow(), false);
    syncSummary();
    // Groups with a slim route divider between them: stops, time with return, settings (party and modes), then the button.
    const form = h("form", { class: "trip" },
      h("div", { class: "fgroup stops-group" },
        h("div", { class: "route" }, rcol, h("div", { class: "swapcol" }, swap)),
        h("div", { class: "addrow" }, addStop, peopleBox)),
      divider(),
      h("div", { class: "fgroup time-group" }, h("div", { class: "seg" }, depart, arrive), h("label", {}, when),
        h("div", { class: "return-group" }, addReturn, returnBox)), // the return belongs to the time: no divider, normal row spacing
      divider(),
      h("div", { class: "fgroup settings-group" }, pm, hint),
      go, err, notes);
    formReady = true; paintStops();

    // Reorder rows (From, stops, To) by dragging a handle (pointer events: mouse and touch) or Alt+Up / Alt+Down. The fields keep their
    // position (and with it the rail marker and the map pin kind); their content moves. One drop is one change.
    const rowFields = () => [from, ...stops.map((st) => st.f), to];
    const rowEls = () => [fromRow, ...stops.map((st) => st.el), toRow];
    const rowHandles = () => [fromHandle, ...stops.map((st) => st.handle), toHandle];
    function moveRow(i, j) {
      const fs = rowFields();
      if (i === j || j < 0 || j >= fs.length) return false;
      const sn = fs.map(snap);
      sn.splice(j, 0, sn.splice(i, 1)[0]);
      fs.forEach((f, k) => apply(f, sn[k]));
      if (i === fs.length - 1 || j === fs.length - 1) onDest(); // the destination row changed
      save();
      return true;
    }
    let drag = null;
    function endDrag(commit) {
      if (!drag) return;
      const d = drag; drag = null;
      document.removeEventListener("pointermove", onDragMove, true); document.removeEventListener("pointerup", onDragUp, true);
      document.removeEventListener("pointercancel", onDragCancel, true); document.removeEventListener("keydown", onDragKey, true);
      d.ph.remove();
      for (const el of d.els) { el.style.transform = ""; el.classList.remove("dragging", "shifting"); }
      if (commit) moveRow(d.from, d.to);
    }
    const onDragUp = () => endDrag(true), onDragCancel = () => endDrag(false);
    const onDragKey = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); endDrag(false); } };
    function onDragMove(e) {
      if (!drag || e.pointerId !== drag.id) return;
      const d = drag, dy = e.clientY - d.y0;
      // Target slot: how many of the other rows lie (by centre) above the dragged row's centre.
      const centre = d.rects[d.from].top + d.rects[d.from].height / 2 + dy;
      let to = 0;
      d.rects.forEach((r, k) => { if (k !== d.from && r.top + r.height / 2 < centre) to++; });
      d.to = to;
      const order = d.rects.map((_, k) => k).filter((k) => k !== d.from);
      order.splice(to, 0, d.from);
      let top = d.rects[0].top;
      order.forEach((k) => { // the rows between slide to make a gap, the dashed placeholder marks the slot
        const r = d.rects[k];
        if (k === d.from) { d.ph.style.top = `${top - d.base}px`; d.ph.style.height = `${r.height}px`; }
        else d.els[k].style.transform = `translateY(${top - r.top}px)`;
        top += r.height;
      });
      d.els[d.from].style.transform = `translateY(${dy}px)`;
    }
    function startDrag(e, i) {
      if (drag || (e.button != null && e.button > 0)) return;
      const els = rowEls();
      if (els.length < 3) return;
      e.preventDefault();
      const handle = rowHandles()[i];
      try { handle.setPointerCapture(e.pointerId); } catch (ex) { /* synthetic pointers cannot be captured */ }
      const rects = els.map((el) => el.getBoundingClientRect());
      const base = rcol.getBoundingClientRect().top;
      const ph = h("div", { class: "drag-ph" });
      rcol.append(ph);
      drag = { id: e.pointerId, from: i, to: i, y0: e.clientY, els, rects, base, ph };
      els.forEach((el, k) => { if (k === i) el.classList.add("dragging"); else el.classList.add("shifting"); });
      ph.style.top = `${rects[i].top - base}px`; ph.style.height = `${rects[i].height}px`;
      document.addEventListener("pointermove", onDragMove, true); document.addEventListener("pointerup", onDragUp, true);
      document.addEventListener("pointercancel", onDragCancel, true); document.addEventListener("keydown", onDragKey, true);
    }
    function wireHandle(handle, index) {
      handle.addEventListener("pointerdown", (e) => startDrag(e, index()));
      handle.addEventListener("keydown", (e) => {
        if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
        e.preventDefault();
        const i = index(), j = i + (e.key === "ArrowDown" ? 1 : -1);
        if (moveRow(i, j)) rowHandles()[j].focus();
      });
    }
    wireHandle(fromHandle, () => 0); wireHandle(toHandle, () => stops.length + 1);
    stopWire = (st) => wireHandle(st.handle, () => stops.indexOf(st) + 1);
    stops.forEach((st) => stopWire(st));

    // Place fields do not replan while typing (a half-typed place costs geocoding calls): only a chosen suggestion, a picked map
    // point, swap, or a committed (Enter or blur) text that changed since the last plan does.
    const placeField = (target) => [from, to, ...stops.map((st) => st.f)].find((f) => f.input === target);
    form.addEventListener("input", (e) => {
      if (e.target === to.input && !to.input.value.trim()) draftId = null; // clearing the destination starts a new session
      if (placeField(e.target)) store(); else save();
    });
    form.addEventListener("change", (e) => {
      const f = placeField(e.target);
      if (f && f.input.value === f.committed) store(); else save();
    });
    function serviceData(auto) {
      if (!val(to) || (auto && noAdult())) return null; // an empty From means home
      const data = { destination: val(to), when: serviceTime(when.value), arrive_by: arriveBy };
      if (members.length) data.party = members.map((m) => m.name).filter((n) => chosen.has(n)); else data.profile = profile.value;
      if (val(from)) data.origin = val(from);
      if (draftId) data.draft_id = draftId;
      const via = stops.filter((st) => val(st.f));
      if (via.length) { data.via = via.map((st) => val(st.f)); }
      if (retOn && returnAt.value) data[retArrive ? "return_at" : "return_leave_at"] = serviceTime(returnAt.value); // never both
      if (modesOff.size) data.exclude = MODES.map(([id]) => id).filter((id) => modesOff.has(id));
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
        if (res && res.draft_id) draftId = res.draft_id;
      } catch (ex) {
        if (mine === seq) err.textContent = errorText(ex); // the inputs stay as they are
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
    // The summary row has a chevron; the one line (places, time, party) shows expanded and collapsed alike. A click is the user's choice and stays
    // while a route is open; with no route the form starts expanded again.
    const tsumChev = svgFrom('<path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>');
    const tsumLine = h("span", { class: "tsum-line" });
    const tsum = h("summary", {}, tsumLine, tsumChev);
    const details = h("details", { class: "trip", open: true }, tsum, form);
    let userFold = null;
    tsum.addEventListener("click", () => { userFold = details.open ? "closed" : "open"; });
    function syncLine() {
      const place = (f) => f.input.value.trim() || f.input.placeholder || "";
      const [d, t] = (when.value || "").split("T");
      const day = d ? new Date(`${d}T12:00:00`).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "2-digit" }) : "";
      const on = members.filter((m) => chosen.has(m.name));
      const who = members.length ? partyText(on.map((m) => m.name), members) : profile.selectedOptions[0].textContent;
      tsumLine.textContent = [`${place(from)} → ${place(to)}`, day ? `${day} ${t || ""}`.trim() : "", who].filter(Boolean).join(" · ");
    }
    form.addEventListener("input", syncLine);
    form.addEventListener("change", syncLine);
    syncSummaryHook = syncLine;
    syncLine();
    return {
      el: details,
      setMembers,
      // A point picked on the map shows as "Map point" but sends its coordinates; typing replaces it.
      setPoint(kind, lat, lon, value, label) {
        const f = [from, to, ...stops.map((st) => st.f)].find((x) => x.kind === kind);
        if (!f) return false;
        // A zone keeps its entity id as the sent value and its name as the text; a map point sends its coordinates.
        f.coords = value || `${lat.toFixed(5)},${lon.toFixed(5)}`; f.pinned = !value; f.committed = label || "Map point"; f.types = null;
        f.input.value = label || "Map point";
        if (f === to) onDest();
        save();
        return true;
      },
      // A clicked map place fills the first empty field (To, a stop, From), else replaces To, and plans at once.
      fillPlace(id, label, types) {
        const empty = (f) => !val(f);
        const target = empty(to) ? to : (stops.find((st) => empty(st.f)) || {}).f || (empty(from) ? from : to);
        target.close(); target.input.value = label; target.committed = label; target.coords = `place:${id}`; target.pinned = false; target.types = Array.isArray(types) ? types : null;
        map.clearPin(target.kind);
        if (target === to) onDest();
        if (hasPlan) { save(); return; }
        store();
        if (val(to)) { clearTimeout(replanTimer); run(false); }
      },
      setZones(zones) { zoneList = zones; },
      setPeople,
      setRules(list) { const changed = JSON.stringify(list) !== JSON.stringify(rules); rules = list || []; if (changed && destTouched) applyRules(); },
      canAddStop: () => stops.length < MAX_STOPS,
      addStop() { const st = newStop(); paintStops(); return st ? st.f.kind : null; },
      onReplan(fn) { onReplan = fn; },
      setDraft(id) { draftId = id; },
      draftId: () => draftId,
      show(plan) {
        hasPlan = !!plan;
        if (!plan) userFold = null; // no route: expanded again
        details.open = userFold ? userFold === "open" : !(plan && matchMedia("(max-width: 800px)").matches);
        syncLine();
      },
    };
  }

  // Standalone Cambio booking: check availability, then book or cancel; the service is only called after the second click.
  function cambioForm(opts) {
    let stations = [], home = null, props = [], note = null, bookErr = null, bookings = null;
    const booked = new Map(); // proposal id -> booking id
    let busy = false;
    const station = h("select", { class: "cb-station", ariaLabel: "Station" });
    const klass = h("select", { class: "cb-class", ariaLabel: "Vehicle class" });
    const start = new Date(Math.ceil(Date.now() / 900000) * 900000);
    const begin = h("input", { type: "datetime-local", class: "cb-begin", value: localInput(start) });
    const end = h("input", { type: "datetime-local", class: "cb-end", value: localInput(new Date(start.getTime() + 3 * 3600000)) });
    const check = h("button", { type: "button", class: "cb-check primary", textContent: "Check availability" });
    const msg = h("div", { class: "err", hidden: true });
    const results = h("div", {});
    const bookingsBox = h("div", {});
    const el = h("details", { class: "cambio" }, h("summary", {}, "Cambio"),
      h("label", {}, "Station", station), h("label", {}, "Vehicle class", klass),
      h("label", {}, "From", begin), h("label", {}, "Until", end), check, msg, results,
      h("h3", {}, "Upcoming bookings"), bookingsBox);
    const say = (t) => { msg.textContent = t || ""; msg.hidden = !t; };
    const span = (b, e) => `${dateShort(b)} ${time(b)}–${time(e)}`;
    function fillClasses() {
      const st = stations.find((x) => x.id === station.value);
      klass.replaceChildren(...((st && st.classes) || []).filter((c) => c.id).map((c) => h("option", { value: c.id, textContent: c.name })));
    }
    station.addEventListener("change", fillClasses);
    function drawStations() {
      const d = (s) => (home ? haversineKm(home, [s.lat, s.lon]) : 0);
      const list = [...stations].sort((a, b) => d(a) - d(b) || a.name.localeCompare(b.name));
      const sig = list.map((s) => s.id).join("|");
      if (sig === station.dataset.sig) return;
      station.dataset.sig = sig;
      const keep = station.value;
      station.replaceChildren(...list.map((s) => h("option", { value: s.id, textContent: s.name })));
      if (list.some((s) => s.id === keep)) station.value = keep;
      fillClasses();
    }
    function drawProposals() {
      results.replaceChildren(...props.map((p) => {
        const row = h("div", { class: "cb-item cb-prop" });
        const off = p.requested_station === false || p.requested_class === false || p.requested_period === false;
        row.append(h("b", {}, p.station_name || ""), h("div", {}, p.class_name || ""), h("div", {}, span(p.begin, p.end)),
          off ? h("div", { class: "cb-note" }, "Differs from your request") : null);
        if (booked.has(p.id)) { row.append(h("div", { class: "booked" }, `Booked (booking ${booked.get(p.id)})`)); return row; }
        const book = h("button", { type: "button", class: "cb-book", textContent: "Book" });
        if (p.range_required) { // no range input here: an e-car is booked in the Cambio app
          book.disabled = true;
          row.append(book, h("div", { class: "cb-note" }, "Needs a projected range (electric car), book it in the Cambio app"));
        } else {
          book.addEventListener("click", () => confirmStep(row, p));
          row.append(book);
        }
        return row;
      }), note ? h("div", { class: "err" }, note) : null, bookErr ? h("div", { class: "book-err" }, bookErr) : null);
    }
    function confirmStep(row, p) {
      const yes = h("button", { type: "button", class: "confirm-book-yes danger", textContent: "Confirm booking" });
      const no = h("button", { type: "button", class: "confirm-book-no", textContent: "Cancel" });
      no.addEventListener("click", drawProposals);
      yes.addEventListener("click", async () => {
        if (busy) return; // no double booking
        busy = true; yes.disabled = true; no.disabled = true; bookErr = null;
        try {
          const res = await opts.bookCambio(p.id);
          const b = (res && res.response && res.response.booking) || {};
          booked.set(p.id, b.id || "?");
          refreshBookings();
        } catch (e) {
          bookErr = `Could not book: ${errorText(e)}. The proposal may have expired, check again.`;
        } finally { busy = false; drawProposals(); }
      });
      row.replaceChildren(h("div", { class: "confirm-book" }, h("b", {}, p.station_name || ""), h("div", {}, p.class_name || ""), h("div", {}, span(p.begin, p.end))),
        h("div", { class: "fb-actions" }, yes, no));
    }
    function drawBookings() {
      if (!bookings) return;
      bookingsBox.replaceChildren(...(bookings.length ? bookings.map((b) => {
        const row = h("div", { class: "cb-item cb-booking" }, h("b", {}, b.station || ""), h("div", {}, `${b.class || ""}${b.vehicle ? ` (${b.vehicle})` : ""}`), h("div", {}, span(b.begin, b.end)));
        const cancel = h("button", { type: "button", class: "cb-cancel", textContent: "Cancel booking" });
        cancel.addEventListener("click", () => {
          const yes = h("button", { type: "button", class: "cb-cancel-yes danger", textContent: "Confirm cancellation" });
          const no = h("button", { type: "button", class: "cb-cancel-no", textContent: "Keep" });
          no.addEventListener("click", drawBookings);
          yes.addEventListener("click", async () => {
            if (yes.disabled) return;
            yes.disabled = true; no.disabled = true;
            try { await opts.cancelCambio(b.id); await refreshBookings(); } catch (e) { drawBookings(); bookingsBox.prepend(h("div", { class: "book-err" }, `Could not cancel: ${errorText(e)}`)); }
          });
          cancel.replaceWith(h("div", { class: "fb-actions" }, yes, no));
        });
        row.append(cancel);
        return row;
      }) : [h("div", { class: "from" }, "No upcoming bookings")]));
    }
    async function refreshBookings() {
      try { bookings = (await opts.cambioBookings()).filter((b) => !b.cancelled); drawBookings(); } catch (e) { bookingsBox.replaceChildren(h("div", { class: "err" }, errorText(e))); }
    }
    el.addEventListener("toggle", () => { if (el.open) refreshBookings(); });
    check.addEventListener("click", async () => {
      say(""); props = []; note = null; bookErr = null;
      if (!station.value || !klass.value || !begin.value || !end.value) { say("Choose a station, a class and both times"); drawProposals(); return; }
      check.disabled = true;
      try {
        props = (await opts.cambioAvailability({ station_id: station.value, vehicle_class: klass.value, begin: serviceTime(begin.value), end: serviceTime(end.value) })).proposals || [];
        if (!props.length) note = "No car is free for that request";
      } catch (e) { say(errorText(e)); } finally { check.disabled = false; }
      drawProposals();
    });
    return {
      el,
      setStations(list) { stations = list || []; drawStations(); },
      setHome(pos) { home = pos; drawStations(); },
    };
  }

  // lib is Leaflet's L (default) or google.maps with opts.provider === "google".
  function mount(host, lib, opts) {
    opts = opts || {};
    host.append(h("style", {}, CSS));
    const mapEl = h("div", { class: "map" });
    const side = h("div", { class: "side" });
    const trip = opts.planTrip ? tripForm(opts.planTrip, { setPin: (k, a, o) => view.setPin(k, a, o), clearPin: (k) => view.clearPin(k) },
      opts.suggest) : null;
    if (trip) trip.setMembers([], null); // the select until map data says otherwise
    const list = h("div", {});
    const savedBox = opts.listSaved ? h("details", { class: "saved" }, h("summary", {}, "Routes")) : null;
    const savedList = h("div", {});
    if (savedBox) savedBox.append(savedList);
    const cambio = opts.cambioAvailability ? cambioForm(opts) : null;
    side.append(...(trip ? [trip.el] : []), ...(cambio ? [cambio.el] : []), ...(savedBox ? [savedBox] : []), list);
    const menu = h("div", { class: "map-menu", hidden: true });
    host.append(h("div", { class: opts.dark ? "hm dark" : "hm" }, mapEl, menu, side));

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
    // Right-click (desktop) or a 500 ms long-press (touch) on the map: directions from or to that point, or a stop.
    // Choosing fills the field like a typed place and counts as a commit for the auto re-plan.
    const closeMenu = () => { menu.hidden = true; };
    function openMenu(lat, lon, cx, cy, zone) {
      const root = menu.parentNode.getBoundingClientRect(), m = mapEl.getBoundingClientRect();
      if (cx == null || cy == null) { cx = m.left + m.width / 2; cy = m.top + m.height / 2; }
      const use = (kind) => {
        closeMenu();
        const k = kind === "stop" ? trip.addStop() : kind;
        if (!k) return;
        if (zone) trip.setPoint(k, lat, lon, zone.id, zone.name);
        else if (trip.setPoint(k, lat, lon)) view.setPin(k, lat, lon);
      };
      const item = (cls, text, kind) => h("button", { type: "button", class: cls, textContent: text, onclick: () => use(kind) });
      menu.replaceChildren(item("menu-from", "Directions from here", "start"), item("menu-to", "Directions to here", "end"),
        trip.canAddStop() ? item("menu-stop", "Add as stop", "stop") : null);
      menu.hidden = false;
      menu.style.left = `${Math.max(0, Math.min(cx - root.left, root.width - 190))}px`;
      menu.style.top = `${Math.max(0, Math.min(cy - root.top, root.height - 140))}px`;
    }
    // hass.states -> shortcuts to the other people: only with GPS, a user, and more than 300 m from the current user.
    const setHass = (hass) => {
      const hs = hass && hass.states && hass.states["zone.home"], ha = hs && hs.attributes;
      if (cambio) cambio.setHome(ha && ha.latitude != null && ha.longitude != null ? [Number(ha.latitude), Number(ha.longitude)] : null);
      if (!trip) return;
      const st = (hass && hass.states) || {}, uid = hass && hass.user && hass.user.id;
      const pos = (s) => (s && s.attributes && s.attributes.latitude != null && s.attributes.longitude != null ? [Number(s.attributes.latitude), Number(s.attributes.longitude)] : null);
      const people = Object.entries(st).filter(([id]) => id.startsWith("person."));
      const me = uid && people.find(([, s]) => s.attributes && s.attributes.user_id === uid);
      const mine = me && pos(me[1]);
      const out = [];
      if (mine) for (const [id, s] of people) {
        const there = pos(s), name = (s.attributes && s.attributes.friendly_name) || id.slice(7);
        if (id === me[0] || !there || !s.attributes.user_id || s.state === "unknown" || s.state === "unavailable") continue;
        const km = haversineKm(mine, there);
        if (km * 1000 <= 300) continue;
        const where = s.state === "home" ? "Home" : s.state !== "not_home" ? s.state : `${km.toFixed(1)} km`;
        out.push({ id, name, first: name.trim().split(/\s+/)[0], where });
      }
      const sig = JSON.stringify(out);
      if (sig !== peopleSig) { peopleSig = sig; trip.setPeople(out); }
    };
    let peopleSig = null;
    const showZones = (zones) => { if (trip) trip.setZones(zones || []); view.setZones(zones || [], (z, cx, cy) => { if (trip) openMenu(z.lat, z.lon, cx, cy, z); }); };
    if (trip && view.onPoi) {
      view.onPoi(async (id) => {
        let label = "Place", types = null;
        try { const info = (opts.placeLabel && (await opts.placeLabel(id))) || {}; label = info.label || label; types = info.types || null; } catch (e) { /* the id still works */ }
        trip.fillPlace(id, label, types);
      });
    }
    if (trip) {
      view.onContext(openMenu);
      let press = null;
      const cancel = () => { if (press) { clearTimeout(press.t); press = null; } };
      mapEl.addEventListener("pointerdown", (e) => {
        if (e.pointerType !== "touch") return;
        cancel();
        press = { x: e.clientX, y: e.clientY, t: setTimeout(() => {
          const p = view.at(press.x, press.y);
          const { x, y } = press;
          press = null;
          if (p) openMenu(p[0], p[1], x, y);
        }, 500) };
      });
      mapEl.addEventListener("pointermove", (e) => { if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 10) cancel(); });
      for (const ev of ["pointerup", "pointercancel"]) mapEl.addEventListener(ev, cancel);
      document.addEventListener("pointerdown", (e) => { if (!menu.hidden && !menu.contains(e.composedPath()[0])) closeMenu(); });
      document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });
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
      const notes = h("div", {}, saved.map(feedbackNote));
      const form = h("div", { class: "fb-form" });
      const stop = (e) => e.stopPropagation(); // do not select the option
      notes.addEventListener("click", stop);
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
          err.textContent = `Could not save: ${errorText(e)}`;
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
      const controls = h("div", { class: "fb-controls" }, open, form);
      controls.addEventListener("click", stop);
      return { controls, notes }; // controls sit in the button row of the open card; saved comments stay visible when folded
    }

    // "Pick up" after a long-distance or regional train ride that has more legs after it: the rest of the trip becomes one car leg
    // (the backend estimates the drive). Reset brings the original legs back.
    function pickUp(opt, idx) {
      const leg = opt.legs[idx];
      if (!opts.editLegs || !leg || opt.speculative || !["long_distance", "regional_rail"].includes(leg.category) || idx >= opt.legs.length - 1
        || opt.legs.slice(idx + 1).every((l) => l.edited)) return null; // nothing left to replace once the rest is an edited leg
      const err = h("span", { class: "pickup-err fb-err" });
      const b = h("button", { type: "button", class: "pickup", title: `Picked up at ${leg.to_place.name}` }, "Pick up");
      b.addEventListener("click", async (e) => {
        e.stopPropagation();
        if (b.disabled) return;
        b.disabled = true; err.textContent = "";
        try { await opts.editLegs({ option_id: opt.id, first_leg: idx + 1, last_leg: opt.legs.length - 1, action: "replace", mode: "car", label: "Pick up" }); }
        catch (x) { err.textContent = errorText(x); b.disabled = false; }
      });
      return h("div", { class: "pickup-row" }, b, err);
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
          : h("span", { class: `chip ${leg.category}` }, ...icons(opt, leg, locked.has(leg)), chipMins(leg));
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
      return main.edited ? editedName(main) : carLabel(opt, main) ? `${carLabel(opt, main)} · ${km(main.distance_m)}` : `${main.category === "car" ? "Drive" : bikeName(main)} · ${km(main.distance_m)}`;
    }

    // The collapsed card as a journey: a rail with a dot at the start, every change point and the destination (the place as its own
    // row, with the time), and between them one row per leg: icon, line badge (transit), short text, duration.
    function legList(opt) {
      const ul = h("ul", { class: "legs" });
      const fate = bikeFate(opt), locked = lockedBikes(opt);
      const NEUTRAL = "var(--neutral)";
      const railColor = (leg) => (leg && isTransit(leg) ? legColor(leg) : NEUTRAL);
      const shown = opt.legs.map((leg, idx) => ({ leg, idx })).filter(({ leg }) => !shortWalk(leg));
      const stop = (name, when, prev, next) => {
        const li = h("li", { class: "lstop" }, h("span", { class: "lrail" }), h("div", { class: "lbody" },
          h("span", { class: "lname", title: name }, name), h("span", { class: "ltime" }, when ? time(when) : "")));
        if (prev) li.style.setProperty("--up", railColor(prev));
        if (next) li.style.setProperty("--down", railColor(next));
        ul.append(li);
      };
      shown.forEach(({ leg, idx }, n) => {
        const prev = n ? shown[n - 1].leg : null;
        if (leg.category !== "stay" && !(prev && prev.category === "stay")) {
          stop(prev ? prev.to_place.name : leg.from_place.name, prev && !isTransit(leg) ? prev.end : leg.start, prev, leg);
        }
        const to = `to ${leg.to_place.name}`;
        // The place names are in the stop rows, so the text is short. The title keeps the full text.
        const [main, took, full] = isTransit(leg) ? [leg.headsign ? `→ ${leg.headsign}` : "", dur(leg.duration_s), to]
          : leg.category === "stay" ? [`Stop at ${leg.from_place.name}`, leg.duration_s >= 60 ? dur(leg.duration_s) : "", ""]
          : leg.edited ? [editedName(leg), dur(leg.duration_s), ""]
          : carLabel(opt, leg) ? [carLabel(opt, leg), dur(leg.duration_s), ""]
          : leg.category === "walk" ? [`Walk ${km(leg.distance_m)}`, dur(leg.duration_s), to]
          : isStadtrad(leg) ? [`StadtRAD ${leg.from_place.name} → ${leg.to_place.name}`, dur(leg.duration_s), ""] // both docks; distance in the tooltip
          : [`${leg.category === "car" ? "Drive" : bikeName(leg)} ${km(leg.distance_m)}`, dur(leg.duration_s), to];
        const ic = icons(opt, leg, locked.has(leg));
        const mark = h("span", { class: `licon ${leg.category}${ic.length > 1 ? " two" : ""}`, title: locked.has(leg) ? bikeText(locked.get(leg)) : "" }, ...ic);
        if (isTransit(leg)) mark.style.color = legColor(leg);
        const line = isTransit(leg) && leg.line
          ? h("span", { class: `lline${leg.route_color ? " fill" : ""}`, style: `--lc:${legColor(leg)};--lt:${legTextColor(leg)}` }, leg.line) : null;
        const title = [main, full].filter(Boolean).join(" ");
        ul.append(h("li", { class: `lleg ${leg.category}`, style: `--lc:${railColor(leg)}` }, h("span", { class: "lrail" }), h("div", { class: "lbody" },
          h("div", { class: "lrow" }, mark, line, h("span", { class: "ltext", title: isStadtrad(leg) ? `${main} · ${km(leg.distance_m)} · ${took}` : `${title} · ${took}` }, main),
            h("span", { class: "ldur" }, took), leg.edited ? h("span", { class: "pencil" }, svgIcon(PENCIL)) : null, idx === opt.hmPick ? modePick(opt) : null),
          fate.has(leg) ? bikeNote(fate.get(leg)) : null, pickUp(opt, idx))));
        const sr = opt.stadtrad_for_second_adult; // the second adult's StadtRAD ride, one bullet in the style of other StadtRAD rides
        if (sr && twoBikes(opt, leg) && !opt.legs.slice(0, idx).some((l) => twoBikes(opt, l))) {
          const text = `StadtRAD ${sr.from} → ${sr.to}`;
          ul.append(h("li", { class: "lleg second-adult bike", style: "--lc:var(--neutral)" }, h("span", { class: "lrail" }), h("div", { class: "lbody" }, h("div", { class: "lrow" },
            h("span", { class: "licon bike", title: "StadtRAD" }, icon({ category: "bike", bike_kind: "stadtrad" }, false)),
            h("span", { class: "ltext", title: text }, text), h("span", { class: "ldur" }, "")))));
        }
        const next = shown[n + 1];
        if (!next && leg.category !== "stay") stop(leg.to_place.name, leg.end, leg, null);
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
    // A car leg of a speculative ("Pick up?") or rental option shows its label with the car icon, without the pencil.
    const carLabel = (opt, leg) => (leg.category === "car" && !leg.edited && (leg.label || (opt.rental ? `Rental car · ${opt.rental.name}` : null))) || null;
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
        } else if (carLabel(opt, leg)) {
          what = [`${carLabel(opt, leg)} · ${dur(leg.duration_s)}`];
        } else {
          const label = leg.category === "walk" ? "Walk" : leg.category === "car" ? "Drive" : bikeName(leg);
          what = [isStadtrad(leg) ? `StadtRAD ${leg.from_place.name} → ${leg.to_place.name} · ${dur(leg.duration_s)}` : `${label} ${km(leg.distance_m)} · ${dur(leg.duration_s)}`];
        }
        if (locked.has(leg) || isStadtrad(leg) || isCargo(leg) || leg.category === "stay") { // the ride's own icon in the timeline too
          what.unshift(h("span", { class: "modeicon", title: locked.has(leg) ? bikeText(locked.get(leg)) : isStadtrad(leg) ? "StadtRAD" : "" }, ...icons(opt, leg, locked.has(leg))), " ");
        }
        const nav = leg.category === "stay" ? null : navigateUrl(leg);
        if (nav) what.push(h("a", { class: "nav-leg", href: nav, target: "_blank", rel: "noopener", title: "Navigate this leg in Google Maps", "aria-label": "Navigate this leg in Google Maps",
          onclick: (e) => e.stopPropagation() }, svgIcon(NAVIGATE)));
        if (idx === opt.hmPick) what.push(modePick(opt));
        if (fate.has(leg)) what.unshift(bikeNote(fate.get(leg)));
        const conn = h("div", { class: `conn ${leg.category === "walk" ? "walk" : ""}${editing && editing.id === opt.id ? " selectable" : ""}${inRange ? " sel" : ""}`, style: `--lc:${legColor(leg)}` },
          h("span", {}), h("span", { class: "rail" }), h("div", { class: "what", title: isStadtrad(leg) ? `${km(leg.distance_m)}` : "" }, what));
        if (editing && editing.id === opt.id) conn.addEventListener("click", (e) => { e.stopPropagation(); tapLeg(opt.id, idx); });
        steps.append(conn);
        const pu = pickUp(opt, idx);
        if (pu) steps.append(pu); // at the arrival stop of the ride
      });
      const last = opt.legs[opt.legs.length - 1];
      steps.append(place(last.end, last.to_place.name, last, "end"));
      return steps;
    }

    function drawList(data) {
      list.replaceChildren();
      if (trip) list.append(divider());
      const head = h("div", { class: "list-head" }, h("h2", {}, "Trip options"), spinner);
      const rid = data.plan && (data.plan.saved_id || data.plan.draft_id);
      if (opts.discardPlan && rid) head.append(discardUi(data.plan));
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
        `${plan.origin.name} to ${plan.destination.name}` + (plan.party ? ` (${partyText(plan.party, partyMembers)})` : plan.profile ? ` (${plan.profile})` : "")));
      if (!plan.options.length) { // a real failure; the notes (kept for the agent) only go into the tooltip
        list.append(h("div", { class: "meta no-trip", title: (plan.notes || []).join("\n") }, "No trip found"));
        return;
      }
      cardPaint.clear();
      // Options keep the server's order. Extras (speculative, rental) in the trailing run get the "Also possible" divider;
      // an extra further up (it arrives earlier than the normal options) has no divider but an "Extra" badge.
      const isExtra = (o) => !!(o.speculative || o.rental);
      let trail = plan.options.length;
      while (trail > 0 && isExtra(plan.options[trail - 1])) trail--;
      plan.options.forEach((raw, i) => {
        if (i === trail && trail > 0) list.append(h("div", { class: "also-possible" }, "Also possible"));
        const fb = opts.postFeedback ? feedbackUi(raw, (data.feedback || []).filter((f) => f.option_id === raw.id).reverse()) : null;
        const book = bookingUi(raw);
        const el = h("div", { class: "opt" });
        const paint = () => { // classes (selected, open) stay on the card
          const opt = effective(raw);
          el.replaceChildren(...[
            h("div", { class: "head" }, h("span", { class: "times" }, `${time(opt.start)} – ${time(opt.end)}`),
              h("span", { class: "total" }, isExtra(raw) && i < trail ? h("span", { class: "extra-badge" }, "Extra") : null, dur(opt.duration_s))),
            chipRow(opt),
            h("div", { class: "from" }, fromLine(opt),
              opt.bike_parking && opt.bike_parking.bookable_daily ? h("span", { class: "pbadge", title: "Secured bike parking, bookable daily" }, "P") : null),
            opt.strategy === "car_share" && plan.cambio_return_at ? h("div", { class: "from booking" }, `Cambio booking until ${timeOn(plan.cambio_return_at, opt.start)}`) : null,
            book,
            legList(opt),
            (opt.violations || []).map((r) => h("span", { class: "badge v" }, r.message)),
            (opt.warnings || []).map((r) => h("span", { class: "badge w" }, r.message)),
            h("div", { class: "detail" }, stepList(opt), dbBookLink(raw, plan),
              h("div", { class: "opt-actions" }, editUi(raw), saveTrip(raw, plan), fb ? fb.controls : null)),
            fb ? fb.notes : null].flat().filter((x) => x != null)); // replaceChildren would print null and arrays as text
        };
        cardPaint.set(raw.id, paint);
        paint();
        el.addEventListener("click", () => select(i));
        list.append(el);
      });
    }

    // Link to the bahn.de search for the DB train part; bahn.de books for adults here, children are added there.
    function dbBookLink(raw, plan) {
      const b = raw.db_booking;
      if (!b || !/^https:\/\/www\.bahn\.de\//.test(b.url)) return null;
      const kids = plan.party ? plan.party.some((n) => { const m = partyMembers.find((x) => x.name === n); return m && m.kind !== "adult"; })
        : ["adult_child", "adult_two_children", "family"].includes(plan.profile);
      const a = h("a", { class: "db-book", href: b.url, target: "_blank", rel: "noopener noreferrer", textContent: "Book on bahn.de" });
      a.addEventListener("click", (e) => e.stopPropagation());
      return h("div", { class: "db-book-row" }, a, kids ? h("div", { class: "db-book-hint" }, "Children: add them on bahn.de") : null);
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
          await opts.savePlan({ option_id: raw.id, ...(plan.saved_id ? { id: plan.saved_id } : {}), ...(plan.draft_id ? { draft_id: plan.draft_id } : {}) });
          b.textContent = "Saved";
          setTimeout(() => { b.textContent = "Save trip"; }, 1500);
          if (savedBox && savedBox.open) refreshSaved();
        } catch (x) { err.textContent = errorText(x); }
        finally { b.disabled = false; }
      });
      return h("div", { class: "save-row" }, b, err);
    }

    // Discard the current route (a draft or an opened planned trip) with an inline confirmation.
    function discardUi(plan) {
      const box = h("span", { class: "discard-row" });
      const err = h("span", { class: "fb-err" });
      const paint = () => box.replaceChildren(h("button", { type: "button", class: "discard-plan", textContent: "Discard", onclick: (e) => { e.stopPropagation(); ask(); } }), err);
      const ask = () => box.replaceChildren(h("span", { class: "discard-ask" }, "Discard?"),
        h("button", { type: "button", class: "discard-yes danger", textContent: "Yes", onclick: async () => {
          try {
            const res = await opts.discardPlan(plan.saved_id ? { id: plan.saved_id } : { draft_id: plan.draft_id });
            if (res && res.already_gone) api.update({ ...lastData, plan: null }); // the store no longer has it: same result as a discard
            if (trip) trip.setDraft(null);
            if (savedBox && savedBox.open) refreshSaved();
          } catch (x) { err.textContent = errorText(x); paint(); }
        } }),
        h("button", { type: "button", class: "discard-no", textContent: "No", onclick: paint }));
      paint();
      return box;
    }

    // Saved plans: collapsed under the form, loaded when it is opened.
    async function refreshSaved() {
      let plans;
      try { plans = await opts.listSaved(); } catch (x) { savedList.replaceChildren(h("div", { class: "fb-err" }, errorText(x))); return; }
      const group = (title, status) => {
        const rows = plans.filter((r) => (r.status || "planned") === status)
          .sort((a, b) => String(b.updated_at || b.created_at).localeCompare(String(a.updated_at || a.created_at))); // newest first
        return h("div", { class: `route-group ${status}` }, h("div", { class: "group-title" }, title),
          ...(rows.length ? rows.map(savedItem) : [h("div", { class: "meta" }, "Nothing here yet.")]));
      };
      savedList.replaceChildren(group("Planned", "planned"), group("Drafts", "draft"));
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
    // Open a planned trip (its chosen option selected) or a draft (all options); the Open button and ?route= links share this.
    async function openSaved(id) {
      freshOpen = true;
      if (trip) trip.setDraft(null); // an opened route is not the form's draft
      try { await opts.openPlan({ id }); } finally { freshOpen = false; }
    }
    function savedItem(rec) {
      const item = h("div", { class: `saved-item ${rec.status || "planned"}` });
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
      const isDraft = rec.status === "draft";
      const actions = h("div", { class: "fb-actions" });
      const run = async (fn) => { try { await fn(); } catch (x) { err.textContent = errorText(x); paint(); } };
      const paint = () => actions.replaceChildren(
        h("button", { type: "button", class: "saved-open", textContent: "Open", onclick: () => run(() => openSaved(rec.id)) }),
        isDraft ? null : h("button", { type: "button", class: "saved-calendar", textContent: "Add to calendar", onclick: () => window.open(calendarUrl(rec), "_blank", "noopener") }),
        h("button", { type: "button", class: "saved-delete", textContent: "Discard", onclick: () => { err.textContent = ""; ask(); } }));
      const ask = () => actions.replaceChildren(
        h("span", { class: "saved-ask" }, "Discard?"),
        h("button", { type: "button", class: "saved-delete-yes danger", textContent: "Yes", onclick: () => run(async () => { await opts.deletePlan({ id: rec.id }); if (trip && trip.draftId() === rec.id) trip.setDraft(null); await refreshSaved(); }) }),
        h("button", { type: "button", class: "saved-delete-no", textContent: "No", onclick: paint }));
      paint();
      item.addEventListener("click", (e) => { if (!e.target.closest("button, a")) run(() => openSaved(rec.id)); }); // tapping the row opens it
      const when = isDraft ? `${rec.options} option${rec.options === 1 ? "" : "s"} · updated ${time(rec.updated_at || rec.created_at)}` : `${dateShort(rec.created_at)} ${time(rec.created_at)}`;
      item.append(h("div", { class: "name" }, rec.name), h("div", { class: "when" }, when), isDraft ? null : chips, actions, err);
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
        try { await fn(); editing = null; } catch (x) { if (editing) editing.err = errorText(x); else err.textContent = errorText(x); }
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
            show(`Could not book: ${errorText(e)}. Plan again, the proposal may have expired.`);
          } finally { busy = false; }
        });
        box.replaceChildren(
          h("div", { class: "confirm-book" }, h("b", {}, a.station || ""), h("div", {}, a.class || ""), h("div", {}, span(a.begin, a.end))),
          h("div", { class: "fb-actions" }, yes, no));
      }
      show();
      return box;
    }

    let lastData = { plan: null };
    const api = {
      map: view.map,
      select,
      // Deep link: open a route by id; an id the service does not know shows its error and leaves the form as it is.
      async openRoute(id) {
        try { await openSaved(id); } catch (x) { list.append(h("div", { class: "err route-link-err" }, errorText(x))); return false; }
        return true;
      },
      setZones: showZones,
      setHass,
      // A plan made elsewhere only changes this list.
      refreshRoutes() { if (savedBox && savedBox.open) return refreshSaved(); },
      update(data) {
        if (savedBox) { // no route open: the list is the start screen; an opened or new route folds it
          if (!data.plan) { if (!savedBox.open) savedBox.open = true; else if (!lastData.plan) refreshSaved(); }
          else if (!lastData.plan) savedBox.open = false;
        }
        lastData = data;
        if (cambio) cambio.setStations(data.cambio);
        currentPlan = data.plan;
        partyMembers = data.party_members || [];
        const sig = data.plan ? data.plan.options.map((o) => o.id).join("|") : "";
        if (sig !== planSig) { walkChoice.clear(); planSig = sig; }
        const keep = !freshOpen && selected != null && planOptions[selected] ? { id: planOptions[selected].id, open: !!list.querySelector(".opt.open") } : null;
        if (editing && !(data.plan && data.plan.options.some((o) => o.id === editing.id))) editing = null;
        drawPlan(data.plan);
        drawList(data);
        if (trip) { trip.setMembers(data.party_members || [], opts.userName); trip.setRules(data.party_rules || []); trip.show(data.plan); }
        selected = null;
        if (data.plan && data.plan.options.length) { // the first option is shown in colour, folded; after an edit the same option stays selected and open
          const want = freshOpen ? data.plan.selected_option_id : keep && keep.id;
          const at = want ? data.plan.options.findIndex((o) => o.id === want) : -1;
          select(at >= 0 ? at : 0, false);
          if (at >= 0 && keep && keep.open) list.querySelectorAll(".opt")[at].classList.add("open");
          view.fitTrip();
        }
      },
    };
    return api;
  }

  root.HmMap = { mount, errorText };
})(globalThis);
