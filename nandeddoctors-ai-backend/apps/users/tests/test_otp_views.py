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
