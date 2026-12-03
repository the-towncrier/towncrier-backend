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
| `api/resend.js` | `POST /api/emails/` (now sent through Brevo) |
| `api/inbound.js` | `POST /anymail/brevo/inbound/` (Brevo replaced Resend) |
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
| Profiles of non-UUID users (local fallback users) | updated by email | not sent to the server | they can never have a server row (the id comes from the auth provider) |
| Live inbox | Supabase realtime | 15 s polling | no realtime service |
| Money columns | `numeric` without precision | `numeric(14,2)`, serialized as numbers | Django `DecimalField` requires precision |
| Error responses | ad hoc | one envelope; the frontend reads `error.message` | [../architecture/errors.md](../architecture/errors.md) |
| URLs and JSON keys | camelCase params, `action` flags | one resource per operation, snake_case | [../architecture/backend-structure.md](../architecture/backend-structure.md) |
| Site origin in previews and sitemap | request `Host` header | `SITE_URL` setting | behind a proxy the host would be the API's own |
| Gemini API key | URL query | `x-goog-api-key` header | URLs are logged |
| Missing provider key | upstream call with an empty key | `500 integration_not_configured` | fail fast |

## Fixed after the port (Phase 1, 2026-11-29)

See section 5 of `../towncrier-frontend/docs/audit-2026-11.md`.

- Every endpoint has a permission (see [../architecture/authentication.md](../architecture/authentication.md)); the default is admin-only.
- Admins are Neon Auth users checked on the server; the password login, hashes and hardcoded browser session are gone.
- Neon Auth sign-in only: no fake local users; email verification is a Neon Auth code.
- Welcome, story request confirmation, donation thank-you, story-ready and referral reward emails are sent by the server from escaped Django templates (`apps/messaging/templates/messaging/emails/`). `POST /api/emails/` is admin-only.
- Referral credit happens on the server when a new profile is created, once per email, never to yourself. The referral code is derived from the user id.
- Profile sync no longer sends `token_balance`, so it no longer resets balances.
- Story ownership comes from the token; only admins save editorial stories; drafts are visible only to their author and admins. Social previews show published stories only.
- The public story request list hides emails and payment references.

## Fixed in the mailing pass, part 1 (2026-12-03)

- Email moved from Resend to Brevo through django-anymail (decision 0007). Every email has a plain-text part and is sent from one real mailbox (`BREVO_SENDER_EMAIL`); replies go to `inbox@reply.thetowncrier.fyi`.
- The Brevo tracking and inbound webhooks require basic auth from `ANYMAIL_WEBHOOK_SECRET`. Repeated inbound emails are saved once (M17). Outbox rows start as `sent` and the tracking webhook marks them `delivered` or `failed`.
- `configure_brevo_webhooks` points both webhooks at a tunnel or the deployed backend.
- Verified with real email: all five automatic emails delivered and marked `delivered`, replies (one with an attachment) saved to the inbox, and Neon Auth's sign-up code sent through Brevo SMTP on Staging.

## Known bugs ported as-is

Full list with evidence: `../towncrier-frontend/docs/audit-2026-11.md`. Those still open in code that runs here or talks to here:

- Token balances are written as absolute values by the client (owner or admin may `PATCH` them) until Phase 2.
- Payments are trusted from the browser; nothing verifies them with Paystack. Billing actions report success even when the refund fails.
- Inbound cleaning deletes the words "null" and "undefined".
- Reply attachments are downloaded from Brevo but not stored; the inbox keeps only the text.
- Broadcast email includes unsubscribed readers; the launch newsletter puts 50 recipients in one `to` field.
- Unsubscribe links carry the plain email and `PATCH /api/subscribers/status/` is admin-only, so the public unsubscribe page does not work until the rest of Phase 2 (mailing).
- Gemini model order is unchanged; on 2026-11-28 the first two models hung, so topic analysis often exceeds the frontend's 25 s limit.

## Not verified

Phase 1 was clicked through in the browser with a temporary sign-in bypass (removed afterwards); see section 5 of the audit for the list. Still not verified:

- An admin invite sent for real (needs a dashboard click).
- Google sign-in (needs a real Google account in the browser).
- Neon Auth's password-reset code (the sign-up verification code was checked on Staging).
- Paystack checkout (no keys set locally).
