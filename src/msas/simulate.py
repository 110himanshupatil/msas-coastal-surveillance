"""
Simulated coastal scenario: radar tracks for every vessel, AIS broadcasts for
the cooperative ones.

Design choices that keep the evaluation honest:
  * Radar track IDs (T00, T01, ...) and AIS identities (9-digit MMSIs) are
    unrelated. The correlator must link them by position alone.
  * AIS positions carry their own noise and random dropouts, so they are never
    a perfect copy of radar.
  * The fleet includes hard negatives: dark-but-harmless vessels and a vessel
    that makes one legitimate sharp turn. A detector that flags "anything
    unusual" will pay for it in precision.
  * Behaviours are shuffled, so track IDs carry no information.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import COASTLINE, Config
from .geo import KM_PER_DEG_LAT, KNOT_KM_PER_MIN, bearing_deg, haversine_km, offset

THREAT_BEHAVIOURS = frozenset(
    {"loitering", "course_reversal", "rendezvous", "dark_loitering"}
)
DARK_BEHAVIOURS = frozenset({"dark_normal", "dark_loitering"})

POS_NOISE_DEG = 0.0003  # radar position jitter, ~33 m
HEADING_NOISE_DEG = 3.0
COAST_BUFFER_DEG = 0.06   # ~6 km
SEAWARD_HEADING = 250.0   # west-south-west, away from this stretch of coast


@dataclass
class Scenario:
    config: Config
    radar_tracks: dict[str, list[dict]]
    ais_by_time: list[list[dict]]          # ais_by_time[t] = [{mmsi, lat, lon}, ...]
    behaviours: dict[str, str]             # evaluation only
    ground_truth: set[str]                 # evaluation only
    true_mmsi: dict[str, str] = field(default_factory=dict)  # evaluation only

    @property
    def track_ids(self) -> list[str]:
        return sorted(self.radar_tracks)


def _random_point(rng, cfg: Config, margin: float = 0.0) -> tuple[float, float]:
    b = cfg.bounds
    return (
        float(rng.uniform(b.lat_min + margin, b.lat_max - margin)),
        float(rng.uniform(b.lon_min + margin, b.lon_max - margin)),
    )


def _point(t, lat, lon, speed, heading) -> dict:
    return {
        "t": t,
        "lat": round(float(lat), 5),
        "lon": round(float(lon), 5),
        "speed_knots": round(float(max(speed, 0.0)), 2),
        "heading": round(float(heading % 360), 1),
    }


def coast_lon(lat: float) -> float:
    """Longitude of the (approximate) coastline at a given latitude."""
    lats, lons = zip(*COASTLINE, strict=True)
    return float(np.interp(lat, lats, lons))


def _steer_off_coast(lat: float, lon: float, heading: float) -> float:
    """Turn gently back out to sea when within ~6 km of the coastline.

    At most 10 degrees per minute: a normal helm turn, well below the sharp-turn
    threshold, so staying off the beach never looks like suspicious behaviour.
    """
    heading %= 360
    if lon > coast_lon(lat) - COAST_BUFFER_DEG:
        diff = (SEAWARD_HEADING - heading + 540) % 360 - 180   # signed, -180..180
        heading += max(-10.0, min(10.0, diff))
    return heading % 360


def _advance(rng, lat, lon, heading, speed):
    lat, lon = offset(lat, lon, speed * KNOT_KM_PER_MIN, heading)
    return lat + rng.normal(0, POS_NOISE_DEG), lon + rng.normal(0, POS_NOISE_DEG)


def _free_track(rng, cfg: Config, behaviour: str) -> list[dict]:
    """Every single-vessel behaviour (everything except rendezvous)."""
    zone = cfg.zone
    loiters = behaviour in ("loitering", "dark_loitering")

    if loiters:
        # Start well inside the zone and slow down almost immediately, so the
        # loiter genuinely happens inside it.
        lat, lon = offset(zone.lat, zone.lon, rng.uniform(0, 2.0), rng.uniform(0, 360))
    else:
        lat, lon = _random_point(rng, cfg)

    heading = float(rng.uniform(0, 360))
    speed = float(rng.uniform(6, 14))
    turn_at = int(rng.integers(30, 90))

    track = []
    for t in range(cfg.n_minutes):
        if loiters and t >= 3:
            speed = float(rng.uniform(0.1, 1.0))
        elif behaviour == "course_reversal" and t == 60:
            heading += 175
        elif behaviour == "sharp_turn" and t == turn_at:
            heading += float(rng.uniform(95, 120))  # legitimate manoeuvre, e.g. into port

        heading = _steer_off_coast(lat, lon, heading)
        lat, lon = _advance(rng, lat, lon, heading, speed)
        heading = (heading + rng.normal(0, HEADING_NOISE_DEG)) % 360
        track.append(_point(t, lat, lon, speed, heading))
    return track


def _rendezvous_pair(rng, cfg: Config) -> tuple[list[dict], list[dict]]:
    """Two vessels steer to a shared point, hold together, then part ways."""
    meet_lat, meet_lon = _random_point(rng, cfg, margin=0.15)
    arrive, depart = 50, 75
    tracks = []
    for _ in range(2):
        speed_in = float(rng.uniform(7, 11))
        approach_from = float(rng.uniform(0, 360))
        lat, lon = offset(meet_lat, meet_lon, speed_in * KNOT_KM_PER_MIN * arrive, approach_from)
        exit_heading = float(rng.uniform(0, 360))
        track = []
        for t in range(cfg.n_minutes):
            if t < arrive:
                remaining_km = haversine_km(lat, lon, meet_lat, meet_lon)
                heading = bearing_deg(lat, lon, meet_lat, meet_lon) + rng.normal(0, 1.0)
                # pace to arrive on time; allowed to speed up a little if noise put it behind
                speed = min(1.5 * speed_in, remaining_km / KNOT_KM_PER_MIN / max(arrive - t, 1))
            elif t < depart:
                # hold station next to the partner
                heading = float(rng.uniform(0, 360))
                speed = float(rng.uniform(0.1, 0.6))
                if haversine_km(lat, lon, meet_lat, meet_lon) > 0.15:
                    heading = bearing_deg(lat, lon, meet_lat, meet_lon)
                    speed = 2.0  # creep back alongside the partner
            else:
                exit_heading = _steer_off_coast(lat, lon, exit_heading + rng.normal(0, HEADING_NOISE_DEG))
                heading, speed = exit_heading, speed_in
            lat, lon = _advance(rng, lat, lon, heading, speed)
            track.append(_point(t, lat, lon, speed, heading))
        tracks.append(track)
    return tracks[0], tracks[1]


def generate_scenario(cfg: Config | None = None) -> Scenario:
    cfg = cfg or Config()
    rng = np.random.default_rng(cfg.seed)

    behaviours = (
        ["normal"] * cfg.n_normal
        + ["sharp_turn", "loitering", "course_reversal", "dark_loitering"]
        + ["dark_normal"] * cfg.n_dark_normal
        + ["rendezvous", "rendezvous"]
    )
    rng.shuffle(behaviours)
    ids = [f"T{i:02d}" for i in range(len(behaviours))]

    radar_tracks: dict[str, list[dict]] = {}
    pending_rendezvous = [tid for tid, b in zip(ids, behaviours, strict=True) if b == "rendezvous"]
    a, b = _rendezvous_pair(rng, cfg)
    radar_tracks[pending_rendezvous[0]], radar_tracks[pending_rendezvous[1]] = a, b
    for tid, beh in zip(ids, behaviours, strict=True):
        if beh != "rendezvous":
            radar_tracks[tid] = _free_track(rng, cfg, beh)

    behaviour_of = dict(zip(ids, behaviours, strict=True))

    # AIS identities are independent of radar IDs.
    true_mmsi = {
        tid: str(rng.integers(100_000_000, 999_999_999))
        for tid in ids
        if behaviour_of[tid] not in DARK_BEHAVIOURS
    }
    noise_deg = cfg.ais_noise_km / KM_PER_DEG_LAT
    ais_by_time: list[list[dict]] = [[] for _ in range(cfg.n_minutes)]
    for tid, mmsi in true_mmsi.items():
        for p in radar_tracks[tid]:
            if rng.random() < cfg.ais_dropout_prob:
                continue
            ais_by_time[p["t"]].append({
                "mmsi": mmsi,
                "lat": p["lat"] + rng.normal(0, noise_deg),
                "lon": p["lon"] + rng.normal(0, noise_deg),
            })
    for reports in ais_by_time:
        rng.shuffle(reports)  # no ordering leaks between radar and AIS

    ground_truth = {tid for tid, beh in behaviour_of.items() if beh in THREAT_BEHAVIOURS}
    return Scenario(cfg, radar_tracks, ais_by_time, behaviour_of, ground_truth, true_mmsi)
