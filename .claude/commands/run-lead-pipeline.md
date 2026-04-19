---
description: Run the lead-gen pipeline end-to-end or a single phase. Usage: /run-lead-pipeline [census|presence|contact|score|report|all]
---

# Run Lead-Gen Pipeline

Orchestrates the five-phase lead-gen pipeline for the Nanded-district B2B outreach workflow. Spec: `docs/superpowers/specs/2026-04-19-lead-gen-pipeline-design.md`.

## Usage

- `/run-lead-pipeline all` — full pipeline (census for every taluka + presence + contact + score + report)
- `/run-lead-pipeline all --taluka=nanded` — scoped to one taluka
- `/run-lead-pipeline census --taluka=<slug>` — just phase 1
- `/run-lead-pipeline presence` — just phase 2
- `/run-lead-pipeline contact` — just phase 3
- `/run-lead-pipeline score` — just phase 4
- `/run-lead-pipeline report` — just phase 5

## What you do

Parse the first arg to pick the phase. Then:

- `census` → dispatch `lead-census-agent` with the provided `--taluka`.
- `presence` → dispatch `digital-presence-agent`.
- `contact` → dispatch `contact-enrichment-agent`.
- `score` → dispatch `lead-ranker-agent`.
- `report` → dispatch `market-report-agent`.
- `all` → run all five in order, stopping on the first failure. If `--taluka` is set, census is scoped to that taluka; the other phases act over the full DB.

After each phase, read the most recent `LeadsPipelineRun` row for that phase and surface `status`, `rows_in`, `rows_written`, `error`.

## Preconditions

- `DJANGO_ENV` is `dev` or `uat` (never `prod` for MVP).
- Local Supabase stack is up (`supabase start`).
- `TAVILY_API_KEY`, `EXA_API_KEY`, `FIRECRAWL_API_KEY`, `APIFY_KEY` are in `nandeddoctors-ai-backend/.env.<env>`.

## Safeguards

- If a phase's last `LeadsPipelineRun` succeeded within 24h, warn and require explicit `--force` to re-run.
- Never run `all` against `DJANGO_ENV=prod`.
