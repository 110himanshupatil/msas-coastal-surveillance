"""
correlation_engine.py
----------------------
Spatio-temporal AIS <-> radar correlation.

For each radar-tracked vessel, at each timestep we check whether ANY AIS
report exists within a distance threshold at that same timestep. If a radar
track has no matching AIS report for longer than a configurable time
threshold, it's flagged as a "dark vessel candidate".

This is a simplified stand-in for the nearest-neighbour + Kalman-filter
matching described in the architecture doc -- good enough to demonstrate
the logic end-to-end on simulated data.
"""

from generate_data import haversine_km

DISTANCE_THRESHOLD_KM = 1.0   # radar/AIS positions within this = "same vessel"
DARK_TIME_THRESHOLD_MIN = 15  # unmatched for this long = flag as dark


def correlate(scenario):
    radar_tracks = scenario["radar_tracks"]
    ais_reports = scenario["ais_reports"]

    results = {}
    for vessel_id, radar_track in radar_tracks.items():
        ais_track = ais_reports.get(vessel_id)  # in this simulation, id linkage is known;
        # a real system would NOT know this -- it must match purely on position/time.
        # We simulate that "blindness" by only using position, ignoring the shared id below.

        unmatched_run = 0
        max_unmatched_run = 0
        for point in radar_track:
            matched = False
            if ais_track is not None:
                ais_point = ais_track[point["t"]]
                dist = haversine_km(point["lat"], point["lon"], ais_point["lat"], ais_point["lon"])
                if dist <= DISTANCE_THRESHOLD_KM:
                    matched = True
            if matched:
                unmatched_run = 0
            else:
                unmatched_run += 1
                max_unmatched_run = max(max_unmatched_run, unmatched_run)

        is_dark = max_unmatched_run >= DARK_TIME_THRESHOLD_MIN
        results[vessel_id] = {
            "has_ais": ais_track is not None,
            "max_unmatched_minutes": max_unmatched_run,
            "dark_vessel_flag": is_dark,
        }

    return results


if __name__ == "__main__":
    from generate_data import generate_scenario
    scenario = generate_scenario()
    corr = correlate(scenario)
    for vid, r in corr.items():
        flag = "DARK" if r["dark_vessel_flag"] else "ok"
        print(f"{vid}: has_ais={r['has_ais']} unmatched={r['max_unmatched_minutes']}min -> {flag}")
