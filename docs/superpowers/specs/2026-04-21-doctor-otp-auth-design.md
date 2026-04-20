# Doctor self-serve OTP auth — design

**Status:** design approved, implementation pending
**Date:** 2026-04-21
**Author:** solution-architect (with operator)
**Related:** `docs/superpowers/specs/2026-04-20-three-env-model-design.md`, existing claim-link flow in `apps/directory/views.py::ClaimDoctorView`

## 1. Motivation

Today a doctor can only land on our profile editor through an **admin-generated claim link**. That is operator-led onboarding and works for the first ~50 doctors we vet in person, but it does not scale and does not match patient expectations: a public directory needs a visible "Log in / Sign up" entry point on the home page so doctors can manage their own presence.

This spec adds **self-serve signup + login for doctors** using OTP as the sole credential (no passwords). Email is the preferred channel; WhatsApp is the fallback when the doctor does not have an email. Admin approval remains the trust gate before a self-signed doctor appears publicly.

Patient auth and admin/staff auth are **out of scope** for this spec.

## 2. Scope

### In scope

- New `OtpCode` model + OTP request/verify endpoints.
- Email OTP via Resend, WhatsApp OTP via existing Cloud API client.
- Next.js `/for-doctors/{signup,login}` routes + header entry points.
- Admin approval queue (list filter + bulk action) on the existing `Doctor` admin.
- Staff-approval gate: self-signed doctors land as `Doctor.status=draft` until approved.
- Coexists with the existing admin-generated claim link flow (no deletion).

### Out of scope

- Patient login / patient accounts.
- Admin / staff login (already handled by Django admin + TOTP).
- MCI number verification against a public registry (no public API exists).
- Paid SMS OTP (we use free WhatsApp + email only).
- Real-time spam detection beyond rate limits and admin approval.

## 3. Chosen approach

**Approach 1 — Extend the existing SimpleJWT + WhatsApp Cloud API infrastructure.**

Rejected alternatives:

- **Approach 2 — Supabase Auth.** Supabase email is magic-link, not OTP; phone OTP requires paid Twilio; introduces two JWT systems to reconcile with our existing SimpleJWT. Not a fit.
- **Approach 3 — Clerk / Auth0 SaaS.** $25/mo floor, PII leaves India (DPDP friction), overkill for a local directory.

## 4. Auth flow

```
SIGNUP                              LOGIN
Doctor enters email or phone        Doctor enters email or phone
        │                                   │
        ▼                                   ▼
POST /auth/otp/request              POST /auth/otp/request
  → send OTP via Resend or WA         → send OTP (same endpoint)
        │                                   │
        ▼                                   ▼
Doctor enters 6-digit code          Doctor enters 6-digit code
        │                                   │
        ▼                                   ▼
POST /auth/otp/verify               POST /auth/otp/verify
  New identifier?                    Existing identifier?
  → create User                      → fetch User
  → create Doctor(status=draft,      → issue JWT pair
      owner=user)
  → issue JWT pair
        │                                   │
        ▼                                   ▼
/for-doctors/signup/details         /for-doctors/profile-editor
 (name + city + specialty           (draft OR published —
  + reg# + clinic name)              doctor can edit anytime)
        │
        ▼
/for-doctors/profile-editor
(pending admin review banner)
```

- Identifier auto-detection: value contains `@` → email channel; otherwise treated as phone (E.164 normalised, assume `+91` if no country code since user base is Nanded).
- OTP: 6 digits, valid 10 min, one-time use.
- Rate limits: 3 requests/hour/identifier, 20 requests/hour/IP.
- A doctor who signs up with email may later add phone (and vice versa) from the profile editor via `POST /auth/me/identifiers`.

## 5. Data model

### 5.1 New model: `apps/users/models.py::OtpCode`

```python
class OtpCode(models.Model):
    id = UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    identifier = CharField(max_length=255, db_index=True)   # email or E.164 phone
    channel = CharField(max_length=12, choices=[("email","email"),("whatsapp","whatsapp")])
    code_hash = CharField(max_length=128)                   # sha256(code + pepper); raw code never stored
    expires_at = DateTimeField                              # created_at + 10 min
    consumed_at = DateTimeField(null=True, blank=True)
    attempts = PositiveSmallIntegerField(default=0)         # 5 wrong attempts → all codes for identifier invalidated
    created_at = DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [Index(fields=["identifier", "expires_at"])]
```

### 5.2 New model: `apps/users/models.py::AuthIdentifier`

Django's stock `auth.User` is in use (no custom user model). Rather than swap `AUTH_USER_MODEL` (large migration), we add a normalised identifier table that links a User to one or more verified identifiers.

```python
class AuthIdentifier(models.Model):
    id = UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = ForeignKey(User, on_delete=CASCADE, related_name="auth_identifiers")
    channel = CharField(max_length=12, choices=[("email","email"),("whatsapp","whatsapp")])
    value = CharField(max_length=255)        # email address or E.164 phone
    verified_at = DateTimeField              # set on successful OTP verify
    created_at = DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            UniqueConstraint(fields=["channel", "value"], name="uniq_channel_value"),
        ]
        indexes = [Index(fields=["channel", "value"])]
```

Lookup contract: `(channel, value) → User`. Note `Doctor.phone` is the *publicly displayed* clinic phone (non-unique, may be scraped) — orthogonal to auth identity. On signup-via-phone, we copy the verified value into `Doctor.phone` as a default (doctor may edit later).

### 5.3 Doctor model

No schema change. Reuses existing `owner` (OneToOneField to User), `status` (draft/published/archived), and `registration_number`. `status=draft` + `owner is not None` is the "pending admin approval" state.

### 5.4 Migrations

1. `apps/users/migrations/0002_otpcode_authidentifier.py` — adds both `OtpCode` and `AuthIdentifier`.
2. No `apps/directory` migration needed.

## 6. API surface

All new endpoints live under `/api/v1/auth/otp/` (module: `apps/users/views_otp.py`). Existing `POST /api/v1/directory/claim/` stays untouched — the admin-invite flow still works.

| Endpoint | Method | Auth | Purpose |
|---|---|---|---|
| `/api/v1/auth/otp/request` | POST | none | Request OTP. Body: `{identifier, channel?}`. Channel auto-detected from identifier if omitted. Rate-limited. Always returns 202 (prevents enumeration). |
| `/api/v1/auth/otp/verify` | POST | none | Verify OTP. Body: `{identifier, code}`. On success: create-or-get User; if new, create `Doctor(owner=user, status=draft)`; return `{access, refresh, doctor_id, is_new_signup}`. |
| `/api/v1/auth/otp/signup-details` | POST | JWT | Finalise signup. Body: `{name, city, specialty_slug, registration_number, primary_clinic_name}`. Updates Doctor (still `status=draft`). Idempotent. |
| `/api/v1/auth/me/logout` | POST | JWT | Blacklist refresh token (SimpleJWT blacklist app). |
| `/api/v1/auth/me/identifiers/request` | POST | JWT | Add a second identifier to the current user. Body: `{identifier}`. Sends OTP to the NEW identifier. |
| `/api/v1/auth/me/identifiers/verify` | POST | JWT | Verify that OTP and attach the identifier to `request.user`. Body: `{identifier, code}`. |

### 6.1 OTP delivery adapter — `apps/users/otp_delivery.py`

- `send_email_otp(email, code)` → Resend HTTP API via `httpx` (already installed).
- `send_whatsapp_otp(phone, code)` → calls the WhatsApp Cloud API Graph `/messages` endpoint. Note: today `apps/engagement/` only has the *inbound* webhook; this spec introduces the first *outbound* client module `apps/engagement/whatsapp_client.py`. Prefers the Meta-approved auth-category template `doctor_login_otp` when available; falls back to free-form text when the 24h customer-service window is open.
- Dev mode (`DJANGO_ENV=dev`): both adapters log the code to the console and skip the external HTTP call. This makes Playwright intercepts simple.

## 7. Web app surface (Next.js)

### 7.1 New routes under `nandeddoctors-ai-web/app/for-doctors/`

```
/for-doctors                     landing (hero + "Login" and "Sign up" buttons)
/for-doctors/signup              step 1 — email or phone → request OTP
/for-doctors/signup/verify       step 2 — enter 6-digit code
/for-doctors/signup/details      step 3 — name + city + specialty + reg# + clinic
/for-doctors/login               enter email or phone → request OTP
/for-doctors/login/verify        enter 6-digit code → redirect to profile-editor
/for-doctors/profile-editor      existing; gets "pending approval" banner when status=draft
```

### 7.2 Header

- Public pages: right-aligned **"For Doctors"** dropdown → `{Login, Sign up}`. Mobile: collapses into hamburger.
- Logged-in doctor: dropdown → `{My Profile, Sign out}`.
- State determined server-side by the existing `lib/auth/doctor-session.ts` cookie reader (no client-side auth flash).

### 7.3 Server Actions (extend `lib/auth/doctor-session.ts`)

- `requestOtpAction(identifier)` → `POST /auth/otp/request`.
- `verifyOtpAction(identifier, code)` → `POST /auth/otp/verify`; stores JWT in httpOnly cookies; returns `{is_new_signup, doctor_id}`.
- `finishSignupAction(payload)` → `POST /auth/otp/signup-details`.
- `logoutAction()` → clears cookies + calls backend blacklist.

### 7.4 UX details

- Identifier input auto-detects email vs phone via regex.
- Phone input uses a E.164 normaliser (assume `+91` when country code is omitted).
- 60-second resend cooldown on the verify screen.
- Paste-friendly 6-digit code input (6 boxes + paste handler).
- `frontend-design` skill is invoked before writing any JSX for these pages.

## 8. Admin approval

- Add `DoctorAdmin.list_filter` entry: `PendingApprovalFilter` — shows `status=draft AND owner__isnull=False`.
- Add bulk action: "Publish selected doctors (approve)" — flips `status=published`.
- Add a saved-search default called "Pending approval" so staff see the queue on page load.
- No email notification to the doctor on approval in this spec (add later if requested).

## 9. Error handling

| Scenario | Response | Client behaviour |
|---|---|---|
| `/otp/request` — unknown identifier | 202 (no leak) | Show "Code sent if account exists" |
| `/otp/request` — rate limit exceeded | 429 | Show "Too many requests, try again in 1 hour" |
| `/otp/verify` — wrong code | 400 `invalid_code` | Increment `attempts`; 5 wrong → all codes for identifier invalidated |
| `/otp/verify` — expired / consumed | 400 `expired` | Offer "Send new code" |
| `/otp/verify` — 5 wrong attempts | 429 `too_many_attempts` | Force a fresh request |
| Resend 5xx | 502 `delivery_failed` | Offer "Try phone instead" |
| WA template unapproved + 24h window closed | 502 `channel_unavailable` | Offer "Try email instead" |
| JWT expiry on profile editor | Server Action refreshes via existing refresh cookie | Transparent to user |

## 10. Security (DPDP + abuse)

- `OtpCode.code_hash` only — raw code never persisted, never logged.
- PII scrubbing in logs: add a filter that masks `email=...` and `identifier=...` query args; extends the existing `django.request` downgrade in `config/settings.py` LOGGING.
- Rate limits: 3/hour/identifier, 20/hour/IP, via `django-ratelimit` using Django's default cache (DB cache in prod, LocMem in dev — no Redis dependency).
- OTP generation: `secrets.randbelow(10**6)` → zero-padded 6-digit string. Uniform distribution.
- 10-min expiry, single use.
- `/otp/*` endpoints are CSRF-exempt (JWT issuance) and `Cache-Control: no-store` to prevent proxy caching of codes.
- `signup-details`: `registration_number` format-validated against `^[A-Z]{2,3}/?\d{3,6}$` (MCI-ish pattern) but NOT verified against MCI. Admin approval is the real gate.
- All OTP-bearing emails/messages include the text "Never share this code with anyone, including us" to counter phishing.

## 11. Testing

### 11.1 Backend (pytest-django, in `apps/users/tests/`)

- `test_otp_models.py` — create / hash / expire / consume lifecycle.
- `test_otp_views.py` (respx-mocked Resend + WA):
  - Happy path: new signup (email) → creates User + draft Doctor.
  - Happy path: new signup (phone) → creates User + draft Doctor.
  - Happy path: login for existing user → no doctor created, issues JWT.
  - Wrong code increments `attempts`, 5 wrong → `too_many_attempts`.
  - Expired code → `expired`.
  - Consumed code → `expired`.
  - Rate limit trip on `/otp/request`.
  - Enumeration proof: `/otp/request` for unknown identifier still returns 202.
  - Adding second identifier via `/auth/me/identifiers`.
- `test_otp_delivery.py` — email adapter, WA adapter, dev-mode logger.

### 11.2 Web (Playwright, in `nandeddoctors-ai-web/playwright/`)

- `e2e/doctor-signup.spec.ts` — full signup flow: enter email → read OTP from dev-mode log endpoint → enter code → fill signup details → land on profile editor with "pending" banner.
- `e2e/doctor-login.spec.ts` — existing-user login path.

### 11.3 UAT

Slot into the existing `/uat-run` pipeline — unit-runner + integration-runner + e2e-runner pick up the new tests automatically.

## 12. Dependencies

### 12.1 New runtime dependencies

- `django-ratelimit` (Python) — rate limiting for OTP endpoints.

### 12.2 New external services

- **Resend** — email delivery. Free tier: 100 emails/day, 3000/month. API key stored as `RESEND_API_KEY` in Vercel env. Sender: `no-reply@nandeddoctors.com` (domain verification required in Resend dashboard — one-time DNS record).

### 12.3 WhatsApp template

- Submit Meta-approved auth-category template named `doctor_login_otp` with body `"Your Nanded Doctors verification code is {{1}}. It expires in 10 minutes."`. Takes 24-72h. Until approved, free-form fallback kicks in.

## 13. Environment variables (new)

Added to `.env.dev.template`, `.env.uat.template`, `.env.prod.template`, and Vercel production/preview:

```
RESEND_API_KEY=
RESEND_FROM_EMAIL=no-reply@nandeddoctors.com
WHATSAPP_AUTH_TEMPLATE_NAME=doctor_login_otp   # existing WA app-level env
```

`WHATSAPP_APP_SECRET` and `WHATSAPP_VERIFY_TOKEN` already exist from the webhook work.

## 14. Rollout

1. Land the spec + implementation plan.
2. Backend migrations + endpoints + tests merged on `feat/doctor-otp-auth`.
3. Web routes + header merged on the same branch.
4. Verify on Vercel preview URL before promoting to production.
5. Add Resend DNS records + verify domain.
6. Submit WhatsApp auth template; email fallback works without it.
7. Ship to production; announce via existing operator channels.

## 15. Open questions deferred

- Email notification on approval (not in v1; admin tells doctor manually for now).
- Doctor delete / deactivate account flow (out of scope).
- Second-device login / session list UI (out of scope — httpOnly cookie is single-device by design; logout revokes).
- Patient auth — separate future spec.

## 16. Success criteria

- Doctor visits `nandeddoctors.com`, clicks "For Doctors → Sign up", completes signup in under 2 minutes.
- Admin receives the draft in `/admin/`, approves with a single bulk action.
- Approved doctor appears in public directory within 60 seconds of approval.
- An existing admin-invited doctor can still log in via OTP using the same phone they used at claim.
- No regression in the existing claim-link flow.
- All new tests pass in `/uat-run`.
