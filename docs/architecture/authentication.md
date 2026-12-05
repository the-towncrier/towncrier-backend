# Authentication

Users sign in with **Neon Auth** (managed Better Auth). Django never handles passwords or sessions for end users; it only verifies tokens. Decision record: [ADR 0003](../decisions/0003-neon-auth-with-bearer-jwt.md).

## How a request is authenticated

1. The frontend signs in against `NEON_AUTH_URL` (email/password or Google) and fetches a JWT from `{NEON_AUTH_URL}/token`.
2. It calls the API with `Authorization: Bearer <jwt>`.
3. `apps.core.authentication.NeonJWTAuthentication` verifies:
   - signature with the key from `NEON_AUTH_JWKS_URL` (EdDSA / Ed25519, keys cached, refetched on unknown `kid`)
   - `exp`, `iat` (30 s clock-skew leeway)
   - `iss` and `aud`, both equal to the origin of `NEON_AUTH_URL`
4. On success `request.user` is a `NeonUser(id, email, name, claims)`; `id` is the token `sub`, the Neon Auth user id.

Requests without a Bearer header are anonymous. A Bearer header with a bad token is rejected with `401 authentication_failed`.

## Token facts (observed on staging)

- Lifetime: 15 minutes; the frontend SDK refreshes it.
- Claims include `sub`, `email`, `name`, `emailVerified`, `role` (`authenticated`), `iss`, `aud`, `iat`, `exp`.

## Permissions

The default permission is `IsAdmin`, so a view that forgets to declare one is closed. Every view still declares its own.

| Class | Who |
|---|---|
| `AllowAny` | Anyone: health, sitemap, social preview, `GET` stories (published and editorial rows only, plus your own), `GET` story requests (public fields only), `POST` subscribers, story requests and donations; unsubscribe and resubscribe with a signed link from an email. |
| `IsAuthenticated` | Any signed-in user: `/api/me`, saving stories (ownership is checked in the service), AI and image search (rate-limited per user: synthesis 10/h, topic analysis 30/h, images 60/h). |
| `IsProfileOwner` / `IsProfileOwnerOrAdmin` | `/api/profiles/<id>/`: the owner syncs their own profile; the owner or an admin reads and edits it. |
| `IsAdmin` | Everything else. |
| `IsSuperAdmin` | Creating, changing and removing admins. |

Owner means the token's `sub` equals the row's id (`UserProfile.id`, `UserStory.author_id`).

The Brevo webhooks (`/anymail/brevo/tracking/` and `/anymail/brevo/inbound/`) take no user token. Brevo does not sign webhooks, so they require HTTP basic auth matching `ANYMAIL_WEBHOOK_SECRET`, and refuse everything while it is unset.

## Admins

Admins are ordinary Neon Auth users. A caller is an admin when the token's `emailVerified` is true and its email is in the `admins` table (`apps.accounts.selectors.get_admin_for_user`). `GET /api/me` returns `admin_role` (`null`, `admin` or `super_admin`). There are no admin passwords in this database.

Neon Auth requires email verification (code by email), so every token belongs to a verified email; Google accounts arrive verified.

To create the first super admin, set `SUPER_ADMIN_EMAIL` and `SUPER_ADMIN_PASSWORD` in `.env` and run:

```sh
uv run python manage.py seed_super_admin
```

It signs the email up with Neon Auth (or keeps the existing account and its password), marks the email verified, and records the `super_admin` row. Further admins are added from the dashboard by a super admin; they sign up with that email themselves.

## Frontend side

`../towncrier-frontend/src/lib/neonAuth.ts` talks to Neon Auth's REST endpoints (`get-session`, `sign-in/email`, `sign-up/email`, `email-otp/verify-email`, `email-otp/send-verification-otp`, `sign-in/social`, `request-password-reset`, `sign-out`, `token`) with `credentials: 'include'`. `src/lib/api.ts` adds the JWT from `token` to every API request, cached until a minute before it expires.

## Testing

`conftest.py` replaces the JWKS client with a local Ed25519 key. Use the `make_token(**claims)` fixture for custom tokens and `authenticated_client` for a client that already sends one. See [../guides/testing.md](../guides/testing.md).
