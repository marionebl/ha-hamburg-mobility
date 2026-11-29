// Minimal google.maps stand-in that records overlays and click handlers.
(() => {
  const log = (window.__g = { markers: [], lines: [] });
  class Evt { addListener(ev, fn) { (this.h ||= {})[ev] = fn; } }
  class Map extends Evt { constructor(el) { super(); log.map = this; el.style.background = "#cfe8cf";
    this.controls = new Proxy({}, { get: () => ({ push: (c) => el.append(c) }) }); }
    fitBounds() {} }
  class Marker extends Evt { constructor(o) { super(); this.o = o; log.markers.push(this); }
    setMap(m) { this.m = m; } setVisible(v) { this.o.visible = v; } }
  class Polyline extends Evt { constructor(o) { super(); this.o = o; log.lines.push(this); }
    setMap(m) { this.m = m; } setOptions(o) { Object.assign(this.o, o); }
    getPath() { return { forEach: (f) => this.o.path.forEach(f) }; } }
  class OverlayView { setMap(m) { this.m = m; if (m && this.onAdd) { this.onAdd(); if (this.draw) this.draw(); } else if (!m && this.onRemove) this.onRemove(); }
    getPanes() { return { overlayMouseTarget: log.pane ||= document.querySelector(".map").appendChild(document.createElement("div")) }; }
    getProjection() { return { fromContainerPixelToLatLng: (p) => ({ lat: () => 50 + p.y / 1000, lng: () => 9 + p.x / 1000 }),
                               fromLatLngToDivPixel: (l) => ({ x: (l.lng - 9.9) * 2000, y: (54 - l.lat) * 2000 }) }; } }
  class Size { constructor(w, h) { this.w = w; this.h = h; } }
  class Point { constructor(x, y) { this.x = x; this.y = y; } }
  class InfoWindow { setContent(c) { log.infoContent = c; log.closed = false; } setPosition() {} open() {} close() { log.closed = true; } }
  class LatLngBounds { extend() {} isEmpty() { return false; } }
  window.google = { maps: { Map, Marker, Polyline, InfoWindow, OverlayView, Size, Point, LatLngBounds,
    ControlPosition: { TOP_LEFT: 2, LEFT_BOTTOM: 3 }, ColorScheme: { DARK: "DARK", LIGHT: "LIGHT" }, SymbolPath: { CIRCLE: 0 } } };
})();
