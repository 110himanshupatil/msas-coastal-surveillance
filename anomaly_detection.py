"""
anomaly_detection.py
---------------------
Behavioural anomaly detection over vessel trajectories.

Approach (matching the architecture doc's "trajectory embedding + clustering"):
  1. Extract per-vessel features: speed variance, max course change, min
     distance ever reached to the restricted zone, and time spent at
     near-zero speed ("loitering") inside/near the zone.
  2. Standardize features and run DBSCAN. Points DBSCAN calls "noise"
     (label == -1) are treated as behavioural outliers relative to the
     rest of the fleet -- i.e. vessels moving unlike the normal pattern-of-life.
  3. Combine with simple rule-based flags (course reversal, loitering-in-zone)
     for explainability, since a pure ML label alone isn't "legally defensible"
     per the problem statement -- every flag needs a stated reason.
"""

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import StandardScaler

from generate_data import haversine_km


def extract_features(vessel_id, track, restricted_zone):
    speeds = np.array([p["speed_knots"] for p in track])
    headings = np.array([p["heading"] for p in track])

    heading_diffs = np.abs(np.diff(headings))
    heading_diffs = np.minimum(heading_diffs, 360 - heading_diffs)  # wraparound fix
    max_course_change = heading_diffs.max() if len(heading_diffs) else 0.0

    dists_to_zone = np.array([
        haversine_km(p["lat"], p["lon"], restricted_zone["lat"], restricted_zone["lon"])
        for p in track
    ])
    min_dist_to_zone = dists_to_zone.min()

    near_zone = dists_to_zone <= restricted_zone["radius_km"]
    slow = speeds <= 1.5
    loiter_minutes = int(np.sum(near_zone & slow))

    return {
        "vessel_id": vessel_id,
        "speed_std": float(np.std(speeds)),
        "max_course_change": float(max_course_change),
        "min_dist_to_zone_km": float(min_dist_to_zone),
        "loiter_minutes_in_zone": loiter_minutes,
    }, np.array([
        np.std(speeds),
        max_course_change,
        min_dist_to_zone,
        loiter_minutes,
    ])


def detect_anomalies(scenario, radar_tracks=None):
    tracks = radar_tracks or scenario["radar_tracks"]
    zone = scenario["restricted_zone"]

    feature_rows = []
    feature_meta = []
    for vid, track in tracks.items():
        meta, vec = extract_features(vid, track, zone)
        feature_meta.append(meta)
        feature_rows.append(vec)

    X = np.vstack(feature_rows)
    Xs = StandardScaler().fit_transform(X)

    # eps/min_samples tuned loosely for a small demo fleet
    labels = DBSCAN(eps=1.4, min_samples=2).fit_predict(Xs)

    results = {}
    for meta, label in zip(feature_meta, labels):
        vid = meta["vessel_id"]
        reasons = []
        if label == -1:
            reasons.append("behavioural outlier vs. fleet pattern-of-life (DBSCAN)")
        if meta["max_course_change"] > 90:
            reasons.append(f"abrupt course change of {meta['max_course_change']:.0f} degrees")
        if meta["loiter_minutes_in_zone"] > 10:
            reasons.append(f"loitered {meta['loiter_minutes_in_zone']} min inside/near restricted zone")
        if meta["min_dist_to_zone_km"] < 1.0:
            reasons.append("track passed within 1km of restricted zone")

        anomaly_score = 0
        anomaly_score += 40 if label == -1 else 0
        anomaly_score += min(meta["max_course_change"] / 180 * 30, 30)
        anomaly_score += min(meta["loiter_minutes_in_zone"] / 30 * 30, 30)

        results[vid] = {
            **meta,
            "cluster_label": int(label),
            "anomaly_score": round(min(anomaly_score, 100), 1),
            "anomaly_reasons": reasons,
        }
    return results


if __name__ == "__main__":
    from generate_data import generate_scenario
    scenario = generate_scenario()
    anomalies = detect_anomalies(scenario)
    for vid, r in sorted(anomalies.items(), key=lambda kv: -kv[1]["anomaly_score"]):
        print(f"{vid}: score={r['anomaly_score']:5.1f}  reasons={r['anomaly_reasons']}")
