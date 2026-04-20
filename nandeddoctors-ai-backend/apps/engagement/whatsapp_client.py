"""Outbound WhatsApp Cloud API client.

Today `apps/engagement/views.py` only handles the inbound webhook. This module
is the first outbound caller — used by the OTP flow to deliver auth codes.

Dev mode (DJANGO_ENV=dev) logs the code and skips the HTTP call so Playwright
e2e tests can read the code from stdout without needing a Meta account.
"""

import json
import logging
import uuid

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

_GRAPH_URL = "https://graph.facebook.com/v19.0/{phone_id}/messages"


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

    try:
        res = httpx.post(
            _GRAPH_URL.format(phone_id=phone_id),
            headers={"Authorization": f"Bearer {token}"},
            content=json.dumps(payload),
            timeout=10.0,
        )
    except httpx.HTTPError as e:
        raise WhatsAppError(f"network: {e}") from e

    if res.status_code >= 400:
        raise WhatsAppError(f"graph {res.status_code}: {res.text[:200]}")

    body = res.json()
    try:
        return body["messages"][0]["id"]
    except (KeyError, IndexError, TypeError) as e:
        raise WhatsAppError(f"unexpected graph response: {body!r}") from e
