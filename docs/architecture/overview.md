# System overview

## Components

| Component | Technology | Hosting | Repo / folder |
|---|---|---|---|
| Frontend | React 18, Vite, TypeScript, Tailwind | Vercel | `../towncrier-frontend` |
| Backend API | Django 5.2, Django REST Framework, drf-spectacular | Google Cloud Run (planned) | this repo |
| Database | Postgres 18 on Neon (AWS Frankfurt) | Neon | branches: `production`, `staging` |
| Authentication | Neon Auth (managed Better Auth) | Neon, per branch | see [authentication.md](authentication.md) |
| Background work | Email queue: `manage.py send_queued_emails --watch` locally; at launch Cloud Scheduler calls `POST /api/tasks/send-queued-emails/`. Delayed and long jobs (the end of a donation subscription's grace period, AI Studio stories): Cloud Tasks calling `POST /api/tasks/...`; story jobs also run from `manage.py run_story_generations` locally and `POST /api/tasks/sweep-story-generations/` (Cloud Scheduler) at launch | GCP | |

External services used by the product: Gemini and Groq (AI story writing), Unsplash and Wikimedia (images), Brevo (email in and out, through django-anymail), Paystack (payments). They are reached only through `integrations/`, except email, which uses Django's mail API with Anymail ([decision 0007](../decisions/0007-brevo-through-anymail.md)) (see [backend-structure.md](backend-structure.md)).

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

The frontend renders and calls this API; it has no Supabase code and no serverless functions left. Sign-in goes to Neon Auth directly. Everything runs locally; deployment is not set up yet. Details and known ported bugs: [../port/status.md](../port/status.md).
