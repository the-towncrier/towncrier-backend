# Environment variables

Read in `config/settings.py` via django-environ. Locally they come from `.env` (template: `.env.example`); on Cloud Run from the service configuration and Secret Manager.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | yes | | Django signing key. Secret. |
| `DJANGO_DEBUG` | no | `false` | Debug mode. Never `true` outside local. |
| `DJANGO_ALLOWED_HOSTS` | no | `localhost,127.0.0.1` | Comma-separated hostnames. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | no | empty | Origins allowed to POST to Django admin. |
| `CORS_ALLOWED_ORIGINS` | no | `http://localhost:3000` | Frontend origins allowed to call the API. |
| `DATABASE_URL` | yes | | Neon **pooled** connection string for the branch. Secret. |
| `TEST_DATABASE_URL` | no | empty | Local Postgres used only by pytest. When empty, tests use a `test_` database on the Neon branch (much slower). |
| `DB_CONN_MAX_AGE` | no | `0` | Persistent connection lifetime in seconds. |
| `NEON_AUTH_URL` | yes | | Neon Auth base URL for the branch (`…/neondb/auth`). |
| `NEON_AUTH_JWKS_URL` | yes | | `{NEON_AUTH_URL}/.well-known/jwks.json`. |
| `SITE_URL` | no | `http://localhost:3000` | Public frontend origin used in social previews and the sitemap. |
| `GEMINI_API_KEY` | for AI | empty | Gemini. Secret. |
| `GROQ_API_KEY` | no | empty | Groq fallback for Gemini; skipped when empty. Secret. |
| `UNSPLASH_ACCESS_KEY` | for images | empty | Unsplash photo search. Secret. |
| `BREVO_API_KEY` | for email | empty | Brevo v3 API key (`xkeysib-…`, not an SMTP key). Sending, and fetching inbound attachments. Secret. |
| `BREVO_SENDER_NAME` | no | `The Towncrier` | Display name when a caller gives none. |
| `BREVO_SENDER_EMAIL` | no | `info@thetowncrier.fyi` | The one mailbox every email is sent from. Must be a real mailbox on the authenticated domain. |
| `PAYSTACK_SECRET_KEY` | no | empty | Live refunds; when empty, billing actions are recorded only. Secret. |
| `ANYMAIL_WEBHOOK_SECRET` | for webhooks | empty | `user:password` that Brevo sends as basic auth (`https://user:password@host/anymail/brevo/…`). Without it the tracking and inbound webhooks refuse every request. Secret. |
| `SUPER_ADMIN_EMAIL` / `SUPER_ADMIN_PASSWORD` | for seeding | empty | Read only by `manage.py seed_super_admin`. Secret. |
| `LOG_LEVEL` | no | `INFO` | Root log level. |
| `PORT` | no | `8000` | Port gunicorn binds to (set by Cloud Run). |
| `GUNICORN_WORKERS` / `GUNICORN_THREADS` / `GUNICORN_TIMEOUT` | no | `1` / `8` / `90` | Gunicorn tuning (`gunicorn.conf.py`). |

When adding a variable: add it to `config/settings.py`, `.env.example` and this table in the same change.
