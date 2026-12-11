"""Geodesy helpers. Vectorised so they accept scalars or numpy arrays."""

from __future__ import annotations

import numpy as np

EARTH_RADIUS_KM = 6371.0
KM_PER_DEG_LAT = 111.0
KNOT_KM_PER_MIN = 1.852 / 60


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dlmb = np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def bearing_deg(lat1, lon1, lat2, lon2) -> float:
    """Initial bearing from point 1 to point 2, degrees clockwise from north."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dlmb = np.radians(lon2 - lon1)
    x = np.sin(dlmb) * np.cos(p2)
    y = np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dlmb)
    return float(np.degrees(np.arctan2(x, y)) % 360)


def heading_diff_deg(a, b):
    """Smallest absolute angle between two headings (handles 350 -> 10 = 20)."""
    d = np.abs(np.asarray(a) - np.asarray(b)) % 360
    return np.minimum(d, 360 - d)


def offset(lat: float, lon: float, dist_km: float, heading: float) -> tuple[float, float]:
    """Move a point dist_km along heading (flat-earth approx, fine at these scales)."""
    h = np.radians(heading)
    dlat = dist_km * np.cos(h) / KM_PER_DEG_LAT
    dlon = dist_km * np.sin(h) / (KM_PER_DEG_LAT * np.cos(np.radians(lat)))
    return lat + dlat, lon + dlon
