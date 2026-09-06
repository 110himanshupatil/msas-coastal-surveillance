# MSAS Prototype — Maritime Security Analytics Software

A runnable, end-to-end demo of the pipeline described in the iDEX problem
statement: AIS–radar correlation, behavioural anomaly detection, explainable
risk scoring, and a web dashboard — built on **simulated** data so it works
completely offline, with no live sensor feed required.

## What this demonstrates (maps to the problem statement)

| Problem statement requirement | Where it's implemented |
|---|---|
| AIS–radar correlation, dark-vessel flagging | `correlation_engine.py` |
| Behavioural anomaly detection (loitering, course reversal, rendezvous) | `anomaly_detection.py` (DBSCAN + rule-based checks) |
| Risk scoring & prioritized alerting | `risk_scoring.py` |
| Explainability (every alert states *why*) | `reasons` list attached to every alert |
| Unified dashboard, historical playback of tracks | `dashboard.html` (Leaflet map, ranked alert panel) |
| Benchmarking (precision/recall, false-alert rate) | `evaluate()` in `risk_scoring.py`, printed by `main.py` |

## How to run

```bash
pip install numpy scikit-learn --break-system-packages   # if not already installed
python3 main.py
```

This prints a risk-ranked alert list and evaluation metrics to the console,
writes `alerts.json` (raw output), and writes `dashboard.html` — open that
file directly in any browser, no server needed.

## Current demo results

On the generated scenario (16 vessels, 3 genuine "threats": one dark vessel
lurking pattern, one course-reversal, one rendezvous-style slow-down, plus
3 vessels that are dark but behaviourally unremarkable — e.g. a fishing
boat with AIS simply switched off):

- **Recall: 100%** — every simulated threat is caught.
- **Precision: ~50%** — half of what gets flagged is a genuine threat; the
  rest are "dark but otherwise normal" vessels, which is a realistic
  false-alert source in real coastal surveillance (this is exactly the
  "alert fatigue" problem the statement describes).
- **False-alert rate: ~19%** of all tracked vessels.

This is a fair number to lead with in a pitch: it shows the system reduces
manual cross-referencing to a short ranked list instead of raw contacts,
while being upfront that dark-vessel detection alone is a blunt signal that
needs the anomaly layer (or a vessel-history whitelist) to sharpen further —
a natural "Milestone 2" improvement to propose.

## File-by-file

- `generate_data.py` — simulates 2 hours of radar tracks + AIS broadcasts
  for 16 vessels, with a subset scripted to loiter, reverse course, or
  perform a rendezvous-style stop near a restricted zone. Also generates
  ground-truth threat labels (only possible in simulation — a real system
  won't have these upfront, which is the whole point of the analytics layer).
- `correlation_engine.py` — matches radar positions to AIS positions
  within a distance/time threshold; flags persistent mismatches as
  dark-vessel candidates. **Note:** in a real system this must match on
  position alone (radar has no vessel ID); this demo simplifies that for
  clarity but the matching logic itself doesn't cheat by using the ID.
- `anomaly_detection.py` — extracts trajectory features (speed variance,
  max course change, distance to restricted zone, loiter time) and runs
  DBSCAN clustering to flag vessels that don't fit the fleet's normal
  pattern-of-life, combined with rule-based explanations.
- `risk_scoring.py` — fuses the two signals into one 0–100 score with a
  tier (LOW/MEDIUM/HIGH) and a plain-English reasons list; also computes
  precision/recall/false-alert-rate against ground truth.
- `main.py` — runs the full pipeline and generates `dashboard.html`.
- `dashboard.html` — self-contained Leaflet map + ranked alert sidebar;
  click an alert to jump the map to that vessel.

## Honest limitations (say this upfront in your submission, don't hide it)

- Data is **simulated**, not live/historical AIS or real radar feeds. The
  README above documents where to plug in real data sources (AISHub,
  MarineTraffic historical exports) per the original build plan.
- The correlation engine uses simple distance thresholding rather than a
  full Kalman-filter track predictor — good enough to prove the concept,
  called out as a next step in the build plan (Phase 2).
- DBSCAN parameters (`eps`, `min_samples`) are tuned by eye on a 16-vessel
  demo fleet; a real deployment needs this re-tuned on a much larger,
  labeled historical dataset.
- EO/IR camera metadata fusion isn't implemented in this prototype — only
  radar + AIS, since that's the highest-value pair to demonstrate first.

## Natural next steps (good talking points if asked "what's left")

1. Swap simulated data for real historical AIS (AISHub) + a synthetic
   radar generator seeded from real coastline geometry.
2. Replace the distance-threshold correlator with a proper Kalman filter
   for track prediction, per the original architecture.
3. Add a vessel-history whitelist (known local fishing boats) to cut the
   false-alert rate from dark-vessel flags without hurting recall.
4. Add the EO/IR metadata as a third fusion input.
