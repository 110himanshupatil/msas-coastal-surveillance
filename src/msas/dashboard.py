"""Writes a self-contained analyst dashboard (Leaflet map, playback, filters and vessel details)."""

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
<title>MSAS | Maritime Security Analytics</title>
<link rel="stylesheet" href="__LEAFLET_CSS__">
<script src="__LEAFLET_JS__"></script>
<style>
  :root {
    color-scheme:dark; --bg:#07111f; --panel:#0d1b2d; --panel2:#11243a; --line:#203650;
    --text:#e8f0fa; --muted:#8fa5bd; --high:#ff727c; --med:#ffc16b; --low:#5bd6a0;
    --blue:#69baff; --radius:10px;
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:13px/1.5 Inter,system-ui,-apple-system,"Segoe UI",sans-serif; }
  button,input { font:inherit; }
  button { color:inherit; cursor:pointer; }
  button:focus-visible,input:focus-visible { outline:2px solid var(--blue); outline-offset:2px; }
  header { height:58px; display:flex; align-items:center; justify-content:space-between; gap:12px;
    padding:0 20px; border-bottom:1px solid var(--line); background:#091625; }
  .brand { display:flex; align-items:center; gap:11px; min-width:0; }
  .brandmark { width:30px; height:30px; border:1px solid #315779; border-radius:9px; display:grid; place-items:center; color:var(--blue); font-weight:800; }
  h1 { font-size:14px; letter-spacing:.04em; margin:0; }
  .subtitle { color:var(--muted); font-size:11px; }
  .status { border:1px solid #6b542b; background:#2b2418; color:#ffd18a; border-radius:99px; padding:4px 9px; font-size:10px; font-weight:700; letter-spacing:.06em; white-space:nowrap; }
  .workspace { min-height:calc(100vh - 58px); display:grid; grid-template-columns:minmax(0,1fr) 390px; }
  .map-column { min-width:0; display:flex; flex-direction:column; min-height:620px; }
  .map-head { display:flex; justify-content:space-between; align-items:center; padding:12px 16px; border-bottom:1px solid var(--line); background:var(--panel); }
  .map-head strong { font-size:12px; }
  .map-head span { color:var(--muted); font-size:11px; }
  #map { flex:1; min-height:470px; background:#10263a; }
  .map-legend { display:flex; flex-wrap:wrap; gap:14px; padding:8px 16px; color:var(--muted); font-size:10px; border-top:1px solid var(--line); background:var(--panel); }
  .legend-dot { display:inline-block; width:7px; height:7px; border-radius:50%; margin-right:5px; }
  .playback { display:grid; grid-template-columns:auto minmax(80px,1fr) 72px; gap:12px; align-items:center; padding:12px 16px; background:#091625; border-top:1px solid var(--line); }
  .play-button { border:1px solid #315779; background:#12304b; border-radius:7px; padding:6px 13px; min-width:64px; }
  .playback input { width:100%; accent-color:var(--blue); }
  output { text-align:right; color:var(--muted); font-variant-numeric:tabular-nums; font-size:11px; }
  aside { min-width:0; border-left:1px solid var(--line); background:var(--panel); display:flex; flex-direction:column; }
  .overview { display:grid; grid-template-columns:repeat(4,1fr); gap:6px; padding:12px; border-bottom:1px solid var(--line); }
  .stat { min-width:0; padding:9px 7px; border:1px solid var(--line); border-radius:8px; background:#091625; }
  .stat b { display:block; font-size:19px; line-height:1.25; font-variant-numeric:tabular-nums; }
  .stat span { color:var(--muted); font-size:9px; text-transform:uppercase; letter-spacing:.06em; }
  .stat.high b { color:var(--high); } .stat.medium b { color:var(--med); } .stat.low b { color:var(--low); }
  .section-title { display:flex; justify-content:space-between; align-items:center; padding:12px 14px 8px; }
  .section-title strong { font-size:12px; }
  .section-title span { color:var(--muted); font-size:10px; }
  .search-wrap { padding:0 12px 9px; }
  .search { width:100%; border:1px solid var(--line); border-radius:7px; background:#081522; color:var(--text); padding:8px 10px; }
  .filters { display:flex; gap:5px; padding:0 12px 10px; }
  .filter { flex:1; border:1px solid var(--line); border-radius:6px; background:#091625; color:var(--muted); padding:5px 2px; font-size:10px; }
  .filter[aria-pressed="true"] { border-color:#4a83ae; background:#16314b; color:var(--text); }
  .alert-list { list-style:none; padding:0; margin:0; overflow:auto; max-height:42vh; border-top:1px solid var(--line); }
  .alert-item { border-bottom:1px solid #1a2d43; }
  .alert-button { width:100%; display:block; text-align:left; border:0; border-left:3px solid transparent; border-radius:0; background:transparent; padding:10px 12px 10px 11px; }
  .alert-button:hover,.alert-button[aria-pressed="true"] { background:#13283e; }
  .alert-button[aria-pressed="true"] { border-left-color:var(--blue); }
  .alert-top { display:flex; align-items:center; justify-content:space-between; gap:8px; }
  .alert-id { font-weight:700; letter-spacing:.02em; }
  .tier { font-size:9px; font-weight:800; letter-spacing:.05em; border-radius:99px; padding:2px 7px; }
  .tier.HIGH { color:var(--high); background:#3b1d2a; } .tier.MEDIUM { color:var(--med); background:#3a2d19; } .tier.LOW { color:var(--low); background:#15352d; }
  .alert-meta { display:flex; justify-content:space-between; gap:8px; color:var(--muted); font-size:10px; margin-top:4px; }
  .alert-reason { color:#b4c4d6; font-size:10px; margin-top:5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .empty { color:var(--muted); text-align:center; padding:22px 12px; font-size:11px; }
  .detail { margin:10px 12px 14px; border:1px solid var(--line); border-radius:9px; background:#091625; overflow:hidden; }
  .detail-head { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:10px 11px; border-bottom:1px solid var(--line); }
  .detail-head strong { font-size:12px; }
  .detail-body { padding:10px 11px; }
  .detail-grid { display:grid; grid-template-columns:repeat(2,1fr); gap:8px; }
  .detail-cell span { display:block; color:var(--muted); font-size:9px; text-transform:uppercase; letter-spacing:.05em; }
  .detail-cell b { display:block; margin-top:2px; font-size:12px; font-variant-numeric:tabular-nums; }
  .reasons { margin:10px 0 0; padding:0 0 0 16px; color:#b9c9d9; font-size:10px; }
  .reasons li+li { margin-top:3px; }
  .metric-note { padding:0 12px 11px; color:var(--muted); font-size:9px; }
  @media (max-width:900px) { .workspace { grid-template-columns:minmax(0,1fr) 340px; } }
  @media (max-width:720px) {
    header { padding:0 12px; } .workspace { display:flex; flex-direction:column; }
    .map-column { min-height:520px; } #map { min-height:390px; flex:none; height:55vh; }
    aside { border-left:0; border-top:1px solid var(--line); }
    .alert-list { max-height:320px; }
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="brandmark">M</div>
    <div><h1>MARITIME SECURITY ANALYTICS</h1><div class="subtitle">Coastal surveillance · Scenario __SEED__</div></div>
  </div>
  <div class="status">SIMULATED DATA · NOT LIVE</div>
</header>
<main class="workspace">
  <section class="map-column" aria-label="Vessel map and playback">
    <div class="map-head"><strong>Operational picture</strong><span id="map-count">Loading tracks…</span></div>
    <div id="map" aria-label="Map showing vessel positions and trails"></div>
    <div class="map-legend">
      <span><i class="legend-dot" style="background:var(--high)"></i>High risk</span>
      <span><i class="legend-dot" style="background:var(--med)"></i>Medium risk</span>
      <span><i class="legend-dot" style="background:var(--low)"></i>Low risk</span>
      <span>Dashed circle · Restricted zone</span>
    </div>
    <div class="playback">
      <button class="play-button" id="play" type="button">Play</button>
      <input id="time" type="range" min="0" value="0" aria-label="Scenario playback minute">
      <output id="clock" for="time">00 / 119 min</output>
    </div>
  </section>
  <aside aria-label="Alert triage panel">
    <div class="overview" id="overview"></div>
    <div class="section-title"><strong>Alert triage</strong><span id="result-count"></span></div>
    <div class="search-wrap"><input class="search" id="search" type="search" placeholder="Search track or alert reason…" aria-label="Search alerts"></div>
    <div class="filters" role="group" aria-label="Filter alerts by risk">
      <button class="filter" data-filter="ALL" aria-pressed="true">All</button>
      <button class="filter" data-filter="HIGH" aria-pressed="false">High</button>
      <button class="filter" data-filter="MEDIUM" aria-pressed="false">Medium</button>
      <button class="filter" data-filter="LOW" aria-pressed="false">Low</button>
    </div>
    <ol class="alert-list" id="alerts"></ol>
    <section class="detail" id="detail" aria-live="polite"></section>
    <div class="metric-note" id="note"></div>
  </aside>
</main>
<script>
const DATA = __DATA_JSON__;
const COLORS = { HIGH:"#ff727c", MEDIUM:"#ffc16b", LOW:"#5bd6a0" };
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  kids.forEach(k => n.append(k));
  return n;
};
const z = DATA.zone;
const map = L.map("map").setView([z.lat,z.lon],10);
L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
  attribution:"&copy; Esri, HERE, Garmin, OpenStreetMap contributors", maxZoom:14
}).addTo(map);
L.circle([z.lat,z.lon],{radius:z.radius_km*1000,color:COLORS.HIGH,fillOpacity:.06,weight:1.5,dashArray:"5,5"})
  .addTo(map).bindTooltip("Restricted zone");

const layers = {};
DATA.alerts.forEach(a => {
  const pts = DATA.tracks[a.track_id].map(p => [p.lat,p.lon]);
  const color = COLORS[a.tier];
  const trail = L.polyline([],{color,weight:a.tier==="LOW"?1.5:2.5,opacity:.8}).addTo(map);
  const marker = L.circleMarker(pts[0],{radius:5,color,fillColor:color,fillOpacity:.9,weight:1.5}).addTo(map);
  const popup = el("div",{},el("b",{textContent:a.track_id}),
    el("div",{textContent:`Risk ${a.risk_score}/100 · ${a.tier}`}),
    el("ul",{},...a.reasons.map(reason=>el("li",{textContent:reason}))));
  marker.bindPopup(popup);
  layers[a.track_id]={pts,trail,marker};
});

const slider=document.getElementById("time"), clock=document.getElementById("clock");
const playBtn=document.getElementById("play");
slider.max=DATA.n_minutes-1;
let currentTime=DATA.n_minutes-1, timer=null, selectedId=null, activeFilter="ALL";
function showTime(t) {
  currentTime=t;
  Object.values(layers).forEach(layer=>{
    layer.trail.setLatLngs(layer.pts.slice(0,t+1));
    layer.marker.setLatLng(layer.pts[t]);
  });
  clock.value=`${String(t).padStart(2,"0")} / ${DATA.n_minutes-1} min`;
}
function stop() { if(timer!==null) clearInterval(timer); timer=null; playBtn.textContent="Play"; }
playBtn.addEventListener("click",()=>{
  if(timer!==null) return stop();
  if(+slider.value>=+slider.max) slider.value=0;
  playBtn.textContent="Pause";
  timer=setInterval(()=>{
    if(+slider.value>=+slider.max) return stop();
    slider.value=+slider.value+1; showTime(+slider.value);
  },100);
});
slider.addEventListener("input",()=>{stop();showTime(+slider.value);});

const ev=DATA.evaluation, pct=v=>`${Math.round(v*100)}%`;
const counts=DATA.alerts.reduce((acc,a)=>(acc[a.tier]++,acc),{HIGH:0,MEDIUM:0,LOW:0});
document.getElementById("overview").append(
  ...[
    ["Tracks",DATA.alerts.length,""],
    ["High",counts.HIGH,"high"],
    ["Medium",counts.MEDIUM,"medium"],
    ["Low",counts.LOW,"low"]
  ].map(([label,value,cls])=>el("div",{className:`stat ${cls}`},el("b",{textContent:value}),el("span",{textContent:label})))
);
document.getElementById("map-count").textContent=`${DATA.alerts.length} vessel tracks · ${DATA.n_minutes} min replay`;
document.getElementById("note").textContent=
  `Evaluation on simulated ground truth · Precision ${pct(ev.precision)} · Recall ${pct(ev.recall)} · Top-${ev.k} hit rate ${pct(ev.precision_at_k)}. These are not real-world accuracy claims.`;

const detail=document.getElementById("detail");
function showDetail(a) {
  const d=DATA.vessel_details[a.track_id];
  detail.replaceChildren();
  const head=el("div",{className:"detail-head"},
    el("strong",{textContent:`Track ${a.track_id} · Vessel detail`}),
    el("span",{className:`tier ${a.tier}`,textContent:a.tier}));
  const grid=el("div",{className:"detail-grid"});
  const cells=[
    ["Risk score",`${a.risk_score} / 100`],
    ["AIS match rate",pct(d.match_ratio)],
    ["Longest AIS gap",`${d.max_unmatched_minutes} min`],
    ["Behaviour score",`${d.anomaly_score} / 100`],
    ["DBSCAN outlier",d.is_outlier?"Yes":"No"],
    ["Rendezvous partner",d.rendezvous_partner||"None"]
  ];
  cells.forEach(([label,value])=>grid.append(el("div",{className:"detail-cell"},el("span",{textContent:label}),el("b",{textContent:value}))));
  const body=el("div",{className:"detail-body"},grid);
  if(a.reasons.length) body.append(el("ul",{className:"reasons"},...a.reasons.map(reason=>el("li",{textContent:reason}))));
  detail.append(head,body);
}
function selectTrack(a) {
  selectedId=a.track_id;
  const layer=layers[selectedId];
  map.setView(layer.marker.getLatLng(),12);
  layer.marker.openPopup();
  Object.entries(layers).forEach(([id,l])=>l.marker.setStyle({radius:id===selectedId?8:5,weight:id===selectedId?3:1.5}));
  showDetail(a);
  renderAlerts();
}
function renderAlerts() {
  const query=document.getElementById("search").value.trim().toLowerCase();
  const visible=DATA.alerts.filter(a=>
    (activeFilter==="ALL"||a.tier===activeFilter) &&
    (!query||a.track_id.toLowerCase().includes(query)||a.reasons.join(" ").toLowerCase().includes(query))
  );
  const list=document.getElementById("alerts");
  list.replaceChildren();
  document.getElementById("result-count").textContent=`${visible.length} of ${DATA.alerts.length}`;
  if(!visible.length) list.append(el("li",{className:"empty",textContent:"No alerts match this filter."}));
  visible.forEach(a=>{
    const button=el("button",{className:"alert-button",type:"button","aria-pressed":String(selectedId===a.track_id)},
      el("div",{className:"alert-top"},el("span",{className:"alert-id",textContent:a.track_id}),
        el("span",{className:`tier ${a.tier}`,textContent:a.tier})),
      el("div",{className:"alert-meta"},el("span",{textContent:a.dark?"AIS unavailable":"AIS reporting"}),
        el("span",{textContent:`Risk ${a.risk_score}/100`})),
      el("div",{className:"alert-reason",textContent:a.reasons[0]||"No anomalous indicators"}));
    button.addEventListener("click",()=>selectTrack(a));
    list.append(el("li",{className:"alert-item"},button));
  });
}
document.querySelectorAll("[data-filter]").forEach(button=>button.addEventListener("click",()=>{
  activeFilter=button.dataset.filter;
  document.querySelectorAll("[data-filter]").forEach(b=>b.setAttribute("aria-pressed",String(b===button)));
  renderAlerts();
}));
document.getElementById("search").addEventListener("input",renderAlerts);
if(DATA.alerts.length) { showDetail(DATA.alerts[0]); selectedId=DATA.alerts[0].track_id; }
showTime(currentTime);
renderAlerts();
</script>
</body>
</html>
"""


def render(result: PipelineResult) -> str:
    cfg = result.scenario.config
    vessel_details = {}
    for tid, corr in result.correlation.items():
        anomaly = result.anomalies[tid]
        vessel_details[tid] = {
            "match_ratio": corr.match_ratio,
            "max_unmatched_minutes": corr.max_unmatched_minutes,
            "anomaly_score": anomaly.anomaly_score,
            "is_outlier": anomaly.is_outlier,
            "rendezvous_partner": anomaly.rendezvous_partner,
            "features": anomaly.features,
        }
    data = {
        "n_minutes": cfg.n_minutes,
        "zone": {"lat": cfg.zone.lat, "lon": cfg.zone.lon, "radius_km": cfg.zone.radius_km},
        "tracks": result.scenario.radar_tracks,
        "alerts": [a.to_dict() for a in ranked(result.alerts)],
        "vessel_details": vessel_details,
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
