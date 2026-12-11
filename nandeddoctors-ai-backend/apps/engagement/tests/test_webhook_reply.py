"""Webhook hardening + reply behaviour (apps.engagement)."""

import hashlib
import hmac
import json
from unittest import mock

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.engagement.models import WhatsAppMessage
from apps.engagement.whatsapp_client import WhatsAppError

WEBHOOK_URL = "/api/v1/engagement/whatsapp/"
SECRET = "test-app-secret"


def _sig(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _payload(*messages: dict) -> dict:
    return {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"display_phone_number": "919000000000"},
                            "messages": list(messages),
                        }
                    }
                ]
            }
        ]
    }


def _text(msg_id: str = "wamid.t1", body: str = "Hi") -> dict:
    return {"id": msg_id, "from": "919876543210", "type": "text", "text": {"body": body}}


def _post(client: APIClient, payload: dict, secret: str = SECRET):
    body = json.dumps(payload).encode()
    return client.post(
        WEBHOOK_URL,
        data=body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=_sig(body, secret),
    )


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET="", DJANGO_ENV="prod")
def test_post_rejected_when_secret_missing_outside_dev(client):
    resp = _post(client, _payload(_text()), secret="anything")
    assert resp.status_code == 403
    assert WhatsAppMessage.objects.count() == 0


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=SECRET)
def test_non_text_message_is_saved_with_type(client):
    image = {
        "id": "wamid.img",
        "from": "919876543210",
        "type": "image",
        "image": {"id": "media1", "caption": "report"},
    }
    with mock.patch("apps.engagement.views.send_text", return_value="wamid.out"):
        resp = _post(client, _payload(image))
    assert resp.status_code == 200
    msg = WhatsAppMessage.objects.get(wa_message_id="wamid.img")
    assert msg.message_type == "image"
    assert msg.body == "report"
    assert msg.raw_payload["image"]["id"] == "media1"


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=SECRET)
def test_inbound_saved_before_reply_and_outbound_saved(client):
    seen_inbound_at_send = []

    def fake_send(to, body):
        seen_inbound_at_send.append(
            WhatsAppMessage.objects.filter(wa_message_id="wamid.t1").exists()
        )
        return "wamid.out1"

    with mock.patch("apps.engagement.views.send_text", side_effect=fake_send) as send:
        resp = _post(client, _payload(_text()))
    assert resp.status_code == 200
    assert seen_inbound_at_send == [True]
    send.assert_called_once()
    assert send.call_args.args[0] == "919876543210"
    out = WhatsAppMessage.objects.get(direction="outbound")
    assert out.wa_message_id == "wamid.out1"
    assert out.to_number == "919876543210"
    assert out.from_number == "919000000000"
    assert out.body


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=SECRET)
def test_meta_retry_does_not_reply_twice(client):
    with mock.patch("apps.engagement.views.send_text", return_value="wamid.o") as send:
        _post(client, _payload(_text()))
        _post(client, _payload(_text()))
    assert send.call_count == 1


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=SECRET)
def test_reply_failure_still_returns_200_and_keeps_inbound(client):
    with mock.patch("apps.engagement.views.send_text", side_effect=WhatsAppError("boom")):
        resp = _post(client, _payload(_text()))
    assert resp.status_code == 200
    assert WhatsAppMessage.objects.filter(direction="inbound").count() == 1
    assert WhatsAppMessage.objects.filter(direction="outbound").count() == 0


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET=SECRET)
def test_every_message_in_batch_saved(client):
    with mock.patch("apps.engagement.views.send_text", return_value=None):
        _post(client, _payload(_text("wamid.a"), _text("wamid.b")))
    assert set(
        WhatsAppMessage.objects.filter(direction="inbound").values_list("wa_message_id", flat=True)
    ) == {"wamid.a", "wamid.b"}


@pytest.mark.django_db
@override_settings(WHATSAPP_APP_SECRET="", DJANGO_ENV="dev", WHATSAPP_ALLOW_UNSIGNED=False)
def test_dev_without_opt_in_still_rejects_unsigned(client):
    resp = _post(client, _payload(_text()), secret="anything")
    assert resp.status_code == 403


@override_settings(WHATSAPP_PHONE_NUMBER_ID="1", WHATSAPP_ACCESS_TOKEN="t", DJANGO_ENV="uat")
def test_graph_error_does_not_leak_body():
    import httpx
    import respx

    from apps.engagement.whatsapp_client import send_text

    with respx.mock:
        respx.post(url__regex=r"https://graph\.facebook\.com/.*").mock(
            return_value=httpx.Response(
                400, json={"error": {"code": 131030, "message": "919876543210 not allowed"}}
            )
        )
        with pytest.raises(WhatsAppError) as exc:
            send_text("919876543210", "hi")
    assert "919876543210" not in str(exc.value)
    assert "131030" in str(exc.value)
