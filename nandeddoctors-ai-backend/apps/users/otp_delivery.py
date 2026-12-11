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
    template_id = settings.MSG91_EMAIL_TEMPLATE_ID
    if not (authkey and from_email and template_id):
        raise DeliveryError("msg91 not configured")

    domain = settings.MSG91_EMAIL_DOMAIN or from_email.rpartition("@")[2]
    # MSG91 v5 is template-only: the subject + HTML live in the dashboard
    # template, which must expose an ``otp`` variable.
    payload = {
        "recipients": [{"to": [{"email": to_email}], "variables": {"otp": code}}],
        "from": {"name": "Nanded Doctors", "email": from_email},
        "domain": domain,
        "template_id": template_id,
    }

    try:
        res = httpx.post(
            MSG91_EMAIL_URL,
            headers={
                "authkey": authkey,
                "accept": "application/json",
                "Content-Type": "application/json",
            },
            content=json.dumps(payload),
            timeout=10.0,
        )
    except httpx.HTTPError as e:
        raise DeliveryError(f"msg91 network: {e}") from e

    if res.status_code >= 400:
        raise DeliveryError(f"msg91 {res.status_code}: {res.text[:200]}")

    # Success body shape is not documented by MSG91 — treat any 2xx as sent
    # unless it explicitly flags an error, and pull an id best-effort.
    try:
        body = res.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        if body.get("hasError") is True or body.get("type") == "error":
            raise DeliveryError(f"msg91 error body: {res.text[:200]}")
        data = body.get("data")
        if isinstance(data, dict):
            for key in ("unique_id", "request_id", "id"):
                if data.get(key):
                    msg_id = str(data[key])
                    break
            else:
                msg_id = f"msg91-{uuid.uuid4()}"
        else:
            msg_id = f"msg91-{uuid.uuid4()}"
    else:
        msg_id = f"msg91-{uuid.uuid4()}"

    # DPDP: never log the recipient address or the code outside dev.
    logger.info("MSG91 OTP email accepted msg_id=%s", msg_id)
    return msg_id
