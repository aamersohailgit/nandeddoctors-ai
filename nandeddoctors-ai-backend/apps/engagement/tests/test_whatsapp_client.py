"""Outbound WhatsApp Cloud API client tests."""

import httpx
import pytest
import respx
from django.test import override_settings

from apps.engagement.whatsapp_client import (
    WhatsAppError,
    send_otp_message,
)

pytestmark = pytest.mark.unit

WA_URL_RE = r"https://graph\.facebook\.com/v\d+\.\d+/\S+/messages"


@override_settings(
    WHATSAPP_PHONE_NUMBER_ID="1234567890",
    WHATSAPP_ACCESS_TOKEN="test-token",
    WHATSAPP_AUTH_TEMPLATE_NAME="doctor_login_otp",
    DJANGO_ENV="uat",
)
@respx.mock
def test_send_otp_template_happy_path():
    route = respx.post(url__regex=WA_URL_RE).mock(
        return_value=httpx.Response(200, json={"messages": [{"id": "wamid.xxx"}]})
    )
    msg_id = send_otp_message("+919876543210", code="123456")
    assert msg_id == "wamid.xxx"
    assert route.called
    payload = route.calls.last.request.content.decode()
    assert '"type": "template"' in payload
    assert '"name": "doctor_login_otp"' in payload
    assert '"123456"' in payload


@override_settings(
    WHATSAPP_PHONE_NUMBER_ID="x",
    WHATSAPP_ACCESS_TOKEN="y",
    WHATSAPP_AUTH_TEMPLATE_NAME="doctor_login_otp",
    DJANGO_ENV="uat",
)
@respx.mock
def test_graph_5xx_raises_whatsapp_error():
    respx.post(url__regex=WA_URL_RE).mock(
        return_value=httpx.Response(500, json={"error": {"message": "boom"}})
    )
    with pytest.raises(WhatsAppError):
        send_otp_message("+919876543210", code="123456")


@override_settings(DJANGO_ENV="dev")
def test_dev_mode_logs_and_returns_fake_id(caplog):
    caplog.set_level("INFO")
    msg_id = send_otp_message("+919876543210", code="123456")
    assert msg_id.startswith("dev-")
    assert "OTP for +919876543210" in caplog.text


@override_settings(
    WHATSAPP_PHONE_NUMBER_ID="1234567890",
    WHATSAPP_ACCESS_TOKEN="test-token",
    DJANGO_ENV="uat",
)
@respx.mock
def test_send_text_happy_path():
    from apps.engagement.whatsapp_client import send_text

    route = respx.post(url__regex=WA_URL_RE).mock(
        return_value=httpx.Response(200, json={"messages": [{"id": "wamid.txt"}]})
    )
    assert send_text("919876543210", "hello") == "wamid.txt"
    sent = route.calls.last.request
    import json as _json

    body = _json.loads(sent.content)
    assert body["type"] == "text"
    assert body["to"] == "919876543210"
    assert body["text"]["body"] == "hello"
    assert sent.headers["Authorization"] == "Bearer test-token"


@override_settings(WHATSAPP_PHONE_NUMBER_ID="", WHATSAPP_ACCESS_TOKEN="", DJANGO_ENV="uat")
def test_send_text_not_configured_raises():
    from apps.engagement.whatsapp_client import send_text

    with pytest.raises(WhatsAppError):
        send_text("919876543210", "hello")
