# Django ops — bulletin board

> **Owner:** `backend-engineer`
> **Rules:** Append-only. Never store secret values — variable NAMES only.

## Apps

- `apps.directory` — Doctor, Specialty, Clinic models. Public DRF endpoints under `/api/v1/directory/`.
- `apps.users` — `PatientProfile` (UUID PK, OneToOneField to auth.User), DPDP export/delete endpoints (`/api/v1/me/`, `/api/v1/me/export/`, `/api/v1/me/delete/`).
- `apps.engagement` — Appointment, Review (scaffolded, empty).
- `apps.chat` — ChatSession, ChatMessage (scaffolded, empty — chat persistence not yet wired).

## Auth

- SimpleJWT for API (`/api/v1/auth/token/`).
- SessionAuthentication kept for Django admin + DRF browsable API.
- Django admin protected by **TOTP MFA via `django-otp`** (F-S-004). Admin URL: `/admin/`.

## MFA enrollment recipe (local dev)

```bash
docker exec -w /app nda-backend python manage.py addstatictoken admin
# prints a one-time token. Use it once at /admin/ OTP challenge.
```

For persistent TOTP (recommended even in dev), see `nandeddoctors-ai-backend/CLAUDE.md` → "Admin MFA" section.

## DPDP endpoints (F-S-010)

- `GET /api/v1/me/` — current patient profile (auth required)
- `GET /api/v1/me/export/` — JSON bundle of all patient-linked data (Content-Disposition: attachment)
- `DELETE /api/v1/me/delete/` — soft-delete (sets `deleted_at`, anonymises `full_name`, scrubs `phone_e164`)

## Logging (F-S-014)

- Console handler at INFO. `django.request` at WARNING. `django.db.backends` at WARNING.
- Inline comment in `config/settings.py` documents the DPDP rationale (no request bodies in logs).

## Sentry (F-S-008)

- `sentry-sdk[django]` installed. `init_sentry()` reads `SENTRY_DSN` (no-op if unset).
- `before_send` + `before_breadcrumb` hooks scrub Indian mobile patterns (+91, bare 10-digit), email, and named keys (phone, full_name, etc.).
- DSN NOT yet provisioned — populate per env in Vercel before launch.

## Migrations log

| Date | App | Migration | Notes |
|---|---|---|---|
| 2026-04-19 | directory | 0001_initial | Doctor/Specialty/Clinic models, hand-written |
| 2026-04-19 | users | 0001_initial | PatientProfile model |
| 2026-04-19 | otp_totp | 0001-0003 | django-otp MFA tables (auto from package) |

## Open work

- Chat persistence (`apps.chat`): models scaffolded but not wired to `/api/chat` route handler.
- pgvector: not enabled (data-engineer territory).
- Backend deploy: Django not yet on Vercel/Railway. `DJANGO_API_URL` from web in production has no target.
