# CLAUDE.md — nandeddoctors-ai-backend

This is the **Django 5.2 + DRF backend** for the Nanded Doctors AI chat-first platform. It is one of two sibling projects in the monorepo:

- `nandeddoctors-ai-web/` — Next.js + Supabase frontend
- `nandeddoctors-ai-backend/` — this folder (Django + DRF, deployed to Vercel Fluid Compute)

## Shared agents/skills

Repo-wide Claude agents and skills live at the **repo root** under `.claude/`. Do not duplicate them here — just write project-specific notes in this file.

## Stack

- Django 5.2, Django REST Framework, drf-spectacular (OpenAPI)
- SimpleJWT for token auth, django-cors-headers for CORS
- psycopg 3 (binary) + dj-database-url for Postgres
- python-dotenv for local env loading

## Database + multi-env

The backend has **three environment profiles**, selected by `DJANGO_ENV`:

| `DJANGO_ENV` | Points at | File | In git? |
|---|---|---|---|
| `dev` (default) | Local Supabase CLI stack (Docker) on localhost:54322 | `.env.dev` | ✅ committed |
| `uat` | Supabase Cloud UAT project (`ofcnwqnjaqfkseqyhbve`) | `.env.uat` | ❌ gitignored |
| `prod` | Future Supabase Cloud prod | `.env.prod` | ❌ gitignored |

### Switching envs

```bash
export DJANGO_ENV=uat        # switch backend to UAT
python manage.py migrate     # hits cloud
export DJANGO_ENV=dev        # back to local
python manage.py runserver   # uses local Supabase CLI stack
```

Vercel gets its envs from the platform (Project Settings → Environment Variables) — no file needed there.

### Connection pooling

- `conn_max_age=0` so connections close per request (serverless-friendly)
- UAT/prod use the **Supabase pooler URL** on port 6543 (not 5432) — IPv4-compatible, serverless-safe
- Dev hits the CLI's Postgres directly on port 54322 (no pooler locally)

## Deployment

Deployed to **Vercel Fluid Compute (Python)** via `vercel.json` using the `@vercel/python` runtime, serving `config/wsgi.py`.

## Django apps

All apps live under `apps/` and are registered as `apps.<name>`:

- `apps.directory` — doctors, specialties, clinics, education, services, awards, photos
- `apps.engagement` — appointments, reviews
- `apps.chat` — AI chat sessions / messages
- `apps.users` — user profiles (Django's native auth replaces the existing Supabase RBAC tables)

## Schema ownership

**Django owns the schema.** All future schema changes go through Django migrations — never edit tables directly in Supabase. The existing Supabase tables (doctors, specialties, etc.) and the legacy RBAC tables (permissions, roles, user_roles, user_permissions, admin_facet_allowlist, audit_logs) will be brought under Django's control via models + migrations; the RBAC tables will be dropped in favor of Django's native auth.

## Local dev quickstart

### Option A — Docker Compose + Supabase CLI (recommended)

**Two-step startup.** Supabase CLI provides Postgres/Auth/Storage locally; Compose runs web + backend on top.

```bash
# 1. Start the local Supabase stack (once per work session)
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
supabase start             # boots Postgres on :54322, API on :54321, Studio on :54323

# 2. Start web + backend
docker compose up -d
docker compose logs -f backend
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py createsuperuser
docker compose down

# 3. Stop Supabase when done for the day
supabase stop
```

Default `DJANGO_ENV=dev` → backend talks to the local Supabase CLI stack. Change it to run against cloud:

```bash
DJANGO_ENV=uat docker compose up -d   # backend hits Supabase Cloud UAT instead
```

### Option B — Native Python (without Docker)

```bash
cd nandeddoctors-ai-backend
source .venv/bin/activate
cp .env.example .env  # then fill in DATABASE_URL + SECRET_KEY
python manage.py check
python manage.py runserver
```

API docs: http://localhost:8000/api/docs/
OpenAPI schema: http://localhost:8000/api/schema/

## Useful endpoints (scaffold)

- `/admin/` — Django admin
- `/api/v1/directory/` — directory app routes
- `/api/v1/engagement/` — engagement app routes
- `/api/v1/chat/` — chat app routes
- `/api/schema/` — OpenAPI schema (JSON)
- `/api/docs/` — Swagger UI

## Conventions

- Time zone: `Asia/Kolkata`, language: `en-in`
- All API routes versioned under `/api/v1/`
- JWT auth (SimpleJWT) is the primary auth class; SessionAuthentication kept for the admin/Browsable API

## Admin MFA

Django admin is protected by TOTP multi-factor authentication via `django-otp`
(F-S-004). Staff users must enroll a TOTP device before they can access any
admin page.

### Enrolling a device in local dev

The quickest path is a static token (no authenticator app needed):

```bash
docker exec -w /app nda-backend python manage.py addstatictoken admin
# prints a one-time-use token, e.g. 12345678
# use it once at the /admin/ OTP challenge to verify, then it is consumed
```

For a persistent TOTP device (recommended even in dev), use the shell:

```python
# docker exec -w /app nda-backend python manage.py shell
from django.contrib.auth import get_user_model
from django_otp.plugins.otp_totp.models import TOTPDevice
import qrcode, io

user = get_user_model().objects.get(username="admin")
device = TOTPDevice.objects.create(user=user, name="admin-totp", confirmed=True)
uri = device.config_url  # otpauth:// URI
img = qrcode.make(uri)
img.save("/tmp/admin-qr.png")
print("Scan /tmp/admin-qr.png with Google Authenticator / Authy")
```

### Production enrollment

In production (Vercel), use the Django admin "OTP TOTP devices" page. A
superuser can add a device for themselves after their first login by visiting
`/admin/otp_totp/totpdevice/add/`. The QR code is shown inline. Never store
the TOTP seed in a log or environment variable.
