# Port status

Moving server-side work out of `../towncrier-frontend` into this backend, under the rules of [ADR 0004](../decisions/0004-faithful-port-first.md).

## Plan

| # | Step | Status |
|---|---|---|
| 1 | Repos side by side in `towncrier/`, work committed | Done |
| 2 | Backend on Neon `staging` | Done |
| 3 | The nine Supabase tables as Django models | Done |
| 4 | Neon Auth sign-in verified by Django (`GET /api/me`) | Done |
| 5 | Frontend calls the backend (`VITE_API_BASE_URL`, `apiUrl()` in `src/lib/api.ts`) | Done |
| 6 | Port the Vercel functions | Done (see mapping below) |
| 7 | Port data access, one domain at a time: subscribers, story requests, donations, admins, users/tokens/referrals, inbox/outbox, stories | Next |
| 8 | Frontend sign-in on Neon Auth; remove Supabase from the frontend | To do |
| 9 | Deploy: Cloud Run + Vercel env, then repoint external callers (below) | To do |

## Vercel functions → backend endpoints

| Old function | Endpoint | App | Frontend caller |
|---|---|---|---|
| `api/gemini.js` `action=validate` | `POST /api/stories/topic-analysis/` | stories | `analyzeTopicWithGemini` |
| `api/gemini.js` `action=synthesize` | `POST /api/stories/synthesis/` | stories | `synthesizeStoryWithGemini` |
| `api/unsplash.js` | `GET /api/stories/images/` | stories | `searchUnsplashPhotos` |
| `api/resend.js` | `POST /api/emails/` | messaging | `sendEmailWithResend` |
| `api/inbound.js` | `POST /api/webhooks/resend/inbound/` | messaging | Resend webhook |
| `api/paystack-refund.js` | `POST /api/payments/billing-actions/` | payments | admin billing modal |
| `api/og.js` | `GET /api/stories/social-preview/?slug=` | stories | Vercel rewrite for social bots |
| `api/sitemap.js` | `GET /api/sitemap/` | stories | Vercel rewrite for `/sitemap.xml` |

The first six are deleted from the frontend. `api/og.js` and `api/sitemap.js` stay until deploy because production `vercel.json` rewrites still point at them.

### At deploy (step 9)

- Point the `vercel.json` rewrites for bots and `/sitemap.xml` at the backend endpoints above.
- Change the Resend inbound webhook URL to `/api/webhooks/resend/inbound/` on the backend.
- Deploy the backend before (or with) the frontend: the frontend no longer has its own `/api` functions.
- Then delete `api/og.js`, `api/sitemap.js` and the dev-server plugin in `vite.config.ts`.

## Where the remaining frontend logic lives

| Frontend file | What it does | Target app |
|---|---|---|
| `src/lib/supabase.ts` (~50 functions) | all database reads and writes, admin login, tokens | accounts, subscribers, payments, stories, messaging |
| `src/lib/email.ts`, `src/lib/emailTemplatesBatch{1,2,3}.ts` | builds ~19 email types (sending already goes through the backend) | messaging |
| `src/contexts/AuthContext.tsx`, `TokenContext.tsx` | sign-in, profile sync, token balance | accounts |
| `src/services/*` | AI story pipeline orchestration (topic check, images, assembly) | stories (later phase) |

## Deliberate differences from the frontend

| Area | Before | Now | Why |
|---|---|---|---|
| Auth | Supabase Auth | Neon Auth, Bearer JWT | [ADR 0003](../decisions/0003-neon-auth-with-bearer-jwt.md) |
| Money columns | `numeric` without precision | `numeric(14,2)` | Django `DecimalField` requires precision |
| Error responses | ad hoc | one envelope; the frontend reads `error.message` where it showed upstream messages | [../architecture/errors.md](../architecture/errors.md) |
| URLs and JSON keys | `/api/gemini` with an `action` flag, camelCase params | one resource per operation, snake_case | [../architecture/backend-structure.md](../architecture/backend-structure.md) |
| Site origin in previews and sitemap | taken from the request `Host` header | `SITE_URL` setting | behind a Vercel rewrite the host would be the API's own |
| Gemini API key | sent in the URL query | `x-goog-api-key` header | URLs are logged; the key must not be |
| Missing provider key | upstream call made with an empty key | `500 integration_not_configured` | fail fast with a clear error |

## Known bugs ported as-is

Full list with evidence: `../towncrier-frontend/docs/audit-2026-11.md`. Those in code already ported or being ported here:

- `/api/emails/`, `/api/payments/billing-actions/`, `/api/stories/*` and the inbound webhook have no authentication; the webhook does not verify Resend's signature and echoes the saved message back.
- Billing actions report success even when the Paystack refund fails ("ledger_recorded"), and subscription cancellation does nothing.
- Inbound email cleaning deletes the words "null" and "undefined" from real messages.
- Social previews read unpublished stories by slug.
- Gemini model order is unchanged; on 2026-11-28 the first two models (`gemini-3.5-flash`, `gemini-3.6-flash`) hung or returned nothing, so topic analysis often exceeds the frontend's 25 s limit.
- Admin login compares an unsalted sha256 hash; the admin session is a hardcoded string checked in the browser.
- Token balances are written as absolute values by the client and can be set to anything.
- Payments are trusted from the browser; nothing verifies them with Paystack.
- Editorial story saves omit `author_id`, which is `NOT NULL`, so they fail (the frontend falls back to localStorage).
- Failed writes report success in the frontend (localStorage fallbacks).
- Broadcast email includes unsubscribed readers; the launch newsletter puts 50 recipients in one `to` field.
