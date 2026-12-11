"""Tests for the WhatsApp webhook receiver (apps.engagement)."""

import hashlib
import hmac
import json

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.engagement.models import WhatsAppMessage

WEBHOOK_URL = "/api/v1/engagement/whatsapp/"
FAKE_VERIFY_TOKEN = "test-verify-token"
FAKE_APP_SECRET = "test-app-secret"


def _make_signature(body: bytes, secret: str = FAKE_APP_SECRET) -> str:
    """Compute a valid X-Hub-Signature-256 header value."""
    hex_digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={hex_digest}"


def _inbound_payload(message_id: str = "wamid.test123") -> dict:
    return {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"display_phone_number": "15550000000"},
                            "messages": [
                                {
                                    "id": message_id,
                                    "from": "919876543210",
                                    "type": "text",
                                    "text": {"body": "Hello doctor"},
                                }
                            ],
                        }
                    }
                ]
            }
        ]
    }


def _delivery_receipt_payload() -> dict:
    return {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"display_phone_number": "15550000000"},
                            "statuses": [{"id": "wamid.status1", "status": "delivered"}],
                        }
                    }
                ]
            }
        ]
    }


@pytest.fixture
def client() -> APIClient:
    return APIClient()


# ---------------------------------------------------------------------------
# GET — handshake
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@override_settings(WHATSAPP_VERIFY_TOKEN=FAKE_VERIFY_TOKEN)
def test_get_handshake_valid(client):
    response = client.get(
        WEBHOOK_URL,
        {
            "hub.mode": "subscribe",
            "hub.verify_token": FAKE_VERIFY_TOKEN,
            "hub.challenge": "abc123",
        },
    )
    assert response.status_code == 200
    assert response.content == b"abc123"


@pytest.mark.django_db
@override_settings(WHATSAPP_VERIFY_TOKEN=FAKE_VERIFY_TOKEN)
def test_get_handshake_invalid_token(client):
    response = client.get(
        WEBHOOK_URL,
        {
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong-token",
            "hub.challenge": "abc123",
        },
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# POST — signature check
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=FAKE_APP_SECRET)
def test_post_invalid_signature(client):
    body = json.dumps(_inbound_payload()).encode()
    response = client.post(
        WEBHOOK_URL,
        data=body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256="sha256=deadbeef",
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# POST — delivery receipt (status only)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=FAKE_APP_SECRET)
def test_post_delivery_receipt_only(client):
    body = json.dumps(_delivery_receipt_payload()).encode()
    sig = _make_signature(body)
    response = client.post(
        WEBHOOK_URL,
        data=body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=sig,
    )
    assert response.status_code == 200
    assert WhatsAppMessage.objects.count() == 0


# ---------------------------------------------------------------------------
# POST — inbound message persistence
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=FAKE_APP_SECRET)
def test_post_inbound_message_persisted(client):
    body = json.dumps(_inbound_payload()).encode()
    sig = _make_signature(body)
    response = client.post(
        WEBHOOK_URL,
        data=body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=sig,
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert WhatsAppMessage.objects.filter(direction="inbound").count() == 1
    msg = WhatsAppMessage.objects.get(direction="inbound")
    assert msg.direction == "inbound"
    assert msg.wa_message_id == "wamid.test123"
    assert msg.from_number == "919876543210"
    assert msg.to_number == "15550000000"
    assert msg.body == "Hello doctor"


# ---------------------------------------------------------------------------
# POST — idempotent (same payload twice → one row)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=FAKE_APP_SECRET)
def test_post_idempotent(client):
    body = json.dumps(_inbound_payload()).encode()
    sig = _make_signature(body)
    for _ in range(2):
        response = client.post(
            WEBHOOK_URL,
            data=body,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=sig,
        )
        assert response.status_code == 200
    assert WhatsAppMessage.objects.filter(direction="inbound").count() == 1
