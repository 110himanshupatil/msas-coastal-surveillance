"""
main.py
--------
End-to-end pipeline runner for the MSAS prototype:
  generate scenario -> correlate AIS/radar -> detect anomalies ->
  fuse into risk scores -> evaluate vs. ground truth -> build dashboard.

Run:  python3 main.py
Output: dashboard.html (open in any browser, no server needed)
        alerts.json (raw pipeline output)
"""

import json

from generate_data import generate_scenario
from correlation_engine import correlate
from anomaly_detection import detect_anomalies
from risk_scoring import fuse, evaluate

DASHBOARD_TEMPLATE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<title>MSAS - Coastal Surveillance Dashboard (Prototype)</title>
<link rel="stylesheet" href="https://unpkg.com/[email protected]/dist/leaflet.css" />
<script src="https://unpkg.com/[email protected]/dist/leaflet.js"></script>
<style>
  :root { --bg:#0b1220; --panel:#121b2e; --line:#22314d; --text:#e6edf7; --muted:#8fa1c0; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: -apple-system, Segoe UI, Roboto, sans-serif; background:var(--bg); color:var(--text); }
  header { padding:14px 20px; border-bottom:1px solid var(--line); display:flex; align-items:baseline; gap:12px; }
  header h1 { font-size:16px; margin:0; letter-spacing:0.3px; }
  header span { color:var(--muted); font-size:12px; }
  .layout { display:flex; height: calc(100vh - 52px); }
  #map { flex: 1 1 auto; }
  #panel { width: 380px; border-left:1px solid var(--line); overflow-y:auto; background:var(--panel); }
  .metrics { display:flex; gap:8px; padding:12px; border-bottom:1px solid var(--line); }
  .metric { flex:1; background:#0f1830; border:1px solid var(--line); border-radius:8px; padding:8px; text-align:center; }
  .metric b { display:block; font-size:18px; }
  .metric span { font-size:10px; color:var(--muted); text-transform:uppercase; }
  .alert { padding:12px 14px; border-bottom:1px solid var(--line); cursor:pointer; }
  .alert:hover { background:#16223d; }
  .alert .top { display:flex; justify-content:space-between; align-items:center; }
  .alert .vid { font-weight:600; font-size:13px; }
  .tier { font-size:10px; padding:2px 8px; border-radius:10px; font-weight:700; }
  .tier.HIGH { background:#3a1420; color:#ff6b6b; }
  .tier.MEDIUM { background:#3a2e14; color:#ffb454; }
  .tier.LOW { background:#12301f; color:#5fd68a; }
  .alert ul { margin:6px 0 0; padding-left:16px; color:var(--muted); font-size:11.5px; }
  .alert .score { font-size:11px; color:var(--muted); margin-top:2px; }
</style>
</head>
<body>
<header>
  <h1>MSAS Prototype &mdash; Coastal Surveillance Common Operating Picture</h1>
  <span>simulated demo scenario, not live sensor data</span>
</header>
<div class="layout">
  <div id="map"></div>
  <div id="panel">
    <div class="metrics" id="metrics"></div>
    <div id="alerts"></div>
  </div>
</div>
<script>
const DATA = __DATA_JSON__;

const zone = DATA.restricted_zone;
const bounds = DATA.bounds;
const map = L.map('map', { zoomControl: true }).setView([zone.lat, zone.lon], 10);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '&copy; OpenStreetMap contributors', maxZoom: 14
}).addTo(map);

L.circle([zone.lat, zone.lon], {
  radius: zone.radius_km * 1000, color: '#ff6b6b', fillColor: '#ff6b6b', fillOpacity: 0.08, weight: 1.5, dashArray: '4,4'
}).addTo(map).bindTooltip('Restricted zone');

function tierColor(tier) {
  return tier === 'HIGH' ? '#ff6b6b' : tier === 'MEDIUM' ? '#ffb454' : '#5fd68a';
}

const layers = {};
Object.keys(DATA.tracks).forEach(vid => {
  const track = DATA.tracks[vid];
  const risk = DATA.risk[vid];
  const latlngs = track.map(p => [p.lat, p.lon]);
  const color = tierColor(risk.risk_tier);
  const line = L.polyline(latlngs, { color, weight: risk.risk_tier === 'HIGH' ? 3 : 1.5, opacity: 0.85 }).addTo(map);
  const marker = L.circleMarker(latlngs[latlngs.length - 1], {
    radius: 6, color, fillColor: color, fillOpacity: 0.9
  }).addTo(map).bindPopup(
    `<b>${vid}</b><br>Risk: ${risk.risk_score} (${risk.risk_tier})<br>` +
    risk.reasons.map(r => `&bull; ${r}`).join('<br>')
  );
  layers[vid] = { line, marker };
});

const metrics = DATA.evaluation;
document.getElementById('metrics').innerHTML = `
  <div class="metric"><b>${(metrics.precision*100).toFixed(0)}%</b><span>Precision</span></div>
  <div class="metric"><b>${(metrics.recall*100).toFixed(0)}%</b><span>Recall</span></div>
  <div class="metric"><b>${(metrics.false_alert_rate*100).toFixed(0)}%</b><span>False alert rate</span></div>
`;

const alertsDiv = document.getElementById('alerts');
const sorted = Object.values(DATA.risk).sort((a, b) => b.risk_score - a.risk_score);
sorted.forEach(r => {
  const el = document.createElement('div');
  el.className = 'alert';
  el.innerHTML = `
    <div class="top"><span class="vid">${r.vessel_id}</span><span class="tier ${r.risk_tier}">${r.risk_tier}</span></div>
    <div class="score">Risk score: ${r.risk_score}/100 ${r.dark_vessel_flag ? '&middot; DARK VESSEL' : ''}</div>
    <ul>${r.reasons.map(reason => `<li>${reason}</li>`).join('')}</ul>
  `;
  el.addEventListener('click', () => {
    map.setView(layers[r.vessel_id].marker.getLatLng(), 12);
    layers[r.vessel_id].marker.openPopup();
  });
  alertsDiv.appendChild(el);
});
</script>
</body>
</html>
"""


def run_pipeline():
    scenario = generate_scenario()
    corr = correlate(scenario)
    anomalies = detect_anomalies(scenario)
    fused = fuse(corr, anomalies)
    evaluation = evaluate(fused, scenario["ground_truth_threats"], threshold=20)
    return scenario, corr, anomalies, fused, evaluation


def build_dashboard(scenario, fused, evaluation, out_path="dashboard.html"):
    data = {
        "tracks": scenario["radar_tracks"],
        "risk": fused,
        "restricted_zone": scenario["restricted_zone"],
        "bounds": scenario["bounds"],
        "evaluation": evaluation,
    }
    html = DASHBOARD_TEMPLATE.replace("__DATA_JSON__", json.dumps(data))
    with open(out_path, "w") as f:
        f.write(html)


def main():
    scenario, corr, anomalies, fused, evaluation = run_pipeline()

    print("=== MSAS Prototype Pipeline ===")
    print(f"Vessels tracked: {len(scenario['radar_tracks'])}")
    print(f"Ground truth threats: {scenario['ground_truth_threats']}")
    print()
    print("--- Risk-ranked alerts ---")
    for vid, r in sorted(fused.items(), key=lambda kv: -kv[1]["risk_score"]):
        print(f"{vid}: {r['risk_score']:5.1f} [{r['risk_tier']:6s}]  {'; '.join(r['reasons'])}")
    print()
    print("--- Evaluation vs. simulated ground truth ---")
    print(json.dumps(evaluation, indent=2))

    with open("alerts.json", "w") as f:
        json.dump({"risk": fused, "evaluation": evaluation,
                   "ground_truth_threats": scenario["ground_truth_threats"]}, f, indent=2)

    build_dashboard(scenario, fused, evaluation)
    print("\nDashboard written to dashboard.html -- open it in a browser.")


if __name__ == "__main__":
    main()
