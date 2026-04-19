"""Sentry SDK initialisation for the Django backend.

Reads SENTRY_DSN from environment. If unset the function is a no-op so the
app runs fine without Sentry configured (local dev, CI).

PII scrubbing (DPDP Act 2023)
------------------------------
before_send  — scrubs exception messages, request URLs, extra fields.
before_breadcrumb — scrubs breadcrumb messages and data dicts.

Patterns scrubbed:
  - Indian mobile numbers: bare 10-digit form (6-9XXXXXXXXX) and
    +91-prefixed variants (+91 98765 10001, +91-9876510001, etc.)
  - Email addresses (RFC-5321 local-part @ domain)
  - Named keys: name, full_name, phone, phone_e164, whatsapp, email —
    replaced wherever they appear in extra, request data, or breadcrumb data.
"""

import logging
import os
import re

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# PII patterns
# ---------------------------------------------------------------------------

_PHONE_PATTERNS = [
    # +91 followed by optional separator then 10-digit mobile (starts 6-9).
    # The 10 digits may themselves contain one optional space/hyphen (e.g.
    # "+91 98765 10001" or "+91-98765-10001") — both are valid display forms.
    re.compile(r"\+91[- ]?[6-9]\d{4}[- ]?\d{5}"),
    # bare 10-digit Indian mobile (starts 6-9) — word-boundary protected
    re.compile(r"\b[6-9]\d{9}\b"),
]

_EMAIL_PATTERN = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)

_PII_KEYS = frozenset(
    {"name", "full_name", "phone", "phone_e164", "whatsapp", "email"}
)

_REDACTED = "[REDACTED]"


def _scrub_string(value: str) -> str:
    """Replace PII patterns inside a single string. Returns the scrubbed string."""
    for pattern in _PHONE_PATTERNS:
        value = pattern.sub(_REDACTED, value)
    value = _EMAIL_PATTERN.sub(_REDACTED, value)
    return value


def _scrub_dict(data: dict) -> dict:
    """Recursively scrub a dict: redact named PII keys and scrub string values."""
    if not isinstance(data, dict):
        return data
    result = {}
    for key, value in data.items():
        if key in _PII_KEYS:
            result[key] = _REDACTED
        elif isinstance(value, str):
            result[key] = _scrub_string(value)
        elif isinstance(value, dict):
            result[key] = _scrub_dict(value)
        elif isinstance(value, list):
            result[key] = [
                _scrub_dict(item) if isinstance(item, dict) else
                (_scrub_string(item) if isinstance(item, str) else item)
                for item in value
            ]
        else:
            result[key] = value
    return result


def _scrub_event(event: dict) -> dict:
    """Apply all PII scrubbing passes to a Sentry event dict.

    Defensive: missing or wrong-typed keys are skipped rather than crashing.
    """
    try:
        # --- Exception messages ---
        for exc in (event.get("exception") or {}).get("values") or []:
            value_str = (exc.get("value") or "")
            if isinstance(value_str, str):
                exc["value"] = _scrub_string(value_str)

        # --- Request URL ---
        request = event.get("request")
        if isinstance(request, dict):
            url = request.get("url")
            if isinstance(url, str):
                request["url"] = _scrub_string(url)
            # Request data (POST body dict)
            req_data = request.get("data")
            if isinstance(req_data, dict):
                request["data"] = _scrub_dict(req_data)

        # --- Extra fields ---
        extra = event.get("extra")
        if isinstance(extra, dict):
            event["extra"] = _scrub_dict(extra)

        # --- Breadcrumbs ---
        breadcrumbs = (event.get("breadcrumbs") or {}).get("values") or []
        for crumb in breadcrumbs:
            if not isinstance(crumb, dict):
                continue
            msg = crumb.get("message")
            if isinstance(msg, str):
                crumb["message"] = _scrub_string(msg)
            data = crumb.get("data")
            if isinstance(data, dict):
                crumb["data"] = _scrub_dict(data)

    except Exception:
        # Never let scrubbing crash the Sentry pipeline — return event as-is.
        logger.exception("sentry before_send scrubber raised unexpectedly; returning event unmodified")

    return event


def _before_send(event: dict, hint: dict) -> dict:  # noqa: ARG001
    return _scrub_event(event)


def _before_breadcrumb(crumb: dict, hint: dict) -> dict:  # noqa: ARG001
    try:
        msg = crumb.get("message")
        if isinstance(msg, str):
            crumb["message"] = _scrub_string(msg)
        data = crumb.get("data")
        if isinstance(data, dict):
            crumb["data"] = _scrub_dict(data)
    except Exception:
        logger.exception("sentry before_breadcrumb scrubber raised unexpectedly")
    return crumb


def init_sentry() -> None:
    """Initialise Sentry SDK.

    Safe to call unconditionally from settings.py.  If SENTRY_DSN is not set
    the function logs one warning and returns without touching the SDK, so
    local dev and CI work with zero Sentry config.
    """
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        logger.warning(
            "SENTRY_DSN is not set — Sentry error reporting is DISABLED. "
            "Set it in Vercel environment variables for production."
        )
        return

    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration

    django_env = os.environ.get("DJANGO_ENV", "dev")

    sentry_sdk.init(
        dsn=dsn,
        environment=django_env,
        integrations=[DjangoIntegration()],
        traces_sample_rate=0.1,
        send_default_pii=False,
        before_send=_before_send,
        before_breadcrumb=_before_breadcrumb,
    )
    logger.info("Sentry initialised (environment=%s)", django_env)
