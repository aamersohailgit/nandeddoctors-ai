"""DPDP data-subject endpoint tests (F-S-010).

Covers:
  - Unauthenticated access → 401
  - Authenticated user gets own profile → 200
  - Export returns profile + chat_sessions keys → 200
  - DELETE soft-deletes and anonymises PII → 204
  - A user can only delete their own profile (isolation check)
"""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.users.models import PatientProfile

User = get_user_model()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def user_a(db):
    u = User.objects.create_user(username="user_a", password="pass_a")
    PatientProfile.objects.create(
        user=u,
        phone_e164="+919000000001",
        full_name="Alice Patient",
        preferred_language="en",
    )
    return u


@pytest.fixture
def user_b(db):
    u = User.objects.create_user(username="user_b", password="pass_b")
    PatientProfile.objects.create(
        user=u,
        phone_e164="+919000000002",
        full_name="Bob Patient",
        preferred_language="hi",
    )
    return u


def _jwt_header(client, username, password):
    """Obtain a SimpleJWT access token and return an Authorization header dict."""
    url = reverse("token_obtain_pair")
    resp = client.post(url, {"username": username, "password": password}, format="json")
    assert resp.status_code == 200, f"Token request failed: {resp.data}"
    return {"HTTP_AUTHORIZATION": f"Bearer {resp.data['access']}"}


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_me_requires_auth(client):
    """GET /api/v1/me/ without a token must return 401."""
    url = reverse("me")
    resp = client.get(url)
    assert resp.status_code == 401


@pytest.mark.django_db
def test_me_returns_own_profile(client, user_a):
    """GET /api/v1/me/ with a valid JWT must return the caller's own profile."""
    headers = _jwt_header(client, "user_a", "pass_a")
    url = reverse("me")
    resp = client.get(url, **headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["full_name"] == "Alice Patient"
    assert data["preferred_language"] == "en"
    # phone_e164 is NOT in the basic /me/ response (PII surface minimisation)
    assert "phone_e164" not in data


@pytest.mark.django_db
def test_export_returns_profile_and_placeholder_for_chat_history(client, user_a):
    """GET /api/v1/me/export/ must return profile data and a chat_sessions key."""
    headers = _jwt_header(client, "user_a", "pass_a")
    url = reverse("me-export")
    resp = client.get(url, **headers)
    assert resp.status_code == 200
    data = resp.json()
    # Required top-level keys per DPDP export spec
    assert "full_name" in data
    assert "chat_sessions" in data
    # Chat persistence not yet implemented — stub returns empty list
    assert isinstance(data["chat_sessions"], list)
    # Content-Disposition header must suggest a downloadable file
    assert "attachment" in resp.get("Content-Disposition", "")


@pytest.mark.django_db
def test_delete_soft_deletes_and_anonymizes(client, user_a):
    """DELETE /api/v1/me/delete/ must soft-delete and scrub PII, return 204."""
    headers = _jwt_header(client, "user_a", "pass_a")
    url = reverse("me-delete")
    resp = client.delete(url, **headers)
    assert resp.status_code == 204

    profile = PatientProfile.objects.get(user=user_a)
    assert profile.deleted_at is not None, "deleted_at must be set after erasure"
    assert profile.full_name == "Deleted User", "full_name must be anonymised"
    assert profile.phone_e164 is None, "phone_e164 must be cleared"


@pytest.mark.django_db
def test_cannot_delete_another_user_profile(client, user_a, user_b):
    """DELETE /api/v1/me/delete/ as user A must not touch user B's profile."""
    headers = _jwt_header(client, "user_a", "pass_a")
    url = reverse("me-delete")
    resp = client.delete(url, **headers)
    assert resp.status_code == 204

    # User B's profile must be completely untouched
    profile_b = PatientProfile.objects.get(user=user_b)
    assert profile_b.deleted_at is None, "user B's deleted_at must remain NULL"
    assert profile_b.full_name == "Bob Patient", "user B's name must be unchanged"
    assert profile_b.phone_e164 == "+919000000002", "user B's phone must be unchanged"
