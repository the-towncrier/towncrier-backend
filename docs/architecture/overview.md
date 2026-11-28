# System overview

## Components

| Component | Technology | Hosting | Repo / folder |
|---|---|---|---|
| Frontend | React 18, Vite, TypeScript, Tailwind | Vercel | `../towncrier-frontend` |
| Backend API | Django 5.2, Django REST Framework, drf-spectacular | Google Cloud Run (planned) | this repo |
| Database | Postgres 18 on Neon (AWS Frankfurt) | Neon | branches: `production`, `staging` |
| Authentication | Neon Auth (managed Better Auth) | Neon, per branch | see [authentication.md](authentication.md) |
| Background work | Cloud Tasks / Cloud Scheduler (planned, not built) | GCP | |

External services used by the product: Gemini and Groq (AI story writing), Unsplash and Wikimedia (images), Resend (email in and out), Paystack (payments). They are reached only through `integrations/` (see [backend-structure.md](backend-structure.md)).

## Request flow

```
Browser ──sign in──▶ Neon Auth ──▶ session cookie + JWT
Browser ──Authorization: Bearer <JWT>──▶ Django API ──▶ Neon Postgres
                                              └──────▶ external providers
```

1. The frontend signs users in directly with Neon Auth and obtains a short-lived JWT.
2. Every API call sends that JWT as a Bearer token.
3. Django verifies the token against the branch's JWKS and treats `sub` as the user id.

## Environments

| Environment | Database branch | Auth | Backend |
|---|---|---|---|
| Local | Neon `staging` | Neon Auth on `staging` | `runserver` on :8000 |
| Staging | Neon `staging` | Neon Auth on `staging` | Cloud Run (planned) |
| Production | Neon `production` | Neon Auth on `production` | Cloud Run (planned) |

Each Neon branch has its own users and auth URLs, so env vars differ per environment; see [../reference/environment.md](../reference/environment.md).

## Current state

All former Vercel functions (AI, images, email, inbound email, refunds, previews, sitemap) are served by this backend; the frontend calls them through `VITE_API_BASE_URL`. Database access still goes from the frontend to Supabase directly. Progress is tracked in [../port/status.md](../port/status.md).
