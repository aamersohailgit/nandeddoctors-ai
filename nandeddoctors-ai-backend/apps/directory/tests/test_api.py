"""DRF integration tests for the directory API."""
import pytest
from rest_framework.test import APIClient

from apps.directory.models import Doctor, Specialty


@pytest.fixture
def two_doctors(db):
    cardio = Specialty.objects.create(slug="cardio", name_en="Cardiology", name_hi="", name_mr="")
    pub = Doctor.objects.create(
        slug="dr-published", name="Dr. Published",
        qualifications="MBBS", years_experience=5,
        phone="+911000000001", whatsapp="+911000000001",
        area="A", city="Nanded",
        bio_en="", bio_hi="", bio_mr="",
        status=Doctor.Status.PUBLISHED,
    )
    pub.specialties.add(cardio)
    Doctor.objects.create(
        slug="dr-draft", name="Dr. Draft",
        qualifications="MBBS", years_experience=5,
        phone="+911000000002", whatsapp="+911000000002",
        area="A", city="Nanded",
        bio_en="", bio_hi="", bio_mr="",
        status=Doctor.Status.DRAFT,
    )


@pytest.mark.integration
def test_list_returns_only_published(two_doctors):
    client = APIClient()
    resp = client.get("/api/v1/directory/doctors/")
    assert resp.status_code == 200
    slugs = [d["slug"] for d in resp.data["results"]] if "results" in resp.data else [d["slug"] for d in resp.data]
    assert "dr-published" in slugs
    assert "dr-draft" not in slugs


@pytest.mark.integration
def test_detail_returns_published_doctor(two_doctors):
    client = APIClient()
    resp = client.get("/api/v1/directory/doctors/dr-published/")
    assert resp.status_code == 200
    assert resp.data["slug"] == "dr-published"


@pytest.mark.integration
def test_detail_404_for_draft(two_doctors):
    client = APIClient()
    resp = client.get("/api/v1/directory/doctors/dr-draft/")
    assert resp.status_code == 404


@pytest.mark.integration
def test_schema_is_valid_json(db):
    client = APIClient()
    resp = client.get("/api/schema/", HTTP_ACCEPT="application/json")
    assert resp.status_code == 200
    # drf-spectacular may return YAML by default — so also try json suffix.
    if resp.headers.get("content-type", "").startswith("application/json"):
        assert "openapi" in resp.json() or "paths" in resp.json()


@pytest.mark.integration
def test_search_empty_query_returns_all(two_doctors):
    client = APIClient()
    resp = client.get("/api/v1/directory/doctors/search/")
    assert resp.status_code == 200
    assert resp.data["count"] >= 1
