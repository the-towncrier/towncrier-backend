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
| `DB_CONN_MAX_AGE` | no | `0` | Persistent connection lifetime in seconds. |
| `NEON_AUTH_URL` | yes | | Neon Auth base URL for the branch (`…/neondb/auth`). |
| `NEON_AUTH_JWKS_URL` | yes | | `{NEON_AUTH_URL}/.well-known/jwks.json`. |
| `LOG_LEVEL` | no | `INFO` | Root log level. |
| `PORT` | no | `8000` | Port gunicorn binds to (set by Cloud Run). |
| `GUNICORN_WORKERS` / `GUNICORN_THREADS` / `GUNICORN_TIMEOUT` | no | `1` / `8` / `90` | Gunicorn tuning (`gunicorn.conf.py`). |

When adding a variable: add it to `config/settings.py`, `.env.example` and this table in the same change.
