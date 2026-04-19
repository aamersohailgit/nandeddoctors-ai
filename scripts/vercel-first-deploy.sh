#!/usr/bin/env bash
# Vercel first-time deploy for Nanded Doctors AI.
#
# Run this ONCE from the repo root. It:
#   1. Links both apps to Vercel projects (creates them if missing)
#   2. Pushes all required env vars to the `preview` environment from your
#      local .env files — values are piped in, never echoed or logged
#   3. Triggers a preview deploy of each app and prints the URLs
#
# Safe to re-run: `vercel link` is idempotent if the project already exists,
# and `vercel env add` will fail non-fatally if a key already exists (we
# catch that and move on).
#
# Prereqs:
#   - vercel CLI installed and `vercel whoami` prints your username
#   - nandeddoctors-ai-web/.env.local has real values
#   - nandeddoctors-ai-backend/.env.dev has real values (local Supabase URL
#     is fine for the first preview; swap for a cloud DB before real UAT)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB="$ROOT/nandeddoctors-ai-web"
API="$ROOT/nandeddoctors-ai-backend"

require_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "missing: $1" >&2; exit 1; }; }
require_cmd vercel

echo "==> whoami: $(vercel whoami)"

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

# push_env <env_file> <vercel_env> <KEY1> <KEY2> …
# Reads each KEY from env_file and sends it to `vercel env add KEY vercel_env`.
# Values never touch stdout. Duplicates are silently skipped.
push_env() {
  local file="$1" venv="$2"; shift 2
  local key val
  for key in "$@"; do
    val="$(grep -E "^${key}=" "$file" 2>/dev/null | head -1 | cut -d= -f2- || true)"
    if [ -z "$val" ]; then
      echo "   skip $key (not in $file)"
      continue
    fi
    # `vercel env add KEY venv` reads the value from stdin when piped.
    if printf '%s' "$val" | vercel env add "$key" "$venv" --force 2>/dev/null; then
      echo "   set  $key in $venv"
    else
      # Retry without --force for CLI versions that don't support it.
      if printf '%s' "$val" | vercel env add "$key" "$venv" 2>/dev/null; then
        echo "   set  $key in $venv"
      else
        echo "   keep $key in $venv (likely already set)"
      fi
    fi
  done
}

# ---------------------------------------------------------------------------
# 1. Web app
# ---------------------------------------------------------------------------

echo ""
echo "==> linking web project…"
cd "$WEB"
vercel link --yes --project nandeddoctors-ai-web >/dev/null

echo "==> pushing web env vars to preview…"
push_env "$WEB/.env.local" preview \
  GOOGLE_GENERATIVE_AI_API_KEY \
  NEXT_PUBLIC_SUPABASE_URL \
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY \
  WHATSAPP_PHONE_NUMBER_ID \
  WHATSAPP_BUSINESS_ACCOUNT_ID \
  WHATSAPP_TOKEN \
  WHATSAPP_VERIFY_TOKEN \
  WHATSAPP_APP_SECRET

# DJANGO_API_URL is set AFTER the backend preview URL is known — see below.

echo "==> deploying web preview…"
WEB_URL="$(vercel deploy --yes 2>&1 | tail -1)"
echo "   web preview: $WEB_URL"

# ---------------------------------------------------------------------------
# 2. Backend app
# ---------------------------------------------------------------------------

echo ""
echo "==> linking backend project…"
cd "$API"
vercel link --yes --project nandeddoctors-ai-backend >/dev/null

echo "==> pushing backend env vars to preview…"
push_env "$API/.env.dev" preview \
  DATABASE_URL \
  SECRET_KEY \
  SUPABASE_URL \
  SUPABASE_ANON_KEY \
  SUPABASE_SERVICE_ROLE_KEY \
  DJANGO_ALLOWED_HOSTS \
  CORS_ALLOWED_ORIGINS

# Hard-coded for preview (overrideable later in dashboard):
printf '%s' "uat" | vercel env add DJANGO_ENV preview --force 2>/dev/null || true
printf '%s' "False" | vercel env add DJANGO_DEBUG preview --force 2>/dev/null || true

echo "==> deploying backend preview…"
API_URL="$(vercel deploy --yes 2>&1 | tail -1)"
echo "   backend preview: $API_URL"

# ---------------------------------------------------------------------------
# 3. Wire the web app at the backend preview URL
# ---------------------------------------------------------------------------

cd "$WEB"
echo ""
echo "==> wiring web DJANGO_API_URL to backend preview URL…"
printf '%s' "$API_URL" | vercel env add DJANGO_API_URL preview --force 2>/dev/null || true

echo "==> redeploying web so it picks up the new DJANGO_API_URL…"
WEB_URL="$(vercel deploy --yes 2>&1 | tail -1)"

# ---------------------------------------------------------------------------
# 4. Summary
# ---------------------------------------------------------------------------

cat <<EOF

================================================================
 Preview deploys complete.

   Web         : $WEB_URL
   Backend API : $API_URL

 Next steps:
   1. Open the web URL, run a Hindi chat query, confirm Gemini replies.
   2. Point Meta WhatsApp webhook at:  ${WEB_URL}/api/whatsapp
      - Verify token: the value of WHATSAPP_VERIFY_TOKEN in your .env.local
      - Subscribe the webhook to the 'messages' field.
   3. Send a message from a test WhatsApp device to your business number;
      you should get a Gemini-backed reply within ~10s.

 To promote to production later:  vercel deploy --prod  (in each app dir)
================================================================
EOF
