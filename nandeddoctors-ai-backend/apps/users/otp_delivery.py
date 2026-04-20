"""OTP delivery router — email via Resend, phone via WhatsApp Cloud API.

DEV mode skips the HTTP calls and logs the code so Playwright can intercept.
"""

import json
import logging
import uuid

import httpx
from django.conf import settings

from apps.engagement.whatsapp_client import WhatsAppError, send_otp_message

logger = logging.getLogger(__name__)


class DeliveryError(Exception):
    """Raised when OTP delivery fails (email or WA)."""


def send_otp(identifier: str, *, channel: str, code: str) -> str:
    if channel == "email":
        return _send_email(identifier, code)
    if channel == "whatsapp":
        try:
            return send_otp_message(identifier, code=code)
        except WhatsAppError as e:
            raise DeliveryError(f"whatsapp: {e}") from e
    raise ValueError(f"unknown channel: {channel}")


def _send_email(to_email: str, code: str) -> str:
    if settings.DJANGO_ENV == "dev":
        logger.info("DEV email OTP for %s → code=%s", to_email, code)
        return f"dev-{uuid.uuid4()}"

    api_key = settings.RESEND_API_KEY
    from_addr = settings.RESEND_FROM_EMAIL
    if not (api_key and from_addr):
        raise DeliveryError("resend not configured")

    payload = {
        "from": from_addr,
        "to": [to_email],
        "subject": "Your Nanded Doctors verification code",
        "text": (
            f"Your verification code is {code}.\n\n"
            "It expires in 10 minutes.\n"
            "Never share this code with anyone, including our team."
        ),
    }

    try:
        res = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            content=json.dumps(payload),
            timeout=10.0,
        )
    except httpx.HTTPError as e:
        raise DeliveryError(f"resend network: {e}") from e

    if res.status_code >= 400:
        raise DeliveryError(f"resend {res.status_code}: {res.text[:200]}")

    try:
        return res.json()["id"]
    except (KeyError, TypeError, ValueError) as e:
        raise DeliveryError(f"resend bad body: {res.text[:200]}") from e
