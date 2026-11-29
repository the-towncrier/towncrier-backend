# Port status

Moving server-side work out of `../towncrier-frontend` into this backend, under the rules of [ADR 0004](../decisions/0004-faithful-port-first.md).

## Plan

| # | Step | Status |
|---|---|---|
| 1 | Repos side by side in `towncrier/`, work committed | Done |
| 2 | Backend on Neon `staging` | Done |
| 3 | The nine Supabase tables as Django models | Done |
| 4 | Neon Auth sign-in verified by Django (`GET /api/me`) | Done |
| 5 | Frontend calls the backend (`VITE_API_BASE_URL`, `src/lib/api.ts`) | Done |
| 6 | Port the Vercel functions | Done |
| 7 | Port data access (`src/lib/data.ts`, formerly `supabase.ts`) | Done |
| 8 | Frontend sign-in on Neon Auth (`src/lib/neonAuth.ts`); Supabase removed from the frontend | Done |
| 9 | Deploy: Cloud Run + Vercel env, repoint external callers | Not started |

The frontend no longer has any Supabase code, package, env var or SQL file, and no `api/` functions.

## Frontend → backend

### Data functions (`src/lib/data.ts`)

Each function keeps its signature and its localStorage behaviour; only the query moved behind the API. Rows come back with the same column names Supabase returned.

| Frontend function | Endpoint |
|---|---|
| `authenticateAdmin` | `POST /api/admins/login/` |
| `getAdmins`, `addAdmin` | `GET`, `POST /api/admins/` |
| `updateAdminRole`, `removeAdmin` | `PATCH`, `DELETE /api/admins/{id}/` |
| `checkUserAdminRole` | `GET /api/admins/role/?email=` |
| `addSubscriber`, `getSubscribers` | `POST`, `GET /api/subscribers/` |
| `unsubscribeSubscriber`, `updateSubscriberStatus` | `PATCH /api/subscribers/status/` |
| `addStoryRequest`, `getStoryRequests` | `POST`, `GET /api/story-requests/` |
| `updateStoryStatus` | `PATCH /api/story-requests/{id}/` |
| `addDonation`, `getDonations` | `POST`, `GET /api/donations/` |
| `updateDonationStatus` | `PATCH /api/donations/{id}/` |
| `syncUserProfileToDb` | `PUT /api/profiles/{id}/` (upsert) |
| `getUserTokenBalanceFromDb` | `GET /api/profiles/{id}/` |
| `saveUserTokenBalanceToDb`, `updateUserTokenBalanceInDb` | `PATCH /api/profiles/{id}/` |
| `getAllUsersForAdmin` | `GET /api/profiles/`, `GET /api/referrals/`, `GET /api/user-stories/` |
| `recordReferral` | `POST /api/referrals/`, `GET /api/profiles/?referral_code=` |
| `saveUserStoryToDb`, `syncEditorialStoryToDb` | `PUT /api/user-stories/{slug}/` (upsert) |
| `getUserStoriesFromDb`, `hydrateEditorialStoriesFromDb` | `GET /api/user-stories/[?author_id=]` |
| `getLiveStoryAndScript` | `GET /api/user-stories/{slug}/` |
| `setUserStoryStatusInDb`, `publishUserStoryInDb` | `PATCH /api/user-stories/{slug}/` |
| `deleteUserStoryFromDb` | `DELETE /api/user-stories/{slug}/` |
| `getInboxMessages`, `createInboxTestMessage`, `clearAllInboxMessages` | `GET`, `POST`, `DELETE /api/inbox/` |
| `setInboxStatus`, `setInboxStarred`, `appendInboxReply`, `deleteInboxMessage` | `GET`, `PATCH`, `DELETE /api/inbox/{id}/` |
| `subscribeToInbox` | polls `GET /api/inbox/` every 15 s |
| `recordOutboxEmail`, `getOutboxEmails`, `clearAllOutboxEmails` | `POST`, `GET`, `DELETE /api/outbox/` |
| `deleteOutboxEmail` | `DELETE /api/outbox/{id}/` |

Removed instead of ported, because nothing called them: `deleteStoryRequestFromDb`, `deleteSubscriberFromDb`, `deleteUserFromDb`, `getReferralCount`, `submitInboxMessage`, `updateUserStatusInDb`.

### Former Vercel functions

| Old function | Endpoint |
|---|---|
| `api/gemini.js` (`validate` / `synthesize`) | `POST /api/stories/topic-analysis/`, `POST /api/stories/synthesis/` |
| `api/unsplash.js` | `GET /api/stories/images/` |
| `api/resend.js` | `POST /api/emails/` |
| `api/inbound.js` | `POST /api/webhooks/resend/inbound/` |
| `api/paystack-refund.js` | `POST /api/payments/billing-actions/` |
| `api/og.js` | `GET /api/stories/social-preview/?slug=` |
| `api/sitemap.js` | `GET /api/sitemap/` |

### Auth (`src/contexts/AuthContext.tsx` → `src/lib/neonAuth.ts`)

| Supabase call | Neon Auth endpoint |
|---|---|
| `getSession` | `GET {NEON_AUTH_URL}/get-session` |
| `signInWithPassword` | `POST /sign-in/email` |
| `signUp` | `POST /sign-up/email` |
| `signInWithOAuth` (Google) | `POST /sign-in/social`, then redirect |
| `resetPasswordForEmail` | `POST /request-password-reset` |
| `signOut` | `POST /sign-out` |
| `onAuthStateChange` | replaced by `applySignedInUser()` after init, sign-in and sign-up |

`apiRequest()` attaches the JWT from `GET /token` to every API call when someone is signed in.

## Deliberate differences from the frontend

| Area | Before | Now | Why |
|---|---|---|---|
| Auth | Supabase Auth | Neon Auth, Bearer JWT | [ADR 0003](../decisions/0003-neon-auth-with-bearer-jwt.md) |
| Admin password hashing | sha256 in the browser, compared with the anon key | sha256 on the server | the hash table is no longer readable from the browser |
| Profiles of non-UUID users (local fallback users) | updated by email | not sent to the server | they can never have a server row (the id comes from the auth provider) |
| Live inbox | Supabase realtime | 15 s polling | no realtime service |
| Money columns | `numeric` without precision | `numeric(14,2)`, serialized as numbers | Django `DecimalField` requires precision |
| Error responses | ad hoc | one envelope; the frontend reads `error.message` | [../architecture/errors.md](../architecture/errors.md) |
| URLs and JSON keys | camelCase params, `action` flags | one resource per operation, snake_case | [../architecture/backend-structure.md](../architecture/backend-structure.md) |
| Site origin in previews and sitemap | request `Host` header | `SITE_URL` setting | behind a proxy the host would be the API's own |
| Gemini API key | URL query | `x-goog-api-key` header | URLs are logged |
| Missing provider key | upstream call with an empty key | `500 integration_not_configured` | fail fast |

## Known bugs ported as-is

Full list with evidence: `../towncrier-frontend/docs/audit-2026-11.md`. Those in code that now runs here or talks to here:

- Every endpoint is public (`AllowAny`), as the Supabase anon key was: anyone can read subscribers, edit token balances, manage admins, or delete inbox and outbox.
- Sign-in falls back to a local fake user when Neon Auth rejects the password or is unreachable; Google sign-in falls back to a mock user.
- Profile sync on every load resets `token_balance` to 2 (the frontend sends its default).
- Token balances are written as absolute values by the client; referral credit is read-then-write in the client.
- Admin session is a hardcoded string checked in the browser; admin passwords are unsalted sha256.
- Payments are trusted from the browser; nothing verifies them with Paystack. Billing actions report success even when the refund fails.
- Editorial story saves send no `author_id`, which is required, so the server rejects them; the frontend keeps them in localStorage and reports success.
- The admin users list counts stories twice when they exist both on the server and in localStorage.
- Inbound webhook has no signature check and echoes the saved message; inbound cleaning deletes the words "null" and "undefined".
- Social previews read unpublished stories by slug.
- Broadcast email includes unsubscribed readers; the launch newsletter puts 50 recipients in one `to` field.
- Gemini model order is unchanged; on 2026-11-28 the first two models hung, so topic analysis often exceeds the frontend's 25 s limit.

## Not verified

- Google sign-in (needs a real Google account in the browser).
- Password reset email (needs a real inbox; depends on Neon Auth's email provider settings).
- Paystack checkout (no keys set locally).
