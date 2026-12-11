"""Outbound WhatsApp Cloud API client.

Used by the OTP flow (template messages) and by the webhook (free-form text
replies inside the 24-hour customer-service window).

Dev mode (DJANGO_ENV=dev) logs the code and skips the HTTP call so Playwright
e2e tests can read the code from stdout without needing a Meta account.
"""

import json
import logging
import uuid

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

_GRAPH_URL = "https://graph.facebook.com/{version}/{phone_id}/messages"


class WhatsAppError(Exception):
    """Raised when the Cloud API returns an error response."""


def send_otp_message(to_e164: str, *, code: str) -> str:
    """Send the 6-digit OTP via the approved auth template.

    Returns the message ID from Graph. Raises WhatsAppError on delivery failure.
    """
    if settings.DJANGO_ENV == "dev":
        logger.info("DEV WhatsApp OTP for %s → code=%s", to_e164, code)
        return f"dev-{uuid.uuid4()}"

    phone_id = settings.WHATSAPP_PHONE_NUMBER_ID
    token = settings.WHATSAPP_ACCESS_TOKEN
    template_name = settings.WHATSAPP_AUTH_TEMPLATE_NAME
    if not (phone_id and token and template_name):
        raise WhatsAppError("WhatsApp client not configured")

    payload = {
        "messaging_product": "whatsapp",
        "to": to_e164.lstrip("+"),
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "en"},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": code}],
                },
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": code}],
                },
            ],
        },
    }

    return _post_message(phone_id, token, payload)


def send_text(to_e164: str, body: str) -> str:
    """Send a free-form text message.

    Only valid within 24h of the user's last inbound message.
    Returns the Graph message ID; raises WhatsAppError.
    """
    if settings.DJANGO_ENV == "dev":
        logger.info("DEV WhatsApp text reply (%d chars) — not sent", len(body))
        return f"dev-{uuid.uuid4()}"

    phone_id = settings.WHATSAPP_PHONE_NUMBER_ID
    token = settings.WHATSAPP_ACCESS_TOKEN
    if not (phone_id and token):
        raise WhatsAppError("WhatsApp client not configured")

    payload = {
        "messaging_product": "whatsapp",
        "to": to_e164.lstrip("+"),
        "type": "text",
        "text": {"body": body, "preview_url": False},
    }
    return _post_message(phone_id, token, payload)


def _post_message(phone_id: str, token: str, payload: dict) -> str:
    url = _GRAPH_URL.format(version=settings.WHATSAPP_GRAPH_VERSION, phone_id=phone_id)
    try:
        res = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            content=json.dumps(payload),
            timeout=3.0,
        )
    except httpx.HTTPError as e:
        raise WhatsAppError(f"network: {type(e).__name__}") from e

    if res.status_code >= 400:
        # Never put the Graph body in the error: it can echo the recipient number.
        try:
            code = res.json().get("error", {}).get("code", "?")
        except ValueError:
            code = "?"
        raise WhatsAppError(f"graph {res.status_code} error_code={code}")

    body = res.json()
    try:
        return body["messages"][0]["id"]
    except (KeyError, IndexError, TypeError) as e:
        raise WhatsAppError("unexpected graph response shape") from e
