# Port status

Moving server-side work out of `../towncrier-frontend` into this backend, under the rules of [ADR 0004](../decisions/0004-faithful-port-first.md).

## Plan

| # | Step | Status |
|---|---|---|
| 1 | Repos side by side in `towncrier/`, work committed | Done |
| 2 | Backend on Neon `staging` | Done |
| 3 | The nine Supabase tables as Django models | Done |
| 4 | Neon Auth sign-in verified by Django (`GET /api/me`) | Done |
| 5 | Frontend calls the backend (`VITE_API_BASE_URL`, shared fetch helper) | Next |
| 6 | Port the Vercel functions in `../towncrier-frontend/api/` (gemini, unsplash, resend, paystack-refund, inbound, og, sitemap) | To do |
| 7 | Port data access, one domain at a time: subscribers, story requests, donations, admins, users/tokens/referrals, inbox/outbox, stories | To do |
| 8 | Frontend sign-in on Neon Auth; remove Supabase from the frontend | To do |
| 9 | Deploy: Cloud Run + Vercel env | To do |

## Where the frontend logic lives today

| Frontend file | What it does | Target app |
|---|---|---|
| `src/lib/supabase.ts` (~50 functions) | all database reads and writes, admin login, tokens | accounts, subscribers, payments, stories, messaging |
| `src/lib/email.ts`, `src/lib/emailTemplatesBatch{1,2,3}.ts` | builds and sends ~19 email types | messaging |
| `src/contexts/AuthContext.tsx`, `TokenContext.tsx` | sign-in, profile sync, token balance | accounts |
| `src/services/*` | AI story pipeline (topic check, Gemini, images, assembly) | stories (later phase) |
| `api/*.js` | Vercel functions | per step 6 |

## Deliberate differences from the frontend

| Area | Before | Now | Why |
|---|---|---|---|
| Auth | Supabase Auth | Neon Auth, Bearer JWT | [ADR 0003](../decisions/0003-neon-auth-with-bearer-jwt.md) |
| Money columns | `numeric` without precision | `numeric(14,2)` | Django `DecimalField` requires precision |
| Error responses | ad hoc | one envelope | [../architecture/errors.md](../architecture/errors.md) |

## Known bugs ported as-is

Full list with evidence: `../towncrier-frontend/docs/audit-2026-11.md`. Those that live in code being ported here:

- Admin login compares an unsalted sha256 hash; the admin session is a hardcoded string checked in the browser.
- Token balances are written as absolute values by the client and can be set to anything.
- Payments are trusted from the browser; nothing verifies them with Paystack.
- Editorial story saves omit `author_id`, which is `NOT NULL`, so they fail (the frontend falls back to localStorage).
- Failed writes report success in the frontend (localStorage fallbacks).
- Broadcast email includes unsubscribed readers; the launch newsletter puts 50 recipients in one `to` field.
- `/api/resend`, `/api/paystack-refund` and `/api/gemini` have no authentication.
