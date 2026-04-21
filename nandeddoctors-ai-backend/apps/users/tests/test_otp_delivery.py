"""OTP delivery adapter tests — email (MSG91) and WhatsApp router."""

import httpx
import pytest
import respx
from django.test import override_settings

from apps.users.otp_delivery import DeliveryError, send_otp

pytestmark = pytest.mark.unit

MSG91_EMAIL_URL = "https://control.msg91.com/api/v5/email/send"


@override_settings(
    MSG91_AUTHKEY="test_authkey_123",
    MSG91_FROM_EMAIL="no-reply@nandeddoctors.com",
    DJANGO_ENV="uat",
)
@respx.mock
def test_send_email_happy_path():
    route = respx.post(MSG91_EMAIL_URL).mock(
        return_value=httpx.Response(
            200,
            json={"status": "success", "data": {"request_id": "msg91_req_abc"}},
        )
    )
    msg_id = send_otp("dr@x.co", channel="email", code="123456")
    assert msg_id == "msg91_req_abc"
    assert route.called
    body = route.calls.last.request.content.decode()
    assert "123456" in body
    assert '"email"' in body and "dr@x.co" in body
    # Verify authkey header is set
    assert route.calls.last.request.headers["authkey"] == "test_authkey_123"


@override_settings(
    MSG91_AUTHKEY="k",
    MSG91_FROM_EMAIL="no-reply@x.co",
    DJANGO_ENV="uat",
)
@respx.mock
def test_send_email_5xx_raises_delivery_error():
    respx.post(MSG91_EMAIL_URL).mock(return_value=httpx.Response(502, json={}))
    with pytest.raises(DeliveryError):
        send_otp("dr@x.co", channel="email", code="123456")


@override_settings(DJANGO_ENV="dev")
def test_dev_mode_email_logs_and_skips_http(caplog):
    caplog.set_level("INFO")
    msg_id = send_otp("dr@x.co", channel="email", code="123456")
    assert msg_id.startswith("dev-")
    assert "OTP for dr@x.co" in caplog.text


def test_unknown_channel_raises():
    with pytest.raises(ValueError):
        send_otp(  # type: ignore[arg-type]
            "x", channel="carrier-pigeon", code="123456"
        )
