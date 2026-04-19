"""Unit tests for the Sentry PII scrubber (F-S-008).

All tests are marked @pytest.mark.unit — no DB, no Django setup beyond settings
import.  The scrubber functions are pure (no side effects) so they can be
called directly without initialising the SDK.
"""

import os

import pytest

from config.sentry import (
    _before_breadcrumb,
    _before_send,
    _scrub_event,
    init_sentry,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_event(**overrides) -> dict:
    """Return a minimal Sentry event dict, optionally deep-merged with overrides."""
    base: dict = {
        "exception": {"values": []},
        "breadcrumbs": {"values": []},
        "request": {},
        "extra": {},
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_phone_scrubbed_from_exception_message():
    """Indian mobile in exception value is replaced with [REDACTED]."""
    event = _make_event(
        exception={
            "values": [
                {"type": "ValueError", "value": "Patient called +91 98765 10001 for appointment"}
            ]
        }
    )
    result = _scrub_event(event)
    exc_value = result["exception"]["values"][0]["value"]
    assert "+91" not in exc_value
    assert "98765" not in exc_value
    assert "[REDACTED]" in exc_value


@pytest.mark.unit
def test_bare_phone_scrubbed_from_exception_message():
    """Bare 10-digit Indian mobile (no country code) is also scrubbed."""
    event = _make_event(
        exception={
            "values": [
                {"type": "RuntimeError", "value": "OTP sent to 9876510001"}
            ]
        }
    )
    result = _scrub_event(event)
    assert "9876510001" not in result["exception"]["values"][0]["value"]
    assert "[REDACTED]" in result["exception"]["values"][0]["value"]


@pytest.mark.unit
def test_email_scrubbed_from_breadcrumbs():
    """Email address inside a breadcrumb message is replaced with [REDACTED]."""
    event = _make_event(
        breadcrumbs={
            "values": [
                {"message": "User patient@example.com submitted form", "data": {}}
            ]
        }
    )
    result = _scrub_event(event)
    msg = result["breadcrumbs"]["values"][0]["message"]
    assert "patient@example.com" not in msg
    assert "[REDACTED]" in msg


@pytest.mark.unit
def test_named_keys_scrubbed_from_extra():
    """PII keys (phone, full_name) in extra dict are replaced with [REDACTED]."""
    event = _make_event(
        extra={
            "phone": "9876543210",
            "full_name": "Ravi Kumar",
            "request_id": "abc-123",  # non-PII key — should pass through unchanged
        }
    )
    result = _scrub_event(event)
    assert result["extra"]["phone"] == "[REDACTED]"
    assert result["extra"]["full_name"] == "[REDACTED]"
    # Non-PII key must be unchanged
    assert result["extra"]["request_id"] == "abc-123"


@pytest.mark.unit
def test_email_key_scrubbed_from_extra():
    """'email' key in extra is a named PII key and must be redacted."""
    event = _make_event(extra={"email": "doctor@nanded.gov.in", "level": "info"})
    result = _scrub_event(event)
    assert result["extra"]["email"] == "[REDACTED]"
    assert result["extra"]["level"] == "info"


@pytest.mark.unit
def test_event_without_pii_passes_through():
    """An event with no PII should be returned identical (baseline)."""
    event = _make_event(
        exception={"values": [{"type": "KeyError", "value": "key 'specialty' not found"}]},
        extra={"request_id": "xyz-789", "view": "DoctorListView"},
        breadcrumbs={
            "values": [{"message": "Fetching doctor list page 2", "data": {"page": 2}}]
        },
    )
    result = _scrub_event(event)
    assert result["exception"]["values"][0]["value"] == "key 'specialty' not found"
    assert result["extra"]["request_id"] == "xyz-789"
    assert result["breadcrumbs"]["values"][0]["message"] == "Fetching doctor list page 2"


@pytest.mark.unit
def test_init_sentry_is_noop_when_dsn_missing(monkeypatch):
    """init_sentry() must not raise when SENTRY_DSN is absent."""
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    # Should complete silently — no exception
    init_sentry()


@pytest.mark.unit
def test_before_send_hook_returns_event():
    """_before_send wraps _scrub_event and always returns the event dict."""
    event = _make_event(extra={"phone": "8888888888"})
    result = _before_send(event, {})
    assert isinstance(result, dict)
    assert result["extra"]["phone"] == "[REDACTED]"


@pytest.mark.unit
def test_before_breadcrumb_hook_scrubs_message():
    """_before_breadcrumb scrubs phone from breadcrumb message in-place."""
    crumb = {"message": "WhatsApp sent to +91-9876543210", "data": {}}
    result = _before_breadcrumb(crumb, {})
    assert "+91" not in result["message"]
    assert "[REDACTED]" in result["message"]


@pytest.mark.unit
def test_before_breadcrumb_hook_scrubs_data_keys():
    """_before_breadcrumb scrubs named PII keys from breadcrumb data dict."""
    crumb = {"message": "User action", "data": {"email": "x@y.com", "action": "login"}}
    result = _before_breadcrumb(crumb, {})
    assert result["data"]["email"] == "[REDACTED]"
    assert result["data"]["action"] == "login"


@pytest.mark.unit
def test_scrub_event_defensive_on_missing_keys():
    """Scrubber must not raise when expected keys are absent from the event."""
    # Completely empty event — no keys at all
    result = _scrub_event({})
    assert result == {}

    # Partial event with only some keys
    result = _scrub_event({"extra": {"phone": "9999999999"}})
    assert result["extra"]["phone"] == "[REDACTED]"
