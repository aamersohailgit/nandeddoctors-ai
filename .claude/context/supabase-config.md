# Supabase config — bulletin board

> **Owner:** `data-engineer`
> **Rules:** Append-only. Never store secret values — variable NAMES only.

## Projects

### Local Supabase CLI stack (dev)

- **Postgres:** `localhost:54322` (host) / `host.docker.internal:54322` (from docker compose containers)
- **Studio:** http://localhost:54323
- **Inbucket (mail):** http://localhost:54324
- **API:** http://localhost:54321
- **Notes:** Auth + Storage + Postgres run via `supabase start`. Service-role key is deterministic in CLI mode (safe to commit `.env.dev`).

### UAT (Supabase Cloud)

- **Project ref:** `ofcnwqnjaqfkseqyhbve`
- **Region:** (verify in dashboard — should be `ap-south-1` Mumbai for India residency)
- **Pooler URL pattern:** port 6543 (not 5432) — IPv4-compatible, serverless-safe.

### Production

- Not yet provisioned.

## Env vars (NAMES only)

- `DATABASE_URL` — Postgres pooler URL with embedded creds (per env)
- `SUPABASE_URL` (server) / `NEXT_PUBLIC_SUPABASE_URL` (client)
- `SUPABASE_SERVICE_ROLE_KEY` (Django only)
- `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (web client)
- `SUPABASE_S3_SECRET_KEY` (storage)

## Schema state

- Owned by Django migrations (`apps/directory/migrations/0001_initial.py`).
- `Doctor`, `Specialty`, `Clinic` published with seed: 4 doctors + 6 specialties + 4 clinics in Nanded.
- pgvector NOT YET ENABLED. MVP uses tokenised `icontains` search.
- `apps/users/migrations/0001_initial.py` — `PatientProfile` model added 2026-04-19 for DPDP export/delete endpoints.

## Known gaps

- RLS policies absent (Django gates writes; reads are public for the directory). Audit before public launch.
- No backup/restore runbook documented.
