"""
Radar <-> AIS correlation by position only.

At each timestep we build a cost matrix of great-circle distances between all
radar contacts and all AIS reports, solve the optimal one-to-one assignment
(Hungarian algorithm), and accept only pairs inside a distance gate. A radar
track that stays unmatched for longer than a threshold is a dark-vessel
candidate. Radar track IDs and AIS MMSIs are never compared.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from .geo import haversine_km
from .simulate import Scenario


@dataclass
class CorrelationResult:
    track_id: str
    matched_mmsi: str | None       # most frequent AIS identity matched to this track
    match_ratio: float             # fraction of timesteps with a valid match
    max_unmatched_minutes: int
    dark_flag: bool


def match_timestep(radar: np.ndarray, ais: np.ndarray, gate_km: float) -> dict[int, int]:
    """Return {radar_index: ais_index} for gated optimal matches.

    radar, ais: arrays of shape (n, 2) / (m, 2) holding (lat, lon).
    """
    if len(radar) == 0 or len(ais) == 0:
        return {}
    cost = haversine_km(radar[:, None, 0], radar[:, None, 1], ais[None, :, 0], ais[None, :, 1])
    rows, cols = linear_sum_assignment(cost)
    return {int(r): int(c) for r, c in zip(rows, cols, strict=True) if cost[r, c] <= gate_km}


def correlate(scenario: Scenario) -> dict[str, CorrelationResult]:
    cfg = scenario.config
    ids = scenario.track_ids
    matches: dict[str, list[str | None]] = {tid: [] for tid in ids}

    for t in range(cfg.n_minutes):
        radar = np.array([[scenario.radar_tracks[tid][t]["lat"],
                           scenario.radar_tracks[tid][t]["lon"]] for tid in ids])
        reports = scenario.ais_by_time[t]
        ais = np.array([[r["lat"], r["lon"]] for r in reports]).reshape(-1, 2)
        assigned = match_timestep(radar, ais, cfg.gate_km)
        for i, tid in enumerate(ids):
            j = assigned.get(i)
            matches[tid].append(reports[j]["mmsi"] if j is not None else None)

    results = {}
    for tid, seq in matches.items():
        run = longest = 0
        for m in seq:
            run = 0 if m is not None else run + 1
            longest = max(longest, run)
        hits = [m for m in seq if m is not None]
        results[tid] = CorrelationResult(
            track_id=tid,
            matched_mmsi=Counter(hits).most_common(1)[0][0] if hits else None,
            match_ratio=round(len(hits) / len(seq), 3),
            max_unmatched_minutes=longest,
            dark_flag=longest >= cfg.dark_threshold_min,
        )
    return results
