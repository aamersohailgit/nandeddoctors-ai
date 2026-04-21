"""OTP delivery router — email via MSG91, phone via WhatsApp Cloud API.

DEV mode skips the HTTP calls and logs the code so Playwright can intercept.
"""

import json
import logging
import uuid

import httpx
from django.conf import settings

from apps.engagement.whatsapp_client import WhatsAppError, send_otp_message

logger = logging.getLogger(__name__)

MSG91_EMAIL_URL = "https://control.msg91.com/api/v5/email/send"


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

    authkey = settings.MSG91_AUTHKEY
    from_email = settings.MSG91_FROM_EMAIL
    if not (authkey and from_email):
        raise DeliveryError("msg91 not configured")

    payload = {
        "from": {
            "name": "Nanded Doctors",
            "email": from_email,
        },
        "to": [{"email": to_email}],
        "subject": "Your Nanded Doctors verification code",
        "body": (
            f"<p>Your verification code is <strong>{code}</strong>.</p>"
            "<p>It expires in 10 minutes.<br>"
            "Never share this code with anyone, including our team.</p>"
        ),
    }

    try:
        res = httpx.post(
            MSG91_EMAIL_URL,
            headers={
                "authkey": authkey,
                "Content-Type": "application/json",
            },
            content=json.dumps(payload),
            timeout=10.0,
        )
    except httpx.HTTPError as e:
        raise DeliveryError(f"msg91 network: {e}") from e

    if res.status_code >= 400:
        raise DeliveryError(f"msg91 {res.status_code}: {res.text[:200]}")

    # MSG91 v5 wraps results: {"data": {"request_id": "..."}, "status": "success"}
    try:
        body = res.json()
        msg_id = body["data"]["request_id"]
    except (KeyError, TypeError, ValueError) as e:
        raise DeliveryError(f"msg91 bad body: {res.text[:200]}") from e

    logger.info(
        "MSG91 email sent for identifier=%s msg_id=%s",
        to_email,
        msg_id,
    )
    return msg_id
