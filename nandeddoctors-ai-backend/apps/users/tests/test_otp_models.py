"""DB tests for OtpCode and AuthIdentifier."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.utils import timezone

from apps.users.models import AuthIdentifier, OtpCode

User = get_user_model()
pytestmark = [pytest.mark.integration, pytest.mark.django_db]


class TestOtpCode:
    def test_create_for_identifier(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        assert code.identifier == "dr@x.co"
        assert code.channel == "email"
        assert code.consumed_at is None
        assert code.attempts == 0
        assert code.expires_at > timezone.now()
        assert code.raw_code and code.raw_code.isdigit() and len(code.raw_code) == 6

    def test_verify_correct_code_consumes_it(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        raw = code.raw_code
        assert code.verify(raw, pepper="p") is True
        code.refresh_from_db()
        assert code.consumed_at is not None

    def test_verify_wrong_code_increments_attempts(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        assert code.verify("000000", pepper="p") is False
        code.refresh_from_db()
        assert code.attempts == 1
        assert code.consumed_at is None

    def test_verify_five_wrong_attempts_locks_code(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        for _ in range(5):
            code.verify("000000", pepper="p")
        code.refresh_from_db()
        assert code.verify(code.raw_code, pepper="p") is False

    def test_expired_code_is_invalid(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        code.expires_at = timezone.now() - timezone.timedelta(minutes=1)
        code.save(update_fields=["expires_at"])
        assert code.verify(code.raw_code, pepper="p") is False


class TestAuthIdentifier:
    def test_unique_per_channel_and_value(self):
        user = User.objects.create_user("u1", password="x")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="a@x.co",
            verified_at=timezone.now(),
        )
        with pytest.raises(IntegrityError):
            AuthIdentifier.objects.create(
                user=user, channel="email", value="a@x.co",
                verified_at=timezone.now(),
            )

    def test_same_value_different_channel_allowed(self):
        user = User.objects.create_user("u1", password="x")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="9876543210",
            verified_at=timezone.now(),
        )
        AuthIdentifier.objects.create(
            user=user, channel="whatsapp", value="+919876543210",
            verified_at=timezone.now(),
        )

    def test_lookup_by_channel_value(self):
        user = User.objects.create_user("u2", password="x")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="dr@x.co",
            verified_at=timezone.now(),
        )
        resolved = AuthIdentifier.resolve_user(channel="email", value="dr@x.co")
        assert resolved == user

    def test_lookup_returns_none_when_missing(self):
        assert AuthIdentifier.resolve_user(channel="email", value="nope@x.co") is None
