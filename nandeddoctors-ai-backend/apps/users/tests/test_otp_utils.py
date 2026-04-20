"""Pure unit tests for OTP helpers — no DB, no HTTP."""

import pytest

from apps.users.otp_utils import (
    detect_channel,
    generate_otp_code,
    hash_otp_code,
    normalise_identifier,
)

pytestmark = pytest.mark.unit


class TestDetectChannel:
    def test_email_is_email(self):
        assert detect_channel("dr.rao@example.com") == "email"

    def test_phone_is_whatsapp(self):
        assert detect_channel("+919876543210") == "whatsapp"

    def test_digits_only_is_whatsapp(self):
        assert detect_channel("9876543210") == "whatsapp"

    def test_spaces_stripped(self):
        assert detect_channel("  dr@x.co  ") == "email"


class TestNormaliseIdentifier:
    def test_email_lowercased(self):
        assert normalise_identifier("Dr.Rao@Example.COM") == "dr.rao@example.com"

    def test_phone_already_e164(self):
        assert normalise_identifier("+919876543210") == "+919876543210"

    def test_phone_10_digits_gets_india_prefix(self):
        assert normalise_identifier("9876543210") == "+919876543210"

    def test_phone_with_spaces_and_dashes(self):
        assert normalise_identifier("98765-43210") == "+919876543210"

    def test_phone_rejects_nonsense(self):
        with pytest.raises(ValueError):
            normalise_identifier("not-a-phone")


class TestOtpGeneration:
    def test_6_digits(self):
        code = generate_otp_code()
        assert len(code) == 6
        assert code.isdigit()

    def test_distribution_nontrivial(self):
        # 100 codes should have at least 50 distinct values.
        codes = {generate_otp_code() for _ in range(100)}
        assert len(codes) >= 50

    def test_hash_is_deterministic(self):
        assert hash_otp_code("123456", pepper="pep") == hash_otp_code(
            "123456", pepper="pep"
        )

    def test_hash_changes_with_pepper(self):
        assert hash_otp_code("123456", pepper="a") != hash_otp_code(
            "123456", pepper="b"
        )

    def test_hash_never_contains_raw_code(self):
        h = hash_otp_code("123456", pepper="x")
        assert "123456" not in h
