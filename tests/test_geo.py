import numpy as np
import pytest

from msas.geo import bearing_deg, haversine_km, heading_diff_deg, offset


def test_one_degree_latitude_is_about_111_km():
    assert haversine_km(0, 0, 1, 0) == pytest.approx(111.19, abs=0.05)


def test_haversine_zero_and_vectorised():
    assert haversine_km(15.3, 73.9, 15.3, 73.9) == 0
    d = haversine_km(np.array([0, 0]), np.array([0, 0]), np.array([1, 0]), np.array([0, 1]))
    assert d.shape == (2,)


@pytest.mark.parametrize("a,b,expected", [(350, 10, 20), (10, 350, 20), (0, 180, 180), (90, 90, 0)])
def test_heading_diff_wraps_around(a, b, expected):
    assert heading_diff_deg(a, b) == pytest.approx(expected)


def test_offset_and_bearing_agree():
    lat, lon = offset(15.0, 74.0, 5.0, 60.0)
    assert haversine_km(15.0, 74.0, lat, lon) == pytest.approx(5.0, rel=0.01)
    assert bearing_deg(15.0, 74.0, lat, lon) == pytest.approx(60.0, abs=0.5)
