"""
generate_data.py
-----------------
Simulates a coastal surveillance scenario for the MSAS prototype.

Produces:
  - radar_tracks: every physical vessel detected by radar (ground truth positions)
  - ais_reports: AIS broadcasts (a subset of radar tracks; "dark" vessels don't broadcast)

Also embeds a small set of "ground truth" threat labels so we can measure
precision/recall of the pipeline later (this is only possible because we
control the simulation -- in a real deployment these labels wouldn't exist
up front, which is exactly the analytics gap MSAS is meant to fill).
"""

import numpy as np

RNG = np.random.default_rng(42)

# Simple bounding box standing in for a stretch of Indian coastline (illustrative, not real geography)
LAT_MIN, LAT_MAX = 15.00, 15.60
LON_MIN, LON_MAX = 73.60, 74.20

# A "restricted zone" (e.g. near a naval installation / IMBL) as a circle
RESTRICTED_ZONE = {"lat": 15.30, "lon": 73.90, "radius_km": 8.0}

N_MINUTES = 120  # 2-hour simulation window, 1-minute steps
N_VESSELS = 16


def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlmb = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(a))


def make_vessel(vessel_id, behaviour):
    """Generate a full 120-minute track for one vessel given a behaviour profile."""
    if behaviour == "loitering":
        # start near the restricted zone so the loiter actually happens inside it
        lat = RESTRICTED_ZONE["lat"] + RNG.uniform(-0.03, 0.03)
        lon = RESTRICTED_ZONE["lon"] + RNG.uniform(-0.03, 0.03)
    else:
        lat = RNG.uniform(LAT_MIN, LAT_MAX)
        lon = RNG.uniform(LON_MIN, LON_MAX)
    heading = RNG.uniform(0, 360)
    speed_knots = RNG.uniform(6, 14)

    track = []
    for t in range(N_MINUTES):
        if behaviour == "loitering" and t > 25:
            speed_knots = RNG.uniform(0.1, 1.0)  # barely moving = loitering, sustained
        elif behaviour == "course_reversal" and t == 60:
            heading = (heading + 175) % 360  # sudden reversal near mid-track
        elif behaviour == "rendezvous" and t == 50:
            heading = (heading + 140) % 360  # sharp diversion to meet another contact
            speed_knots = 2.0
        elif behaviour == "rendezvous" and 50 < t <= 75:
            speed_knots = 2.0  # holds near-stationary during the "meeting"

        # simple kinematics: knots -> km per minute
        dist_km = speed_knots * 1.852 / 60
        dlat = (dist_km / 111.0) * np.cos(np.radians(heading))
        dlon = (dist_km / (111.0 * np.cos(np.radians(lat)))) * np.sin(np.radians(heading))
        lat += dlat + RNG.normal(0, 0.0003)
        lon += dlon + RNG.normal(0, 0.0003)
        heading = (heading + RNG.normal(0, 3)) % 360

        track.append({
            "t": t, "lat": round(lat, 5), "lon": round(lon, 5),
            "speed_knots": round(max(speed_knots, 0), 2),
            "heading": round(heading, 1),
        })
    return {"vessel_id": vessel_id, "behaviour": behaviour, "track": track}


def generate_scenario():
    behaviours = (
        ["normal"] * 10
        + ["loitering", "course_reversal", "rendezvous"]
        + ["dark_normal"] * 3  # dark vessels with otherwise unremarkable movement
    )
    RNG.shuffle(behaviours)

    vessels = [make_vessel(f"V{i:02d}", b) for i, b in enumerate(behaviours)]

    # Ground truth: which vessels SHOULD be flagged as threats (for evaluation only)
    ground_truth_threats = {
        v["vessel_id"] for v in vessels
        if v["behaviour"] in ("loitering", "course_reversal", "rendezvous")
        or v["behaviour"].startswith("dark") and v["behaviour"] != "dark_normal"
    }

    radar_tracks = {v["vessel_id"]: v["track"] for v in vessels}

    # AIS: every vessel broadcasts EXCEPT true "dark" vessels (behaviour starts with "dark")
    ais_reports = {
        v["vessel_id"]: v["track"]
        for v in vessels
        if not v["behaviour"].startswith("dark")
    }

    meta = {v["vessel_id"]: v["behaviour"] for v in vessels}

    return {
        "radar_tracks": radar_tracks,
        "ais_reports": ais_reports,
        "meta": meta,
        "ground_truth_threats": sorted(ground_truth_threats),
        "restricted_zone": RESTRICTED_ZONE,
        "bounds": {"lat_min": LAT_MIN, "lat_max": LAT_MAX, "lon_min": LON_MIN, "lon_max": LON_MAX},
    }


if __name__ == "__main__":
    scenario = generate_scenario()
    print(f"Vessels: {len(scenario['radar_tracks'])}")
    print(f"AIS-broadcasting vessels: {len(scenario['ais_reports'])}")
    print(f"Dark vessels (radar-only): {len(scenario['radar_tracks']) - len(scenario['ais_reports'])}")
    print(f"Ground truth threats: {scenario['ground_truth_threats']}")
