"""Regression tests for DoctorViewSet.search tokenization.

The search action was fixed 2026-04-19 to tokenize whitespace-separated
queries and fall back to OR when AND-of-tokens returned zero rows.
"""
import pytest
from rest_framework.test import APIClient

from apps.directory.models import Doctor, Specialty


@pytest.fixture
def neuro_doctor(db):
    specialty = Specialty.objects.create(
        slug="neurology", name_en="Neurology", name_hi="न्यूरोलॉजी", name_mr="न्यूरोलॉजी"
    )
    doctor = Doctor.objects.create(
        slug="dr-test-neuro",
        name="Dr. Test Neuro",
        qualifications="MBBS, MD (General Medicine), DM (Neurology)",
        years_experience=10,
        phone="+910000000000",
        whatsapp="+910000000000",
        area="Shivaji Nagar",
        city="Nanded",
        bio_en="Treats headache and migraine.",
        bio_hi="",
        bio_mr="",
        status=Doctor.Status.PUBLISHED,
    )
    doctor.specialties.add(specialty)
    return doctor


@pytest.mark.integration
def test_single_token_query_finds_match(neuro_doctor):
    client = APIClient()
    resp = client.get("/api/v1/directory/doctors/search/", {"q": "headache"})
    assert resp.status_code == 200
    assert resp.data["count"] == 1
    assert resp.data["results"][0]["slug"] == "dr-test-neuro"


@pytest.mark.integration
def test_multi_token_and_match(neuro_doctor):
    client = APIClient()
    resp = client.get(
        "/api/v1/directory/doctors/search/", {"q": "headache neurology"}
    )
    assert resp.status_code == 200
    assert resp.data["count"] == 1


@pytest.mark.integration
def test_multi_token_falls_back_to_or(neuro_doctor):
    """When every token can't be found in a single row, OR fallback kicks in."""
    client = APIClient()
    resp = client.get(
        "/api/v1/directory/doctors/search/", {"q": "headache xyzz-unknown-word"}
    )
    assert resp.status_code == 200
    assert resp.data["count"] == 1
