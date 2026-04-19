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
