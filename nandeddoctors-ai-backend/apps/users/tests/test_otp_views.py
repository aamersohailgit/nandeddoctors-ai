"""OTP view tests — request endpoint (verify/signup-details added in later tasks)."""

from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def client():
    return APIClient()


class TestOtpRequest:
    url = "/api/v1/auth/otp/request"

    def test_email_identifier_returns_202(self, client):
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = client.post(self.url, {"identifier": "dr@x.co"}, format="json")
        assert res.status_code == 202
        assert mock_send.called
        args, kwargs = mock_send.call_args
        assert args[0] == "dr@x.co"
        assert kwargs["channel"] == "email"

    def test_phone_identifier_normalised_and_routed(self, client):
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = client.post(self.url, {"identifier": "9876543210"}, format="json")
        assert res.status_code == 202
        args, kwargs = mock_send.call_args
        assert args[0] == "+919876543210"
        assert kwargs["channel"] == "whatsapp"

    def test_invalid_identifier_still_returns_202(self, client):
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = client.post(self.url, {"identifier": "not-an-identifier-at-all"}, format="json")
        assert res.status_code == 202
        assert not mock_send.called

    def test_no_store_cache_header(self, client):
        with patch("apps.users.views_otp.send_otp"):
            res = client.post(self.url, {"identifier": "dr@x.co"}, format="json")
        assert res.headers.get("Cache-Control") == "no-store"

    def test_delivery_failure_still_returns_202(self, client):
        from apps.users.otp_delivery import DeliveryError

        with patch("apps.users.views_otp.send_otp", side_effect=DeliveryError("boom")):
            res = client.post(self.url, {"identifier": "dr@x.co"}, format="json")
        assert res.status_code == 202


from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.directory.models import Doctor
from apps.users.models import AuthIdentifier, OtpCode

User = get_user_model()


class TestOtpVerify:
    url = "/api/v1/auth/otp/verify"

    def _issue_code(self, identifier="dr@x.co", channel="email"):
        return OtpCode.create_for(identifier, channel=channel)

    def test_new_user_signup_creates_user_and_draft_doctor(self, client):
        code = self._issue_code("dr@x.co")
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200, res.content
        body = res.json()
        assert body["is_new_signup"] is True
        assert body["access"] and body["refresh"]
        ident = AuthIdentifier.objects.get(channel="email", value="dr@x.co")
        assert ident.verified_at is not None
        doctor = Doctor.objects.get(owner=ident.user)
        assert doctor.status == Doctor.Status.DRAFT
        assert str(doctor.id) == body["doctor_id"]

    def test_existing_user_login_no_duplicate_doctor(self, client):
        user = User.objects.create_user(username="seed", email="seed@x.co")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="seed@x.co",
            verified_at=timezone.now(),
        )
        d = Doctor.objects.create(
            slug="seed-doc", name="Seeded Doctor", owner=user,
            status=Doctor.Status.PUBLISHED,
        )
        code = self._issue_code("seed@x.co")
        res = client.post(
            self.url,
            {"identifier": "seed@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200
        body = res.json()
        assert body["is_new_signup"] is False
        assert body["doctor_id"] == str(d.id)
        assert Doctor.objects.filter(owner=user).count() == 1

    def test_phone_signup_copies_to_doctor_phone(self, client):
        code = self._issue_code("+919876543210", channel="whatsapp")
        res = client.post(
            self.url,
            {"identifier": "9876543210", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200
        ident = AuthIdentifier.objects.get(channel="whatsapp", value="+919876543210")
        doctor = Doctor.objects.get(owner=ident.user)
        assert doctor.phone == "+919876543210"

    def test_wrong_code_400_invalid_code(self, client):
        self._issue_code("dr@x.co")
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": "000000"},
            format="json",
        )
        assert res.status_code == 400
        assert res.json()["detail"] == "invalid_code"

    def test_expired_code_400_expired(self, client):
        code = self._issue_code("dr@x.co")
        code.expires_at = timezone.now() - timezone.timedelta(minutes=1)
        code.save(update_fields=["expires_at"])
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 400
        assert res.json()["detail"] == "expired"

    def test_no_store_cache_header(self, client):
        code = self._issue_code("dr@x.co")
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.headers["Cache-Control"] == "no-store"


from rest_framework_simplejwt.tokens import RefreshToken

from apps.directory.models import Specialty


class TestSignupDetails:
    url = "/api/v1/auth/otp/signup-details"

    def _auth_client(self):
        user = User.objects.create_user(username="pending", email="p@x.co")
        doctor = Doctor.objects.create(
            slug="pending-doc", name="(pending)", owner=user,
            status=Doctor.Status.DRAFT,
        )
        spec = Specialty.objects.create(slug="gp", name_en="General Practice")
        c = APIClient()
        access = str(RefreshToken.for_user(user).access_token)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return c, user, doctor, spec

    def test_happy_path_updates_doctor(self):
        c, user, doctor, spec = self._auth_client()
        res = c.post(
            self.url,
            {
                "name": "Dr. Ravi Kumar",
                "city": "Nanded",
                "specialty_slug": "gp",
                "registration_number": "MH/12345",
                "primary_clinic_name": "Kumar Clinic",
            },
            format="json",
        )
        assert res.status_code == 200, res.content
        doctor.refresh_from_db()
        assert doctor.name == "Dr. Ravi Kumar"
        assert doctor.status == Doctor.Status.DRAFT
        assert spec in doctor.specialties.all()
        assert doctor.clinics.filter(name="Kumar Clinic").count() == 1

    def test_idempotent_second_call_updates_in_place(self):
        c, user, doctor, _ = self._auth_client()
        Specialty.objects.create(slug="cardio", name_en="Cardiology")
        for name in ["Dr. A", "Dr. B"]:
            c.post(
                self.url,
                {
                    "name": name,
                    "city": "Nanded",
                    "specialty_slug": "cardio",
                    "registration_number": "MH/99",
                    "primary_clinic_name": "Heart Clinic",
                },
                format="json",
            )
        doctor.refresh_from_db()
        assert doctor.name == "Dr. B"
        assert doctor.clinics.filter(name="Heart Clinic").count() == 1

    def test_requires_auth(self):
        c = APIClient()
        res = c.post(self.url, {}, format="json")
        assert res.status_code in (401, 403)

    def test_invalid_registration_number_rejected(self):
        c, _, _, _ = self._auth_client()
        res = c.post(
            self.url,
            {
                "name": "Dr. X",
                "specialty_slug": "gp",
                "registration_number": "garbage",
                "primary_clinic_name": "Clinic",
            },
            format="json",
        )
        assert res.status_code == 400

    def test_unknown_specialty_rejected(self):
        c, _, _, _ = self._auth_client()
        res = c.post(
            self.url,
            {
                "name": "Dr. X",
                "specialty_slug": "no-such",
                "registration_number": "MH/1",
                "primary_clinic_name": "Clinic",
            },
            format="json",
        )
        assert res.status_code == 400


class TestAddIdentifier:
    request_url = "/api/v1/auth/me/identifiers/request"
    verify_url = "/api/v1/auth/me/identifiers/verify"

    def _auth_client(self):
        user = User.objects.create_user(username="u", email="u@x.co")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="u@x.co",
            verified_at=timezone.now(),
        )
        Doctor.objects.create(slug="u-doc", name="Dr U", owner=user)
        c = APIClient()
        access = str(RefreshToken.for_user(user).access_token)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return c, user

    def test_request_sends_otp_and_returns_202(self):
        c, _ = self._auth_client()
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = c.post(self.request_url, {"identifier": "9876543210"}, format="json")
        assert res.status_code == 202
        args, kwargs = mock_send.call_args
        assert args[0] == "+919876543210"
        assert kwargs["channel"] == "whatsapp"

    def test_verify_attaches_second_identifier(self):
        c, user = self._auth_client()
        code = OtpCode.create_for("+919876543210", channel="whatsapp")
        res = c.post(
            self.verify_url,
            {"identifier": "9876543210", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200
        assert user.auth_identifiers.filter(
            channel="whatsapp", value="+919876543210"
        ).exists()

    def test_verify_rejects_if_identifier_belongs_to_another_user(self):
        c, _ = self._auth_client()
        other = User.objects.create_user(username="other")
        AuthIdentifier.objects.create(
            user=other, channel="whatsapp", value="+919876543210",
            verified_at=timezone.now(),
        )
        code = OtpCode.create_for("+919876543210", channel="whatsapp")
        res = c.post(
            self.verify_url,
            {"identifier": "9876543210", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 409


class TestLogout:
    url = "/api/v1/auth/me/logout"

    def test_blacklists_refresh(self, client):
        user = User.objects.create_user(username="z", email="z@x.co")
        refresh = RefreshToken.for_user(user)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
        res = client.post(self.url, {"refresh": str(refresh)}, format="json")
        assert res.status_code == 205
        r = APIClient()
        ref_res = r.post(
            "/api/v1/auth/token/refresh/", {"refresh": str(refresh)}, format="json"
        )
        assert ref_res.status_code == 401
