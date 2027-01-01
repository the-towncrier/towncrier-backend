# Environment variables

Read in `config/settings.py` via django-environ. Locally they come from `.env` (template: `.env.example`); on Cloud Run from one Secret Manager secret in the same `KEY=value` format, mounted as a file and named by `ENV_FILE`.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `ENV_FILE` | no | `.env` in the project root | Path of the file the other variables are read from. Set on the service itself, not inside the file. Variables already in the environment win over the file. |
| `DJANGO_SECRET_KEY` | yes | | Django signing key. Secret. |
| `DJANGO_DEBUG` | no | `false` | Debug mode. Never `true` outside local. |
| `DJANGO_ALLOWED_HOSTS` | no | `localhost,127.0.0.1` | Comma-separated hostnames. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | no | empty | Origins allowed to POST to Django admin. |
| `CORS_ALLOWED_ORIGINS` | no | `http://localhost:3000` | Frontend origins allowed to call the API. |
| `DATABASE_URL` | yes | | Neon **pooled** connection string for the branch. Secret. |
| `TEST_DATABASE_URL` | no | empty | Local Postgres used only by pytest. When empty, tests use a `test_` database on the Neon branch (much slower). |
| `DB_CONN_MAX_AGE` | no | `60` | Persistent connection lifetime in seconds. `0` opens a new connection per request (about 1.2 s each to Neon). |
| `NEON_AUTH_URL` | yes | | Neon Auth base URL for the branch (`…/neondb/auth`). |
| `NEON_AUTH_JWKS_URL` | yes | | `{NEON_AUTH_URL}/.well-known/jwks.json`. |
| `SITE_URL` | no | `http://localhost:3000` | Public frontend origin used in social previews and the sitemap. |
| `GEMINI_API_KEY` | for AI | empty | Gemini. Secret. |
| `GROQ_API_KEY` | no | empty | Groq fallback for Gemini; skipped when empty. Secret. |
| `UNSPLASH_ACCESS_KEY` | for images | empty | Unsplash photo search. Secret. |
| `OPENVERSE_CLIENT_ID` | no | empty | Openverse image search. Empty means anonymous requests, which work at a lower rate limit. Registering is in `docs/guides/local-development.md`. |
| `OPENVERSE_CLIENT_SECRET` | with the client id | empty | Openverse client secret. Secret. |
| `EUROPEANA_API_KEY` | no | empty | Europeana image search (museum and archive photos). Empty means the source is skipped. A personal key is for development; production needs a project key. Sent as the `X-Api-Key` header. Secret. |
| `BREVO_API_KEY` | for email | empty | Brevo v3 API key (`xkeysib-…`, not an SMTP key). Sending, and fetching inbound attachments. Secret. |
| `BREVO_SENDER_NAME` | no | `The Towncrier` | Display name when a caller gives none. |
| `BREVO_SENDER_EMAIL` | no | `info@thetowncrier.fyi` | The one mailbox every email is sent from. Must be a real mailbox on the authenticated domain. |
| `PAYSTACK_TEST_SECRET_KEY` | no | empty | Paystack key used when `ENVIRONMENT` is not `production` (local, Staging). When the key in use is empty, billing actions are recorded only. Secret. |
| `PAYSTACK_LIVE_SECRET_KEY` | in production | empty | Paystack key used when `ENVIRONMENT=production`. Secret. |
| `STORAGE_ENDPOINT_URL` | for media uploads | empty | S3 endpoint of the Neon branch whose bucket takes uploads. |
| `STORAGE_BUCKET` | no | `media` | Public-read bucket for story media, with a CORS rule that lets browsers `PUT`. |
| `STORAGE_ACCESS_KEY_ID` / `STORAGE_SECRET_ACCESS_KEY` | for media uploads | empty | Neon storage credential with `storage:write`, per branch. When any storage value is empty, uploads fail with `integration_not_configured`. Secret. |
| `CLOUD_TASKS_PROJECT` / `CLOUD_TASKS_QUEUE` | for background tasks | empty | Google Cloud project and Cloud Tasks queue that run delayed jobs (the subscription grace-period expiry). When either, or the service account, is empty, tasks are logged and not queued. |
| `CLOUD_TASKS_LOCATION` | no | `europe-west3` | Region of the queue. |
| `CLOUD_TASKS_SERVICE_ACCOUNT` | for background tasks | empty | Email of the service account Cloud Tasks signs its calls with. The task endpoints (called by Cloud Tasks and Cloud Scheduler) accept only a Google token for this account with `API_URL` as audience; with it empty they refuse every request. |
| `ANYMAIL_WEBHOOK_SECRET` | for webhooks | empty | `user:password` that Brevo sends as basic auth (`https://user:password@host/anymail/brevo/…`). Without it the tracking and inbound webhooks refuse every request. Secret. |
| `API_URL` | no | `http://localhost:8000` | Public origin of this API. Used in the one-click `List-Unsubscribe` header of newsletters, which mail apps call directly. |
| `EMAIL_DAILY_ALERT_THRESHOLD` | no | `300` | When the emails sent today (UTC) go over this number, the server logs a warning and sends one Sentry alert. 300 is Brevo's free daily limit; raise it when the Brevo plan changes. Counts only emails in the outbox, not Neon Auth's sign-in codes. |
| `SENTRY_DSN` | no | empty | DSN of the Sentry project `towncrier-server` (organization `the-towncrier`). When empty, Sentry is off and the daily email alert only logs. Never active under pytest. Errors, traces and logs are sent; reader data (user identity, request bodies, query strings, stack-frame variables, SQL values) is not. |
| `ENVIRONMENT` | no | `development` | Environment name reported to Sentry (`development`, `staging`, `production`). `production` samples 10% of traces; anything else samples all of them. |
| `SUPER_ADMIN_EMAIL` / `SUPER_ADMIN_PASSWORD` | for seeding | empty | Read only by `manage.py seed_super_admin`. Secret. |
| `LOG_LEVEL` | no | `INFO` | Root log level. |
| `PORT` | no | `8000` | Port gunicorn binds to (set by Cloud Run). |
| `GUNICORN_WORKERS` / `GUNICORN_THREADS` / `GUNICORN_TIMEOUT` | no | `1` / `8` / `90` | Gunicorn tuning (`gunicorn.conf.py`). |

When adding a variable: add it to `config/settings.py`, `.env.example` and this table in the same change.
