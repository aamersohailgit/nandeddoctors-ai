# Vercel deploy — dev / UAT / prod for the two apps

**TL;DR:** every git push to a branch → Vercel builds a public HTTPS preview URL in ~60 s. Merge to `master` → that same build gets promoted to production. No ngrok, no tunnels. Meta can talk to it directly.

## The environment model

| Stage | Git branch | Vercel env | URL shape | Meta webhook target |
|---|---|---|---|---|
| **dev** | any feature branch | `preview` | `https://nandeddoctors-ai-web-git-<branch>-<team>.vercel.app` | only if actively testing |
| **UAT** | `feat/uat-agent-team` or a dedicated `uat` branch | `preview` | same shape | yes — for end-to-end Meta tests before merge |
| **prod** | `master` | `production` | `https://nandeddoctors.ai` (custom) or `https://<project>.vercel.app` | yes — real patient traffic |

Vercel only ships two real environments (preview + production). "UAT" is a convention — a specific branch (`uat`) pinned to a Meta test number while `master` drives production.

## Monorepo layout

Two Vercel projects, each pointing at a subdirectory:

| Vercel project | Root directory | Framework |
|---|---|---|
| `nandeddoctors-ai-web` | `nandeddoctors-ai-web` | Next.js (auto-detected) |
| `nandeddoctors-ai-backend` | `nandeddoctors-ai-backend` | Other — Python / `vercel.json` in the dir |

Each gets its own deploy history + env vars + domains.

## One-time setup (per project)

### 1. Connect the GitHub repo

Vercel Dashboard → Add New… → Project → Import Git Repository → select the repo. **Set Root Directory** to the right subdir (`nandeddoctors-ai-web` OR `nandeddoctors-ai-backend`) — this is the single most common source of failed deploys.

### 2. Set env vars (per env — preview vs production)

Use `vercel env add` locally, or do it in the dashboard:

**Web project (`nandeddoctors-ai-web`) — Preview + Production:**

```
GOOGLE_GENERATIVE_AI_API_KEY     # Gemini — separate key per env if you want quota isolation
DJANGO_API_URL                   # https URL of the deployed Django backend (no NEXT_PUBLIC_ prefix)
NEXT_PUBLIC_SUPABASE_URL
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
WHATSAPP_PHONE_NUMBER_ID
WHATSAPP_TOKEN
WHATSAPP_VERIFY_TOKEN            # can differ per env — Meta accepts any string
WHATSAPP_APP_SECRET
SENTRY_DSN                       # once Sentry is wired
NEXT_PUBLIC_SENTRY_DSN
```

**Backend project (`nandeddoctors-ai-backend`) — Preview + Production:**

```
DJANGO_ENV=uat      # preview
DJANGO_ENV=prod     # production
SECRET_KEY          # python -c 'import secrets; print(secrets.token_urlsafe(50))' per env
DATABASE_URL        # Supabase pooler URL for the UAT or prod project (port 6543)
DJANGO_DEBUG=False  # ALWAYS False on Vercel
DJANGO_ALLOWED_HOSTS=.vercel.app,api.nandeddoctors.ai   # narrow this before launch
CORS_ALLOWED_ORIGINS=https://nandeddoctors-ai-web-<project>.vercel.app,https://nandeddoctors.ai
SENTRY_DSN
```

### 3. Run `vercel link` once per project root

```bash
cd nandeddoctors-ai-web
vercel link     # pick the existing project
cd ../nandeddoctors-ai-backend
vercel link
```

That writes `.vercel/project.json` (gitignored) so subsequent `vercel deploy` commands know which project to target.

## Daily loop

- Push any branch → Vercel preview URL appears as a GitHub check within 60 s
- Copy the preview URL
- Meta Business UI → WhatsApp → Configuration → set webhook URL to `${PREVIEW_URL}/api/whatsapp` (if testing WhatsApp changes on that branch)
- Run the `uat-whatsapp-tester` subagent with `{base_url: "<preview_url>", channel: "preview"}`
- Merge → `master` deploys to production

## Recommended alternatives (and why we didn't pick them)

- **ngrok / cloudflared tunnels** — fine for one-off local hacking, but the URL changes every restart, it's not a long-lived target for Meta, and it complicates the "preview per PR" workflow. Avoid for any env Meta has to hit repeatedly.
- **Vercel Sandbox** — ephemeral microVM; great for agent-run code, not for serving webhooks.
- **Fly.io / Railway** — capable alternatives but they'd be a second platform to manage. Vercel covers both apps.

## Meta-specific gotchas

1. Meta retries a webhook if it doesn't get HTTP 200 in ≤20 s. Our handler responds fast (logs, 200, then processes — actually we do it inline; move to a queue when volume picks up).
2. Meta's signature uses the **raw** request body, not the parsed JSON. We already do `const rawBody = await req.text()`; keep it that way.
3. `WHATSAPP_VERIFY_TOKEN` can be any string — we generate per-env values so a leaked preview token can't verify production.
4. `x-hub-signature-256` uses `WHATSAPP_APP_SECRET`, which is the **App Secret** (Facebook Developer → App Settings), NOT the access token.

## Production launch checklist

- [ ] All three HIGH security findings closed (F-S-004 MFA, F-S-008 Sentry+PII, F-S-010 DPDP)
- [ ] Real Anthropic key rotated (unused now but still live per UAT report F-S-001)
- [ ] `DJANGO_ALLOWED_HOSTS` narrowed to the real production domain(s)
- [ ] `CORS_ALLOWED_ORIGINS` narrowed to the real web origin
- [ ] Sentry DSNs populated for production
- [ ] Rate limiting in front of `/api/chat` (F-S-005 — still open)
- [ ] Meta webhook pointed at production URL
- [ ] `uat-whatsapp-tester` green against the production URL

## Quick commands

```bash
# Deploy the current web branch as a preview
cd nandeddoctors-ai-web && vercel deploy

# Deploy to production (after merge to master)
cd nandeddoctors-ai-web && vercel deploy --prod

# List env vars in a given environment
vercel env ls production
vercel env ls preview

# Pull preview env vars into .env.local for local dev mirroring
vercel env pull .env.local.vercel
```
