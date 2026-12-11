"""
Behavioural anomaly detection.

1. Extract per-track features, including one pairwise feature (time spent
   alongside another slow vessel) so a rendezvous needs two participants.
2. Standardise and run DBSCAN; noise points (label -1) are outliers relative
   to the fleet's pattern-of-life.
3. Add rule-based components so every point of score has a stated reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import StandardScaler

from .config import Config
from .geo import haversine_km, heading_diff_deg
from .simulate import Scenario

UNDERWAY_KNOTS = 3.0  # below this, a tracker's course estimate is mostly noise

FEATURE_NAMES = (
    "speed_std",
    "max_course_change",
    "min_dist_to_zone_km",
    "loiter_minutes_in_zone",
    "rendezvous_minutes",
)


@dataclass
class AnomalyResult:
    track_id: str
    features: dict[str, float]
    rendezvous_partner: str | None
    is_outlier: bool
    anomaly_score: float
    reasons: list[str] = field(default_factory=list)


def _rendezvous_minutes(scenario: Scenario, cfg: Config) -> tuple[np.ndarray, list[str | None]]:
    """For each track, longest time spent close to another slow vessel."""
    ids = scenario.track_ids
    n = len(ids)
    lat = np.array([[p["lat"] for p in scenario.radar_tracks[i]] for i in ids])   # (n, T)
    lon = np.array([[p["lon"] for p in scenario.radar_tracks[i]] for i in ids])
    spd = np.array([[p["speed_knots"] for p in scenario.radar_tracks[i]] for i in ids])

    together = np.zeros((n, n), dtype=int)
    for t in range(lat.shape[1]):
        d = haversine_km(lat[:, None, t], lon[:, None, t], lat[None, :, t], lon[None, :, t])
        slow = spd[:, t] < cfg.rendezvous_slow_knots
        close = (d < cfg.rendezvous_dist_km) & slow[:, None] & slow[None, :]
        np.fill_diagonal(close, False)
        together += close
    best = together.argmax(axis=1)
    minutes = together.max(axis=1)
    partners = [ids[j] if minutes[i] > 0 else None for i, j in enumerate(best)]
    return minutes, partners


def extract_features(track: list[dict], cfg: Config) -> dict[str, float]:
    speeds = np.array([p["speed_knots"] for p in track])
    headings = np.array([p["heading"] for p in track])
    lat = np.array([p["lat"] for p in track])
    lon = np.array([p["lon"] for p in track])

    underway = (speeds[1:] >= UNDERWAY_KNOTS) & (speeds[:-1] >= UNDERWAY_KNOTS)
    turns = heading_diff_deg(headings[1:], headings[:-1])[underway]

    dist = haversine_km(lat, lon, cfg.zone.lat, cfg.zone.lon)
    in_zone = dist <= cfg.zone.radius_km
    return {
        "speed_std": float(speeds.std()),
        "max_course_change": float(turns.max()) if turns.size else 0.0,
        "min_dist_to_zone_km": float(dist.min()),
        "loiter_minutes_in_zone": float(np.sum(in_zone & (speeds <= cfg.slow_knots))),
    }


def score(features: dict[str, float], is_outlier: bool, partner: str | None,
          cfg: Config) -> tuple[float, list[str]]:
    s, reasons = 0.0, []
    if is_outlier:
        s += 30
        reasons.append("moves unlike the rest of the fleet (DBSCAN outlier)")

    cc = features["max_course_change"]
    if cc > cfg.sharp_turn_deg:
        # Reversals (~180 deg) are the suspicious pattern; ordinary sharp turns score little.
        s += min((cc - cfg.sharp_turn_deg) / 90 * 35, 35)
        label = "course reversal" if cc >= 150 else "sharp course change"
        reasons.append(f"{label} of {cc:.0f} degrees while underway")

    loiter = features["loiter_minutes_in_zone"]
    if loiter > 10:
        s += min(loiter / 30 * 40, 40)
        reasons.append(f"loitered {loiter:.0f} min inside the restricted zone")

    rv = features["rendezvous_minutes"]
    if rv >= 10:
        s += min(rv / 15 * 40, 40)
        reasons.append(f"held station alongside {partner} for {rv:.0f} min (possible rendezvous)")

    if features["min_dist_to_zone_km"] <= cfg.zone.radius_km:
        s += 10
        reasons.append("entered the restricted zone")
    return round(min(s, 100.0), 1), reasons


def detect_anomalies(scenario: Scenario) -> dict[str, AnomalyResult]:
    cfg = scenario.config
    ids = scenario.track_ids
    rv_minutes, partners = _rendezvous_minutes(scenario, cfg)

    feats = []
    for i, tid in enumerate(ids):
        f = extract_features(scenario.radar_tracks[tid], cfg)
        f["rendezvous_minutes"] = float(rv_minutes[i])
        feats.append(f)

    X = np.array([[f[k] for k in FEATURE_NAMES] for f in feats])
    labels = DBSCAN(eps=cfg.dbscan_eps, min_samples=cfg.dbscan_min_samples).fit_predict(
        StandardScaler().fit_transform(X)
    )

    results = {}
    for tid, f, label, partner in zip(ids, feats, labels, partners, strict=True):
        outlier = bool(label == -1)
        s, reasons = score(f, outlier, partner, cfg)
        results[tid] = AnomalyResult(tid, f, partner, outlier, s, reasons)
    return results
