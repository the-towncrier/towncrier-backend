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
| `updateSubscriberStatus` | `PATCH /api/subscribers/status/` |
| `setSubscriptionFromLink` | `POST /api/subscribers/unsubscribe/`, `POST /api/subscribers/resubscribe/` |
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
| `getOutboxEmails`, `clearAllOutboxEmails` | `GET`, `DELETE /api/outbox/` (the server writes every row) |
| `sendEmail`, `queueBroadcast` (`src/lib/email.ts`) | `POST /api/emails/`, `POST /api/broadcasts/` |
| `deleteOutboxEmail` | `DELETE /api/outbox/{id}/` |

Removed instead of ported, because nothing called them: `deleteStoryRequestFromDb`, `deleteSubscriberFromDb`, `deleteUserFromDb`, `getReferralCount`, `submitInboxMessage`, `updateUserStatusInDb`.

### Former Vercel functions

| Old function | Endpoint |
|---|---|
| `api/gemini.js` (`validate` / `synthesize`), `api/unsplash.js` | `POST /api/stories/generations/` (the whole story is now written on the server, see Phase 4) |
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
| Unpublished editorial stories | every visitor could read all of them, full text included | Draft (admins only), Coming soon (visitors get the card fields only), Published; `is_coming_soon` on `user_stories` | a draft's text and a requester's email were public |
| Admin invite | the browser emailed a link to the login page; the invitee made an ordinary account (name, password, 6-digit code) | the server emails a one-time link to a page where only a password is chosen; the account is created already verified | the link proves the mailbox; fewer steps; the secret never passes through the browser |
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

## Fixed in the mailing pass, part 2 (2026-12-03)

- Broadcasts are queued on the server (H11): `POST /api/broadcasts/` writes a `Broadcast` and one `queued` outbox row per reader; `manage.py send_queued_emails` sends them one message per reader (C14), retries a failure up to 3 times, and skips anyone who unsubscribed meanwhile. "All subscribers" means active newsletter subscribers only (C13); picked readers who opted out are left out.
- `POST /api/emails/` sends one message per recipient and logs each in the outbox itself; the browser no longer writes outbox rows (`POST /api/outbox/` is gone).
- Merge tags `{{recipient_name}}`, `{{recipient_email}}` and `{{unsubscribe_url}}` are filled per reader on the server, escaped.
- Unsubscribe links are signed (`django.core.signing`), newsletters carry `List-Unsubscribe` and `List-Unsubscribe-Post` (one-click, RFC 8058), and subscribing again or the resubscribe link reactivates an unsubscribed reader (H10).
- Admin replies thread on the reader's email: `in_reply_to` (an inbox message id) sets `In-Reply-To` and `References` from its stored Message-ID (rest of M17).
- Publishing with a newsletter is one action, `PATCH /api/user-stories/{slug}/` with `newsletter`; it is admin-only and queues the newsletter once per story, guarded by `newsletter_sent_at` (H14).
- Admin emails carry only real values: per-reader merge tags (`{{recipient_name}}`, `{{referral_code}}`, `{{referral_url}}`, `{{friends_count}}`, `{{tokens_left}}`) are filled from the reader's account, and `<!--tc:if tag-->…<!--tc:endif tag-->` blocks are dropped for readers without that value. The request confirmation shows the real request date, the welcome email the real starting tokens (`STARTING_TOKENS`), and the donation thank-you no longer shows a made-up budget split.
- Sentry is wired (`SENTRY_DSN`, off when empty). When today's sent emails go over `EMAIL_DAILY_ALERT_THRESHOLD` (300, Brevo's free limit), the server logs a warning and sends one Sentry message.

## Fixed in Phase 3, money (2026-12-07)

- Payments are created and confirmed on the server (C5). `POST /api/payments/checkout/` records a `Payment` with the price the server expects (token packs, minimums come from `GET /api/payments/prices/`); the browser opens Paystack with that reference. Only a Paystack-confirmed payment delivers anything, through one idempotent `fulfil_payment`, reached by the signed webhook (`POST /api/payments/paystack/webhook/`) or `POST /api/payments/<reference>/verify/`. Wrong amount or currency delivers nothing. No queue: the webhook works inline and relies on Paystack's retries.
- The browser can no longer write donations or story requests (`POST /api/donations/` and `POST /api/story-requests/` are gone).
- Token balances belong to the server (C7, H1, M5): only an admin can `PATCH` a balance, profile sync ignores it, and spending is one atomic `UPDATE`. Writing a story charges one token, after the story passes validation (H17, H18); a reader without a token gets 402 `insufficient_tokens`.
- Story unlocks are server rows (H5): `POST /api/stories/<slug>/unlock/` spends one token, once; `GET /api/stories/unlocks/` lists them. Authors, editorial stories and admins are free. The server enforces it (2026-12-31): anyone else gets a published community story as a teaser (card fields, no chapters, script or prompt), and lists send the teaser even after unlocking. A reader who paid keeps the story after it is unpublished or archived (2026-12-31); archived stories are hidden from everyone else but the author and admins. The old frontend downloaded the full text and hid it in the browser.
- A refused Paystack refund is a 502 and changes nothing (H13); a full refund marks the `Payment` refunded.
- Monthly donations are real Paystack subscriptions (H16): any amount, one plan per amount made on first use (`DonationPlan`), webhook events move a `DonationSubscription` through legal states only, a failed charge starts a 4-day grace period ended by a Cloud Task (`POST /api/tasks/expire-subscription-grace/`, Google-signed token), and donors cancel with the signed link in their email (`POST /api/donations/subscriptions/cancel/`). Admin cancel works from a payment or renewal reference.
- Every fixed value on a model is a `TextChoices` with a database check constraint.

## Fixed in Phase 4, AI Studio (2026-12-10)

- A story is one server job (`StoryGeneration`): `POST /api/stories/generations/` takes the token at once and answers 202; `GET /api/stories/generations/` and `GET /api/stories/generations/<id>/` show its status and step (1 checking topic, 2 researching, 3 writing, 4 finding photos, 5 laying out). One job at a time per reader (409 `story_generation_in_progress`, enforced by the database). A rejected topic or a failed job gives the token back and emails the reader why, with suggestions for a rejected topic. Editorial jobs (admin regenerate, draft from a request) are admin-only and send no email.
- Cloud Tasks runs each job (`POST /api/tasks/run-story-generation/`); without it, `manage.py run_story_generations` runs queued jobs. Both end jobs stuck for 10 minutes and refund them.
- Research comes from Wikipedia; photos are real and credited only: Wikimedia Commons, Openverse (commercial licences), Europeana (open licences, credited to the museum or archive), Wikipedia lead images that are Commons files, and Unsplash for a "today" photo. Nothing is drawn or made up; a section without real material is left out. Each photo keeps its creator, licence and source.
- The server saves the section order (`templatePlan.sequence`); the browser picks each section's look.
- Gemini gets 45 s per model and 120 s in all, with 8192 output tokens (M11, M12); an answer cut off at the limit counts as a failure. The old `topic-analysis`, `synthesis` and `images` endpoints are gone.

## Known bugs ported as-is

Full list with evidence: `../towncrier-frontend/docs/audit-2026-11.md`. Those still open in code that runs here or talks to here:

- Inbound cleaning deletes the words "null" and "undefined".
- Reply attachments are downloaded from Brevo but not stored; the inbox keeps only the text.

## Not verified

A record from the port; some items have been checked since. What is still open is ticked in `../towncrier-frontend/docs/` (`pre-launch.md`, `launch.md`, `post-launch.md`).

Phase 1 was clicked through in the browser with a temporary sign-in bypass (removed afterwards); see section 5 of the audit for the list. Still not verified:

- An admin invite accepted for real: the email arrives, the link opens the password page, and the new admin reaches the dashboard.
- A real broadcast and a story newsletter through the queue, and Gmail's one-click unsubscribe (needs `API_URL` reachable from the internet, so a tunnel or the deploy).
- Google sign-in (needs a real Google account in the browser).
- Neon Auth's password-reset code (the sign-up verification code was checked on Staging).
- Phase 3 was clicked through on 2026-12-07 in the browser against Paystack test mode through a Cloudflare tunnel: one-time and monthly gifts, the cancel link, story requests (paid and declined), token packs, a paid unlock, a Studio charge, the out-of-tokens modal, webhook replay and a forged signature. Still not verified, for further work:
  - **Paystack-delivered webhooks.** The dashboard webhook URL was never set, so every event was a signed payload I sent myself (`charge.success` came through `verify`, `subscription.create` and `subscription.not_renew` were posted by hand). Real delivery, event ordering and Paystack's retries are untested. To check: set the test-mode webhook to a tunnel, pay, and watch `PaystackEvent` rows reach `processed`.
  - **Failed monthly charge and grace period.** `invoice.payment_failed`, the 4-day grace timer, `POST /api/tasks/expire-subscription-grace/` with a real Google-signed token, and the Cloud Task itself (Cloud Tasks is only in tests, with fakes). Paystack test mode cannot easily fail a renewal on demand; the realistic check is on Staging with a Cloud Tasks queue and a shortened grace period.
  - **Real monthly renewals.** Only the first subscription charge was seen; a later `charge.success` for the same subscription (renewal receipts, `Payment` rows with a `subscription`) has not run against Paystack.
  - **Admin billing screen.** Refund, cancel-subscription and the 502 message when Paystack refuses a refund were tested through the API and unit tests only, not clicked in `AdminDashboard`.
  - **Live Paystack key.** Nothing was run with `pk_live`/`sk_live`; the first real payment and refund are a launch step in `launch.md`.
