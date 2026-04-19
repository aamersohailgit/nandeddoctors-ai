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
