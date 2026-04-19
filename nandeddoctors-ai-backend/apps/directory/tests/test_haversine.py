"""Pure-Python unit tests for _haversine_km.

These tests require no database — they exercise only the math helper.
All tests are marked @pytest.mark.unit to skip the DB fixture.
"""
import pytest

from apps.directory.views import _haversine_km


@pytest.mark.unit
def test_same_point_is_zero():
    """Distance from a point to itself must be exactly 0."""
    assert _haversine_km(19.15, 77.30, 19.15, 77.30) == 0.0


@pytest.mark.unit
def test_nanded_to_mumbai_in_range():
    """Nanded (~19.15, 77.30) to Mumbai (~19.07, 72.88) should be 400–500 km."""
    dist = _haversine_km(19.15, 77.30, 19.07, 72.88)
    assert 400 < dist < 500, f"Expected 400–500 km, got {dist:.2f} km"


@pytest.mark.unit
def test_symmetry():
    """Distance A→B must equal distance B→A (commutativity of great-circle)."""
    a_to_b = _haversine_km(19.15, 77.30, 19.07, 72.88)
    b_to_a = _haversine_km(19.07, 72.88, 19.15, 77.30)
    assert abs(a_to_b - b_to_a) < 1e-9
