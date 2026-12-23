import numpy as np

from msas.correlation import correlate, match_timestep


def test_match_timestep_is_one_to_one_and_gated():
    radar = np.array([[15.0, 74.0], [15.1, 74.1], [15.3, 74.3]])
    ais = np.array([[15.1001, 74.1001], [15.0001, 74.0001]])  # shuffled, third vessel dark
    assert match_timestep(radar, ais, gate_km=1.0) == {0: 1, 1: 0}


def test_match_rejects_pairs_outside_gate():
    radar = np.array([[15.0, 74.0]])
    ais = np.array([[15.2, 74.2]])  # ~31 km away
    assert match_timestep(radar, ais, gate_km=1.0) == {}


def test_maximizes_valid_matches_before_minimizing_distance():
    # The shortest unconstrained assignment is (radar 0 -> AIS 0,
    # radar 1 -> AIS 1), but its second pair is outside the 1 km gate.
    # The cross-assignment contains two valid matches and must win.
    radar = np.array([
        [-0.00763790, -0.00279472],
        [-0.00812826,  0.00199049],
    ])
    ais = np.array([
        [-0.00479272, -0.00471321],
        [-0.00423344, -0.00804569],
    ])
    assert match_timestep(radar, ais, gate_km=1.0) == {0: 1, 1: 0}


def test_empty_inputs():
    assert match_timestep(np.empty((0, 2)), np.array([[1.0, 1.0]]), 1.0) == {}
    assert match_timestep(np.array([[1.0, 1.0]]), np.empty((0, 2)), 1.0) == {}


def test_negative_gate_is_rejected():
    with np.testing.assert_raises(ValueError):
        match_timestep(np.array([[1.0, 1.0]]), np.array([[1.0, 1.0]]), -1.0)


def test_correlation_recovers_identities_from_position_only(result):
    s = result.scenario
    for tid, c in result.correlation.items():
        assert c.matched_mmsi == s.true_mmsi.get(tid)
        assert c.dark_flag == (tid not in s.true_mmsi)


def test_short_ais_dropouts_do_not_trigger_dark_flag(result):
    for tid in result.scenario.true_mmsi:
        assert result.correlation[tid].max_unmatched_minutes < result.scenario.config.dark_threshold_min


def test_correlation_ignores_ids_entirely(result):
    # Rename every radar track; correlation output must be unchanged up to the renaming.
    s = result.scenario
    renamed = {f"X{tid}": track for tid, track in s.radar_tracks.items()}
    s2 = type(s)(s.config, renamed, s.ais_by_time, {}, set())
    c2 = correlate(s2)
    for tid, c in result.correlation.items():
        assert c2[f"X{tid}"].matched_mmsi == c.matched_mmsi
