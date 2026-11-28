# 0003. Neon Auth, verified by Django as Bearer JWTs

- Status: Accepted
- Date: 2026-11-28

## Context
Users need email/password and Google sign-in. Neon Auth (managed Better Auth) stores users in the database branch and costs nothing up to 60,000 monthly active users per project. Neon documents separate frontend and backend deployments as not yet supported, because its session cookie lives on the Neon Auth domain and cannot be shared with another API domain.

## Decision
The frontend signs in with Neon Auth and obtains a JWT (Neon's JWT plugin). It sends that token to Django as `Authorization: Bearer`. Django verifies signature, expiry, issuer and audience against the branch JWKS and never sees the cookie.

Verified end to end on 2026-11-28 from a browser on `localhost:3000`: sign-up, token, `GET /api/me` returning the same user.

## Consequences
- No password or session handling in Django.
- Each Neon branch has its own users and auth URLs; environments configure `NEON_AUTH_URL` and `NEON_AUTH_JWKS_URL`.
- Tokens last 15 minutes; the frontend SDK refreshes them.
- We rely on supported pieces combined in an undocumented way. If Neon changes token claims or issuer format, `apps/core/authentication.py` and its tests are the single place to update.
- Neon Auth stops working if IP Allow or Private Networking is enabled on the project.
