"""Self-service doctor profile tests.

Covers: claim flow, profile GET/PATCH, specialty replace,
photo upload size/type guard, clinic CRUD scope.
"""

from __future__ import annotations

import io
import uuid
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.directory.models import Clinic, Doctor, DoctorPhoto

User = get_user_model()


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------


def _make_doctor(**kwargs) -> Doctor:
    defaults = dict(
        slug=f"dr-{uuid.uuid4().hex[:8]}",
        name="Dr. Test",
        phone="+911234567890",
        status=Doctor.Status.PUBLISHED,
        city="Nanded",
    )
    defaults.update(kwargs)
    return Doctor.objects.create(**defaults)


def _make_claimable_doctor(phone: str = "+911234567890") -> Doctor:
    doc = _make_doctor(phone=phone)
    doc.set_claim_token()
    doc.save()
    return doc


def _client_for_user(user) -> APIClient:
    from rest_framework_simplejwt.tokens import RefreshToken

    refresh = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


def _minimal_jpeg(size_bytes: int = 100) -> io.BytesIO:
    """Return a BytesIO with a minimal JPEG header + padding."""
    header = bytes(
        [
            0xFF,
            0xD8,
            0xFF,
            0xE0,
            0x00,
            0x10,
            0x4A,
            0x46,
            0x49,
            0x46,
            0x00,
            0x01,
        ]
    )
    buf = io.BytesIO(header + b"\x00" * max(0, size_bytes - len(header)))
    buf.name = "photo.jpg"
    return buf


# ---------------------------------------------------------------------------
# Claim flow
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_claim_with_valid_token_returns_jwt():
    doc = _make_claimable_doctor(phone="+911234567890")
    client = APIClient()
    resp = client.post(
        "/api/v1/directory/doctors/claim/",
        {"token": str(doc.claim_token), "phone": "+911234567890"},
        format="json",
    )
    assert resp.status_code == 200
    assert "access" in resp.data
    assert "refresh" in resp.data
    doc.refresh_from_db()
    assert doc.owner is not None
    assert doc.claim_token is None


@pytest.mark.django_db
def test_claim_with_expired_token_returns_400():
    doc = _make_claimable_doctor()
    doc.claim_token_expires_at = timezone.now() - timedelta(seconds=1)
    doc.save()
    client = APIClient()
    resp = client.post(
        "/api/v1/directory/doctors/claim/",
        {"token": str(doc.claim_token), "phone": doc.phone},
        format="json",
    )
    assert resp.status_code == 400
    assert "detail" in resp.data


@pytest.mark.django_db
def test_claim_with_phone_mismatch_returns_400():
    doc = _make_claimable_doctor(phone="+911234567890")
    client = APIClient()
    resp = client.post(
        "/api/v1/directory/doctors/claim/",
        {"token": str(doc.claim_token), "phone": "+919999999999"},
        format="json",
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_claim_idempotent():
    """Second claim with the same (already-consumed) token returns 400."""
    doc = _make_claimable_doctor()
    token = str(doc.claim_token)
    phone = doc.phone
    client = APIClient()

    # First claim succeeds
    resp = client.post(
        "/api/v1/directory/doctors/claim/",
        {"token": token, "phone": phone},
        format="json",
    )
    assert resp.status_code == 200

    # Second claim with the same token must fail
    resp2 = client.post(
        "/api/v1/directory/doctors/claim/",
        {"token": token, "phone": phone},
        format="json",
    )
    assert resp2.status_code == 400


# ---------------------------------------------------------------------------
# Self profile GET / PATCH
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_doctor_can_get_own_profile():
    user = User.objects.create_user(username="+910000000001", password="x")
    doc = _make_doctor()
    doc.owner = user
    doc.save()

    client = _client_for_user(user)
    resp = client.get("/api/v1/directory/me/doctor/")
    assert resp.status_code == 200
    assert resp.data["id"] == str(doc.id)


@pytest.mark.django_db
def test_doctor_cannot_patch_other_doctor():
    user_a = User.objects.create_user(username="+910000000002", password="x")
    user_b = User.objects.create_user(username="+910000000003", password="x")
    doc_a = _make_doctor()
    doc_a.owner = user_a
    doc_a.save()
    # user_b has no doctor profile
    client = _client_for_user(user_b)
    resp = client.patch(
        "/api/v1/directory/me/doctor/",
        {"bio_en": "Hacked"},
        format="json",
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Specialty replace
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_specialty_replace_with_unknown_slug_returns_400():
    user = User.objects.create_user(username="+910000000004", password="x")
    doc = _make_doctor()
    doc.owner = user
    doc.save()

    client = _client_for_user(user)
    resp = client.patch(
        "/api/v1/directory/me/doctor/",
        {"specialty_slugs": ["cardiology", "does-not-exist"]},
        format="json",
    )
    assert resp.status_code == 400
    body = resp.data
    # Error should mention the missing slug
    assert "does-not-exist" in str(body)


# ---------------------------------------------------------------------------
# Photo upload
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_photo_upload_too_large_rejected():
    user = User.objects.create_user(username="+910000000005", password="x")
    doc = _make_doctor()
    doc.owner = user
    doc.save()

    client = _client_for_user(user)
    big_file = io.BytesIO(b"\xff\xd8\xff" + b"\x00" * (5 * 1024 * 1024 + 1))
    big_file.name = "big.jpg"
    resp = client.post(
        "/api/v1/directory/me/doctor/photo/",
        {"image": big_file},
        format="multipart",
    )
    assert resp.status_code == 400
    assert "large" in resp.data["detail"].lower()


@pytest.mark.django_db
def test_photo_upload_valid_sets_primary():
    user = User.objects.create_user(username="+910000000006", password="x")
    doc = _make_doctor()
    doc.owner = user
    doc.save()

    client = _client_for_user(user)
    small_jpeg = _minimal_jpeg(200)
    small_jpeg.content_type = "image/jpeg"

    from django.core.files.uploadedfile import SimpleUploadedFile

    f = SimpleUploadedFile("photo.jpg", small_jpeg.read(), content_type="image/jpeg")
    resp = client.post(
        "/api/v1/directory/me/doctor/photo/",
        {"image": f},
        format="multipart",
    )
    assert resp.status_code == 201
    assert resp.data["is_primary"] is True
    assert DoctorPhoto.objects.filter(doctor=doc, is_primary=True).count() == 1


# ---------------------------------------------------------------------------
# Clinic CRUD scope
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_clinic_create_forces_doctor_to_self():
    user = User.objects.create_user(username="+910000000007", password="x")
    doc = _make_doctor()
    doc.owner = user
    doc.save()

    other_doc = _make_doctor(slug="dr-other")

    client = _client_for_user(user)
    resp = client.post(
        "/api/v1/directory/me/clinics/",
        # Attempt to set doctor to some other id — should be ignored
        {"name": "My Clinic", "doctor": str(other_doc.id)},
        format="json",
    )
    assert resp.status_code == 201
    clinic = Clinic.objects.get(id=resp.data["id"])
    assert clinic.doctor_id == doc.id


@pytest.mark.django_db
def test_clinic_list_scoped_to_own_doctor():
    user = User.objects.create_user(username="+910000000008", password="x")
    doc = _make_doctor()
    doc.owner = user
    doc.save()

    Clinic.objects.create(doctor=doc, name="My Clinic")

    other_user = User.objects.create_user(username="+910000000009", password="x")
    other_doc = _make_doctor(slug="dr-other2")
    other_doc.owner = other_user
    other_doc.save()
    Clinic.objects.create(doctor=other_doc, name="Other Clinic")

    client = _client_for_user(user)
    resp = client.get("/api/v1/directory/me/clinics/")
    assert resp.status_code == 200
    names = [c["name"] for c in resp.data["results"]]
    assert "My Clinic" in names
    assert "Other Clinic" not in names
