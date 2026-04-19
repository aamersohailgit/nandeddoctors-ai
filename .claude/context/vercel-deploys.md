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
