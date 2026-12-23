"""
Radar <-> AIS correlation by position only.

At each timestep we build a cost matrix of great-circle distances between radar
contacts and AIS reports, then solve an optional one-to-one assignment.

The assignment explicitly includes an unmatched option for every radar contact.
Its penalty is chosen so the solver first maximizes the number of valid
within-gate matches, then minimizes total distance among assignments with that
maximum cardinality. This avoids a subtle failure of a plain rectangular
Hungarian assignment: a globally shorter assignment can contain an out-of-gate
pair and cause a second, perfectly valid match to be discarded.

A radar track that stays unmatched for longer than a threshold is a
dark-vessel candidate. Radar track IDs and AIS MMSIs are never compared.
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
    matched_mmsi: str | None
    match_ratio: float
    max_unmatched_minutes: int
    dark_flag: bool


def match_timestep(radar: np.ndarray, ais: np.ndarray, gate_km: float) -> dict[int, int]:
    """Return maximum-cardinality gated matches as {radar_index: ais_index}.

    radar and ais are arrays of shape (n, 2) / (m, 2), holding (lat, lon).
    Among assignments with the same number of valid matches, the one with the
    smallest total great-circle distance is selected.
    """
    if gate_km < 0:
        raise ValueError("gate_km must be non-negative")
    if len(radar) == 0 or len(ais) == 0:
        return {}

    distances = haversine_km(
        radar[:, None, 0],
        radar[:, None, 1],
        ais[None, :, 0],
        ais[None, :, 1],
    )

    n_radar, n_ais = distances.shape
    # There is one private dummy column per radar row, so every radar contact
    # can remain unmatched without competing for another contact's dummy.
    # The penalty exceeds the largest possible aggregate distance saving from
    # changing all real assignments, making match cardinality the first goal.
    unmatched_cost = (n_radar + 1) * (gate_km + 1.0)
    forbidden_cost = unmatched_cost * (n_radar + n_ais + 1)

    costs = np.full((n_radar, n_ais + n_radar), unmatched_cost, dtype=float)
    costs[:, :n_ais] = np.where(distances <= gate_km, distances, forbidden_cost)

    rows, cols = linear_sum_assignment(costs)
    return {
        int(row): int(col)
        for row, col in zip(rows, cols, strict=True)
        if col < n_ais and distances[row, col] <= gate_km
    }


def correlate(scenario: Scenario) -> dict[str, CorrelationResult]:
    cfg = scenario.config
    ids = scenario.track_ids
    matches: dict[str, list[str | None]] = {tid: [] for tid in ids}

    for t in range(cfg.n_minutes):
        radar = np.array(
            [
                [scenario.radar_tracks[tid][t]["lat"], scenario.radar_tracks[tid][t]["lon"]]
                for tid in ids
            ]
        )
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
