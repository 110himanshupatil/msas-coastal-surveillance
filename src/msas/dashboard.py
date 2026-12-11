"""Writes a self-contained HTML dashboard (Leaflet map, playback, ranked alerts)."""

from __future__ import annotations

import json
from pathlib import Path

from .pipeline import PipelineResult
from .risk import ranked

LEAFLET_CSS = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css"
LEAFLET_JS = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MSAS coastal surveillance dashboard (simulated)</title>
<link rel="stylesheet" href="__LEAFLET_CSS__">
<script src="__LEAFLET_JS__"></script>
<style>
  :root { --bg:#0a1626; --panel:#0f2036; --line:#1e3553; --text:#e3ecf6; --muted:#8ea3bd;
          --high:#ff6b6b; --med:#ffb454; --low:#5fd68a; --sea:#4aa3df; }
  * { box-sizing:border-box; }
  body { margin:0; font:14px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
         background:var(--bg); color:var(--text); }
  header { padding:12px 18px; border-bottom:1px solid var(--line); display:flex;
           flex-wrap:wrap; align-items:baseline; gap:4px 12px; }
  header h1 { font-size:16px; margin:0; }
  header p { margin:0; color:var(--muted); font-size:12px; }
  .layout { display:flex; height:calc(100vh - 50px); }
  .mapcol { flex:1; display:flex; flex-direction:column; min-width:0; }
  #map { flex:1; }
  .playback { display:flex; align-items:center; gap:12px; padding:10px 14px;
              border-top:1px solid var(--line); background:var(--panel); }
  .playback input { flex:1; accent-color:var(--sea); }
  .playback output { font-variant-numeric:tabular-nums; min-width:5.5em; color:var(--muted); }
  button { font:inherit; color:var(--text); background:#17304f; border:1px solid var(--line);
           border-radius:6px; padding:5px 12px; cursor:pointer; }
  :focus-visible { outline:2px solid var(--sea); outline-offset:2px; }
  aside { width:380px; border-left:1px solid var(--line); background:var(--panel); overflow-y:auto; }
  .metrics { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; padding:12px;
             border-bottom:1px solid var(--line); }
  .metric { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:8px; text-align:center; }
  .metric b { display:block; font-size:18px; }
  .metric span { font-size:11px; color:var(--muted); }
  .note { padding:8px 14px; font-size:11.5px; color:var(--muted); border-bottom:1px solid var(--line); }
  ol { list-style:none; margin:0; padding:0; }
  .alert { width:100%; text-align:left; border:0; border-bottom:1px solid var(--line);
           border-radius:0; background:transparent; padding:11px 14px; }
  .alert:hover { background:#14294a; }
  .alert .top { display:flex; justify-content:space-between; align-items:center; font-weight:600; }
  .tier { font-size:11px; padding:1px 8px; border-radius:10px; font-weight:700; }
  .tier.HIGH { background:#3a1420; color:var(--high); }
  .tier.MEDIUM { background:#3a2e14; color:var(--med); }
  .tier.LOW { background:#12301f; color:var(--low); }
  .alert .score { font-size:12px; color:var(--muted); }
  .alert ul { margin:4px 0 0; padding-left:16px; color:var(--muted); font-size:12px; }
  @media (max-width: 760px) {
    .layout { flex-direction:column; height:auto; }
    #map { height:60vh; flex:none; }
    aside { width:auto; border-left:0; border-top:1px solid var(--line); }
  }
</style>
</head>
<body>
<header>
  <h1>MSAS coastal surveillance</h1>
  <p>Simulated scenario (seed __SEED__), not live sensor data</p>
</header>
<div class="layout">
  <div class="mapcol">
    <div id="map" aria-label="Map of vessel tracks"></div>
    <div class="playback">
      <button id="play" type="button">Play</button>
      <input id="time" type="range" min="0" value="0" aria-label="Playback time">
      <output id="clock" for="time">t = 0 min</output>
    </div>
  </div>
  <aside>
    <div class="metrics" id="metrics"></div>
    <div class="note" id="note"></div>
    <ol id="alerts"></ol>
  </aside>
</div>
<script>
const DATA = __DATA_JSON__;
const COLORS = { HIGH: "#ff6b6b", MEDIUM: "#ffb454", LOW: "#5fd68a" };
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  kids.forEach(k => n.append(k));
  return n;
};

const z = DATA.zone;
const map = L.map("map").setView([z.lat, z.lon], 10);
// Esri basemap: loads without an API key, even when the page is opened from disk
L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
  attribution: "&copy; Esri, HERE, Garmin, OpenStreetMap contributors", maxZoom: 14
}).addTo(map);
L.circle([z.lat, z.lon], { radius: z.radius_km * 1000, color: COLORS.HIGH,
  fillOpacity: 0.07, weight: 1.5, dashArray: "4,4" }).addTo(map).bindTooltip("Restricted zone");

const layers = {};
DATA.alerts.forEach(a => {
  const pts = DATA.tracks[a.track_id].map(p => [p.lat, p.lon]);
  const color = COLORS[a.tier];
  const trail = L.polyline([], { color, weight: a.tier === "LOW" ? 1.5 : 3, opacity: 0.85 }).addTo(map);
  const popup = el("div", {}, el("b", { textContent: a.track_id }),
    el("div", { textContent: `Risk ${a.risk_score} (${a.tier})${a.dark ? ", dark" : ""}` }),
    el("ul", {}, ...a.reasons.map(r => el("li", { textContent: r }))));
  const marker = L.circleMarker(pts[0], { radius: 6, color, fillColor: color, fillOpacity: 0.9 })
    .addTo(map).bindPopup(popup);
  layers[a.track_id] = { pts, trail, marker };
});

const slider = document.getElementById("time");
const clock = document.getElementById("clock");
const playBtn = document.getElementById("play");
slider.max = DATA.n_minutes - 1;
function showTime(t) {
  Object.values(layers).forEach(l => { l.trail.setLatLngs(l.pts.slice(0, t + 1)); l.marker.setLatLng(l.pts[t]); });
  clock.value = `t = ${t} min`;
}
let timer = null;
function stop() { clearInterval(timer); timer = null; playBtn.textContent = "Play"; }
playBtn.addEventListener("click", () => {
  if (timer) return stop();
  if (+slider.value >= +slider.max) slider.value = 0;
  playBtn.textContent = "Pause";
  timer = setInterval(() => {
    if (+slider.value >= +slider.max) return stop();
    slider.value = +slider.value + 1; showTime(+slider.value);
  }, 80);
});
slider.addEventListener("input", () => { stop(); showTime(+slider.value); });
slider.value = slider.max; showTime(+slider.max);

const ev = DATA.evaluation, pct = v => `${Math.round(v * 100)}%`;
document.getElementById("metrics").append(
  ...[["Precision", ev.precision], ["Recall", ev.recall], [`Top-${ev.k} hit rate`, ev.precision_at_k]]
    .map(([label, v]) => el("div", { className: "metric" }, el("b", { textContent: pct(v) }), el("span", { textContent: label }))));
document.getElementById("note").textContent =
  `Alerts are tracks scoring ${ev.threshold}+ (medium or high). Measured against simulated ground truth.`;

const list = document.getElementById("alerts");
DATA.alerts.forEach(a => {
  const btn = el("button", { className: "alert", type: "button" },
    el("div", { className: "top" }, el("span", { textContent: a.track_id }),
      el("span", { className: `tier ${a.tier}`, textContent: a.tier })),
    el("div", { className: "score", textContent: `Risk score ${a.risk_score}/100${a.dark ? ", dark vessel" : ""}` }),
    el("ul", {}, ...a.reasons.map(r => el("li", { textContent: r }))));
  btn.addEventListener("click", () => {
    const l = layers[a.track_id];
    map.setView(l.marker.getLatLng(), 12); l.marker.openPopup();
  });
  list.append(el("li", {}, btn));
});
</script>
</body>
</html>
"""


def render(result: PipelineResult) -> str:
    cfg = result.scenario.config
    data = {
        "n_minutes": cfg.n_minutes,
        "zone": {"lat": cfg.zone.lat, "lon": cfg.zone.lon, "radius_km": cfg.zone.radius_km},
        "tracks": result.scenario.radar_tracks,
        "alerts": [a.to_dict() for a in ranked(result.alerts)],
        "evaluation": result.evaluation,
    }
    # Escape "<" so no data value can close the <script> tag.
    payload = json.dumps(data).replace("<", "\\u003c")
    return (TEMPLATE.replace("__LEAFLET_CSS__", LEAFLET_CSS)
            .replace("__LEAFLET_JS__", LEAFLET_JS)
            .replace("__SEED__", str(cfg.seed))
            .replace("__DATA_JSON__", payload))


def write(result: PipelineResult, path: str | Path) -> Path:
    path = Path(path)
    path.write_text(render(result), encoding="utf-8")
    return path
