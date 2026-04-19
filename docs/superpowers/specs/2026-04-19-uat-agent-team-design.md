# UAT Agent Team — Design

**Date:** 2026-04-19
**Status:** Approved (brainstorming)
**Author:** session via brainstorming skill
**Next step:** implementation plan via writing-plans skill

## Context

The monorepo `nandeddoctors-ai` has a chat-first AI doctor directory that just reached end-to-end green on the happy path (Hindi query → `searchDoctors` tool → grounded doctor recommendation). Outside that single path:

- Zero persistent tests exist (no pytest, vitest, or Playwright suites).
- Several surfaces are scaffolded but unbuilt (chat transcript persistence, appointment booking, auth, WhatsApp webhook, pgvector).
- Eight specialist agents are defined under `.claude/agents/` — none of them currently run test orchestration.

The owner wants a durable **UAT agent team** that can be invoked to:

1. Execute the full test pyramid (unit → integration → system → UAT) as a sequential backbone.
2. Run functional + non-functional categories (smoke, sanity, regression, e2e, exploratory, usability, performance, load, stress, security) as a parallel fan-out once the backbone is green.
3. Produce a single routed report that maps each finding to the specialist agent best suited to fix it.
4. Run one bounded auto-fix pass by dispatching specialists with their routed findings.
5. Stop, summarize, and return control to the owner.

## Scope decisions (recorded from brainstorming)

| Decision | Choice | Rationale |
|---|---|---|
| Artifacts | **Hybrid** — persistent tests for unit/integration/e2e, ephemeral inspectors for exploratory/usability/perf/security | No CI suite exists; we want regression protection for cheap layers and LLM judgment for expensive ones. |
| Autonomy | **Auto-fix, one pass** | Auto mode is active, but one bounded pass keeps blast radius predictable. Unresolved findings escalate to the owner. |
| Run scope | **Built + document the gaps** | Test what works, file `NOT_IMPLEMENTED` findings for what doesn't. Report becomes tomorrow's roadmap. |

## Team roster

### New agents (`.claude/agents/uat-*.md`)

| Agent | Primary responsibility |
|---|---|
| `uat-orchestrator` | Captain. Sequences phases, holds shared state, compiles the report, dispatches the one-pass fix round. Sub-agents never talk to each other — everything funnels through the orchestrator. |
| `uat-unit-runner` | Writes + runs pytest (Django) and vitest (Next.js). Backend + web fan out in parallel sub-dispatch. |
| `uat-integration-runner` | Django `TestCase` with DB, Next.js route-handler tests, cross-service contract checks. Covers integration + system + smoke + sanity. |
| `uat-e2e-runner` | Playwright specs (real browser via MCP). Covers e2e + regression + UAT happy-path scripts. |
| `uat-explorer` | LLM-driven exploratory + usability. Opens pages via Playwright MCP, tries adversarial inputs (injection, huge text, wrong-script Marathi, emergency keywords), logs UX bugs and surprises. |
| `uat-perf-tester` | Performance / load / stress. Hits Django endpoints with `autocannon` (Node, avoids extra toolchain). **Caps Anthropic calls** — measures chat throughput with a mocked LLM to avoid cost burn. |

### Reused existing agents

- `security-reviewer` — runs the security + DPDP + secrets-scan dimension during Phase 2.
- `backend-engineer`, `frontend-engineer`, `ai-ml-engineer`, `data-engineer`, `devops-engineer` — dispatched **only** during Phase 4 auto-fix, each scoped to its routed findings.

## Orchestration flow

```
Phase 0 — Preflight (serial, orchestrator only)
  docker compose ps, supabase status, curl :3000 + :8000 health
  seed sanity: GET /api/v1/directory/doctors/ returns 4 rows
  FAIL here → route to devops-engineer, abort run

Phase 1 — Sequential backbone (hard gate for Phase 2)
  1. uat-unit-runner         (backend + web in parallel sub-dispatch)
  2. uat-integration-runner  (DB + route handlers + cross-service contracts)
  3. uat-integration-runner  (system step: full-stack assertions against
                              live docker compose + Supabase CLI — same agent,
                              different test tag)
  4. UAT happy path          (uat-e2e-runner — 3 canonical scripts: hi / en / mr)

Phase 2 — Parallel fan-out (single message, four Agent calls)
  ├─ uat-e2e-runner     (regression suite)
  ├─ uat-explorer       (exploratory + usability via Playwright MCP)
  ├─ uat-perf-tester    (perf + load + stress, mocked LLM)
  └─ security-reviewer  (security + DPDP + secrets scan)

Phase 3 — Report synthesis
  orchestrator merges JSON payloads → docs/uat/<ts>/report.md + ledger.json

Phase 4 — Auto-fix (one pass, bounded)
  group findings by owner_agent
  dispatch specialists in parallel, each with only their findings
  re-run ONLY the failed test IDs
  record post_fix_status per finding

Phase 5 — Final summary to owner
```

### Hard rules

1. **Phase 1 is a hard gate.** If unit or integration fails, Phase 2 does not start. Exploratory tests against a broken stack produce noise, not signal.
2. **Phase 2 agents get a 10-minute wall-clock budget each** (enforced by prompt, not runtime). Over budget → submit partial, flag as `TIMEOUT`.
3. **No cross-agent chatter.** Every payload goes through the orchestrator. Prevents the spaghetti that kills multi-agent runs.

## Communication protocol

### Shared ledger

`docs/uat/<run-id>/ledger.json` — orchestrator is the only writer. Sub-agents return JSON; the orchestrator validates and merges.

### Sub-agent return schema (strict)

```json
{
  "category": "unit|integration|system|e2e|exploratory|usability|perf|security",
  "status": "pass|fail|partial|timeout|skipped",
  "tests": [
    {"id": "string", "status": "pass|fail", "duration_ms": 123, "location": "path:line"}
  ],
  "findings": [
    {
      "id": "F-001",
      "severity": "critical|high|medium|low|info",
      "kind": "bug|regression|gap|ux|perf|security|not_implemented",
      "description": "string",
      "location": "file:line or URL",
      "owner_agent": "backend-engineer|frontend-engineer|ai-ml-engineer|data-engineer|devops-engineer|security-reviewer|none",
      "suggested_action": "string"
    }
  ]
}
```

## Artifacts

### Persistent (Hybrid, part A)

- `nandeddoctors-ai-backend/apps/*/tests/test_*.py` — pytest + pytest-django (new dep)
- `nandeddoctors-ai-web/tests/unit/**/*.test.ts` — vitest (new dep)
- `nandeddoctors-ai-web/tests/e2e/**/*.spec.ts` — Playwright (new dep)

### Ephemeral (Hybrid, part B)

- `docs/uat/<ts>/report.md` — human-readable index
- `docs/uat/<ts>/ledger.json` — machine-readable, drives the auto-fix pass
- `docs/uat/<ts>/by-category/*.md` — one file per test category

### Test config touched

- `nandeddoctors-ai-backend/pyproject.toml` — pytest + pytest-django section
- `nandeddoctors-ai-web/vitest.config.ts` — new
- `nandeddoctors-ai-web/playwright.config.ts` — new

## Auto-fix bounds

- **Max 1 fix pass.** Anything still failing stays as a finding for the owner to arbitrate.
- **Severity threshold:** only `critical | high | medium` get auto-dispatched. Low/info stay as notes.
- **`kind: not_implemented`** never auto-fixes — it routes into the "future plan" bucket (maps to the roadmap: transcript persistence → booking → pgvector → auth).
- **Fix agents are boxed:** ≤ 5 files edited, scoped prompt containing only their findings.
- **Post-fix verification:** orchestrator re-runs ONLY the failed test IDs, records `post_fix_status` per finding.

## Trigger

New slash command: **`/uat-run [scope]`**

| Scope | What runs |
|---|---|
| (default) | Full run: Phase 0 → 5, including auto-fix |
| `smoke` | Phase 0 + unit + UAT happy path only. ~2 min. |
| `backbone` | Phase 0 + full Phase 1. No parallel fan-out. |
| `no-fix` | Full run, skip Phase 4 auto-fix (report-only). |

## Risks & deliberate cuts

- **LLM cost exposure in perf tests.** Mitigated by mocking Anthropic in the perf runner. If a real-model perf number is needed, owner invokes explicitly.
- **Playwright MCP flakiness.** The exploratory agent may trip on transient network / render issues — these get logged as `severity: low, kind: ux` and don't fail the run.
- **First run will be long.** Bootstrapping pytest + vitest + Playwright means the first `/uat-run` includes dep installs. Expected 10–20 min. Subsequent runs ~5 min.
- **No flaky-test quarantine.** A test that fails intermittently will keep failing the run. Owner can add a flake allow-list later — out of scope for v1.
- **No integration with Vercel Preview deployments.** The team runs against local `docker compose`. Remote UAT gets its own follow-up spec when Vercel deploys land.

## Success criteria

1. `/uat-run smoke` completes in under 3 minutes against a healthy local stack and produces a report with at least one pass per test category covered.
2. A deliberately broken change (e.g. remove `convertToModelMessages` await) is caught by the e2e runner and routed to `ai-ml-engineer` for the auto-fix pass.
3. The report includes at least 4 `NOT_IMPLEMENTED` findings (chat persistence, appointments, auth, WhatsApp) routed to the correct owner agents.
4. No sub-agent edits files outside its scoped allow-list during the fix pass.

## Out of scope

- CI integration (GitHub Actions etc.)
- Flake retry / quarantine
- Cross-browser / mobile-browser e2e
- Production smoke tests against Vercel
- Load-testing with real LLM calls
