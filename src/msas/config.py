"""All tunable parameters in one place, so experiments change config, not code."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Zone:
    # Offshore restricted area ~45 km west of Goa (all scenario geography is at sea)
    lat: float = 15.30
    lon: float = 73.45
    radius_km: float = 8.0


@dataclass(frozen=True)
class Bounds:
    lat_min: float = 15.00
    lat_max: float = 15.60
    lon_min: float = 73.05
    lon_max: float = 73.65


# Approximate Konkan/Goa coastline as (lat, lon) points, south to north.
# Coarse on purpose: it only has to keep simulated vessels off land.
COASTLINE: tuple[tuple[float, float], ...] = (
    (14.6, 74.10), (14.8, 74.05), (15.0, 73.98), (15.3, 73.90), (15.45, 73.78),
    (15.6, 73.73), (15.8, 73.65), (16.0, 73.47), (16.2, 73.40), (16.5, 73.33),
)


@dataclass(frozen=True)
class Config:
    # --- scenario ---------------------------------------------------------
    seed: int = 42
    n_minutes: int = 120
    n_normal: int = 7
    n_dark_normal: int = 3
    zone: Zone = field(default_factory=Zone)
    bounds: Bounds = field(default_factory=Bounds)

    # --- AIS realism (AIS is never a perfect copy of radar) ---------------
    ais_noise_km: float = 0.08       # GPS + reporting jitter
    ais_dropout_prob: float = 0.05   # individual missed broadcasts

    # --- correlation ------------------------------------------------------
    gate_km: float = 1.0             # max radar<->AIS distance for a valid match
    dark_threshold_min: int = 15     # unmatched this long -> dark-vessel candidate

    # --- anomaly detection ------------------------------------------------
    dbscan_eps: float = 1.4
    dbscan_min_samples: int = 3  # 2 lets a pair of similar threats form their own 'normal' cluster
    slow_knots: float = 1.5
    sharp_turn_deg: float = 90.0
    rendezvous_dist_km: float = 0.5
    rendezvous_slow_knots: float = 2.5

    # --- risk fusion ------------------------------------------------------
    dark_weight: float = 20.0          # dark alone is a weak signal
    anomaly_weight: float = 0.8
    dark_and_anomalous_bonus: float = 25.0
    dark_anomaly_min: float = 30.0     # anomaly score needed to earn the bonus
    tier_high: float = 60.0
    tier_medium: float = 35.0

    @property
    def alert_threshold(self) -> float:
        """An 'alert' is anything an analyst is shown: MEDIUM or above."""
        return self.tier_medium
