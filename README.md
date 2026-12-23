# MSAS: Maritime Security Analytics Software (prototype)

![CI](https://github.com/aryaa183/msas-coastal-surveillance/actions/workflows/ci.yml/badge.svg)
![Deploy](https://github.com/aryaa183/msas-coastal-surveillance/actions/workflows/pages.yml/badge.svg)

**Live dashboard:** https://aryaa183.github.io/msas-coastal-surveillance/  
Rebuilt automatically from `main` on every push.

Coastal surveillance teams watch hundreds of radar contacts and AIS broadcasts and have to decide which few
vessels deserve attention. MSAS is an end-to-end prototype of that triage step, built for the iDEX maritime
security problem statement. It:

1. **correlates radar with AIS by position alone** to find vessels that aren't broadcasting ("dark" vessels),
2. **detects suspicious behaviour** (loitering in a restricted zone, course reversals, at-sea rendezvous),
3. **fuses both signals into an explainable 0–100 risk score**, where every alert states why it was raised, and
4. **shows a ranked alert list on a map with time playback.**

All data is simulated (an offshore area west of Goa), so the project needs no sensor feed.

## Architecture

```mermaid
flowchart LR
    S[simulate.py<br/>radar tracks + AIS reports<br/>independent IDs, noise, dropouts] --> C
    S --> A
    C[correlation.py<br/>Hungarian assignment per minute<br/>1 km gate → dark flag] --> R
    A[anomaly.py<br/>5 trajectory features<br/>DBSCAN + explainable rules] --> R
    R[risk.py<br/>fused 0–100 score<br/>LOW / MEDIUM / HIGH + reasons] --> E[evaluation.py<br/>precision, recall,<br/>precision@k, multi-seed]
    R --> D[dashboard.py<br/>Leaflet map, playback,<br/>ranked alerts]
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

msas run --seed 42          # writes output/alerts.json and output/dashboard.html
msas benchmark --runs 50    # mean ± std over 50 unseen scenarios
pytest -q                   # 30 tests
```

No install? `pip install -r requirements.txt && python main.py` does the same as `msas run`.\n\n## Import real AIS CSV data\n\n`msas import-ais` streams a NOAA Marine Cadastre-style AIS broadcast CSV into normalized JSON Lines (`.jsonl`) without loading the full file into memory. It accepts both legacy uppercase fields (`MMSI`, `BaseDateTime`, `LAT`, `LON`) and newer lowercase fields (`mmsi`, `base_date_time`, `latitude`, `longitude`).\n\n```bash\nmsas import-ais --csv path/to/AIS.csv --out output/ais.jsonl \\\n  --bbox 73.0 14.0 74.0 16.0 \\\n  --start 2025-01-01T00:00:00Z --end 2025-01-02T00:00:00Z \\\n  --max-rows 500000\n```\n\nThe bounding box order is `MIN_LON MIN_LAT MAX_LON MAX_LAT`. A companion report is written to `output/ais.jsonl.report.json` by default and records rows read, written, invalid, and filtered. Invalid records are skipped and counted. Missing/invalid optional speed and course values are kept as `null`.\n\n**Important data caveat:** NOAA Marine Cadastre AIS data covers U.S. coastal waters, not the Goa/Indian coast simulated in this project. Use a geographically appropriate, legally accessible AIS export for Indian waters if you want to validate that region. This importer accepts compatible CSV exports; it does not download data automatically, infer radar tracks, or label real vessels as threats. Keep imported observations separate from the synthetic radar/AIS simulator until a real sensor-fusion pipeline is implemented.\n\nData references: [NOAA Marine Cadastre AIS / AccessAIS](https://coast.noaa.gov/accessais/) · [AIS data dictionary](https://coast.noaa.gov/data/marinecadastre/ais/data-dictionary.pdf) · [NOAA data metadata](https://www.fisheries.noaa.gov/inport/item/77594).

## Results

Benchmark over 50 scenarios on **held-out seeds 1000–1049**. Weights were tuned on seeds 0–49 only. Each
scenario has 16 vessels and 5 true threats. An alert is anything scored MEDIUM or above (35+).

| Metric | v0.1 | v0.2 (mean ± std) |
|---|---|---|
| Precision | 0.00 | 0.97 ± 0.06 |
| Recall | 0.00 | 1.00 ± 0.00 |
| Precision@k (are the top 5 alerts real threats?) | 0.00 | 1.00 ± 0.00 |
| False-alert rate | 0.19 | 0.01 ± 0.02 |

v0.1 is measured at its own MEDIUM threshold (40). It originally reported 100% recall, but only at a threshold
of 20 that the dashboard didn't use.

The remaining false alarms all come from one hard negative: a vessel making a legitimate sharp turn (95–120°).
It is a genuine fleet outlier, so it sometimes crosses the alert line.

**How to read these numbers.** The detector and the simulator were built by the same person, so high scores
show that the pipeline is *internally correct* (each scripted behaviour is caught and ranked properly). They
are not a claim about real-world accuracy, which would need real AIS data and labelled incidents.

## Design decisions

- **Position-only correlation.** Radar track IDs (`T07`) and AIS identities (9-digit MMSIs) are unrelated.
  Each minute, a distance cost matrix is solved with the Hungarian algorithm
  (`scipy.optimize.linear_sum_assignment`), and only pairs within a 1 km gate count as matches. A test renames
  every radar track and checks that the output doesn't change.
- **Realistic AIS.** AIS positions get their own GPS jitter and 5% random dropouts, so short gaps happen
  naturally. A vessel is flagged dark only after 15 straight unmatched minutes.
- **A dark flag alone is weak evidence.** Fishing boats switch AIS off routinely, so dark-only vessels score
  LOW. Being dark *and* behaving anomalously earns a bonus. This fixes v0.1, which ranked harmless dark
  vessels above every real threat.
- **`min_samples=3` for DBSCAN.** With 2, a pair of similar threats (two loiterers, or both rendezvous
  vessels) forms its own "normal" cluster and neither is flagged as an outlier.
- **Course changes count only while underway (>3 kn).** A near-stationary vessel's course estimate is mostly
  noise. Scoring rises from 90° to 180°, so a reversal scores high and an ordinary turn scores low.
- **Rendezvous is a pairwise feature.** It is the time spent within 0.5 km of another slow vessel, so a
  rendezvous needs two vessels, and the alert names the partner.
- **Honest evaluation.** Metrics use the same threshold the dashboard uses, are reported on unseen seeds, and
  include precision@k, because analysts work from the top of a ranked list.

## Project layout

```
src/msas/
  config.py        every tunable parameter (one frozen dataclass)
  geo.py           vectorised haversine, bearing, heading difference
  simulate.py      scenario generator (normal, loitering, reversal, rendezvous pair, dark, hard negatives)
  correlation.py   radar <-> AIS matching
  anomaly.py       features, DBSCAN, rule scoring with reasons
  risk.py          fusion and tiers
  evaluation.py    metrics and multi-seed benchmark
  dashboard.py     self-contained HTML dashboard
  cli.py           `msas run` / `msas benchmark`
tests/             regression tests for every v0.1 bug, plus unit and end-to-end tests
```

## Limitations

- Simulated data only. Real historical AIS (for example, NOAA Marine Cadastre exports) is the next step.
- Radar is simulated as perfect detection with position noise. There is no clutter, no missed detections,
  and no Kalman-filter track prediction yet.
- The correlator is O(n·m) per minute. Fine for hundreds of vessels; thousands would need spatial indexing
  (KD-tree or geohash buckets) before assignment.
- DBSCAN parameters suit a 16-vessel fleet and would need re-tuning on a larger, labelled dataset.
- EO/IR camera metadata isn't fused yet. Only radar and AIS are used.

## Roadmap

1. Serve results through a FastAPI backend (`/alerts`, `/vessels/{id}/track`, WebSocket replay) and deploy it.
2. Load real historical AIS data and run a scale test with thousands of vessels.
3. Add a Kalman filter for track prediction inside the correlator.
4. Whitelist known local fishing vessels to cut dark-vessel noise further.

## Changelog

**v0.2**
- Fixed the inverted risk ranking (dark-only vessels had outranked all real threats).
- Fixed the evaluation threshold mismatch (metrics at 20, dashboard tiers at 40).
- Fixed the loitering scenario (the vessel had left the zone before slowing down).
- Made correlation position-only (v0.1 looked AIS up by radar track ID).
- Made rendezvous a real two-vessel meeting.
- Added hard negatives, held-out multi-seed benchmarking, and precision@k.
- Added dashboard playback (time slider), XSS-safe rendering, and a mobile layout.
- Restructured as a package with a CLI, config, logging, 30 tests, ruff, and GitHub Actions CI.
- Moved the scenario offshore (the zone had sat on the Goa mainland); vessels steer gently away from an
  approximate coastline, and a test checks that no track touches land.
- Added a GitHub Pages workflow that re-runs the pipeline and redeploys the live dashboard on every push to `main`.
- Switched map tiles to Esri's dark basemap, which loads without an API key even when the dashboard is
  opened from disk.
