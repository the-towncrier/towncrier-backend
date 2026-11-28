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

- Every view declares `permission_classes`.
- `IsAuthenticated` for anything tied to a user.
- During the faithful port, endpoints that are public today stay public (`AllowAny`); tightening them is tracked in [../port/status.md](../port/status.md).

## Admins

Not migrated yet. The ported `admins` table (sha256 password hashes compared by the frontend) is kept as-is for the port; the target is Neon Auth users with an admin role.

## Testing

`conftest.py` replaces the JWKS client with a local Ed25519 key. Use the `make_token(**claims)` fixture for custom tokens and `authenticated_client` for a client that already sends one. See [../guides/testing.md](../guides/testing.md).
