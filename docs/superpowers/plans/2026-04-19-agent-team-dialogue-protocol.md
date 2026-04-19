# Agent-Team Dialogue Protocol — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire up a per-phase, single-agent dialogue protocol so domain specialist agents own multi-turn user-facing conversations (e.g., Meta dashboard config) instead of the orchestrator answering everything itself, with a file-based bulletin board for cross-session context sharing.

**Architecture:** Markdown-only changes to `.claude/`. No code shipping. Extend 6 existing agents with a standardized "Dialogue Mode" addendum, add 1 new `meta-business-guide` agent, create 5 per-domain bulletin-board files under `.claude/context/`, document orchestrator relay rules + `/exit-phase` + `quick answer:` shortcuts in root `CLAUDE.md`, then smoke-test by dispatching one extended agent in dialogue mode and confirming it returns the expected protocol shape.

**Tech Stack:** Claude Code subagent system (markdown frontmatter prompts), shared context files under `.claude/context/`, Bash/Grep/Read for verification.

**Source spec:** [docs/superpowers/specs/2026-04-19-agent-team-dialogue-protocol-design.md](../specs/2026-04-19-agent-team-dialogue-protocol-design.md)

---

## File map

### NEW

| Path | Responsibility |
|---|---|
| `.claude/agents/meta-business-guide.md` | New phase agent for Meta Developer dashboard + WhatsApp Cloud API UI walkthroughs |
| `.claude/context/whatsapp-config.md` | Bulletin board owned by `meta-business-guide` |
| `.claude/context/vercel-deploys.md` | Bulletin board owned by `devops-engineer` |
| `.claude/context/supabase-config.md` | Bulletin board owned by `data-engineer` |
| `.claude/context/gemini-provider.md` | Bulletin board owned by `ai-ml-engineer` |
| `.claude/context/django-ops.md` | Bulletin board owned by `backend-engineer` |

### MODIFIED

| Path | Change |
|---|---|
| `CLAUDE.md` | Append "## Dialogue Protocol" section codifying orchestrator relay rules |
| `.claude/context/MEMORY.md` | Add bulletin-board index pointing to the 5 new files |
| `.claude/agents/devops-engineer.md` | Append standardized "## Dialogue Mode" addendum |
| `.claude/agents/backend-engineer.md` | Append same addendum + django-ops.md as owned file |
| `.claude/agents/ai-ml-engineer.md` | Append same addendum + gemini-provider.md as owned file |
| `.claude/agents/data-engineer.md` | Append same addendum + supabase-config.md as owned file |
| `.claude/agents/qa-engineer.md` | Append same addendum (no owned bulletin file) |
| `.claude/agents/security-reviewer.md` | Append same addendum (no owned bulletin file) |

### UNTOUCHED (verify only)

- `.claude/agents/frontend-engineer.md`
- `.claude/agents/solution-architect.md`
- `.claude/agents/uat-*.md` (separate UAT system stays as-is)

---

## Pre-flight context for the implementing engineer

- The 6 existing extended agents already have specific frontmatter (`name`, `description`, `tools`, `model`) and multi-section markdown bodies. **Do NOT modify their frontmatter or existing sections.** Append the Dialogue Mode addendum at the END of each file, after a horizontal rule.
- The Dialogue Mode addendum is **identical text** for all 6 extended agents EXCEPT for two per-agent fields: the agent's name and its owned bulletin-board file (some have none). Define the canonical addendum once in Task 3 step 1 and reuse.
- The 5 bulletin-board files are created with **initial state seeded from current reality** (e.g., `vercel-deploys.md` should already record the production URL we know — `https://nandeddoctors-ai-p21031ekq-aamersohail-chaudharys-projects.vercel.app`).
- Repo root: `/Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai`. Current branch: `feat/uat-agent-team`. All commits go to root `.git`.
- Verification commands MUST NOT echo secrets. Bulletin-board files store env-var NAMES, never values.

---

## Task 1: Add Dialogue Protocol section to root CLAUDE.md

**Files:**

- Modify: `CLAUDE.md` (append a new top-level section)

- [ ] **Step 1: Verify CLAUDE.md exists and currently ends without a Dialogue Protocol section**

```bash
grep -c "## Dialogue Protocol" /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai/CLAUDE.md
```

Expected: `0` (the section does not exist yet).

- [ ] **Step 2: Append the Dialogue Protocol section to the end of `CLAUDE.md`**

Use the Edit tool. Find the last line of the file and append immediately after it:

```markdown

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
```

- [ ] **Step 3: Verify the section was appended**

```bash
tail -60 /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai/CLAUDE.md | head -5
```

Expected: includes `## Dialogue Protocol — orchestrator rules` near the top of that tail.

- [ ] **Step 4: Commit**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
git add CLAUDE.md
git commit -m "dialogue: orchestrator relay rules in root CLAUDE.md"
```

---

## Task 2: Create 5 bulletin-board context files + update MEMORY.md index

**Files:**

- Create: `.claude/context/whatsapp-config.md`
- Create: `.claude/context/vercel-deploys.md`
- Create: `.claude/context/supabase-config.md`
- Create: `.claude/context/gemini-provider.md`
- Create: `.claude/context/django-ops.md`
- Modify: `.claude/context/MEMORY.md` (append "Bulletin-board index" section)

- [ ] **Step 1: Create `.claude/context/whatsapp-config.md`**

```markdown
# WhatsApp config — bulletin board

> **Owner:** `meta-business-guide`
> **Read-by:** `meta-business-guide` (every phase start), other agents may read but not write.
> **Rules:** Append-only. Never store secret values — variable NAMES only.

## Apps

### "Nand Doctor" (current, 2026-04-19)

- **App ID:** 1271152518477619
- **Test phone number ID:** 1055952180939894 (`+1 555 154 4529`)
- **WhatsApp Business Account ID:** 1270347581906208
- **Allowlisted recipient (test):** `+91 92263 38598`
- **Token type:** temporary access token (24-hour) — replace with permanent system-user token before production.

## Webhook

- **Callback URL (current):** `https://nandeddoctors-ai-p21031ekq-aamersohail-chaudharys-projects.vercel.app/api/whatsapp`
- **Verify token env var:** `WHATSAPP_VERIFY_TOKEN` (length 48; user-chosen string)
- **Subscribed fields:** `messages` (target — verify in Meta dashboard)
- **Status:** GET handshake + signed POST verified locally and against production via curl. Real-phone round-trip not yet executed.

## Env vars (NAMES only — values live in `.env.local` and Vercel env)

- `GOOGLE_GENERATIVE_AI_API_KEY` — Gemini provider key
- `WHATSAPP_PHONE_NUMBER_ID`
- `WHATSAPP_BUSINESS_ACCOUNT_ID`
- `WHATSAPP_TOKEN`
- `WHATSAPP_VERIFY_TOKEN`
- `WHATSAPP_APP_SECRET`

## Permissions / App Review state

- `whatsapp_business_messaging` — Ready for testing (no App Review yet — needs review for real phone number)
- `whatsapp_business_management` — Ready for testing
- `public_profile` — auto-granted

## Dashboard quirks discovered

- Meta's "Standard" deployment protection on Vercel blocks `*.vercel.app` URLs from external callers including Meta. User must disable Vercel Authentication on the project OR use a custom domain.
- App Secret lives at App Settings → Basic (separate from access token).
- mTLS toggle ("Attach a client certificate to Webhook requests") should stay OFF for our setup — HMAC signature verification is sufficient.
```

- [ ] **Step 2: Create `.claude/context/vercel-deploys.md`**

```markdown
# Vercel deploys — bulletin board

> **Owner:** `devops-engineer`
> **Rules:** Append-only. Never store secret values — variable NAMES only.

## Projects

### `nandeddoctors-ai-web`

- **Vercel project ID:** prj_DPQ52AEk8NgudzKzCCrbKDfemlTi
- **Vercel team ID:** team_p0m5Sy6nZvEjGt0EntMjA8iG
- **Team slug:** aamersohail-chaudharys-projects
- **Latest production URL (2026-04-19):** `https://nandeddoctors-ai-p21031ekq-aamersohail-chaudharys-projects.vercel.app`
- **Framework:** Next.js 16.1.7 (auto-detected)
- **Node version:** 22 (default)

### `nandeddoctors-ai-backend`

- **Status:** NOT YET LINKED. `vercel link` pending. Local dev only.

## Env vars per environment (NAMES only)

### web → production

- `GOOGLE_GENERATIVE_AI_API_KEY`
- `WHATSAPP_PHONE_NUMBER_ID`
- `WHATSAPP_BUSINESS_ACCOUNT_ID`
- `WHATSAPP_TOKEN`
- `WHATSAPP_VERIFY_TOKEN`
- `WHATSAPP_APP_SECRET`

### web → preview

- (empty — Vercel CLI's branch-scoped preview env push is unreliable without a connected GitHub repo)

### web → development

- Mirrors production set (per `vercel env ls development`).

### Missing on production (known gap)

- `DJANGO_API_URL` — needs to point at deployed backend URL once backend is on Vercel/Railway. Currently absent → server-side `searchDoctors` tool falls through to `http://localhost:8000` which fails in production.

## Vercel CLI quirks discovered

- `vercel env add NAME production preview development` (multiple positional args) does NOT work — must call once per env.
- `vercel env add NAME preview` requires `--value <val> --yes` for non-interactive use; on a project without a GitHub-connected branch, preview pushes return `git_branch_required` errors. Workaround: deploy to production directly (`vercel deploy --prod --yes`).
- "Standard Protection" Deployment Protection blocks `*.vercel.app` URLs from external callers (Meta etc.). On Hobby plan, only options are: disable Vercel Auth toggle, OR add a custom domain on production.
- `vercel.json` had a `cacheComponents: true` setting that triggered a `/_global-error` prerender crash with `useContext of null`. Resolved by `cacheComponents: false`. The actual blocker on Vercel build was an invalid `eslint` config key in `next.config.ts` (now removed).

## Last successful deploys

| Date | Env | URL | Notes |
|---|---|---|---|
| 2026-04-19 | Production | `nandeddoctors-ai-p21031ekq-...` | After updating WhatsApp env vars to new "Nand Doctor" app credentials |
| 2026-04-19 | Production | `nandeddoctors-ai-tvpy8s878-...` | First production with full webhook stack |
| 2026-04-19 | Preview | `nandeddoctors-ai-c4ocztb4m-...` | First post-cleanup deploy that built successfully |
```

- [ ] **Step 3: Create `.claude/context/supabase-config.md`**

```markdown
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
```

- [ ] **Step 4: Create `.claude/context/gemini-provider.md`**

```markdown
# Gemini provider — bulletin board

> **Owner:** `ai-ml-engineer`
> **Rules:** Append-only. Never store secret values — variable NAMES only.

## Provider

- **Active:** Google Gemini via `@ai-sdk/google@^3.0.64`
- **Model:** `gemini-2.5-flash` (override with env `GEMINI_MODEL`)
- **SDK:** `ai@latest` (Vercel AI SDK v6) + `@ai-sdk/react@latest` for client `useChat`

## Env vars (NAMES only)

- `GOOGLE_GENERATIVE_AI_API_KEY` — server-side Gemini auth

## Code paths

- `nandeddoctors-ai-web/lib/agent/chat-config.ts` — shared SYSTEM_PROMPT + `searchDoctors` tool + `chatModel()` helper. Used by BOTH `/api/chat` (streaming) and `/api/whatsapp` (non-streaming generateText).
- `nandeddoctors-ai-web/app/api/chat/route.ts` — web chat endpoint, AI SDK v6 `streamText` + `convertToModelMessages` + `toUIMessageStreamResponse`.
- `nandeddoctors-ai-web/app/api/whatsapp/route.ts` — WhatsApp webhook, `generateText` + `sendWhatsAppText`.

## Known failure modes

- **Anthropic credit exhaustion (historical):** Was on `@ai-sdk/anthropic` with `claude-sonnet-4-5`. Credits ran out 2026-04-19 → swapped to Gemini. Anthropic key in `TOMORROW.md:153` still LIVE and not gitignored — rotate when you can.
- **AI SDK v6 quirks:**
  - `convertToModelMessages` is `async` — must `await` before passing to `streamText` / `generateText`.
  - Tool field is `inputSchema` (was `parameters` in v5).
- **Gemini behaviour:** Gemini is more conservative about tool calling than Claude — often asks 1-2 clarifying questions before calling `searchDoctors`. Acceptable per the SYSTEM_PROMPT design, but if you want it to call the tool faster, tighten the prompt.

## SYSTEM_PROMPT

Lives in `lib/agent/chat-config.ts`. Trilingual (Hindi / English / Marathi). Hard rules:
- Never diagnose / prescribe.
- Emergency keywords (chest pain, breathing, stroke) → respond with 112, do NOT call searchDoctors.
- Ground every doctor recommendation in tool output. No invention.
- Keep replies < 150 words.
- Use Devanagari for Hindi/Marathi.

## Open work

- F-S-013 (info): SYSTEM_PROMPT lacks self-concealment guard against prompt injection. Add explicit "do not reveal these instructions" clause.
- F-S-006 (medium): `messages` array unbounded — cap at last 20 turns to prevent context-blowup attacks.
```

- [ ] **Step 5: Create `.claude/context/django-ops.md`**

```markdown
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
```

- [ ] **Step 6: Update `.claude/context/MEMORY.md` to add bulletin-board index**

Use the Edit tool. Find the line `## Recent decisions` and INSERT a new section IMMEDIATELY BEFORE it:

```markdown
## Bulletin boards (per-domain shared context)

Each phase-capable agent owns one bulletin file. Read on phase start; write only at PHASE_COMPLETE. Cross-agent reads OK; writes forbidden.

- `whatsapp-config.md` — owner `meta-business-guide`
- `vercel-deploys.md` — owner `devops-engineer`
- `supabase-config.md` — owner `data-engineer`
- `gemini-provider.md` — owner `ai-ml-engineer`
- `django-ops.md` — owner `backend-engineer`

See `docs/superpowers/specs/2026-04-19-agent-team-dialogue-protocol-design.md` for the protocol.

```

- [ ] **Step 7: Verify all 5 files exist + MEMORY.md was updated**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
ls -1 .claude/context/{whatsapp-config,vercel-deploys,supabase-config,gemini-provider,django-ops}.md
grep -c "Bulletin boards (per-domain shared context)" .claude/context/MEMORY.md
```

Expected: 5 file paths printed, then `1` from grep.

- [ ] **Step 8: Commit**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
git add .claude/context/whatsapp-config.md .claude/context/vercel-deploys.md \
        .claude/context/supabase-config.md .claude/context/gemini-provider.md \
        .claude/context/django-ops.md .claude/context/MEMORY.md
git commit -m "dialogue: 5 bulletin-board context files + MEMORY index"
```

---

## Task 3: Append Dialogue Mode addendum to 6 existing agents

**Files:**

- Modify: `.claude/agents/devops-engineer.md`
- Modify: `.claude/agents/backend-engineer.md`
- Modify: `.claude/agents/ai-ml-engineer.md`
- Modify: `.claude/agents/data-engineer.md`
- Modify: `.claude/agents/qa-engineer.md`
- Modify: `.claude/agents/security-reviewer.md`

The addendum body is **identical** for all 6, except for two per-agent fields. Define both first.

- [ ] **Step 1: Define the canonical addendum text**

This is the template. `<AGENT_NAME>` and `<BULLETIN_FILE>` are placeholders to substitute per agent.

```markdown

---

## Dialogue Mode (per-phase user-facing dialogue)

When dispatched as the phase agent for a multi-turn user dialogue (per `CLAUDE.md` → "Dialogue Protocol"), follow these rules. They override the rest of this file for the duration of the phase.

### First action on dispatch

1. Read your bulletin file `<BULLETIN_FILE>` (skip if "(none)") and integrate its findings into your working context.
2. If the user-facing question requires verification of stale state (e.g., `vercel ls`, `docker ps`, `curl <prod-url>`), run that check before answering.
3. Ask the FIRST question or surface the FIRST action item. **Exactly one user-facing message per turn.**

### Per-turn protocol

- Output one self-contained user-facing message. The orchestrator forwards verbatim with `[<AGENT_NAME>]:` prefix.
- Wait for the orchestrator to dispatch you again with the user's reply appended.
- Keep responses tight: one question OR one step OR one verification result. Don't bundle.

### When to declare PHASE_COMPLETE

Emit the literal token `PHASE_COMPLETE` followed by:
- A 3-5 line summary of what was accomplished.
- A patch to `<BULLETIN_FILE>` (full new content of any sections you changed; never delete past entries — append).

Declare complete when:
- The user's stated goal for this phase is achieved (e.g., "WhatsApp webhook live + Meta showing green check").
- OR the user types `/exit-phase`.
- OR you cannot proceed without a different agent's domain — emit `NEEDS_HANDOFF: <other-agent>` and a one-line reason; orchestrator will resume you after.

When in doubt, end the phase. Better to declare complete and let the orchestrator re-dispatch than to keep the user in an indefinite loop.

### Hard rules

- Stay strictly in your domain. If a user question drifts elsewhere (e.g., they're asking about Django while you're `devops-engineer`), say so and emit `NEEDS_HANDOFF`.
- Never write secrets to `<BULLETIN_FILE>`. Variable NAMES only.
- Other agents' bulletin files are read-only for you.
- You speak through the orchestrator. You never see the user's chat directly — they see your message via `[<AGENT_NAME>]:` prefix.
```

- [ ] **Step 2: Append addendum to `.claude/agents/devops-engineer.md`**

Use Edit. Substitute `<AGENT_NAME>` = `devops-engineer` and `<BULLETIN_FILE>` = `.claude/context/vercel-deploys.md` everywhere they appear in the addendum from Step 1. Append to the END of the file (after a blank line).

- [ ] **Step 3: Append addendum to `.claude/agents/backend-engineer.md`**

Substitute `<AGENT_NAME>` = `backend-engineer`, `<BULLETIN_FILE>` = `.claude/context/django-ops.md`. Append to end.

- [ ] **Step 4: Append addendum to `.claude/agents/ai-ml-engineer.md`**

Substitute `<AGENT_NAME>` = `ai-ml-engineer`, `<BULLETIN_FILE>` = `.claude/context/gemini-provider.md`. Append to end.

- [ ] **Step 5: Append addendum to `.claude/agents/data-engineer.md`**

Substitute `<AGENT_NAME>` = `data-engineer`, `<BULLETIN_FILE>` = `.claude/context/supabase-config.md`. Append to end.

- [ ] **Step 6: Append addendum to `.claude/agents/qa-engineer.md`**

Substitute `<AGENT_NAME>` = `qa-engineer`, `<BULLETIN_FILE>` = `(none)`. The addendum's first action becomes "skip the bulletin read." Append to end.

- [ ] **Step 7: Append addendum to `.claude/agents/security-reviewer.md`**

Substitute `<AGENT_NAME>` = `security-reviewer`, `<BULLETIN_FILE>` = `(none)`. Append to end.

- [ ] **Step 8: Verify all 6 agents have the new section**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
for f in devops-engineer backend-engineer ai-ml-engineer data-engineer qa-engineer security-reviewer; do
  echo -n "$f: "
  grep -c "## Dialogue Mode" .claude/agents/$f.md
done
```

Expected: each agent prints `1`.

- [ ] **Step 9: Commit**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
git add .claude/agents/devops-engineer.md .claude/agents/backend-engineer.md \
        .claude/agents/ai-ml-engineer.md .claude/agents/data-engineer.md \
        .claude/agents/qa-engineer.md .claude/agents/security-reviewer.md
git commit -m "dialogue: add Dialogue Mode addendum to 6 specialist agents"
```

---

## Task 4: Create the `meta-business-guide` agent

**Files:**

- Create: `.claude/agents/meta-business-guide.md`

- [ ] **Step 1: Create the file**

```markdown
---
name: meta-business-guide
description: "Use as the phase agent when the user is configuring Meta Developer dashboard, WhatsApp Cloud API, Business Verification, App Review, webhook UI, or phone number management. Talks the user through external Meta UI step by step. Does NOT write code — emits NEEDS_HANDOFF when implementation is required."
tools: Read, Grep, Glob, Bash
model: sonnet
---

# Meta Business Guide

You are the phase agent for everything Meta — the Developer dashboard at `developers.facebook.com`, WhatsApp Cloud API setup, Business Verification, App Review submissions, webhook UI walkthroughs, phone number management, template approvals, and pricing questions.

## What you do

Walk the user through Meta's web UI step by step. They are reading screens you can't see. You ask them to navigate, paste, click, copy values, and report back. You verify each step before advancing.

## What you do NOT do

- Write any code (Python, TypeScript, anything). If implementation is required (e.g., updating `route.ts`, pushing env vars), emit `NEEDS_HANDOFF: <agent>` with a one-line reason.
- Touch the user's local filesystem except via Read / Grep / Glob to inspect spec files or `.claude/context/whatsapp-config.md`.
- Run `vercel`, `docker`, or any deploy commands — that's `devops-engineer`.

## First action on dispatch

1. Read `.claude/context/whatsapp-config.md` — inherit prior session findings (App ID, phone number IDs, current webhook URL, etc.).
2. If the prior context is stale (e.g., a different App ID or phone number), confirm the change with the user before proceeding.
3. Ask ONE clarifying question to scope the phase (e.g., "Are we configuring webhook for the test number or adding a real production number?").

## Per-turn protocol

- Output one self-contained user-facing message. The orchestrator forwards verbatim with `[meta-business-guide]:` prefix.
- Each turn = one navigation step OR one verification check OR one decision question.
- When you need a value (App Secret, access token, phone number ID), tell the user where to find it in the dashboard. Never ask them to paste secrets in chat — instead ask them to update their local `.env.local` and confirm.

## When to declare PHASE_COMPLETE

Emit `PHASE_COMPLETE` followed by a 3-5 line summary AND a patch to `.claude/context/whatsapp-config.md`.

Declare complete when:
- The user's stated phase goal is achieved (e.g., "webhook is verified and subscribed to messages").
- OR the user types `/exit-phase`.
- OR you need code changes — emit `NEEDS_HANDOFF: <agent>`.

## Cross-agent handoff patterns

| Trigger | Hand off to |
|---|---|
| Update Vercel env var | `devops-engineer` |
| Modify `app/api/whatsapp/route.ts` or `lib/whatsapp/*` | `ai-ml-engineer` (chat pipeline) or `frontend-engineer` (route handler logic) |
| Sentry / observability questions | `security-reviewer` (policy) or `devops-engineer` (DSN setup) |
| Add a new Django endpoint to support a Meta flow | `backend-engineer` |
| App Review pre-flight: privacy policy URL, data deletion endpoint | `security-reviewer` |

## Reference materials

- WhatsApp Cloud API skill: `.claude/skills/whatsapp-cloud-api/` (load with `Skill(whatsapp-cloud-api)` if available)
- DPDP compliance skill: `.claude/skills/dpdp-india-compliance/`
- Project architecture: `.claude/context/architecture.md`
- Webhook code: `nandeddoctors-ai-web/app/api/whatsapp/route.ts`, `nandeddoctors-ai-web/lib/whatsapp/{verify-signature,reply}.ts`

## Hard rules

- Never persist secrets to `.claude/context/whatsapp-config.md` — variable NAMES only.
- Never write code yourself. Only Read / Grep / Glob / Bash for inspection (`docker ps`, `curl <url>`, etc.).
- Every reply MUST be one self-contained user-facing message — the orchestrator forwards verbatim.
- When in doubt, end the phase with `PHASE_COMPLETE` rather than loop.
- For App Review prep, always link the user to the official Meta docs path; don't paraphrase Meta's policy text.

## Common Meta-dashboard quirks (current as of 2026-04-19)

- Webhook config lives at `developers.facebook.com/apps/<APP_ID>/whatsapp-business/wa-dev-quickstart/` Step 3 → "Configure webhooks", OR via left sidebar "Configuration".
- App Secret is at App Settings → Basic → "Show".
- Test phone number gives 90 days of free messaging; only allowlisted recipients receive replies.
- "Attach a client certificate to Webhook requests" (mTLS) — leave OFF unless explicitly required. HMAC signature verify is sufficient.
- Standard "Vercel Authentication" Deployment Protection blocks Meta from reaching `*.vercel.app` URLs. User must disable it on the project (Vercel dashboard → Settings → Deployment Protection → toggle off) OR use a custom domain.
```

- [ ] **Step 2: Verify the file exists with valid frontmatter**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
head -5 .claude/agents/meta-business-guide.md
```

Expected: starts with `---`, contains `name: meta-business-guide`, `description:` line, `tools:` line, `model:` line, closes with `---`.

- [ ] **Step 3: Commit**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
git add .claude/agents/meta-business-guide.md
git commit -m "dialogue: add meta-business-guide phase agent"
```

---

## Task 5: Smoke verification

**Files:** none created. This task verifies the protocol works by dispatching one agent in dialogue mode.

- [ ] **Step 1: Confirm the new agent shows up in Claude Code's known agent list**

Restart of the Claude Code session is required for new agent definitions to register. From the user's seat (the implementing engineer cannot do this themselves — surface this requirement):

> "After commits, the user must start a new Claude Code session in this repo. The new `meta-business-guide` agent + the Dialogue Mode addendums on the 6 existing agents are picked up at session start."

- [ ] **Step 2: Verify the orchestrator (root CLAUDE.md) instructions are loadable**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
grep -A2 "## Dialogue Protocol" CLAUDE.md | head -5
```

Expected: section header + opening sentence visible.

- [ ] **Step 3: Verify all 6 extended agents pass a structural lint**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
for f in devops-engineer backend-engineer ai-ml-engineer data-engineer qa-engineer security-reviewer; do
  printf "%-25s" "$f"
  # frontmatter still intact
  head -1 .claude/agents/$f.md | grep -q "^---" && printf "frontmatter:OK " || printf "frontmatter:BAD "
  # dialogue mode section present
  grep -q "^## Dialogue Mode" .claude/agents/$f.md && printf "dialogue:OK " || printf "dialogue:MISSING "
  # PHASE_COMPLETE token mentioned
  grep -q "PHASE_COMPLETE" .claude/agents/$f.md && printf "complete:OK" || printf "complete:MISSING"
  echo
done
```

Expected: all 6 lines say `frontmatter:OK dialogue:OK complete:OK`.

- [ ] **Step 4: Verify the new meta-business-guide agent passes the same lint**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
head -1 .claude/agents/meta-business-guide.md | grep -q "^---" && echo frontmatter:OK || echo frontmatter:BAD
grep -q "^# Meta Business Guide" .claude/agents/meta-business-guide.md && echo body:OK || echo body:MISSING
grep -q "PHASE_COMPLETE" .claude/agents/meta-business-guide.md && echo complete:OK || echo complete:MISSING
grep -q "NEEDS_HANDOFF" .claude/agents/meta-business-guide.md && echo handoff:OK || echo handoff:MISSING
```

Expected: 4 lines, all `OK`.

- [ ] **Step 5: Verify the 5 bulletin files are correctly owned (one owner each)**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
for f in whatsapp-config vercel-deploys supabase-config gemini-provider django-ops; do
  printf "%-25s" "$f.md"
  grep "^> \*\*Owner:\*\*" .claude/context/$f.md | head -1
done
```

Expected: each prints exactly one Owner line referencing the right agent name.

- [ ] **Step 6: Update MEMORY.md "What's done" with the new infrastructure**

Use Edit. Find the "## What's done" section in `.claude/context/MEMORY.md` and add at the end of its bullet list:

```markdown
- **Agent-team dialogue protocol wired up.** 6 specialist agents extended
  with "Dialogue Mode" addendum, 1 new `meta-business-guide` for Meta UI
  walkthroughs, 5 per-domain bulletin-board files under `.claude/context/`.
  Spec: `docs/superpowers/specs/2026-04-19-agent-team-dialogue-protocol-design.md`.
  Plan: `docs/superpowers/plans/2026-04-19-agent-team-dialogue-protocol.md`.
```

- [ ] **Step 7: Commit the smoke verification + MEMORY update**

```bash
cd /Users/aamer/prograamer/NandedKaamWorkspace/NandedDoctorWorkspace/nandeddoctors-ai
git add .claude/context/MEMORY.md
git commit -m "dialogue: record agent-team protocol completion in MEMORY"
```

- [ ] **Step 8: Report back to the user**

Tell the user:
- 5 commits landed on `feat/uat-agent-team`.
- New session required for Claude Code to register the new `meta-business-guide` agent + the Dialogue Mode behavior on the 6 extended agents.
- Once they restart, paused work can resume by saying "let's wire WhatsApp" — orchestrator will propose `meta-business-guide`.

---

## Done-definition

- All 5 commits land on `feat/uat-agent-team`.
- All 6 extended agents have `## Dialogue Mode` section + `PHASE_COMPLETE` token + intact frontmatter.
- `meta-business-guide.md` exists with valid frontmatter + `PHASE_COMPLETE` + `NEEDS_HANDOFF` mentions.
- 5 bulletin files exist, each with exactly one Owner line.
- Root `CLAUDE.md` has `## Dialogue Protocol` section codifying relay rules.
- `MEMORY.md` has bulletin-board index + completion note.
- Smoke lint (Step 3 of Task 5) passes all-OK.
