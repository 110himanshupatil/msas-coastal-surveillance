"""Regression tests: the scripted behaviours actually happen."""

from msas.config import Config
from msas.geo import haversine_km
from msas.simulate import DARK_BEHAVIOURS, coast_lon, generate_scenario


def _of(scenario, behaviour):
    return [t for t, b in scenario.behaviours.items() if b == behaviour]


def test_loitering_vessel_stays_slow_inside_zone():
    # Bug in v0.1: the loiterer sailed out of the zone before slowing down.
    for seed in range(10):
        s = generate_scenario(Config(seed=seed))
        z = s.config.zone
        for tid in _of(s, "loitering") + _of(s, "dark_loitering"):
            inside_slow = sum(
                haversine_km(p["lat"], p["lon"], z.lat, z.lon) <= z.radius_km and p["speed_knots"] <= 1.5
                for p in s.radar_tracks[tid]
            )
            assert inside_slow >= 100, (seed, tid, inside_slow)


def test_rendezvous_involves_two_vessels_meeting():
    s = generate_scenario(Config(seed=3))
    a, b = _of(s, "rendezvous")
    ta, tb = s.radar_tracks[a], s.radar_tracks[b]
    pairs = zip(ta[50:75], tb[50:75], strict=True)
    close = sum(haversine_km(p["lat"], p["lon"], q["lat"], q["lon"]) < 0.5 for p, q in pairs)
    assert close >= 20


def test_ais_does_not_leak_radar_ids_or_copy_positions():
    s = generate_scenario(Config(seed=1))
    reports = [r for step in s.ais_by_time for r in step]
    assert not {r["mmsi"] for r in reports} & set(s.radar_tracks)
    tid, mmsi = next(iter(s.true_mmsi.items()))
    t0 = next(r for r in s.ais_by_time[0] if r["mmsi"] == mmsi) if any(
        r["mmsi"] == mmsi for r in s.ais_by_time[0]) else None
    if t0:
        assert (t0["lat"], t0["lon"]) != (s.radar_tracks[tid][0]["lat"], s.radar_tracks[tid][0]["lon"])


def test_dark_vessels_never_broadcast():
    s = generate_scenario(Config(seed=5))
    for tid, beh in s.behaviours.items():
        assert (tid in s.true_mmsi) == (beh not in DARK_BEHAVIOURS)


def test_same_seed_is_reproducible():
    assert generate_scenario(Config(seed=9)).radar_tracks == generate_scenario(Config(seed=9)).radar_tracks


def test_every_vessel_stays_at_sea():
    # v0.2.0 placed the zone on the Goa mainland; tracks crossed land on the map.
    for seed in range(30):
        s = generate_scenario(Config(seed=seed))
        for tid, track in s.radar_tracks.items():
            for p in track:
                assert p["lon"] < coast_lon(p["lat"]), (seed, tid, p)
