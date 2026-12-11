"""OTP delivery adapter tests — email (MSG91) and WhatsApp router."""

import json

import httpx
import pytest
import respx
from django.test import override_settings

from apps.users.otp_delivery import DeliveryError, send_otp

pytestmark = pytest.mark.unit

MSG91_EMAIL_URL = "https://control.msg91.com/api/v5/email/send"

MSG91_OK = override_settings(
    MSG91_AUTHKEY="test_authkey_123",
    MSG91_FROM_EMAIL="noreply@nandeddoctors.com",
    MSG91_EMAIL_DOMAIN="",
    MSG91_EMAIL_TEMPLATE_ID="doctor_login_otp",
    DJANGO_ENV="uat",
)


@MSG91_OK
@respx.mock
def test_send_email_payload_matches_msg91_template_contract():
    route = respx.post(MSG91_EMAIL_URL).mock(
        return_value=httpx.Response(200, json={"status": "success", "data": {}})
    )
    send_otp("dr@x.co", channel="email", code="123456")

    req = route.calls.last.request
    assert req.headers["authkey"] == "test_authkey_123"
    payload = json.loads(req.content)
    assert payload["recipients"] == [
        {"to": [{"email": "dr@x.co"}], "variables": {"otp": "123456"}}
    ]
    assert payload["from"] == {"name": "Nanded Doctors", "email": "noreply@nandeddoctors.com"}
    # domain defaults to the from-address domain
    assert payload["domain"] == "nandeddoctors.com"
    assert payload["template_id"] == "doctor_login_otp"
    # inline-body fields are not part of the MSG91 v5 contract
    assert not {"to", "subject", "body"} & payload.keys()


@override_settings(
    MSG91_AUTHKEY="k",
    MSG91_FROM_EMAIL="info@abc.mailer91.com",
    MSG91_EMAIL_DOMAIN="abc.mailer91.com",
    MSG91_EMAIL_TEMPLATE_ID="t",
    DJANGO_ENV="uat",
)
@respx.mock
def test_explicit_domain_setting_wins():
    route = respx.post(MSG91_EMAIL_URL).mock(return_value=httpx.Response(200, json={}))
    send_otp("dr@x.co", channel="email", code="123456")
    assert json.loads(route.calls.last.request.content)["domain"] == "abc.mailer91.com"


@MSG91_OK
@respx.mock
def test_message_id_extracted_when_present():
    respx.post(MSG91_EMAIL_URL).mock(
        return_value=httpx.Response(200, json={"data": {"unique_id": "msg91_abc"}})
    )
    assert send_otp("dr@x.co", channel="email", code="123456") == "msg91_abc"


@MSG91_OK
@respx.mock
def test_2xx_with_unknown_body_still_succeeds():
    """Response shape is undocumented — a 2xx must not be reported as a failure."""
    respx.post(MSG91_EMAIL_URL).mock(return_value=httpx.Response(200, text="OK"))
    msg_id = send_otp("dr@x.co", channel="email", code="123456")
    assert msg_id.startswith("msg91-")


@MSG91_OK
@respx.mock
def test_2xx_with_explicit_error_flag_raises():
    respx.post(MSG91_EMAIL_URL).mock(
        return_value=httpx.Response(200, json={"hasError": True, "errors": ["bad template"]})
    )
    with pytest.raises(DeliveryError):
        send_otp("dr@x.co", channel="email", code="123456")


@MSG91_OK
@respx.mock
def test_send_email_5xx_raises_delivery_error():
    respx.post(MSG91_EMAIL_URL).mock(return_value=httpx.Response(502, json={}))
    with pytest.raises(DeliveryError):
        send_otp("dr@x.co", channel="email", code="123456")


@override_settings(
    MSG91_AUTHKEY="k",
    MSG91_FROM_EMAIL="noreply@nandeddoctors.com",
    MSG91_EMAIL_TEMPLATE_ID="",
    DJANGO_ENV="uat",
)
def test_missing_template_id_is_not_configured():
    with pytest.raises(DeliveryError, match="not configured"):
        send_otp("dr@x.co", channel="email", code="123456")


@MSG91_OK
@respx.mock
def test_success_log_does_not_contain_recipient_email(caplog):
    caplog.set_level("INFO")
    respx.post(MSG91_EMAIL_URL).mock(return_value=httpx.Response(200, json={}))
    send_otp("dr@x.co", channel="email", code="123456")
    assert "dr@x.co" not in caplog.text
    assert "123456" not in caplog.text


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
