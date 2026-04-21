# Handoff Log

Append-only log of agent-to-agent handoffs. Keeps the next session oriented
without forcing a full re-read of everything.

## Entry format

```
## YYYY-MM-DD HH:MM — <from-agent> → <to-agent>
**Context:** <1-2 sentences: what was being worked on>
**Done:** <bullet list>
**Open:** <bullet list of unfinished items or questions>
**Files touched:** <paths>
**Next suggested action:** <one sentence>
```

Keep each entry under 15 lines. Prune entries older than 30 days once the
work is superseded.

---

## 2026-04-19 06:30 — session → next
**Context:** Smoke-test of the overnight MVP chat flow. Two bugs blocked Hindi → doctor recommendation.
**Done:**
- `app/api/chat/route.ts`: `convertToModelMessages` is async in current AI SDK v6 — now awaited. Also renamed tool `parameters` → `inputSchema` (v6 naming).
- `docker-compose.yml`: added `DJANGO_API_URL=http://backend:8000` so server-side tool calls reach the backend container (client still uses `NEXT_PUBLIC_DJANGO_API_URL=http://localhost:8000`). Route reads server var first.
- `apps/directory/views.py` `DoctorViewSet.search`: tokenize `q` on whitespace; AND tokens; fallback to OR if AND returns zero. Fixes multi-word queries like "severe headache neurology".
**Verified:** Hindi query "मुझे तीन दिनों से सिर में बहुत तेज दर्द है" → agent calls searchDoctors → returns Dr. Suresh Iyer → reply in Devanagari with booking + emergency guidance.
**Open:** Chat transcript persistence next (per user preference order). 5 policy lint warnings in route.ts (Gateway/OIDC) deliberately ignored for local dev.
**Files touched:** `nandeddoctors-ai-web/app/api/chat/route.ts`, `docker-compose.yml`, `nandeddoctors-ai-backend/apps/directory/views.py`.

## 2026-04-18 17:40 — scaffolding-agent → solution-architect
**Context:** Initial `.claude/` control center set up for the monorepo.
**Done:**
- Created `.claude/` with agents, skills, commands, hooks, context files.
- Wrote root `CLAUDE.md` and `.gitignore`.
- Hooks made executable.
**Open:**
- Django backend not yet scaffolded (separate subagent).
- Embeddings provider decision pending (see `MEMORY.md`).
- No CI yet.
**Files touched:** `.claude/**/*`, `CLAUDE.md`, `.gitignore`.
**Next suggested action:** Run `/context-refresh`, then have the
solution-architect plan Day 1 chat endpoint and dispatch to backend-engineer
for Django scaffold.

## 2026-04-20 22:45 — solution-architect (autonomous three-env correction)
**Context:** Three-environment model corrected. UAT was wrongly pointing at Supabase Cloud (prod). All file changes executed directly by solution-architect in auto mode.
**Done:**
- ADR: `docs/superpowers/specs/2026-04-20-three-env-model-design.md`
- Plan: `docs/superpowers/plans/2026-04-20-three-env-model.md`
- `docker-compose.yml`: `postgres-uat` (54333) + `backend-uat` (8001) under `--profile backend-uat`
- `.env.uat.template`: rewritten — LOCAL postgres `:54333`, not cloud
- `.env.prod.template`: new file — Supabase Cloud `ofcnwqnjaqfkseqyhbve`
- `scripts/uat-refresh.sh` + `scripts/uat-scrub.sql`: prod snapshot + DPDP PII scrub
- `CLAUDE.md` (root + backend): corrected three-env table
- Bulletin files updated: `django-ops.md`, `supabase-config.md`, `vercel-deploys.md`
- `MEMORY.md`: updated
**Open:**
- Task 4 BLOCKED on user confirmation: `vercel env rm DJANGO_ENV production` + `vercel env add DJANGO_ENV production --value prod` on `nandeddoctors-ai-backend` Vercel project. Commands documented in `vercel-deploys.md`. Do NOT execute without explicit user OK.
**Files touched:** `docker-compose.yml`, `nandeddoctors-ai-backend/.env.uat.template`, `nandeddoctors-ai-backend/.env.prod.template`, `scripts/uat-refresh.sh`, `scripts/uat-scrub.sql`, `CLAUDE.md`, `nandeddoctors-ai-backend/CLAUDE.md`, `.claude/context/{MEMORY,django-ops,supabase-config,vercel-deploys}.md`, `docs/superpowers/specs/2026-04-20-three-env-model-design.md`, `docs/superpowers/plans/2026-04-20-three-env-model.md`
**Next suggested action:** User confirms the Vercel env rename (exact commands in `vercel-deploys.md`), then devops-engineer executes Task 4 and redeploys.

## 2026-04-19 19:10 — solution-architect → backend-engineer → operator
**Context:** B2B lead-gen pipeline built autonomously (Motion A). Targets Nanded-district doctors with weak digital presence for subdomain-sales outreach. Motion B (Meta Lead Ads) deferred.
**Done:**
- Design spec: `docs/superpowers/specs/2026-04-19-lead-gen-pipeline-design.md`
- Plan (22 TDD tasks): `docs/superpowers/plans/2026-04-19-lead-gen-pipeline.md`
- New Django app `apps/leads/` — 6 models, migration, admin registration
- 4 external-API clients (Tavily, Exa, Firecrawl, Apify) with caching + rate limiting
- Pipeline modules: normalize, dedup, scoring, report, extract
- 6 management commands: `census_run`, `presence_run`, `contact_run`, `score_run`, `report_run`, `leads_erase`
- 5 Claude Code sub-agents in `.claude/agents/lead-*.md` + `digital-presence-agent.md` + `contact-enrichment-agent.md` + `market-report-agent.md`
- `/run-lead-pipeline [census|presence|contact|score|report|all]` slash command
- 54 unit + integration tests, all passing (`pytest apps/leads/tests`)
- Tests use SQLite via `pytest.ini` DATABASE_URL override (works offline)
**Open:**
- First real run not yet executed — nothing has hit external APIs. Operator should run `python manage.py census_run --taluka=nanded --dry-run` first to sanity-check planned API calls, then drop `--dry-run`.
- Scoring weights in `pipeline/scoring.py` are untuned — revise after first 50 leads have been worked.
- Dedup threshold (88 on rapidfuzz token_set_ratio) is a guess — may need tightening once real data lands.
- Meta Lead Ads (Motion B) deferred to separate spec; prereq is a verified Meta Business Account + approved privacy-policy URL.
- No admin-UI customization yet — leads worked via Supabase Studio or default Django admin.
**Files touched:** `nandeddoctors-ai-backend/apps/leads/**`, `nandeddoctors-ai-backend/config/settings.py`, `nandeddoctors-ai-backend/pyproject.toml`, `nandeddoctors-ai-backend/pytest.ini`, `.claude/agents/lead-*.md` + 2 peers, `.claude/commands/run-lead-pipeline.md`, `docs/superpowers/{specs,plans}/2026-04-19-lead-gen-pipeline*.md`
**Next suggested action:** Operator kicks off `python manage.py census_run --taluka=nanded --dry-run` from `nandeddoctors-ai-backend/`, reviews the planned API call, then runs it for real. After the first live census, invoke `/run-lead-pipeline all --taluka=nanded` to execute the full chain and generate a market report.


## 2026-04-21 09:25 — solution-architect (subagent-driven) → operator
**Context:** Doctor self-serve OTP signup + login shipped autonomously via 21-task TDD plan. Branch `feat/doctor-otp-auth`. 20 backend + e2e implementer subagents (1 per task), all green.
**Done:**
- Spec: `docs/superpowers/specs/2026-04-21-doctor-otp-auth-design.md`
- Plan: `docs/superpowers/plans/2026-04-21-doctor-otp-auth.md`
- Backend: 2 new models (`OtpCode`, `AuthIdentifier`), 6 endpoints under `/api/v1/auth/otp/...`, Resend email + outbound WhatsApp client, admin pending-approval filter + bulk publish
- Web: `/for-doctors` landing, `/for-doctors/{signup,login}` flows (5 pages), header dropdown, draft-status banner on profile editor, OTP Server Actions
- Tests: 139 backend pytest passing, 26 web vitest passing for new code, 2 Playwright e2e passing
**Open / next suggested actions:**
- 2 pre-existing vitest failures in `tests/unit/doctor-card.test.tsx` (unrelated `DoctorCardProps` shape mismatch — flagged by Task 14)
- pytest + pytest-django + respx not in `requirements.txt` (only `pyproject.toml [test]`); they were pip-installed ad-hoc inside the running Docker container during Task 2 and will vanish on rebuild. Either add to `requirements.txt` or build a `test` Docker stage.
- Resend domain DNS verification + Meta `doctor_login_otp` auth-template approval are external prerequisites before prod rollout.
- Vercel env vars to add (production + preview): `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_AUTH_TEMPLATE_NAME`.
- Branch not yet pushed / no PR opened (deferred — operator decides when to ship).
**Files touched:**
- Backend: `nandeddoctors-ai-backend/apps/users/{auth_identifiers,otp_models,otp_utils,otp_delivery,serializers_otp,views_otp,models,urls}.py` + migrations + tests; `apps/engagement/{whatsapp_client.py,tests/}`; `apps/directory/admin.py`; `config/settings.py`; `pyproject.toml`; `requirements.txt`; `.env.{dev,uat,prod}.template`.
- Web (nested git): `lib/utils/identifier.{ts,test.ts}`; `lib/auth/{otp-actions.ts,doctor-session.ts}`; `components/{for-doctors,header,shell}/...`; `app/for-doctors/{page,signup/**,login/**,profile-editor/**}.tsx`; `app/layout.tsx`; `app/globals.css`; `tests/e2e/doctor-{signup,login}.spec.ts`.
**Next suggested action:** Operator runs the full UAT smoke (`/uat-run smoke`), then deploys `feat/doctor-otp-auth` to Vercel preview and walks through `/for-doctors/signup` against the preview URL. Once Resend DNS + WA template are approved, promote to prod.
