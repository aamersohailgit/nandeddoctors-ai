# Lead-Gen Pipeline — Nanded Doctor B2B Outreach

**Date:** 2026-04-19
**Status:** Approved by user (autonomous execution)
**Scope:** Motion A only (outbound lead-gen pipeline). Motion B (Meta Lead Ads) deferred to a separate spec.
**Owner:** solution-architect (routing) → backend-engineer + data-engineer (build) + ai-ml-engineer (agent orchestration)

---

## 1. Problem

The operator wants to sell Nanded Doctor subdomain websites to individual doctors in Nanded district whose current digital presence is weak (no website, no Google Business listing, no online booking). The pitch:

> "You don't have a website, you're not visible on Google, patients can't book you online. We'll put you on nandeddoctors.ai/<your-slug> so patients across Nanded can find and book you."

To execute that pitch, the operator needs:

1. **A census** — how many doctors practice in Nanded district, and what fraction actually lack a website / GMB / bookings? This validates the pitch's core premise with real numbers.
2. **A ranked lead list** — reachable doctors (phone and/or email) in high-intent specialties with the largest presence gap, ordered by fit.
3. **A durable store** — leads live in Supabase so state (contacted, interested, sold, dead) persists across days.

## 2. Non-goals

- **No Meta / Facebook / Instagram ads.** Separate spec, separate motion.
- **No CRM UI.** MVP uses Supabase Studio + optional Django admin later.
- **No auto-outreach.** The pipeline produces a list; humans send the first email/WhatsApp. An `outreach-drafter` agent is listed as optional-future; not built in MVP.
- **No patient-facing changes.** This is pure B2B sales-assist; no impact on the doctor directory or chat product.
- **No guarantees of data completeness.** This is a best-effort scrape; we expect gaps, duplicates, and stale data. The market-report agent quantifies coverage.

## 3. Success criteria

- Census enumerates ≥ 1,500 distinct Nanded-district doctors with at least `full_name` + `specialty` + `locality`.
- ≥ 60% of census rows have a verified phone number written to `contact_signals`.
- A market report lands in `docs/leads/reports/YYYY-MM-DD-nanded-district.md` with: total doctors, % with website, % on GMB, % with bookings, top specialties.
- Top-100 ranked leads are exportable as CSV for manual outreach within one slash-command invocation.
- End-to-end pipeline runs locally from a clean DB in ≤ 4 hours (hard-capped by rate limits, not bugs).

## 4. Architecture

### 4.1 Placement

- **Django app:** `nandeddoctors-ai-backend/apps/leads/` (new) — owns models, migrations, admin registration (minimal), management commands, service clients.
- **Claude Code agents:** five new files under `.claude/agents/lead-*.md` — orchestration layer only; agents invoke Django management commands and reason over their output.
- **Slash command:** `/run-lead-pipeline [census|presence|contact|score|report|all]` — drives the five phases from a single entry point.
- **No web-app changes.** `nandeddoctors-ai-web/` is untouched.

### 4.2 Execution model

All pipeline work runs **locally** via Django management commands, not on Vercel. Reasons:

- Vercel Hobby has a 10s function timeout — incompatible with multi-minute scrapes.
- Apify runs are long-lived webhooks we can poll from a local process; no always-on worker needed.
- Supabase connection string is env-scoped; `DJANGO_ENV=dev|uat` selects which DB receives writes. Pipeline writes by default to local Supabase (`dev`) during development.

The operator kicks off a run with `/run-lead-pipeline` (or directly `python manage.py census_run --district=nanded`). Each command is restartable and idempotent: scrape-cache keys on source URL, so re-runs don't re-hit paid APIs.

### 4.3 Agent decomposition (5 agents)

Each agent is a Claude Code subagent (markdown spec in `.claude/agents/`). Agents coordinate but don't share state directly — they coordinate **through the Supabase tables**. Each agent:

- Reads only from upstream tables.
- Writes only to its own assigned tables.
- Reports progress to stdout + appends a run-row to `leads_pipeline_runs`.

| Agent | Reads | Writes | External APIs |
|---|---|---|---|
| `lead-census-agent` | — | `leads`, `presence_signals` (bootstrap row per source) | Tavily, Exa, Apify (Google Maps + Practo + JustDial actors) |
| `digital-presence-agent` | `leads` | `presence_signals` | Tavily (site existence), Firecrawl (crawl clinic pages), Apify (GMB) |
| `contact-enrichment-agent` | `leads`, `presence_signals` | `contact_signals` | Firecrawl, Apify (Facebook actor), Exa (neural search for "email dr X Nanded") |
| `lead-ranker-agent` | `leads`, `presence_signals`, `contact_signals` | `lead_scores` | — (pure SQL / Python) |
| `market-report-agent` | All tables | File at `docs/leads/reports/<date>-nanded-district.md` | — |

Optional future: `outreach-drafter-agent` — drafts per-lead Hindi/Marathi/English messages. Out of MVP scope.

### 4.4 Data flow

```
[Tavily/Exa/Apify listing scrapers]
       ↓
   lead-census-agent   ─────►  leads (raw rows)
                                 + presence_signals (bootstrap)
       ↓
digital-presence-agent ─────►  presence_signals (enriched per lead)
       ↓
contact-enrichment-agent ───►  contact_signals
       ↓
   lead-ranker-agent   ─────►  lead_scores
       ↓
 market-report-agent   ─────►  docs/leads/reports/<date>.md
```

## 5. Data model

New Django app `apps/leads/` with these models. All models in a single `models.py` for now — split when it grows past ~500 lines.

### 5.1 `Lead`

One row per unique doctor. Dedup key: `(normalized_name, locality)` — with a fuzzy-matcher pass at census-merge time.

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK |
| `full_name` | text | As scraped |
| `normalized_name` | text | Lowercase, stripped titles ("dr.", "prof."), collapsed whitespace — used for dedup |
| `specialty` | text | Free text from source; mapped to `specialty_slug` via `SPECIALTY_MAP` dict |
| `specialty_slug` | text, indexed | Canonical slug (e.g., `dermatologist`) |
| `locality` | text | E.g., "Nanded City", "Degloor" |
| `taluka` | text | One of the 16 Nanded-district talukas (enum-validated) |
| `primary_source` | text | "practo" \| "justdial" \| "google_maps" \| "tavily" \| "exa" \| "manual" |
| `primary_source_url` | text | The listing URL we first saw this doctor on |
| `raw_json` | jsonb | Full scraped payload for forensics |
| `status` | text | "new" \| "contacted" \| "interested" \| "sold" \| "dead" \| "dnd" — default "new" |
| `notes` | text | Free text for the operator |
| `erasure_requested_at` | timestamptz, nullable | DPDP erasure flag |
| `created_at`, `updated_at` | timestamptz | |

Indexes: `specialty_slug`, `taluka`, `status`, GIN on `raw_json` for ad-hoc queries.

### 5.2 `PresenceSignal`

One row per (lead, signal-kind). Enables recomputing `presence_score` without re-scraping.

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK |
| `lead_id` | FK | |
| `kind` | text | "website" \| "gmb" \| "practo" \| "justdial" \| "facebook" \| "instagram" |
| `present` | bool | |
| `url` | text, nullable | |
| `review_count` | int, nullable | |
| `rating` | decimal(2,1), nullable | |
| `booking_available` | bool, nullable | |
| `last_checked_at` | timestamptz | |
| `raw_json` | jsonb | Source payload |

Unique: `(lead_id, kind)` — latest write wins.

### 5.3 `ContactSignal`

Multiple contacts per lead allowed (clinic phone + personal mobile, primary email + alt).

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK |
| `lead_id` | FK | |
| `channel` | text | "phone" \| "email" \| "whatsapp" |
| `value` | text | E.164 for phone, lowercased for email |
| `source` | text | "practo" \| "justdial" \| "clinic_website" \| "facebook" \| "manual" |
| `confidence` | decimal(3,2) | 0.00-1.00. Clinic-website-scraped = 0.9; Practo listing = 0.8; Facebook about-page = 0.6 |
| `last_verified_at` | timestamptz | |

Unique: `(lead_id, channel, value)`.

### 5.4 `LeadScore`

Recomputed fresh by `lead-ranker-agent`. Not appended — upsert on `lead_id`.

| Field | Type | Notes |
|---|---|---|
| `lead_id` | FK, PK | |
| `specialty_weight` | decimal(3,2) | |
| `presence_gap` | decimal(3,2) | |
| `reachability` | decimal(3,2) | |
| `fit_score` | decimal(4,2) | product × 100, for easy sorting |
| `computed_at` | timestamptz | |

### 5.5 `LeadsPipelineRun`

Append-only run log. One row per management-command invocation.

| Field | Type |
|---|---|
| `id` | UUID |
| `phase` | text — one of "census" \| "presence" \| "contact" \| "score" \| "report" |
| `started_at`, `finished_at` | timestamptz |
| `status` | "running" \| "ok" \| "failed" \| "cancelled" |
| `rows_in` | int |
| `rows_written` | int |
| `api_cost_estimate_usd` | decimal(6,2), nullable |
| `error` | text, nullable |
| `command_args_json` | jsonb |

### 5.6 `ScrapeCache`

Cuts repeat external API calls.

| Field | Type |
|---|---|
| `cache_key` | text, PK — `sha256(provider + ':' + url_or_query)` |
| `provider` | "tavily" \| "exa" \| "firecrawl" \| "apify" |
| `payload_json` | jsonb |
| `fetched_at` | timestamptz |
| `ttl_seconds` | int — default 86400 (24h) |

## 6. Scoring

```
specialty_weight:
  1.00: dermatologist, gynecologist, dentist, cosmetic, IVF, plastic_surgeon
  0.90: orthopedic, ent, ophthalmologist, pediatrician, cardiologist
  0.75: general_physician, diabetologist, gastroenterologist
  0.50: psychiatrist, neurologist, urologist
  0.30: (govt-hospital-only / specialty not in list)

presence_gap = 1 - (
  0.40 * has_own_domain_website
  + 0.25 * has_gmb
  + 0.20 * has_booking_capability
  + 0.15 * has_practo_with_more_than_50_reviews
)
# range [0, 1]. Higher = bigger gap = better pitch target.

reachability:
  0.00: no phone and no email
  0.50: phone only
  0.80: email only (rare for Indian doctors)
  1.00: both

fit_score = round(specialty_weight * presence_gap * reachability * 100, 2)
```

Ties broken by (desc) review_count on Practo/GMB (busier practices = better ICP).

## 7. External-API strategy

One client module per provider in `apps/leads/services/`. Each client:

- Reads API key from env (`TAVILY_API_KEY`, `EXA_API_KEY`, `FIRECRAWL_API_KEY`, `APIFY_KEY`).
- Hits `ScrapeCache` first; on hit inside TTL, returns cached payload.
- Respects per-provider rate limit via a simple token bucket (default: 1 req/sec, configurable).
- Logs the request + estimated cost to the current run row.

| Provider | Used for | Cost profile |
|---|---|---|
| **Tavily** | Broad web search ("dermatologist in Nanded"), quick "does this domain exist" check | Free tier ~1,000/mo. Cheap, use liberally. |
| **Exa** | Neural search for hard cases (find email for "Dr. X" in Nanded) | Paid per query; use only when Tavily + Firecrawl fail. |
| **Firecrawl** | Crawl clinic websites once found (extract phone/email from contact pages) | Paid per page. Use sparingly — only on leads that have a website. |
| **Apify** | Google Maps, Practo, JustDial, Facebook scrapers via actors | Paid per compute-unit. **Bulk** source for census phase — one actor run per taluka, not per doctor. |

Cost guard: `--dry-run` flag on every management command shows projected API cost without executing. `--max-spend-usd` flag halts if estimate would exceed budget.

## 8. Compliance (DPDP Act 2023)

This is B2B outreach using doctors' published professional contact info — defensible under "legitimate business purpose" but still constrained.

- **Minimization:** Store only business-context signals. If a scrape surfaces a personal-looking number (e.g., a number from a personal Facebook page not linked to the clinic), mark it `confidence=0.3` and flag `is_personal_candidate=true`; do not use for outreach by default.
- **Erasure:** `Lead.erasure_requested_at` — when set, contact_signals are hard-deleted and lead rows are anonymized (name → "REDACTED", raw_json cleared). Management command `leads_erase --lead-id=<uuid>` handles this.
- **Audit:** Every scrape hits `ScrapeCache` which retains the source URL + timestamp — answers "where did you get my data?"
- **robots.txt respect:** Firecrawl handles this by default. Apify actors vary — prefer actors flagged `respectsRobotsTxt: true`.
- **No re-sale / no chat surface:** Lead data never leaves Django; never queried by the web app; never exposed to the patient-facing chat.

Security review required before any outbound message uses data from this pipeline. See `.claude/context/security.md`.

## 9. Error handling & observability

- **Restartability:** Every phase is idempotent. Re-running `census_run` upserts on `(normalized_name, locality)`; re-running `presence_run` upserts `PresenceSignal` on `(lead_id, kind)`.
- **Partial failures:** If an Apify actor fails mid-run, the phase writes what it has and the next run picks up. `LeadsPipelineRun.status` captures the terminal state.
- **Circuit-breaker:** After 10 consecutive failures from one provider, pause that provider for 10 minutes before retrying.
- **No Sentry integration in MVP** — local-only pipeline. Logs to stdout + `logs/leads-pipeline-<date>.log`.

## 10. Testing

Per `qa-engineer.md` conventions.

- **Unit:** pytest tests for scoring math (fixture: synthetic lead → expected score), normalizer (fixture: messy names → canonical), dedup matcher.
- **Integration:** One end-to-end test against a VCR-recorded fixture of Apify + Tavily responses, producing a deterministic 20-lead output.
- **No real API calls in tests** — all providers mocked. Fixtures live in `apps/leads/tests/fixtures/`.
- **Manual sanity:** `python manage.py census_run --taluka=nanded --dry-run --limit=10` prints the plan without calling APIs.

## 11. Rollout

1. **Day 1:** Scaffold app, models, migration, service-client skeletons (mocked), 5 agent markdown files, slash command. Zero real scrapes. All tests pass.
2. **Day 2:** Wire real Tavily + Apify Google Maps actor → run census on `--taluka=nanded` only (smallest scope). Review output with operator. Tune dedup + specialty mapping.
3. **Day 3:** Wire presence + contact agents. Run on the 100-lead sample. Verify scores.
4. **Day 4:** Expand to full district. Generate first market report. Export top-100 CSV.
5. **Day 5+:** Operator starts outreach. Iterate on scoring based on what actually converts.

## 12. Open questions (deferred, not blocking)

- **Meta Lead Ads (Motion B):** Separate spec once Motion A produces a converting list. Prerequisite: verified Meta Business Account + registered business entity + approved privacy-policy URL.
- **`outreach-drafter-agent`:** Deferred until operator has manually sent ~20 messages and knows which phrases convert.
- **Admin UI:** Deferred until operator outgrows Supabase Studio.
- **Auto-refresh cadence:** Do we re-scrape monthly to catch new doctors / new websites? Decide after first full run.

## 13. Files to be created

```
nandeddoctors-ai-backend/apps/leads/
├── __init__.py
├── apps.py
├── admin.py                                    # minimal registration
├── models.py                                   # all 6 models
├── migrations/
│   └── 0001_initial.py
├── services/
│   ├── __init__.py
│   ├── cache.py                                # ScrapeCache helper
│   ├── rate_limit.py                           # token bucket
│   ├── tavily.py
│   ├── exa.py
│   ├── firecrawl.py
│   └── apify.py
├── pipeline/
│   ├── __init__.py
│   ├── normalize.py                            # name + specialty normalizer
│   ├── dedup.py                                # fuzzy-match merger
│   ├── scoring.py                              # the formula from §6
│   └── report.py                               # markdown report generator
├── management/
│   └── commands/
│       ├── census_run.py
│       ├── presence_run.py
│       ├── contact_run.py
│       ├── score_run.py
│       ├── report_run.py
│       └── leads_erase.py
└── tests/
    ├── fixtures/
    │   ├── apify_google_maps_nanded.json
    │   └── tavily_doctor_queries.json
    ├── test_scoring.py
    ├── test_normalize.py
    ├── test_dedup.py
    └── test_pipeline_e2e.py

.claude/agents/
├── lead-census-agent.md
├── digital-presence-agent.md
├── contact-enrichment-agent.md
├── lead-ranker-agent.md
└── market-report-agent.md

.claude/commands/
└── run-lead-pipeline.md

docs/leads/reports/                             # created on first report_run
```

## 14. Out of scope (explicit)

- Meta / Facebook / Instagram ad campaigns
- WhatsApp Business API outreach automation
- Email-sending infrastructure
- Per-lead personalized message generation
- Patient-facing changes
- Mobile app surface
- Changes to the chat pipeline or doctor directory
