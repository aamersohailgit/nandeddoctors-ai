# Doctor Self-Serve OTP Auth — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship self-serve OTP signup + login for doctors on the public website, so a doctor can click "For Doctors → Sign up / Login" on `nandeddoctors.com`, receive a 6-digit code by email or WhatsApp, and land in their profile editor (status=draft until a staff member approves them in Django admin).

**Architecture:** Two new Django models (`OtpCode`, `AuthIdentifier`) plus four new DRF endpoints under `/api/v1/auth/otp/…`. Email delivery uses Resend (free tier); WhatsApp uses a new outbound client module built on the existing Cloud API config. Issues SimpleJWT pairs identical to the existing `ClaimDoctorView` so the current `doctor-session.ts` helpers keep working unchanged. Web adds `/for-doctors/signup` (3 steps) and `/for-doctors/login` (2 steps), a `"For Doctors"` header dropdown, and a draft-approval banner on the profile editor.

**Tech Stack:** Django 5.2 + DRF + SimpleJWT + django-ratelimit, httpx (Resend + WhatsApp Cloud API), Next.js 16 App Router + Server Actions, Playwright for e2e, pytest-django + respx for backend tests.

**Spec:** `docs/superpowers/specs/2026-04-21-doctor-otp-auth-design.md`

---

## File Structure

### Backend (`nandeddoctors-ai-backend/`)

**Created:**
- `apps/users/auth_identifiers.py` — `AuthIdentifier` model + manager helpers
- `apps/users/otp_models.py` — `OtpCode` model + `create_and_hash()` factory
- `apps/users/otp_utils.py` — pure identifier/code utilities (no Django imports)
- `apps/users/otp_delivery.py` — channel router `send_otp(identifier, channel, code)`
- `apps/engagement/whatsapp_client.py` — outbound WA Cloud API client
- `apps/users/views_otp.py` — DRF views (request, verify, signup-details, me/identifiers)
- `apps/users/serializers_otp.py` — input + output serializers
- `apps/users/migrations/0002_otpcode_authidentifier.py`
- `apps/users/tests/test_otp_utils.py`
- `apps/users/tests/test_otp_models.py`
- `apps/users/tests/test_otp_delivery.py`
- `apps/users/tests/test_otp_views.py`
- `apps/users/tests/test_admin_approval.py`
- `apps/engagement/tests/test_whatsapp_client.py`

**Modified:**
- `apps/users/models.py` — re-export new models so `from apps.users.models import …` keeps working
- `apps/users/urls.py` — add OTP routes
- `apps/directory/admin.py` — `PendingApprovalFilter` + bulk approve action
- `config/settings.py` — CACHES, RESEND vars, WhatsApp vars, INSTALLED_APPS += `rest_framework_simplejwt.token_blacklist`
- `pyproject.toml`, `requirements.txt` — add `django-ratelimit`
- `.env.dev.template`, `.env.uat.template`, `.env.prod.template` — add Resend vars

### Web (`nandeddoctors-ai-web/`)

**Created:**
- `lib/utils/identifier.ts` — `detectChannel(value)` + `normaliseE164(value)`
- `lib/auth/otp-actions.ts` — Server Actions calling the Django OTP endpoints
- `app/for-doctors/page.tsx` — landing (login/signup buttons)
- `app/for-doctors/signup/page.tsx` — step 1 (identifier)
- `app/for-doctors/signup/verify/page.tsx` — step 2 (code)
- `app/for-doctors/signup/details/page.tsx` — step 3 (name/city/specialty/reg#/clinic)
- `app/for-doctors/login/page.tsx` — step 1 (identifier)
- `app/for-doctors/login/verify/page.tsx` — step 2 (code)
- `components/for-doctors/identifier-form.tsx` — shared identifier-entry form
- `components/for-doctors/otp-form.tsx` — shared 6-digit code input
- `components/header/for-doctors-menu.tsx` — dropdown used in site header
- `playwright/e2e/doctor-signup.spec.ts`
- `playwright/e2e/doctor-login.spec.ts`

**Modified:**
- `lib/auth/doctor-session.ts` — change redirect target `/for-doctors/signin` → `/for-doctors/login` (the existing magic string points to a non-existent route)
- `app/layout.tsx` or existing header component — mount `ForDoctorsMenu`
- `app/for-doctors/profile-editor/page.tsx` — render approval banner when `doctor.status === "draft"`

---

## Task 1: Add django-ratelimit dependency + cache backend

**Files:**
- Modify: `nandeddoctors-ai-backend/pyproject.toml`
- Modify: `nandeddoctors-ai-backend/requirements.txt`
- Modify: `nandeddoctors-ai-backend/config/settings.py`

- [ ] **Step 1: Add the dependency**

In `pyproject.toml`, under `[project] dependencies`, append:

```toml
  "django-ratelimit~=4.1",
```

In `requirements.txt`, append:

```
django-ratelimit~=4.1
```

- [ ] **Step 2: Install locally**

Run: `docker compose exec backend pip install django-ratelimit~=4.1`
Expected: `Successfully installed django-ratelimit-4.1.0`

- [ ] **Step 3: Configure the DB cache backend (used by ratelimit)**

In `config/settings.py`, after the `DATABASES` block, add:

```python
# django-ratelimit backing store — DB cache avoids an extra Redis dependency
# and is serverless-safe (one round-trip per request).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "nda_ratelimit_cache",
    },
}

# OTP endpoints use django-ratelimit; in DEBUG we relax limits for manual
# testing.  Never set this to True in prod.
RATELIMIT_ENABLE = True
```

- [ ] **Step 4: Create the cache table**

Run: `docker compose exec backend python manage.py createcachetable`
Expected: `Cache table 'nda_ratelimit_cache' created.`

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/pyproject.toml nandeddoctors-ai-backend/requirements.txt nandeddoctors-ai-backend/config/settings.py
git commit -m "feat(auth): add django-ratelimit + DB cache backend"
```

---

## Task 2: Identifier utilities (`otp_utils.py`)

Pure functions — no Django imports — so tests run without DB.

**Files:**
- Create: `nandeddoctors-ai-backend/apps/users/otp_utils.py`
- Create: `nandeddoctors-ai-backend/apps/users/tests/test_otp_utils.py`

- [ ] **Step 1: Write failing tests**

Create `apps/users/tests/test_otp_utils.py`:

```python
"""Pure unit tests for OTP helpers — no DB, no HTTP."""

import pytest

from apps.users.otp_utils import (
    detect_channel,
    generate_otp_code,
    hash_otp_code,
    normalise_identifier,
)

pytestmark = pytest.mark.unit


class TestDetectChannel:
    def test_email_is_email(self):
        assert detect_channel("dr.rao@example.com") == "email"

    def test_phone_is_whatsapp(self):
        assert detect_channel("+919876543210") == "whatsapp"

    def test_digits_only_is_whatsapp(self):
        assert detect_channel("9876543210") == "whatsapp"

    def test_spaces_stripped(self):
        assert detect_channel("  dr@x.co  ") == "email"


class TestNormaliseIdentifier:
    def test_email_lowercased(self):
        assert normalise_identifier("Dr.Rao@Example.COM") == "dr.rao@example.com"

    def test_phone_already_e164(self):
        assert normalise_identifier("+919876543210") == "+919876543210"

    def test_phone_10_digits_gets_india_prefix(self):
        assert normalise_identifier("9876543210") == "+919876543210"

    def test_phone_with_spaces_and_dashes(self):
        assert normalise_identifier("98765-43210") == "+919876543210"

    def test_phone_rejects_nonsense(self):
        with pytest.raises(ValueError):
            normalise_identifier("not-a-phone")


class TestOtpGeneration:
    def test_6_digits(self):
        code = generate_otp_code()
        assert len(code) == 6
        assert code.isdigit()

    def test_distribution_nontrivial(self):
        # 100 codes should have at least 50 distinct values.
        codes = {generate_otp_code() for _ in range(100)}
        assert len(codes) >= 50

    def test_hash_is_deterministic(self):
        assert hash_otp_code("123456", pepper="pep") == hash_otp_code(
            "123456", pepper="pep"
        )

    def test_hash_changes_with_pepper(self):
        assert hash_otp_code("123456", pepper="a") != hash_otp_code(
            "123456", pepper="b"
        )

    def test_hash_never_contains_raw_code(self):
        h = hash_otp_code("123456", pepper="x")
        assert "123456" not in h
```

- [ ] **Step 2: Run tests — confirm they fail**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_utils.py -v`
Expected: `ModuleNotFoundError: No module named 'apps.users.otp_utils'`

- [ ] **Step 3: Implement the module**

Create `apps/users/otp_utils.py`:

```python
"""Pure helpers for OTP flow — no Django imports so tests run without DB."""

import hashlib
import hmac
import re
import secrets
from typing import Literal

Channel = Literal["email", "whatsapp"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_ALLOWED = re.compile(r"[^\d+]")


def detect_channel(identifier: str) -> Channel:
    """Return 'email' if the value looks like an email, else 'whatsapp'."""
    value = identifier.strip()
    return "email" if "@" in value else "whatsapp"


def normalise_identifier(identifier: str) -> str:
    """Canonicalise an email or phone before DB lookup.

    - Emails → lowercase, stripped.
    - Phones → digits only, then E.164 (assume +91 if 10 digits).
    """
    value = identifier.strip()
    if "@" in value:
        if not _EMAIL_RE.match(value):
            raise ValueError("invalid email")
        return value.lower()

    digits = _PHONE_ALLOWED.sub("", value)
    if digits.startswith("+"):
        e164 = digits
    elif len(digits) == 10:
        e164 = "+91" + digits
    elif len(digits) == 12 and digits.startswith("91"):
        e164 = "+" + digits
    else:
        raise ValueError("invalid phone")
    if not re.match(r"^\+\d{10,15}$", e164):
        raise ValueError("invalid phone")
    return e164


def generate_otp_code() -> str:
    """Crypto-random 6-digit code, uniform distribution."""
    return f"{secrets.randbelow(10**6):06d}"


def hash_otp_code(code: str, *, pepper: str) -> str:
    """HMAC-SHA256(code, pepper). Storing only the hash means a DB leak
    does not hand attackers active OTPs."""
    return hmac.new(pepper.encode(), code.encode(), hashlib.sha256).hexdigest()
```

- [ ] **Step 4: Run tests — confirm they pass**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_utils.py -v`
Expected: `11 passed`

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/otp_utils.py nandeddoctors-ai-backend/apps/users/tests/test_otp_utils.py
git commit -m "feat(auth): OTP pure utilities (detect, normalise, generate, hash)"
```

---

## Task 3: `OtpCode` and `AuthIdentifier` models + migration

**Files:**
- Create: `nandeddoctors-ai-backend/apps/users/auth_identifiers.py`
- Create: `nandeddoctors-ai-backend/apps/users/otp_models.py`
- Modify: `nandeddoctors-ai-backend/apps/users/models.py` (add re-exports)
- Create: `nandeddoctors-ai-backend/apps/users/migrations/0002_otpcode_authidentifier.py`
- Create: `nandeddoctors-ai-backend/apps/users/tests/test_otp_models.py`

- [ ] **Step 1: Write failing model tests**

Create `apps/users/tests/test_otp_models.py`:

```python
"""DB tests for OtpCode and AuthIdentifier."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.utils import timezone

from apps.users.models import AuthIdentifier, OtpCode

User = get_user_model()
pytestmark = [pytest.mark.integration, pytest.mark.django_db]


class TestOtpCode:
    def test_create_for_identifier(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        assert code.identifier == "dr@x.co"
        assert code.channel == "email"
        assert code.consumed_at is None
        assert code.attempts == 0
        assert code.expires_at > timezone.now()
        # Raw code is returned once but never re-stored.
        assert code.raw_code and code.raw_code.isdigit() and len(code.raw_code) == 6

    def test_verify_correct_code_consumes_it(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        raw = code.raw_code
        assert code.verify(raw, pepper="p") is True
        code.refresh_from_db()
        assert code.consumed_at is not None

    def test_verify_wrong_code_increments_attempts(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        assert code.verify("000000", pepper="p") is False
        code.refresh_from_db()
        assert code.attempts == 1
        assert code.consumed_at is None

    def test_verify_five_wrong_attempts_locks_code(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        for _ in range(5):
            code.verify("000000", pepper="p")
        code.refresh_from_db()
        # After 5 wrong attempts the code is permanently unusable.
        assert code.verify(code.raw_code, pepper="p") is False

    def test_expired_code_is_invalid(self):
        code = OtpCode.create_for("dr@x.co", channel="email", pepper="p")
        code.expires_at = timezone.now() - timezone.timedelta(minutes=1)
        code.save(update_fields=["expires_at"])
        assert code.verify(code.raw_code, pepper="p") is False


class TestAuthIdentifier:
    def test_unique_per_channel_and_value(self):
        user = User.objects.create_user("u1", password="x")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="a@x.co",
            verified_at=timezone.now(),
        )
        with pytest.raises(IntegrityError):
            AuthIdentifier.objects.create(
                user=user, channel="email", value="a@x.co",
                verified_at=timezone.now(),
            )

    def test_same_value_different_channel_allowed(self):
        user = User.objects.create_user("u1", password="x")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="9876543210",
            verified_at=timezone.now(),
        )
        # Silly but legal — different channel, same normalised value.
        AuthIdentifier.objects.create(
            user=user, channel="whatsapp", value="+919876543210",
            verified_at=timezone.now(),
        )

    def test_lookup_by_channel_value(self):
        user = User.objects.create_user("u2", password="x")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="dr@x.co",
            verified_at=timezone.now(),
        )
        resolved = AuthIdentifier.resolve_user(channel="email", value="dr@x.co")
        assert resolved == user

    def test_lookup_returns_none_when_missing(self):
        assert AuthIdentifier.resolve_user(channel="email", value="nope@x.co") is None
```

- [ ] **Step 2: Run tests — confirm they fail**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_models.py -v`
Expected: `ImportError: cannot import name 'AuthIdentifier' from 'apps.users.models'`

- [ ] **Step 3: Implement `AuthIdentifier`**

Create `apps/users/auth_identifiers.py`:

```python
"""Auth identifier model — links (channel, value) uniquely to a User.

Separate table (rather than fields on User) because Django's stock auth.User
is in use and swapping AUTH_USER_MODEL is a large migration we don't need.
"""

import uuid

from django.conf import settings
from django.db import models


class AuthIdentifier(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="auth_identifiers",
    )
    channel = models.CharField(
        max_length=12,
        choices=[("email", "email"), ("whatsapp", "whatsapp")],
    )
    value = models.CharField(max_length=255)
    verified_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["channel", "value"], name="uniq_channel_value"
            ),
        ]
        indexes = [models.Index(fields=["channel", "value"])]

    def __str__(self):
        return f"{self.channel}:{self.value}"

    @classmethod
    def resolve_user(cls, *, channel: str, value: str):
        """Return the User for (channel, value) or None."""
        try:
            return cls.objects.select_related("user").get(
                channel=channel, value=value
            ).user
        except cls.DoesNotExist:
            return None
```

- [ ] **Step 4: Implement `OtpCode`**

Create `apps/users/otp_models.py`:

```python
"""OTP code storage — raw code never persisted, only hashed."""

import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from apps.users.otp_utils import generate_otp_code, hash_otp_code

# Config
OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5


def _pepper() -> str:
    # Derived from SECRET_KEY so peppers are per-deployment.
    return "otp-v1:" + settings.SECRET_KEY


class OtpCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    identifier = models.CharField(max_length=255, db_index=True)
    channel = models.CharField(
        max_length=12,
        choices=[("email", "email"), ("whatsapp", "whatsapp")],
    )
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    # Populated only when returned by create_for(); NEVER persisted.
    raw_code: str = ""

    class Meta:
        indexes = [models.Index(fields=["identifier", "expires_at"])]

    def __str__(self):
        return f"OtpCode({self.identifier}, {self.channel}, exp={self.expires_at:%H:%M})"

    @classmethod
    def create_for(cls, identifier: str, *, channel: str, pepper: str | None = None):
        code = generate_otp_code()
        pepper_val = pepper or _pepper()
        obj = cls.objects.create(
            identifier=identifier,
            channel=channel,
            code_hash=hash_otp_code(code, pepper=pepper_val),
            expires_at=timezone.now() + timezone.timedelta(minutes=OTP_TTL_MINUTES),
        )
        obj.raw_code = code
        return obj

    def verify(self, candidate: str, *, pepper: str | None = None) -> bool:
        pepper_val = pepper or _pepper()
        if self.consumed_at is not None:
            return False
        if self.expires_at <= timezone.now():
            return False
        if self.attempts >= OTP_MAX_ATTEMPTS:
            return False

        expected = hash_otp_code(candidate, pepper=pepper_val)
        if expected != self.code_hash:
            with transaction.atomic():
                type(self).objects.filter(pk=self.pk).update(
                    attempts=models.F("attempts") + 1
                )
            return False

        with transaction.atomic():
            type(self).objects.filter(pk=self.pk, consumed_at__isnull=True).update(
                consumed_at=timezone.now()
            )
        return True
```

- [ ] **Step 5: Re-export from the app's models module**

Replace `apps/users/models.py` (append after existing content — do NOT touch `PatientProfile`):

```python
# --- appended for OTP auth (spec 2026-04-21) ---
from apps.users.auth_identifiers import AuthIdentifier  # noqa: E402, F401
from apps.users.otp_models import OtpCode  # noqa: E402, F401
```

- [ ] **Step 6: Generate the migration**

Run: `docker compose exec backend python manage.py makemigrations users --name otpcode_authidentifier`
Expected: creates `apps/users/migrations/0002_otpcode_authidentifier.py`

- [ ] **Step 7: Apply it**

Run: `docker compose exec backend python manage.py migrate users`
Expected: `Applying users.0002_otpcode_authidentifier... OK`

- [ ] **Step 8: Run the tests — confirm they pass**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_models.py -v`
Expected: `9 passed`

- [ ] **Step 9: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/auth_identifiers.py \
        nandeddoctors-ai-backend/apps/users/otp_models.py \
        nandeddoctors-ai-backend/apps/users/models.py \
        nandeddoctors-ai-backend/apps/users/migrations/0002_otpcode_authidentifier.py \
        nandeddoctors-ai-backend/apps/users/tests/test_otp_models.py
git commit -m "feat(auth): OtpCode + AuthIdentifier models + migration"
```

---

## Task 4: Outbound WhatsApp client (`apps/engagement/whatsapp_client.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/engagement/whatsapp_client.py`
- Create: `nandeddoctors-ai-backend/apps/engagement/tests/test_whatsapp_client.py`

- [ ] **Step 1: Write failing tests**

Create `apps/engagement/tests/test_whatsapp_client.py`:

```python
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
    # Dev mode skips the HTTP call entirely — makes Playwright interception easy.
    caplog.set_level("INFO")
    msg_id = send_otp_message("+919876543210", code="123456")
    assert msg_id.startswith("dev-")
    assert "OTP for +919876543210" in caplog.text
```

- [ ] **Step 2: Run tests — confirm they fail**

Run: `docker compose exec backend pytest apps/engagement/tests/test_whatsapp_client.py -v`
Expected: `ModuleNotFoundError: No module named 'apps.engagement.whatsapp_client'`

- [ ] **Step 3: Implement the client**

Create `apps/engagement/whatsapp_client.py`:

```python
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
                # Meta auth templates require a button parameter block that
                # carries the code so the user can one-tap-copy it.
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

    if res.status_code >= 500 or res.status_code >= 400:
        raise WhatsAppError(f"graph {res.status_code}: {res.text[:200]}")

    body = res.json()
    try:
        return body["messages"][0]["id"]
    except (KeyError, IndexError, TypeError) as e:
        raise WhatsAppError(f"unexpected graph response: {body!r}") from e
```

- [ ] **Step 4: Run tests — confirm they pass**

Run: `docker compose exec backend pytest apps/engagement/tests/test_whatsapp_client.py -v`
Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/engagement/whatsapp_client.py \
        nandeddoctors-ai-backend/apps/engagement/tests/test_whatsapp_client.py
git commit -m "feat(engagement): outbound WhatsApp Cloud API client (OTP templates)"
```

---

## Task 5: Email delivery via Resend + OTP channel router

**Files:**
- Create: `nandeddoctors-ai-backend/apps/users/otp_delivery.py`
- Create: `nandeddoctors-ai-backend/apps/users/tests/test_otp_delivery.py`

- [ ] **Step 1: Write failing tests**

Create `apps/users/tests/test_otp_delivery.py`:

```python
"""OTP delivery adapter tests — email (Resend) and WhatsApp router."""

import httpx
import pytest
import respx
from django.test import override_settings

from apps.users.otp_delivery import DeliveryError, send_otp

pytestmark = pytest.mark.unit


@override_settings(
    RESEND_API_KEY="re_test_123",
    RESEND_FROM_EMAIL="no-reply@nandeddoctors.com",
    DJANGO_ENV="uat",
)
@respx.mock
def test_send_email_happy_path():
    route = respx.post("https://api.resend.com/emails").mock(
        return_value=httpx.Response(200, json={"id": "em_abc"})
    )
    msg_id = send_otp("dr@x.co", channel="email", code="123456")
    assert msg_id == "em_abc"
    assert route.called
    body = route.calls.last.request.content.decode()
    assert "123456" in body
    assert '"to"' in body and '"dr@x.co"' in body


@override_settings(
    RESEND_API_KEY="k", RESEND_FROM_EMAIL="no-reply@x.co", DJANGO_ENV="uat",
)
@respx.mock
def test_send_email_5xx_raises_delivery_error():
    respx.post("https://api.resend.com/emails").mock(
        return_value=httpx.Response(502, json={})
    )
    with pytest.raises(DeliveryError):
        send_otp("dr@x.co", channel="email", code="123456")


@override_settings(DJANGO_ENV="dev")
def test_dev_mode_email_logs_and_skips_http(caplog):
    caplog.set_level("INFO")
    msg_id = send_otp("dr@x.co", channel="email", code="123456")
    assert msg_id.startswith("dev-")
    assert "OTP for dr@x.co" in caplog.text


def test_unknown_channel_raises():
    with pytest.raises(ValueError):
        send_otp("x", channel="carrier-pigeon", code="123456")  # type: ignore[arg-type]
```

- [ ] **Step 2: Run tests — confirm they fail**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_delivery.py -v`
Expected: `ModuleNotFoundError: No module named 'apps.users.otp_delivery'`

- [ ] **Step 3: Implement the module**

Create `apps/users/otp_delivery.py`:

```python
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
```

- [ ] **Step 4: Run tests — confirm they pass**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_delivery.py -v`
Expected: `4 passed`

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/otp_delivery.py \
        nandeddoctors-ai-backend/apps/users/tests/test_otp_delivery.py
git commit -m "feat(auth): OTP delivery adapter (Resend email + WA router)"
```

---

## Task 6: Settings — Resend + WhatsApp env, blacklist app

**Files:**
- Modify: `nandeddoctors-ai-backend/config/settings.py`
- Modify: `.env.dev.template`, `.env.uat.template`, `.env.prod.template`

- [ ] **Step 1: Add settings**

In `config/settings.py`:

1. In `INSTALLED_APPS`, append (enables JWT refresh blacklist on logout):

```python
    "rest_framework_simplejwt.token_blacklist",
```

2. Near the existing WhatsApp settings block, append:

```python
WHATSAPP_PHONE_NUMBER_ID: str = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_ACCESS_TOKEN: str = os.environ.get("WHATSAPP_ACCESS_TOKEN", "")
WHATSAPP_AUTH_TEMPLATE_NAME: str = os.environ.get(
    "WHATSAPP_AUTH_TEMPLATE_NAME", "doctor_login_otp"
)

# Resend email provider
RESEND_API_KEY: str = os.environ.get("RESEND_API_KEY", "")
RESEND_FROM_EMAIL: str = os.environ.get(
    "RESEND_FROM_EMAIL", "no-reply@nandeddoctors.com"
)

# Expose DJANGO_ENV for code that branches on env (OTP dev-mode logging)
DJANGO_ENV = DJANGO_ENV  # already set at the top; alias here for clarity
```

- [ ] **Step 2: Migrate blacklist tables**

Run: `docker compose exec backend python manage.py migrate token_blacklist`
Expected: `Applying token_blacklist.0001_initial... OK` (plus follow-up migrations)

- [ ] **Step 3: Add env-file placeholders**

Append to `.env.dev.template`:

```
# Email OTP (Resend) — in dev mode, the code is logged to stdout and NOT sent
RESEND_API_KEY=
RESEND_FROM_EMAIL=no-reply@nandeddoctors.com

# WhatsApp Cloud API outbound (OTP delivery)
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_AUTH_TEMPLATE_NAME=doctor_login_otp
```

Repeat for `.env.uat.template` and `.env.prod.template` (same keys, blank values — real values live in Vercel env).

- [ ] **Step 4: Smoke-check Django boots**

Run: `docker compose exec backend python manage.py check`
Expected: `System check identified no issues (0 silenced).`

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/config/settings.py \
        nandeddoctors-ai-backend/.env.dev.template \
        nandeddoctors-ai-backend/.env.uat.template \
        nandeddoctors-ai-backend/.env.prod.template
git commit -m "feat(auth): Resend + WhatsApp outbound settings, JWT blacklist app"
```

---

## Task 7: Serializers

**Files:**
- Create: `nandeddoctors-ai-backend/apps/users/serializers_otp.py`

- [ ] **Step 1: Implement the serializers**

Create `apps/users/serializers_otp.py`:

```python
"""Input/output serializers for the OTP endpoints."""

from rest_framework import serializers

from apps.users.otp_utils import detect_channel, normalise_identifier


class IdentifierInputSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255)

    def validate_identifier(self, raw: str) -> str:
        try:
            return normalise_identifier(raw)
        except ValueError as e:
            raise serializers.ValidationError(str(e)) from e

    @property
    def channel(self) -> str:
        return detect_channel(self.validated_data["identifier"])


class VerifyInputSerializer(IdentifierInputSerializer):
    code = serializers.RegexField(regex=r"^\d{6}$")


class SignupDetailsSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    city = serializers.CharField(max_length=80, required=False, default="Nanded")
    specialty_slug = serializers.SlugField(max_length=80)
    registration_number = serializers.RegexField(regex=r"^[A-Z]{2,3}/?\d{3,6}$")
    primary_clinic_name = serializers.CharField(max_length=200)


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    doctor_id = serializers.UUIDField()
    is_new_signup = serializers.BooleanField()
```

- [ ] **Step 2: Sanity-run existing test suite**

Run: `docker compose exec backend pytest apps/users -v`
Expected: all existing tests still pass; no new failures introduced.

- [ ] **Step 3: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/serializers_otp.py
git commit -m "feat(auth): OTP request/verify/signup-details serializers"
```

---

## Task 8: OTP request endpoint

**Files:**
- Create: `nandeddoctors-ai-backend/apps/users/views_otp.py` (initial — request view only)
- Modify: `nandeddoctors-ai-backend/apps/users/urls.py`
- Create: `nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py` (initial — request tests)

- [ ] **Step 1: Write failing tests**

Create `apps/users/tests/test_otp_views.py`:

```python
"""OTP view tests — request endpoint (verify/signup-details added in later tasks)."""

from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def client():
    return APIClient()


class TestOtpRequest:
    url = "/api/v1/auth/otp/request"

    def test_email_identifier_returns_202(self, client):
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = client.post(self.url, {"identifier": "dr@x.co"}, format="json")
        assert res.status_code == 202
        assert mock_send.called
        args, kwargs = mock_send.call_args
        assert args[0] == "dr@x.co"
        assert kwargs["channel"] == "email"

    def test_phone_identifier_normalised_and_routed(self, client):
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = client.post(
                self.url, {"identifier": "9876543210"}, format="json"
            )
        assert res.status_code == 202
        args, kwargs = mock_send.call_args
        assert args[0] == "+919876543210"
        assert kwargs["channel"] == "whatsapp"

    def test_invalid_identifier_still_returns_202(self, client):
        # Enumeration-proof: never leak that the identifier is malformed.
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = client.post(
                self.url, {"identifier": "not-an-identifier-at-all"}, format="json"
            )
        assert res.status_code == 202
        assert not mock_send.called

    def test_no_store_cache_header(self, client):
        with patch("apps.users.views_otp.send_otp"):
            res = client.post(self.url, {"identifier": "dr@x.co"}, format="json")
        assert res.headers.get("Cache-Control") == "no-store"

    def test_delivery_failure_still_returns_202(self, client):
        # We don't leak delivery status; admin watches logs for failures.
        from apps.users.otp_delivery import DeliveryError

        with patch(
            "apps.users.views_otp.send_otp", side_effect=DeliveryError("boom")
        ):
            res = client.post(self.url, {"identifier": "dr@x.co"}, format="json")
        assert res.status_code == 202
```

- [ ] **Step 2: Run tests — confirm they fail**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py -v`
Expected: 404 on the URL (view not registered yet).

- [ ] **Step 3: Implement the request view**

Create `apps/users/views_otp.py`:

```python
"""OTP auth views — request, verify, signup-details, add-identifier."""

import logging

from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.users.models import OtpCode
from apps.users.otp_delivery import DeliveryError, send_otp
from apps.users.serializers_otp import IdentifierInputSerializer

logger = logging.getLogger(__name__)


def _no_store(response: Response) -> Response:
    response["Cache-Control"] = "no-store"
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
@ratelimit(key="ip", rate="20/h", block=False)
def otp_request(request):
    """POST /api/v1/auth/otp/request — always returns 202 (enum-proof)."""
    # Identifier-scoped rate limit: 3/h. Falls through to 202 on limit hit
    # so we never leak whether the identifier exists.
    ser = IdentifierInputSerializer(data=request.data)
    if not ser.is_valid():
        return _no_store(Response(status=status.HTTP_202_ACCEPTED))

    identifier = ser.validated_data["identifier"]
    channel = ser.channel

    # Per-identifier ratelimit via a manual check
    from django_ratelimit.core import is_ratelimited

    if is_ratelimited(
        request,
        group="otp:identifier",
        key=lambda _g, _r: identifier,
        rate="3/h",
        increment=True,
    ):
        return _no_store(Response(status=status.HTTP_202_ACCEPTED))

    code = OtpCode.create_for(identifier, channel=channel)
    try:
        send_otp(identifier, channel=channel, code=code.raw_code)
    except DeliveryError:
        logger.warning("OTP delivery failed for channel=%s", channel)
        # still return 202 — do not leak
    return _no_store(Response(status=status.HTTP_202_ACCEPTED))
```

- [ ] **Step 4: Wire the URL**

Replace `apps/users/urls.py` with:

```python
"""URL routing for the users app — DPDP + OTP auth."""

from django.urls import path

from .views import MeDeleteView, MeExportView, MeView
from .views_otp import otp_request

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("me/export/", MeExportView.as_view(), name="me-export"),
    path("me/delete/", MeDeleteView.as_view(), name="me-delete"),
    # OTP auth
    path("auth/otp/request", otp_request, name="otp-request"),
]
```

- [ ] **Step 5: Run tests — confirm they pass**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py -v`
Expected: `5 passed`

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/views_otp.py \
        nandeddoctors-ai-backend/apps/users/urls.py \
        nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py
git commit -m "feat(auth): POST /auth/otp/request (rate-limited, enum-proof 202)"
```

---

## Task 9: OTP verify endpoint — login + first-time signup

**Files:**
- Modify: `nandeddoctors-ai-backend/apps/users/views_otp.py`
- Modify: `nandeddoctors-ai-backend/apps/users/urls.py`
- Modify: `nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py`

- [ ] **Step 1: Add failing tests — verify**

Append to `apps/users/tests/test_otp_views.py`:

```python
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.directory.models import Doctor
from apps.users.models import AuthIdentifier, OtpCode

User = get_user_model()


class TestOtpVerify:
    url = "/api/v1/auth/otp/verify"

    def _issue_code(self, identifier="dr@x.co", channel="email"):
        return OtpCode.create_for(identifier, channel=channel)

    def test_new_user_signup_creates_user_and_draft_doctor(self, client):
        code = self._issue_code("dr@x.co")
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200, res.content
        body = res.json()
        assert body["is_new_signup"] is True
        assert body["access"] and body["refresh"]
        # The identifier is attached to the new user
        ident = AuthIdentifier.objects.get(channel="email", value="dr@x.co")
        assert ident.verified_at is not None
        # A draft Doctor is linked as the user's profile
        doctor = Doctor.objects.get(owner=ident.user)
        assert doctor.status == Doctor.Status.DRAFT
        assert str(doctor.id) == body["doctor_id"]

    def test_existing_user_login_no_duplicate_doctor(self, client):
        # Seed a user + identifier + doctor
        user = User.objects.create_user(username="seed", email="seed@x.co")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="seed@x.co",
            verified_at=timezone.now(),
        )
        d = Doctor.objects.create(
            slug="seed-doc", name="Seeded Doctor", owner=user,
            status=Doctor.Status.PUBLISHED,
        )
        code = self._issue_code("seed@x.co")
        res = client.post(
            self.url,
            {"identifier": "seed@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200
        body = res.json()
        assert body["is_new_signup"] is False
        assert body["doctor_id"] == str(d.id)
        # Still exactly one doctor for this user
        assert Doctor.objects.filter(owner=user).count() == 1

    def test_phone_signup_copies_to_doctor_phone(self, client):
        code = self._issue_code("+919876543210", channel="whatsapp")
        res = client.post(
            self.url,
            {"identifier": "9876543210", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200
        ident = AuthIdentifier.objects.get(channel="whatsapp", value="+919876543210")
        doctor = Doctor.objects.get(owner=ident.user)
        assert doctor.phone == "+919876543210"

    def test_wrong_code_400_invalid_code(self, client):
        self._issue_code("dr@x.co")
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": "000000"},
            format="json",
        )
        assert res.status_code == 400
        assert res.json()["detail"] == "invalid_code"

    def test_expired_code_400_expired(self, client):
        code = self._issue_code("dr@x.co")
        code.expires_at = timezone.now() - timezone.timedelta(minutes=1)
        code.save(update_fields=["expires_at"])
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 400
        assert res.json()["detail"] == "expired"

    def test_no_store_cache_header(self, client):
        code = self._issue_code("dr@x.co")
        res = client.post(
            self.url,
            {"identifier": "dr@x.co", "code": code.raw_code},
            format="json",
        )
        assert res.headers["Cache-Control"] == "no-store"
```

- [ ] **Step 2: Run — confirm failures**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py::TestOtpVerify -v`
Expected: 404 on the URL.

- [ ] **Step 3: Implement `otp_verify` + helper**

Append to `apps/users/views_otp.py`:

```python
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from apps.directory.models import Doctor
from apps.users.models import AuthIdentifier, OtpCode
from apps.users.serializers_otp import VerifyInputSerializer

User = get_user_model()


def _issue_tokens(user) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def _get_or_create_doctor_user(identifier: str, channel: str):
    """Return (user, doctor, is_new_signup). Creates both if missing."""
    user = AuthIdentifier.resolve_user(channel=channel, value=identifier)
    if user is not None:
        doctor = Doctor.objects.get(owner=user)
        return user, doctor, False

    with transaction.atomic():
        # Username must be unique — derive something deterministic but unique.
        username_base = identifier.replace("@", "_at_").replace("+", "")[:140]
        username = username_base
        i = 0
        while User.objects.filter(username=username).exists():
            i += 1
            username = f"{username_base}_{i}"
        user = User.objects.create_user(
            username=username,
            email=identifier if channel == "email" else "",
        )
        AuthIdentifier.objects.create(
            user=user, channel=channel, value=identifier,
            verified_at=timezone.now(),
        )
        # Create a draft Doctor shell linked to this user
        slug_base = username[:100].lower()
        slug = slug_base
        j = 0
        while Doctor.objects.filter(slug=slug).exists():
            j += 1
            slug = f"{slug_base}-{j}"
        doctor = Doctor.objects.create(
            slug=slug,
            name="(pending)",
            owner=user,
            status=Doctor.Status.DRAFT,
            phone=identifier if channel == "whatsapp" else "",
            email=identifier if channel == "email" else "",
        )
    return user, doctor, True


@api_view(["POST"])
@permission_classes([AllowAny])
def otp_verify(request):
    """POST /api/v1/auth/otp/verify — returns JWT pair + doctor_id."""
    ser = VerifyInputSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    identifier = ser.validated_data["identifier"]
    channel = ser.channel
    candidate = ser.validated_data["code"]

    code = (
        OtpCode.objects
        .filter(identifier=identifier, channel=channel, consumed_at__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if code is None:
        return _no_store(
            Response({"detail": "expired"}, status=status.HTTP_400_BAD_REQUEST)
        )
    if code.expires_at <= timezone.now():
        return _no_store(
            Response({"detail": "expired"}, status=status.HTTP_400_BAD_REQUEST)
        )
    if not code.verify(candidate):
        return _no_store(
            Response({"detail": "invalid_code"}, status=status.HTTP_400_BAD_REQUEST)
        )

    user, doctor, is_new = _get_or_create_doctor_user(identifier, channel)
    tokens = _issue_tokens(user)
    return _no_store(
        Response(
            {
                **tokens,
                "doctor_id": str(doctor.id),
                "is_new_signup": is_new,
            },
            status=status.HTTP_200_OK,
        )
    )
```

- [ ] **Step 4: Wire the URL**

In `apps/users/urls.py`, extend the urlpatterns:

```python
from .views_otp import otp_request, otp_verify

urlpatterns += [
    path("auth/otp/verify", otp_verify, name="otp-verify"),
]
```

- [ ] **Step 5: Run tests — confirm they pass**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py -v`
Expected: `11 passed` (5 request + 6 verify).

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/views_otp.py \
        nandeddoctors-ai-backend/apps/users/urls.py \
        nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py
git commit -m "feat(auth): POST /auth/otp/verify — login + first-time signup"
```

---

## Task 10: Signup-details endpoint

**Files:**
- Modify: `nandeddoctors-ai-backend/apps/users/views_otp.py`
- Modify: `nandeddoctors-ai-backend/apps/users/urls.py`
- Modify: `nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py`

- [ ] **Step 1: Write failing tests**

Append to `apps/users/tests/test_otp_views.py`:

```python
from rest_framework_simplejwt.tokens import RefreshToken

from apps.directory.models import Specialty


class TestSignupDetails:
    url = "/api/v1/auth/otp/signup-details"

    def _auth_client(self):
        user = User.objects.create_user(username="pending", email="p@x.co")
        doctor = Doctor.objects.create(
            slug="pending-doc", name="(pending)", owner=user,
            status=Doctor.Status.DRAFT,
        )
        spec = Specialty.objects.create(slug="gp", name_en="General Practice")
        c = APIClient()
        access = str(RefreshToken.for_user(user).access_token)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return c, user, doctor, spec

    def test_happy_path_updates_doctor(self):
        c, user, doctor, spec = self._auth_client()
        res = c.post(
            self.url,
            {
                "name": "Dr. Ravi Kumar",
                "city": "Nanded",
                "specialty_slug": "gp",
                "registration_number": "MH/12345",
                "primary_clinic_name": "Kumar Clinic",
            },
            format="json",
        )
        assert res.status_code == 200, res.content
        doctor.refresh_from_db()
        assert doctor.name == "Dr. Ravi Kumar"
        assert doctor.status == Doctor.Status.DRAFT  # still draft pending admin
        assert spec in doctor.specialties.all()
        assert doctor.clinics.filter(name="Kumar Clinic").count() == 1

    def test_idempotent_second_call_updates_in_place(self):
        c, user, doctor, _ = self._auth_client()
        Specialty.objects.create(slug="cardio", name_en="Cardiology")
        for name in ["Dr. A", "Dr. B"]:
            c.post(
                self.url,
                {
                    "name": name,
                    "city": "Nanded",
                    "specialty_slug": "cardio",
                    "registration_number": "MH/99",
                    "primary_clinic_name": "Heart Clinic",
                },
                format="json",
            )
        doctor.refresh_from_db()
        assert doctor.name == "Dr. B"
        assert doctor.clinics.filter(name="Heart Clinic").count() == 1  # no duplicate

    def test_requires_auth(self):
        c = APIClient()
        res = c.post(self.url, {}, format="json")
        assert res.status_code in (401, 403)

    def test_invalid_registration_number_rejected(self):
        c, _, _, _ = self._auth_client()
        res = c.post(
            self.url,
            {
                "name": "Dr. X",
                "specialty_slug": "gp",
                "registration_number": "garbage",
                "primary_clinic_name": "Clinic",
            },
            format="json",
        )
        assert res.status_code == 400

    def test_unknown_specialty_rejected(self):
        c, _, _, _ = self._auth_client()
        res = c.post(
            self.url,
            {
                "name": "Dr. X",
                "specialty_slug": "no-such",
                "registration_number": "MH/1",
                "primary_clinic_name": "Clinic",
            },
            format="json",
        )
        assert res.status_code == 400
```

- [ ] **Step 2: Run — confirm failures**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py::TestSignupDetails -v`
Expected: 404 on URL.

- [ ] **Step 3: Implement**

Append to `apps/users/views_otp.py`:

```python
from rest_framework.permissions import IsAuthenticated

from apps.directory.models import Clinic, Specialty
from apps.users.serializers_otp import SignupDetailsSerializer


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def signup_details(request):
    ser = SignupDetailsSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    data = ser.validated_data

    try:
        doctor = Doctor.objects.get(owner=request.user)
    except Doctor.DoesNotExist:
        return Response(
            {"detail": "no_draft_doctor"}, status=status.HTTP_400_BAD_REQUEST
        )

    try:
        spec = Specialty.objects.get(slug=data["specialty_slug"])
    except Specialty.DoesNotExist:
        return Response(
            {"detail": "unknown_specialty"}, status=status.HTTP_400_BAD_REQUEST
        )

    with transaction.atomic():
        doctor.name = data["name"]
        doctor.city = data.get("city", "Nanded")
        doctor.registration_number = data["registration_number"]
        doctor.save(update_fields=["name", "city", "registration_number"])
        doctor.specialties.add(spec)

        clinic_name = data["primary_clinic_name"]
        Clinic.objects.get_or_create(
            doctor=doctor,
            name=clinic_name,
            defaults={"sort_order": 0},
        )

    return _no_store(
        Response(
            {
                "doctor_id": str(doctor.id),
                "status": doctor.status,
                "name": doctor.name,
            },
            status=status.HTTP_200_OK,
        )
    )
```

- [ ] **Step 4: Wire URL**

In `apps/users/urls.py`:

```python
from .views_otp import otp_request, otp_verify, signup_details

urlpatterns += [
    path("auth/otp/signup-details", signup_details, name="otp-signup-details"),
]
```

- [ ] **Step 5: Run tests — confirm pass**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py -v`
Expected: `16 passed`.

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/views_otp.py \
        nandeddoctors-ai-backend/apps/users/urls.py \
        nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py
git commit -m "feat(auth): POST /auth/otp/signup-details — finalise doctor profile"
```

---

## Task 11: Add-identifier endpoints (request + verify)

**Files:**
- Modify: `nandeddoctors-ai-backend/apps/users/views_otp.py`
- Modify: `nandeddoctors-ai-backend/apps/users/urls.py`
- Modify: `nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py`

- [ ] **Step 1: Write failing tests**

Append:

```python
class TestAddIdentifier:
    request_url = "/api/v1/auth/me/identifiers/request"
    verify_url = "/api/v1/auth/me/identifiers/verify"

    def _auth_client(self):
        user = User.objects.create_user(username="u", email="u@x.co")
        AuthIdentifier.objects.create(
            user=user, channel="email", value="u@x.co",
            verified_at=timezone.now(),
        )
        Doctor.objects.create(slug="u-doc", name="Dr U", owner=user)
        c = APIClient()
        access = str(RefreshToken.for_user(user).access_token)
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return c, user

    def test_request_sends_otp_and_returns_202(self):
        c, _ = self._auth_client()
        with patch("apps.users.views_otp.send_otp") as mock_send:
            res = c.post(self.request_url, {"identifier": "9876543210"}, format="json")
        assert res.status_code == 202
        args, kwargs = mock_send.call_args
        assert args[0] == "+919876543210"
        assert kwargs["channel"] == "whatsapp"

    def test_verify_attaches_second_identifier(self):
        c, user = self._auth_client()
        code = OtpCode.create_for("+919876543210", channel="whatsapp")
        res = c.post(
            self.verify_url,
            {"identifier": "9876543210", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 200
        assert user.auth_identifiers.filter(
            channel="whatsapp", value="+919876543210"
        ).exists()

    def test_verify_rejects_if_identifier_belongs_to_another_user(self):
        c, _ = self._auth_client()
        other = User.objects.create_user(username="other")
        AuthIdentifier.objects.create(
            user=other, channel="whatsapp", value="+919876543210",
            verified_at=timezone.now(),
        )
        code = OtpCode.create_for("+919876543210", channel="whatsapp")
        res = c.post(
            self.verify_url,
            {"identifier": "9876543210", "code": code.raw_code},
            format="json",
        )
        assert res.status_code == 409
```

- [ ] **Step 2: Run — confirm failures**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py::TestAddIdentifier -v`
Expected: 404.

- [ ] **Step 3: Implement**

Append to `apps/users/views_otp.py`:

```python
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_identifier_request(request):
    ser = IdentifierInputSerializer(data=request.data)
    if not ser.is_valid():
        return _no_store(Response(status=status.HTTP_202_ACCEPTED))
    identifier = ser.validated_data["identifier"]
    channel = ser.channel
    code = OtpCode.create_for(identifier, channel=channel)
    try:
        send_otp(identifier, channel=channel, code=code.raw_code)
    except DeliveryError:
        pass  # still 202
    return _no_store(Response(status=status.HTTP_202_ACCEPTED))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_identifier_verify(request):
    ser = VerifyInputSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    identifier = ser.validated_data["identifier"]
    channel = ser.channel
    candidate = ser.validated_data["code"]

    # Conflict: identifier already in use
    owner = AuthIdentifier.resolve_user(channel=channel, value=identifier)
    if owner is not None and owner != request.user:
        return _no_store(
            Response({"detail": "identifier_in_use"}, status=status.HTTP_409_CONFLICT)
        )

    code = (
        OtpCode.objects.filter(
            identifier=identifier, channel=channel, consumed_at__isnull=True
        )
        .order_by("-created_at")
        .first()
    )
    if code is None or code.expires_at <= timezone.now():
        return _no_store(
            Response({"detail": "expired"}, status=status.HTTP_400_BAD_REQUEST)
        )
    if not code.verify(candidate):
        return _no_store(
            Response({"detail": "invalid_code"}, status=status.HTTP_400_BAD_REQUEST)
        )

    AuthIdentifier.objects.get_or_create(
        user=request.user,
        channel=channel,
        value=identifier,
        defaults={"verified_at": timezone.now()},
    )
    return _no_store(
        Response({"detail": "attached"}, status=status.HTTP_200_OK)
    )
```

- [ ] **Step 4: Wire URLs**

In `apps/users/urls.py`:

```python
from .views_otp import (
    add_identifier_request,
    add_identifier_verify,
    otp_request,
    otp_verify,
    signup_details,
)

urlpatterns += [
    path(
        "auth/me/identifiers/request",
        add_identifier_request,
        name="me-add-identifier-request",
    ),
    path(
        "auth/me/identifiers/verify",
        add_identifier_verify,
        name="me-add-identifier-verify",
    ),
]
```

- [ ] **Step 5: Run tests**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py -v`
Expected: `19 passed`.

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/views_otp.py \
        nandeddoctors-ai-backend/apps/users/urls.py \
        nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py
git commit -m "feat(auth): add-identifier request + verify endpoints"
```

---

## Task 12: Logout endpoint (JWT blacklist)

**Files:**
- Modify: `nandeddoctors-ai-backend/apps/users/views_otp.py`
- Modify: `nandeddoctors-ai-backend/apps/users/urls.py`
- Modify: `nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py`

- [ ] **Step 1: Failing test**

Append:

```python
class TestLogout:
    url = "/api/v1/auth/me/logout"

    def test_blacklists_refresh(self, client):
        user = User.objects.create_user(username="z", email="z@x.co")
        refresh = RefreshToken.for_user(user)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
        res = client.post(self.url, {"refresh": str(refresh)}, format="json")
        assert res.status_code == 205
        # Reusing the refresh now fails at the token_refresh endpoint
        r = APIClient()
        ref_res = r.post(
            "/api/v1/auth/token/refresh/", {"refresh": str(refresh)}, format="json"
        )
        assert ref_res.status_code == 401
```

- [ ] **Step 2: Run — confirm failure**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py::TestLogout -v`

- [ ] **Step 3: Implement**

Append to `apps/users/views_otp.py`:

```python
from rest_framework_simplejwt.exceptions import TokenError


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    refresh = request.data.get("refresh")
    if not refresh:
        return Response({"detail": "refresh_required"}, status=400)
    try:
        RefreshToken(refresh).blacklist()
    except TokenError:
        pass  # already blacklisted / invalid — idempotent
    return Response(status=status.HTTP_205_RESET_CONTENT)
```

- [ ] **Step 4: URL**

In `apps/users/urls.py`:

```python
from .views_otp import (
    add_identifier_request,
    add_identifier_verify,
    logout_view,
    otp_request,
    otp_verify,
    signup_details,
)

urlpatterns += [
    path("auth/me/logout", logout_view, name="me-logout"),
]
```

- [ ] **Step 5: Run tests**

Run: `docker compose exec backend pytest apps/users/tests/test_otp_views.py -v`
Expected: `20 passed`.

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-backend/apps/users/views_otp.py \
        nandeddoctors-ai-backend/apps/users/urls.py \
        nandeddoctors-ai-backend/apps/users/tests/test_otp_views.py
git commit -m "feat(auth): POST /auth/me/logout — blacklist refresh token"
```

---

## Task 13: Admin "pending approval" filter + bulk publish action

**Files:**
- Modify: `nandeddoctors-ai-backend/apps/directory/admin.py`
- Create: `nandeddoctors-ai-backend/apps/users/tests/test_admin_approval.py`

- [ ] **Step 1: Write failing test**

Create `apps/users/tests/test_admin_approval.py`:

```python
"""Admin approval queue — filter + bulk action."""

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from apps.directory.admin import DoctorAdmin, PendingApprovalFilter
from apps.directory.models import Doctor

User = get_user_model()
pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _staff_request():
    rf = RequestFactory()
    req = rf.get("/admin/directory/doctor/")
    req.user = User.objects.create_user("s", is_staff=True, is_superuser=True)
    return req


def test_pending_filter_shows_only_draft_with_owner():
    # Three doctors: draft+owner (should match), draft no-owner, published+owner
    u = User.objects.create_user("d1")
    Doctor.objects.create(slug="a", name="A", owner=u, status=Doctor.Status.DRAFT)
    Doctor.objects.create(slug="b", name="B", status=Doctor.Status.DRAFT)
    u2 = User.objects.create_user("d2")
    Doctor.objects.create(
        slug="c", name="C", owner=u2, status=Doctor.Status.PUBLISHED
    )

    admin = DoctorAdmin(Doctor, AdminSite())
    req = _staff_request()
    f = PendingApprovalFilter(
        req, {"pending": ["yes"]}, Doctor, admin,
    )
    qs = f.queryset(req, Doctor.objects.all())
    names = sorted(qs.values_list("name", flat=True))
    assert names == ["A"]


def test_bulk_publish_action():
    u1 = User.objects.create_user("x1")
    u2 = User.objects.create_user("x2")
    d1 = Doctor.objects.create(
        slug="x1", name="X1", owner=u1, status=Doctor.Status.DRAFT
    )
    d2 = Doctor.objects.create(
        slug="x2", name="X2", owner=u2, status=Doctor.Status.DRAFT
    )

    admin = DoctorAdmin(Doctor, AdminSite())
    req = _staff_request()
    admin.publish_selected(req, Doctor.objects.filter(pk__in=[d1.pk, d2.pk]))

    d1.refresh_from_db(); d2.refresh_from_db()
    assert d1.status == Doctor.Status.PUBLISHED
    assert d2.status == Doctor.Status.PUBLISHED
```

- [ ] **Step 2: Run — confirm failure**

Run: `docker compose exec backend pytest apps/users/tests/test_admin_approval.py -v`
Expected: `ImportError: cannot import name 'PendingApprovalFilter'`.

- [ ] **Step 3: Implement filter + action**

Read the current top of `apps/directory/admin.py` to see existing `DoctorAdmin`. Add near the top (after imports):

```python
from django.contrib import admin as _admin


class PendingApprovalFilter(_admin.SimpleListFilter):
    title = "Approval state"
    parameter_name = "pending"

    def lookups(self, request, model_admin):
        return [("yes", "Pending approval"), ("no", "Approved")]

    def queryset(self, request, queryset):
        from apps.directory.models import Doctor

        if self.value() == "yes":
            return queryset.filter(
                status=Doctor.Status.DRAFT, owner__isnull=False
            )
        if self.value() == "no":
            return queryset.filter(status=Doctor.Status.PUBLISHED)
        return queryset
```

Add to the existing `DoctorAdmin` class:

```python
    list_filter = (*getattr(super_list_filter := (), "", ()), PendingApprovalFilter, "status", "city", "featured")
    actions = ["publish_selected"]

    @admin.action(description="Publish selected (approve)")
    def publish_selected(self, request, queryset):
        from apps.directory.models import Doctor

        updated = queryset.update(status=Doctor.Status.PUBLISHED)
        self.message_user(request, f"{updated} doctor(s) published.")
```

*Agentic worker note:* the existing `DoctorAdmin` likely already defines `list_filter`. Replace the tuple rather than merging with `super_list_filter`. Inspect the file first; keep whatever filters exist and add `PendingApprovalFilter` as the first entry.

- [ ] **Step 4: Run tests**

Run: `docker compose exec backend pytest apps/users/tests/test_admin_approval.py -v`
Expected: `2 passed`.

- [ ] **Step 5: Smoke-check the admin UI**

Start the stack, log in to `/admin/`, navigate to Directory → Doctors. Verify:
- A new "Approval state" filter appears in the right sidebar.
- The action dropdown shows "Publish selected (approve)".

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-backend/apps/directory/admin.py \
        nandeddoctors-ai-backend/apps/users/tests/test_admin_approval.py
git commit -m "feat(admin): pending-approval filter + bulk publish action"
```

---

## Task 14: Web identifier utilities + Server Actions

**Files:**
- Create: `nandeddoctors-ai-web/lib/utils/identifier.ts`
- Create: `nandeddoctors-ai-web/lib/auth/otp-actions.ts`
- Create: `nandeddoctors-ai-web/lib/utils/identifier.test.ts`
- Modify: `nandeddoctors-ai-web/lib/auth/doctor-session.ts` (redirect target fix)

- [ ] **Step 1: Write failing vitest for identifier util**

Create `nandeddoctors-ai-web/lib/utils/identifier.test.ts`:

```typescript
import { describe, expect, it } from "vitest";
import { detectChannel, normaliseIdentifier } from "./identifier";

describe("detectChannel", () => {
  it("email when value contains @", () => {
    expect(detectChannel("dr@x.co")).toBe("email");
  });
  it("whatsapp when value looks like a phone", () => {
    expect(detectChannel("+919876543210")).toBe("whatsapp");
    expect(detectChannel("9876543210")).toBe("whatsapp");
  });
});

describe("normaliseIdentifier", () => {
  it("lowercases emails", () => {
    expect(normaliseIdentifier("Dr@Example.COM")).toBe("dr@example.com");
  });
  it("adds +91 to 10-digit phones", () => {
    expect(normaliseIdentifier("9876543210")).toBe("+919876543210");
  });
  it("strips spaces + dashes in phones", () => {
    expect(normaliseIdentifier("98765-43210")).toBe("+919876543210");
  });
  it("keeps existing E.164 phone", () => {
    expect(normaliseIdentifier("+919876543210")).toBe("+919876543210");
  });
  it("throws on garbage", () => {
    expect(() => normaliseIdentifier("junk")).toThrow();
  });
});
```

- [ ] **Step 2: Run — confirm failure**

Run: `pnpm --filter nandeddoctors-ai-web test lib/utils/identifier`
Expected: `Cannot find module './identifier'`.

- [ ] **Step 3: Implement the utility**

Create `nandeddoctors-ai-web/lib/utils/identifier.ts`:

```typescript
export type Channel = "email" | "whatsapp";

export function detectChannel(value: string): Channel {
  return value.includes("@") ? "email" : "whatsapp";
}

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const PHONE_STRIP = /[^\d+]/g;

export function normaliseIdentifier(raw: string): string {
  const value = raw.trim();
  if (value.includes("@")) {
    if (!EMAIL_RE.test(value)) throw new Error("invalid email");
    return value.toLowerCase();
  }
  const digits = value.replace(PHONE_STRIP, "");
  let e164: string;
  if (digits.startsWith("+")) e164 = digits;
  else if (digits.length === 10) e164 = "+91" + digits;
  else if (digits.length === 12 && digits.startsWith("91")) e164 = "+" + digits;
  else throw new Error("invalid phone");
  if (!/^\+\d{10,15}$/.test(e164)) throw new Error("invalid phone");
  return e164;
}
```

- [ ] **Step 4: Run — confirm pass**

Run: `pnpm --filter nandeddoctors-ai-web test lib/utils/identifier`
Expected: `5 passed`.

- [ ] **Step 5: Fix the stale redirect in `doctor-session.ts`**

In `nandeddoctors-ai-web/lib/auth/doctor-session.ts`, replace both occurrences:

- `redirect("/for-doctors/signin");` → `redirect("/for-doctors/login");`

(There are two occurrences inside `apiFetch`.)

- [ ] **Step 6: Implement OTP Server Actions**

Create `nandeddoctors-ai-web/lib/auth/otp-actions.ts`:

```typescript
"use server";

/**
 * Doctor OTP signup + login Server Actions.
 * Called from page components; fetches Django and stores JWTs in httpOnly
 * cookies via `setDoctorSession`.
 */

import {
  clearDoctorSession,
  getDoctorSession,
  setDoctorSession,
} from "@/lib/auth/doctor-session";
import { normaliseIdentifier } from "@/lib/utils/identifier";

const API_BASE =
  process.env.DJANGO_API_URL ??
  process.env.NEXT_PUBLIC_DJANGO_API_URL ??
  "http://localhost:8000";

type RequestResult = { ok: true } | { ok: false; error: string };

export async function requestOtpAction(
  rawIdentifier: string,
): Promise<RequestResult> {
  let identifier: string;
  try {
    identifier = normaliseIdentifier(rawIdentifier);
  } catch {
    return { ok: false, error: "invalid_identifier" };
  }
  const res = await fetch(`${API_BASE}/api/v1/auth/otp/request`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ identifier }),
    cache: "no-store",
  });
  if (res.status !== 202) return { ok: false, error: "request_failed" };
  return { ok: true };
}

type VerifyResult =
  | { ok: true; isNewSignup: boolean; doctorId: string }
  | { ok: false; error: "invalid_code" | "expired" | "request_failed" };

export async function verifyOtpAction(
  rawIdentifier: string,
  code: string,
): Promise<VerifyResult> {
  let identifier: string;
  try {
    identifier = normaliseIdentifier(rawIdentifier);
  } catch {
    return { ok: false, error: "request_failed" };
  }
  const res = await fetch(`${API_BASE}/api/v1/auth/otp/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ identifier, code }),
    cache: "no-store",
  });
  if (res.status === 400) {
    const body = (await res.json()) as { detail?: string };
    const err = body.detail === "expired" ? "expired" : "invalid_code";
    return { ok: false, error: err };
  }
  if (!res.ok) return { ok: false, error: "request_failed" };
  const body = (await res.json()) as {
    access: string;
    refresh: string;
    doctor_id: string;
    is_new_signup: boolean;
  };
  await setDoctorSession({ access: body.access, refresh: body.refresh });
  return {
    ok: true,
    isNewSignup: body.is_new_signup,
    doctorId: body.doctor_id,
  };
}

export async function finishSignupAction(payload: {
  name: string;
  city?: string;
  specialtySlug: string;
  registrationNumber: string;
  primaryClinicName: string;
}): Promise<RequestResult> {
  const session = await getDoctorSession();
  if (!session) return { ok: false, error: "unauthenticated" };
  const res = await fetch(`${API_BASE}/api/v1/auth/otp/signup-details`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session.access}`,
    },
    body: JSON.stringify({
      name: payload.name,
      city: payload.city ?? "Nanded",
      specialty_slug: payload.specialtySlug,
      registration_number: payload.registrationNumber,
      primary_clinic_name: payload.primaryClinicName,
    }),
    cache: "no-store",
  });
  if (!res.ok) return { ok: false, error: "request_failed" };
  return { ok: true };
}

export async function logoutAction(): Promise<void> {
  const session = await getDoctorSession();
  if (session) {
    await fetch(`${API_BASE}/api/v1/auth/me/logout`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.access}`,
      },
      body: JSON.stringify({ refresh: session.refresh }),
      cache: "no-store",
    });
  }
  await clearDoctorSession();
}
```

- [ ] **Step 7: Commit**

```bash
git add nandeddoctors-ai-web/lib/utils/identifier.ts \
        nandeddoctors-ai-web/lib/utils/identifier.test.ts \
        nandeddoctors-ai-web/lib/auth/otp-actions.ts \
        nandeddoctors-ai-web/lib/auth/doctor-session.ts
git commit -m "feat(web): identifier util + OTP Server Actions"
```

---

## Task 15: `/for-doctors` landing page + shared form components

**Files:**
- Create: `nandeddoctors-ai-web/components/for-doctors/identifier-form.tsx`
- Create: `nandeddoctors-ai-web/components/for-doctors/otp-form.tsx`
- Create: `nandeddoctors-ai-web/app/for-doctors/page.tsx`

> **VISUAL WORK:** Before writing any JSX in this task, invoke `Skill(frontend-design)`. Every new page triggers the gate per root `CLAUDE.md`.

- [ ] **Step 1: Invoke `frontend-design` skill**

Run: `Skill(frontend-design)` and follow its output before writing JSX.

- [ ] **Step 2: `IdentifierForm` component**

Create `nandeddoctors-ai-web/components/for-doctors/identifier-form.tsx`:

```tsx
"use client";

import { useState, useTransition } from "react";
import { detectChannel } from "@/lib/utils/identifier";

export type IdentifierFormProps = {
  action: (identifier: string) => Promise<{ ok: true } | { ok: false; error: string }>;
  onSuccess: (identifier: string) => void;
  submitLabel: string;
};

export function IdentifierForm({ action, onSuccess, submitLabel }: IdentifierFormProps) {
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isPending, start] = useTransition();

  const channel = detectChannel(value || "placeholder@x.co");

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    start(async () => {
      const res = await action(value);
      if (res.ok) onSuccess(value);
      else setError("Couldn't send the code. Check the email / phone and try again.");
    });
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <label className="block">
        <span className="block text-sm font-medium mb-1">Email or phone</span>
        <input
          type="text"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="dr@example.com or 9876543210"
          className="w-full rounded-md border px-3 py-2"
          autoComplete="email"
          required
        />
      </label>
      <p className="text-xs text-gray-500">
        {value ? `We'll send a code via ${channel === "email" ? "email" : "WhatsApp"}.` : "We'll send a 6-digit verification code."}
      </p>
      {error && <p className="text-sm text-red-600">{error}</p>}
      <button
        type="submit"
        disabled={isPending || !value}
        className="w-full rounded-md bg-black text-white py-2 disabled:opacity-50"
      >
        {isPending ? "Sending…" : submitLabel}
      </button>
    </form>
  );
}
```

- [ ] **Step 3: `OtpForm` component**

Create `nandeddoctors-ai-web/components/for-doctors/otp-form.tsx`:

```tsx
"use client";

import { useEffect, useRef, useState, useTransition } from "react";

export type OtpFormProps = {
  identifier: string;
  verify: (code: string) => Promise<{ ok: true } | { ok: false; error: string }>;
  onVerified: () => void;
  onResend: () => Promise<void>;
};

export function OtpForm({ identifier, verify, onVerified, onResend }: OtpFormProps) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(60);
  const [isPending, start] = useTransition();
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => inputRef.current?.focus(), []);
  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown(cooldown - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    start(async () => {
      const res = await verify(code);
      if (res.ok) onVerified();
      else {
        setError(
          res.error === "expired"
            ? "Code expired — request a new one."
            : "That code didn't match. Try again.",
        );
      }
    });
  }

  async function resend() {
    await onResend();
    setCooldown(60);
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <p className="text-sm text-gray-600">
        We sent a 6-digit code to <strong>{identifier}</strong>.
      </p>
      <input
        ref={inputRef}
        type="text"
        inputMode="numeric"
        pattern="\d{6}"
        maxLength={6}
        value={code}
        onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
        className="w-full rounded-md border px-3 py-2 tracking-[0.4em] text-center text-lg"
        required
      />
      {error && <p className="text-sm text-red-600">{error}</p>}
      <button
        type="submit"
        disabled={isPending || code.length !== 6}
        className="w-full rounded-md bg-black text-white py-2 disabled:opacity-50"
      >
        {isPending ? "Verifying…" : "Verify"}
      </button>
      <button
        type="button"
        onClick={resend}
        disabled={cooldown > 0}
        className="w-full text-sm text-gray-600 hover:underline disabled:opacity-50"
      >
        {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend code"}
      </button>
    </form>
  );
}
```

- [ ] **Step 4: `/for-doctors` landing page**

Create `nandeddoctors-ai-web/app/for-doctors/page.tsx`:

```tsx
import Link from "next/link";

export const metadata = { title: "For Doctors — Nanded Doctors" };

export default function ForDoctorsLandingPage() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <h1 className="text-3xl font-semibold mb-4">For Doctors</h1>
      <p className="text-gray-700 mb-8">
        Claim your profile on Nanded's leading AI-powered doctor directory.
        Patients find you through chat searches in Hindi, Marathi, and English —
        make sure your details are up to date.
      </p>
      <div className="flex flex-col sm:flex-row gap-3">
        <Link
          href="/for-doctors/signup"
          className="flex-1 rounded-md bg-black text-white py-3 text-center font-medium"
        >
          Sign up
        </Link>
        <Link
          href="/for-doctors/login"
          className="flex-1 rounded-md border border-black py-3 text-center font-medium"
        >
          Log in
        </Link>
      </div>
    </main>
  );
}
```

- [ ] **Step 5: Smoke test**

Run: `pnpm --filter nandeddoctors-ai-web dev` then visit `http://localhost:3000/for-doctors`. Confirm both buttons render and navigate (even though target pages don't exist yet — we'll build them in the next task).

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-web/components/for-doctors/identifier-form.tsx \
        nandeddoctors-ai-web/components/for-doctors/otp-form.tsx \
        nandeddoctors-ai-web/app/for-doctors/page.tsx
git commit -m "feat(web): /for-doctors landing + identifier/otp form components"
```

---

## Task 16: Signup flow pages (identifier → verify → details)

**Files:**
- Create: `nandeddoctors-ai-web/app/for-doctors/signup/page.tsx`
- Create: `nandeddoctors-ai-web/app/for-doctors/signup/verify/page.tsx`
- Create: `nandeddoctors-ai-web/app/for-doctors/signup/details/page.tsx`

> Invoke `Skill(frontend-design)` before writing JSX.

- [ ] **Step 1: Step 1 — `signup/page.tsx`**

```tsx
"use client";

import { useRouter } from "next/navigation";
import { IdentifierForm } from "@/components/for-doctors/identifier-form";
import { requestOtpAction } from "@/lib/auth/otp-actions";

export default function SignupStart() {
  const router = useRouter();
  return (
    <main className="mx-auto max-w-md px-6 py-16">
      <h1 className="text-2xl font-semibold mb-2">Sign up as a doctor</h1>
      <p className="text-sm text-gray-600 mb-6">
        Enter your email or phone and we'll send a verification code.
      </p>
      <IdentifierForm
        action={requestOtpAction}
        submitLabel="Send code"
        onSuccess={(identifier) => {
          const q = new URLSearchParams({ id: identifier }).toString();
          router.push(`/for-doctors/signup/verify?${q}`);
        }}
      />
    </main>
  );
}
```

- [ ] **Step 2: Step 2 — `signup/verify/page.tsx`**

```tsx
"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { OtpForm } from "@/components/for-doctors/otp-form";
import { requestOtpAction, verifyOtpAction } from "@/lib/auth/otp-actions";

export default function SignupVerify() {
  const router = useRouter();
  const params = useSearchParams();
  const identifier = params.get("id") ?? "";

  if (!identifier) {
    if (typeof window !== "undefined") router.replace("/for-doctors/signup");
    return null;
  }

  return (
    <main className="mx-auto max-w-md px-6 py-16">
      <h1 className="text-2xl font-semibold mb-4">Verify your code</h1>
      <OtpForm
        identifier={identifier}
        verify={(code) => verifyOtpAction(identifier, code)}
        onVerified={() => router.replace("/for-doctors/signup/details")}
        onResend={async () => {
          await requestOtpAction(identifier);
        }}
      />
    </main>
  );
}
```

- [ ] **Step 3: Step 3 — `signup/details/page.tsx`**

```tsx
"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { finishSignupAction } from "@/lib/auth/otp-actions";

export default function SignupDetails() {
  const router = useRouter();
  const [form, setForm] = useState({
    name: "",
    city: "Nanded",
    specialtySlug: "",
    registrationNumber: "",
    primaryClinicName: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [isPending, start] = useTransition();

  function onChange(k: keyof typeof form) {
    return (e: React.ChangeEvent<HTMLInputElement>) =>
      setForm({ ...form, [k]: e.target.value });
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    start(async () => {
      const res = await finishSignupAction(form);
      if (res.ok) router.replace("/for-doctors/profile-editor?signup=success");
      else setError("Something went wrong — check the fields and try again.");
    });
  }

  return (
    <main className="mx-auto max-w-md px-6 py-16">
      <h1 className="text-2xl font-semibold mb-6">Complete your profile</h1>
      <form onSubmit={onSubmit} className="space-y-4">
        {[
          ["name", "Full name", "Dr. Your Name"],
          ["specialtySlug", "Specialty (slug)", "general-physician"],
          ["registrationNumber", "MCI / MH reg. number", "MH/12345"],
          ["primaryClinicName", "Primary clinic name", "Your Clinic"],
          ["city", "City", "Nanded"],
        ].map(([k, label, placeholder]) => (
          <label key={k} className="block">
            <span className="block text-sm font-medium mb-1">{label}</span>
            <input
              type="text"
              value={form[k as keyof typeof form]}
              onChange={onChange(k as keyof typeof form)}
              placeholder={placeholder}
              className="w-full rounded-md border px-3 py-2"
              required
            />
          </label>
        ))}
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button
          type="submit"
          disabled={isPending}
          className="w-full rounded-md bg-black text-white py-2 disabled:opacity-50"
        >
          {isPending ? "Saving…" : "Submit for approval"}
        </button>
      </form>
      <p className="mt-4 text-xs text-gray-500">
        Your profile will be reviewed by our team before it appears publicly.
        You can continue editing it while it's under review.
      </p>
    </main>
  );
}
```

- [ ] **Step 4: Manual smoke test**

With the stack running, walk through: `/for-doctors` → Sign up → enter email → fetch the code from `docker compose logs backend | grep "DEV email OTP"` → paste → fill details → land on `/for-doctors/profile-editor?signup=success`.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-web/app/for-doctors/signup
git commit -m "feat(web): doctor signup flow (identifier → otp → details)"
```

---

## Task 17: Login flow pages (identifier → verify)

**Files:**
- Create: `nandeddoctors-ai-web/app/for-doctors/login/page.tsx`
- Create: `nandeddoctors-ai-web/app/for-doctors/login/verify/page.tsx`

> Invoke `Skill(frontend-design)` before writing JSX.

- [ ] **Step 1: `login/page.tsx`**

```tsx
"use client";

import { useRouter } from "next/navigation";
import { IdentifierForm } from "@/components/for-doctors/identifier-form";
import { requestOtpAction } from "@/lib/auth/otp-actions";

export default function LoginStart() {
  const router = useRouter();
  return (
    <main className="mx-auto max-w-md px-6 py-16">
      <h1 className="text-2xl font-semibold mb-2">Log in</h1>
      <p className="text-sm text-gray-600 mb-6">
        We'll send a verification code to your email or phone.
      </p>
      <IdentifierForm
        action={requestOtpAction}
        submitLabel="Send code"
        onSuccess={(identifier) => {
          const q = new URLSearchParams({ id: identifier }).toString();
          router.push(`/for-doctors/login/verify?${q}`);
        }}
      />
    </main>
  );
}
```

- [ ] **Step 2: `login/verify/page.tsx`**

```tsx
"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { OtpForm } from "@/components/for-doctors/otp-form";
import { requestOtpAction, verifyOtpAction } from "@/lib/auth/otp-actions";

export default function LoginVerify() {
  const router = useRouter();
  const params = useSearchParams();
  const identifier = params.get("id") ?? "";

  if (!identifier) {
    if (typeof window !== "undefined") router.replace("/for-doctors/login");
    return null;
  }

  return (
    <main className="mx-auto max-w-md px-6 py-16">
      <h1 className="text-2xl font-semibold mb-4">Verify your code</h1>
      <OtpForm
        identifier={identifier}
        verify={(code) => verifyOtpAction(identifier, code)}
        onVerified={() => router.replace("/for-doctors/profile-editor")}
        onResend={async () => {
          await requestOtpAction(identifier);
        }}
      />
    </main>
  );
}
```

- [ ] **Step 3: Commit**

```bash
git add nandeddoctors-ai-web/app/for-doctors/login
git commit -m "feat(web): doctor login flow (identifier → otp)"
```

---

## Task 18: Header dropdown + profile-editor draft banner

**Files:**
- Create: `nandeddoctors-ai-web/components/header/for-doctors-menu.tsx`
- Modify: site-header component (grep for the existing public header; the typical location is `nandeddoctors-ai-web/components/site-header.tsx` or `nandeddoctors-ai-web/app/layout.tsx` — find it before editing)
- Modify: `nandeddoctors-ai-web/app/for-doctors/profile-editor/page.tsx`

> Invoke `Skill(frontend-design)` before writing JSX.

- [ ] **Step 1: Create the dropdown component**

Create `nandeddoctors-ai-web/components/header/for-doctors-menu.tsx`:

```tsx
import Link from "next/link";
import { getDoctorSession } from "@/lib/auth/doctor-session";
import { logoutAction } from "@/lib/auth/otp-actions";

export async function ForDoctorsMenu() {
  const session = await getDoctorSession();

  if (!session) {
    return (
      <div className="flex items-center gap-3">
        <Link href="/for-doctors/login" className="text-sm hover:underline">
          Log in
        </Link>
        <Link
          href="/for-doctors/signup"
          className="rounded-md bg-black text-white text-sm px-3 py-1.5"
        >
          For doctors
        </Link>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-3">
      <Link
        href="/for-doctors/profile-editor"
        className="text-sm hover:underline"
      >
        My profile
      </Link>
      <form action={logoutAction}>
        <button type="submit" className="text-sm text-gray-500 hover:underline">
          Sign out
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 2: Locate the public site header**

Run: `rg -n "<header" nandeddoctors-ai-web/components nandeddoctors-ai-web/app`

Pick the single component that renders on all public pages (usually `components/site-header.tsx`). Open it. Add the import:

```tsx
import { ForDoctorsMenu } from "@/components/header/for-doctors-menu";
```

Render `<ForDoctorsMenu />` in the right-hand nav slot (replace or sit alongside whatever nav items exist; do not remove existing items).

- [ ] **Step 3: Add draft banner on profile editor**

Open `nandeddoctors-ai-web/app/for-doctors/profile-editor/page.tsx`. Where the page fetches the doctor (existing code), add near the top of the rendered output:

```tsx
{doctor.status === "draft" && (
  <div className="mb-6 rounded-md bg-amber-50 border border-amber-300 p-4">
    <p className="text-sm">
      Your profile is <strong>pending approval</strong> by our team. You can
      continue editing — patients won't see it until we approve it.
    </p>
  </div>
)}
```

If `doctor.status` is not already in scope on that page, fetch it via the existing `apiFetch` helper: `GET /api/v1/directory/me/doctor/` (already used by that page). Use the existing field names.

- [ ] **Step 4: Smoke test**

- Log out → header shows "Log in / For doctors".
- Log in → header shows "My profile / Sign out".
- Profile editor for a draft doctor shows the amber banner; for a published doctor it does not.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-web/components/header/for-doctors-menu.tsx \
        nandeddoctors-ai-web/components/site-header.tsx \
        nandeddoctors-ai-web/app/for-doctors/profile-editor/page.tsx
git commit -m "feat(web): For-doctors header menu + draft approval banner"
```

*(If the site header file has a different name than `site-header.tsx`, substitute the real path in the `git add` command.)*

---

## Task 19: Playwright e2e — signup happy path

**Files:**
- Create: `nandeddoctors-ai-web/playwright/e2e/doctor-signup.spec.ts`

- [ ] **Step 1: Write the spec**

Create `nandeddoctors-ai-web/playwright/e2e/doctor-signup.spec.ts`:

```typescript
import { expect, test } from "@playwright/test";
import { exec } from "node:child_process";
import { promisify } from "node:util";

const pexec = promisify(exec);

/**
 * Pulls the latest OTP code from the backend container's stdout.
 * Dev mode logs "DEV email OTP for <id> → code=NNNNNN".
 */
async function readLatestOtp(identifier: string): Promise<string> {
  const { stdout } = await pexec(
    `docker compose logs --tail=200 backend | grep "OTP for ${identifier}"`,
  );
  const m = stdout.match(/code=(\d{6})/);
  if (!m) throw new Error(`no OTP in logs for ${identifier}`);
  return m[1];
}

test("doctor can sign up, verify OTP, fill details, and land in profile editor", async ({
  page,
}) => {
  const uniq = Date.now();
  const email = `e2e-${uniq}@test.local`;

  await page.goto("/for-doctors");
  await page.getByRole("link", { name: "Sign up" }).click();

  await page.getByLabel("Email or phone").fill(email);
  await page.getByRole("button", { name: "Send code" }).click();

  await expect(page).toHaveURL(/\/for-doctors\/signup\/verify/);
  const code = await readLatestOtp(email);
  await page.getByRole("textbox").first().fill(code);
  await page.getByRole("button", { name: "Verify" }).click();

  await expect(page).toHaveURL(/\/for-doctors\/signup\/details/);
  await page.getByLabel("Full name").fill("Dr. E2E Test");
  await page.getByLabel("Specialty (slug)").fill("general-physician");
  await page.getByLabel("MCI / MH reg. number").fill("MH/99999");
  await page.getByLabel("Primary clinic name").fill("E2E Test Clinic");
  await page.getByRole("button", { name: "Submit for approval" }).click();

  await expect(page).toHaveURL(/\/for-doctors\/profile-editor/);
  await expect(page.getByText(/pending approval/i)).toBeVisible();
});
```

- [ ] **Step 2: Precondition — specialty must exist**

Run once locally (dev DB):

```bash
docker compose exec backend python -c "
from apps.directory.models import Specialty
Specialty.objects.get_or_create(slug='general-physician', defaults={'name_en': 'General Physician'})
"
```

- [ ] **Step 3: Run the spec**

Run: `pnpm --filter nandeddoctors-ai-web test:e2e playwright/e2e/doctor-signup.spec.ts`
Expected: `1 passed`.

- [ ] **Step 4: Commit**

```bash
git add nandeddoctors-ai-web/playwright/e2e/doctor-signup.spec.ts
git commit -m "test(e2e): doctor signup happy-path Playwright spec"
```

---

## Task 20: Playwright e2e — login happy path

**Files:**
- Create: `nandeddoctors-ai-web/playwright/e2e/doctor-login.spec.ts`

- [ ] **Step 1: Write the spec**

Create `nandeddoctors-ai-web/playwright/e2e/doctor-login.spec.ts`:

```typescript
import { expect, test } from "@playwright/test";
import { exec } from "node:child_process";
import { promisify } from "node:util";

const pexec = promisify(exec);

async function readLatestOtp(identifier: string): Promise<string> {
  const { stdout } = await pexec(
    `docker compose logs --tail=200 backend | grep "OTP for ${identifier}"`,
  );
  const m = stdout.match(/code=(\d{6})/);
  if (!m) throw new Error(`no OTP in logs for ${identifier}`);
  return m[1];
}

test.describe("doctor login", () => {
  const email = `login-${Date.now()}@test.local`;

  test.beforeAll(async () => {
    // Seed user+identifier+doctor via the Django management shell
    await pexec(
      `docker compose exec -T backend python manage.py shell -c "
from django.contrib.auth import get_user_model
from django.utils import timezone
from apps.users.models import AuthIdentifier
from apps.directory.models import Doctor
U = get_user_model()
u, _ = U.objects.get_or_create(username='${email}', email='${email}')
AuthIdentifier.objects.get_or_create(
    user=u, channel='email', value='${email}',
    defaults={'verified_at': timezone.now()},
)
Doctor.objects.get_or_create(
    slug='login-${Date.now()}', defaults={'name': 'Login E2E', 'owner': u},
)
"`,
    );
  });

  test("existing doctor logs in via OTP and sees profile editor", async ({ page }) => {
    await page.goto("/for-doctors/login");
    await page.getByLabel("Email or phone").fill(email);
    await page.getByRole("button", { name: "Send code" }).click();

    await expect(page).toHaveURL(/\/for-doctors\/login\/verify/);
    const code = await readLatestOtp(email);
    await page.getByRole("textbox").first().fill(code);
    await page.getByRole("button", { name: "Verify" }).click();

    await expect(page).toHaveURL(/\/for-doctors\/profile-editor/);
  });
});
```

- [ ] **Step 2: Run the spec**

Run: `pnpm --filter nandeddoctors-ai-web test:e2e playwright/e2e/doctor-login.spec.ts`
Expected: `1 passed`.

- [ ] **Step 3: Commit**

```bash
git add nandeddoctors-ai-web/playwright/e2e/doctor-login.spec.ts
git commit -m "test(e2e): doctor login happy-path Playwright spec"
```

---

## Task 21: Final integration pass + merge to main

- [ ] **Step 1: Full test matrix**

Run:

```bash
docker compose exec backend pytest apps/ -v
pnpm --filter nandeddoctors-ai-web test
pnpm --filter nandeddoctors-ai-web test:e2e
```

All three should pass. If any fail, fix before merging.

- [ ] **Step 2: Run `/uat-run smoke`**

Run: `/uat-run smoke`
Expected: green across unit + integration + e2e runners.

- [ ] **Step 3: Update MEMORY + handoff log**

Append to `.claude/context/MEMORY.md` under "What's done":

```
- **Doctor self-serve OTP auth** shipped. `/for-doctors/{signup,login}` live; admin approval queue in Django admin; Resend email + WhatsApp WA outbound. Spec/plan: docs/superpowers/{specs,plans}/2026-04-21-doctor-otp-auth*.md.
```

Append a handoff entry to `.claude/context/handoff-log.md` noting the Vercel env keys that must be set before prod rollout:
- `RESEND_API_KEY`, `RESEND_FROM_EMAIL`
- `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_AUTH_TEMPLATE_NAME`

- [ ] **Step 4: Deploy to Vercel preview**

Run: `vercel deploy` in `nandeddoctors-ai-backend/` and confirm 200s on:
- `/api/v1/auth/otp/request` (POST, JSON body → 202)
- `/admin/` (200)

- [ ] **Step 5: Merge PR**

Open PR from `feat/doctor-otp-auth` → `master`. Request `security-reviewer` sign-off before merging (touches auth + PII).

---

## Self-review summary

- Spec §1 motivation → covered by the overall plan scope.
- Spec §4 auth flow → tasks 8 (request) + 9 (verify + doctor creation) + 10 (signup-details).
- Spec §5 data model → task 3 (`AuthIdentifier` + `OtpCode`).
- Spec §6 API surface → tasks 8, 9, 10, 11, 12 (every endpoint listed).
- Spec §7 web surface → tasks 14 (actions), 15 (landing + forms), 16 (signup pages), 17 (login pages), 18 (header + banner).
- Spec §8 admin approval → task 13.
- Spec §9 error handling → verified by tests in tasks 8–11.
- Spec §10 security → pepper-based hashing in task 3; rate limits in task 8; `Cache-Control: no-store` across all OTP views.
- Spec §11 testing → tasks 2, 3, 4, 5, 8–13 (backend); 14 (web unit); 19, 20 (e2e).
- Spec §12 deps → task 1 (django-ratelimit), task 6 (settings).
- Spec §13 env vars → task 6.
- Spec §14 rollout → task 21.
