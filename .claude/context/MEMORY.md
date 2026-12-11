# MEMORY — Living state

> This file is read at every session start. Keep it short, current, and honest.
> When reality changes, edit this file BEFORE writing code.

## Project

**Name:** Nanded Doctors AI
**Purpose:** AI chat-first doctor directory for Nanded, Maharashtra. Users
converse in Hindi, English, or Marathi; the agent returns grounded doctor
recommendations with contact details and can assist with booking.
**Audience:** Patients in Nanded district (Tier-3 city, heavy WhatsApp usage,
mixed digital literacy).

## Current phase

**Scaffolding — Day 0.** Foundations laid; feature work has not started.
Three-environment model corrected (2026-04-20). One item still pending user confirmation (Vercel env rename).

## What's done

- Repo initialized at root (`.git` present).
- `nandeddoctors-ai-web/` scaffolded with Next.js 15 (App Router).
- Supabase MCP configured in `nandeddoctors-ai-web/.mcp.json`.
- Supabase Postgres provisioned with initial tables (see `data-model.md`).
- Vercel plugins installed locally in Claude Code.
- `.claude/` control center created (this directory).
- Root `CLAUDE.md` and `.gitignore` in place.
- **UAT agent team wired up** (`uat-orchestrator` + 5 runners: unit, integration,
  e2e, explorer, perf). Run with `/uat-run [smoke|backbone|full|no-fix]`. Reports
  land in `docs/uat/<ts>/`. Persistent tests: pytest-django (backend),
  vitest + Playwright (web). Spec: `docs/superpowers/specs/2026-04-19-uat-agent-team-design.md`.
- **Agent-team dialogue protocol wired up.** 6 specialist agents extended
  with "Dialogue Mode" addendum, 1 new `meta-business-guide` for Meta UI
  walkthroughs, 5 per-domain bulletin-board files under `.claude/context/`.
  Spec: `docs/superpowers/specs/2026-04-19-agent-team-dialogue-protocol-design.md`.
  Plan: `docs/superpowers/plans/2026-04-19-agent-team-dialogue-protocol.md`.
- **Structural note:** `nandeddoctors-ai-web/` has its own nested `.git` (from
  `create-next-app`, never absorbed). Web-side commits go into the nested
  repo; backend + `.claude/` + docs commit to root. Decide later: absorb,
  submodule, or accept.

## What's next (prioritized)

1. **Django backend scaffold** (separate subagent) — `manage.py` project in
   `nandeddoctors-ai-backend/`, DRF, admin, Vercel `vercel.json` for Python
   Fluid Compute, introspect existing Supabase tables via `inspectdb`.
2. **Chat endpoint skeleton** — `POST /api/chat` in the web app, Vercel AI
   SDK, streaming, no tools yet. Hardcoded system prompt in Hinglish.
3. **pgvector embeddings column** — add `doctors.embedding vector(1536)` and a
   one-shot script to backfill from `specialties + bio + services`.
4. **Tool: `find_doctors(specialty, locality)`** — the chat's first real tool.
5. **WhatsApp Cloud API webhook** — Django endpoint, verify signature,
   forward to same chat pipeline.

## Known constraints

- **Vercel Hobby tier** for now — 10s function timeout, no always-on workers.
  Long tasks (embedding batch, WhatsApp broadcast) must be chunked or offloaded.
- **DPDP Act 2023 compliance required before launch.** See `security.md` for
  the five non-negotiables.
- **1-day MVP target:** Hindi chat query → grounded doctor recommendation,
  working end-to-end. Polish can slip; this cannot.
- **No dedicated ops budget** — everything must run on Vercel + Supabase free
  tier until traction justifies paid plans.
- **Data quality is unknown.** Doctor listings were seeded from scraped
  sources; expect missing phone numbers, wrong specialties, duplicate rows.

## Open questions

- Which LLM provider for production? (Leaning: Anthropic Haiku via Vercel AI
  Gateway for cost; fallback OpenAI.)
- Embeddings: OpenAI `text-embedding-3-small` (1536 dims) vs Gemini
  text-embedding-004 (768 dims)? Decide before pgvector column is created.
- Marathi script fidelity — users often type romanized Marathi, not Devanagari.
  Do we normalize or handle both? (Tentative: handle both via prompt.)

## Bulletin boards (per-domain shared context)

Each phase-capable agent owns one bulletin file. Read on phase start; write only at PHASE_COMPLETE. Cross-agent reads OK; writes forbidden.

- `whatsapp-config.md` — owner `meta-business-guide`
- `vercel-deploys.md` — owner `devops-engineer`
- `supabase-config.md` — owner `data-engineer`
- `gemini-provider.md` — owner `ai-ml-engineer`
- `django-ops.md` — owner `backend-engineer`

See `docs/superpowers/specs/2026-04-19-agent-team-dialogue-protocol-design.md` for the protocol.

## Recent decisions

- **2026-04-21:** Doctor self-serve OTP signup + login shipped on `feat/doctor-otp-auth` (21 tasks, TDD). Public `/for-doctors/{login,signup}` routes; email-first OTP via MSG91 (swapped from Resend in 96205c3), WhatsApp fallback; `OtpCode` + `AuthIdentifier` models; admin approval gate (`Doctor.status=draft` until staff publishes). Spec/plan: `docs/superpowers/{specs,plans}/2026-04-21-doctor-otp-auth*.md`. **Pre-prod gates:** verify MSG91 sending domain, create MSG91 email template exposing an `otp` variable, get Meta `doctor_login_otp` template approved, live-send smoke test (MSG91 success body shape is undocumented), set Vercel envs `MSG91_AUTHKEY`, `MSG91_FROM_EMAIL`, `MSG91_EMAIL_TEMPLATE_ID`, `MSG91_EMAIL_DOMAIN` (optional), `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_AUTH_TEMPLATE_NAME`.
- **2026-04-20:** Three-env model corrected. `uat` = local plain Postgres `:54333` (Docker profile), `prod` = Supabase Cloud `ofcnwqnjaqfkseqyhbve` + Vercel. Previously `uat` and `prod` were conflated at the same cloud target. ADR: `docs/superpowers/specs/2026-04-20-three-env-model-design.md`.
- **2026-04-18:** Django chosen over FastAPI for backend — admin UI comes free
  and the non-technical operator needs it by week 2.
- **2026-04-18:** Supabase kept as Postgres host even after Django scaffold.
  Django connects via pooled connection string; RLS stays on for web-app path.

## Do NOT

- Do not run destructive SQL against Supabase without a dump first.
- Do not commit `.env*` files (see `.gitignore`).
- Do not ship LLM responses without source-grounding citations.
- Do not bypass Django when writing from the web app.
