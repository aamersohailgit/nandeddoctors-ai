# Nanded Doctors AI — Project Root

## Summary

An AI chat-first doctor directory for Nanded, Maharashtra. Users discover local
doctors by asking a conversational AI agent in Hindi, English, or Marathi. The
repo is a monorepo with two deployable apps sharing a single Supabase Postgres
(pgvector-enabled) and a common Vercel deployment model.

- **Public web + AI chat:** `nandeddoctors-ai-web/` — Next.js 15 (App Router),
  Vercel AI SDK, Supabase JS client (anon key, RLS-bound reads).
- **Backend + admin + writes:** `nandeddoctors-ai-backend/` — Django 5.2 on
  Vercel Python (Fluid Compute). Owns migrations, admin UI, privileged DB
  access via pgbouncer, and DPDP-sensitive endpoints.

Future: Expo mobile app (not yet scaffolded).

## Architecture

Read `.claude/context/architecture.md` for the authoritative picture.
Read `.claude/context/data-model.md` for the schema.
Read `.claude/context/security.md` for DPDP + boundary rules.

## Agent team

All subagents live in `.claude/agents/`. The Solution Architect is the router
for non-trivial requests. Single-domain work can go directly to the relevant
specialist.

- `solution-architect` — plans, delegates, writes ADRs
- `frontend-engineer` — Next.js, chat UI, server actions
- `backend-engineer` — Django, DRF, admin, migrations
- `ai-ml-engineer` — prompts, tools, RAG, embeddings
- `data-engineer` — schema, pgvector, seed data, ETL
- `devops-engineer` — Vercel, CI, envs, monitoring
- `qa-engineer` — tests, fixtures, regression
- `security-reviewer` — DPDP, RLS, boundary enforcement

## Convention — always read MEMORY first

**ALWAYS read `.claude/context/MEMORY.md` at session start.** It is the living
source of truth for "what's done, what's next, what's blocked." The
`session-start.sh` hook cats it automatically.

After finishing meaningful work, append a short entry to
`.claude/context/handoff-log.md` so the next agent has context.

## Sub-project boundaries

1. **Django owns schema and writes.** Next.js reads via Supabase anon key with
   RLS. Any write from the web app goes through a Django REST endpoint — never
   direct INSERT/UPDATE from the browser.
2. **Secrets never cross the boundary.** Service-role keys, WhatsApp tokens,
   and admin credentials live only in Django env. The web app gets a scoped
   anon key.
3. **Migrations are Django-only.** Do not hand-edit Supabase schema once
   Django is scaffolded — run `python manage.py makemigrations` instead.
4. **Admin UI is Django admin.** Do not build a second admin in Next.js.

## Local development — Supabase CLI + Docker Compose

We run a **full local Supabase stack** (Postgres + Auth + Storage + Studio + mail) via the Supabase CLI, then web + backend via docker-compose on top.

### One-time setup

```bash
# Install Supabase CLI (if not already — check with `which supabase`)
brew install supabase/tap/supabase

# Initialize Supabase in this repo (creates supabase/config.toml + migrations/)
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
supabase init

# Link the repo to your cloud project (for pull / push / UAT operations)
supabase link --project-ref ofcnwqnjaqfkseqyhbve
```

### Daily dev loop

```bash
# 1. Start local Supabase (Postgres:54322, API:54321, Studio:54323)
supabase start

# 2. Start web + backend on top
docker compose up -d

# 3. Stop everything
docker compose down
supabase stop
```

### Service URLs

- **Web** → http://localhost:3000
- **Backend** → http://localhost:8000
- **Backend admin** → http://localhost:8000/admin
- **API docs** → http://localhost:8000/api/docs
- **Supabase Studio** → http://localhost:54323
- **Local mail inbox (Inbucket)** → http://localhost:54324

### Three environments

| `DJANGO_ENV` | Points at | File |
|---|---|---|
| `dev` (default) | Local Supabase CLI stack | `.env.dev` (committed — deterministic keys) |
| `uat` | Supabase Cloud project `ofcnwqnjaqfkseqyhbve` | `.env.uat` (gitignored) |
| `prod` | Future Supabase Cloud prod | `.env.prod` (gitignored) |

Switch at any time: `DJANGO_ENV=uat docker compose up -d`

Production deploys to Vercel — envs come from Vercel's platform settings. Docker is strictly local dev. See `.claude/agents/devops-engineer.md`.

## Frontend quality gate — the `frontend-design` skill

**Every frontend change** (new component, new page, visual tweak) MUST invoke Anthropic's `frontend-design` skill before writing JSX:

```
Skill(frontend-design)
```

This is enforced by `frontend-engineer` and `ai-ml-engineer` agents. It prevents generic AI-looking output and enforces production-grade design discipline. Skip it only for pure logic/typing edits with zero visual impact.

## Quick commands

- `/new-feature NAME` — dispatch a feature spec + plan to agents
- `/scaffold-model NAME` — generate a Django model + DRF serializer + view
- `/sync-api-types` — regenerate TypeScript types from OpenAPI schema
- `/run-tests` — run both web and backend test suites
- `/context-refresh` — re-read all `.claude/context/*.md` files

## One-day MVP target

Chat endpoint returns a grounded doctor recommendation for a Hindi query by
end of Day 1. Everything else (reviews UI, appointment flow, i18n polish) can
slip without blocking that demo.

## Dialogue Protocol — orchestrator rules

This project uses a **per-phase single-agent dialogue protocol** for domain-specific multi-turn work (Meta dashboard config, Vercel deploys, Django setup, etc.). Spec: `docs/superpowers/specs/2026-04-19-agent-team-dialogue-protocol-design.md`.

### Phase agents

The following agents own multi-turn user-facing dialogue in their domain:

| Agent | Owns dialogue for | Bulletin-board file |
|---|---|---|
| `meta-business-guide` | Meta Developer dashboard, WhatsApp Cloud API UI, Business Verification, App Review | `.claude/context/whatsapp-config.md` |
| `devops-engineer` | Vercel deploys, Railway, env vars, custom domains, Docker | `.claude/context/vercel-deploys.md` |
| `backend-engineer` | Django setup, MFA enrollment, DPDP endpoints, migrations | `.claude/context/django-ops.md` |
| `ai-ml-engineer` | Gemini/Anthropic provider swaps, AI SDK, prompt-injection defense | `.claude/context/gemini-provider.md` |
| `data-engineer` | Supabase, pgvector, schema | `.claude/context/supabase-config.md` |
| `qa-engineer` | Test suite, eval set | (no owned file — uses code paths) |
| `security-reviewer` | Policy, App Review prep, DPDP audit | (no owned file — uses code paths) |

### Orchestrator behavior

1. **Detect domain shift, propose handoff.** When the user enters a domain owned by a phase agent, propose: `⤴ Looks like <agent> territory. Switching now — ok?` Wait for explicit confirmation.

2. **Pure relay during a phase.** Once the user confirms:
   - Read `.claude/context/<topic>.md` if one exists.
   - Dispatch the agent with the cumulative thread + the bulletin file's contents.
   - Forward the agent's reply VERBATIM with mandatory header: `[<agent-name>]: <message>`
   - Forward the user's reply back to the agent on the next turn (re-dispatch with growing thread).
   - Do NOT paraphrase, interpret, or answer domain questions yourself during a phase.

3. **End the phase.** When the agent emits `PHASE_COMPLETE`, surface its 3-5 line summary and: `⤴ Phase done. Back to me as orchestrator. What's next?`

4. **Cross-domain handoff during a phase.** If the agent emits `NEEDS_HANDOFF: <other-agent>`, propose the temporary switch, run a one-shot with the second agent, then resume the original. No nesting beyond depth 2.

### User shortcuts

- **`/exit-phase`** — drops the current phase agent immediately, emits a "where you left off" summary.
- **`quick answer:`** prefix — orchestrator answers the question without spinning up a phase agent (escape hatch for trivial questions like "should I enable mTLS?").

### Hard rules

- The bracketed `[<agent-name>]:` prefix is **mandatory** so the user always knows who is talking.
- Never persist secrets in bulletin-board files. Variable NAMES only; values stay in `.env*` (gitignored).
- Cross-agent reads of bulletin files are allowed; cross-agent writes are forbidden — each file has exactly one owner.
- If you (the orchestrator) catch yourself answering a domain question mid-phase, that is a bug — call it out and re-dispatch the phase agent.
