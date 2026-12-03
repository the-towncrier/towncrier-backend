# Local development

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.13 and dependencies)
- Access to the Neon project, `staging` branch
- Docker, only to test the production image

## Setup

```sh
uv sync
cp .env.example .env
```

Fill `.env` as described in [../reference/environment.md](../reference/environment.md). Locally everything points at the Neon `staging` branch.

```sh
uv run python manage.py migrate
uv run python manage.py runserver 8000
```

| URL | What |
|---|---|
| http://localhost:8000/api/health/ | Health check |
| http://localhost:8000/api/docs/ | Swagger UI (OpenAPI) |
| http://localhost:8000/admin/ | Django admin (`uv run python manage.py createsuperuser` first) |

The frontend (`../towncrier-frontend`, `npm run dev`) runs on http://localhost:3000, which is already allowed by CORS. Its `.env` needs `VITE_API_BASE_URL=http://localhost:8000` and `VITE_NEON_AUTH_URL` (the same branch as `NEON_AUTH_URL` here); see its `.env.example`.

The staging database starts empty. Create an admin to use the dashboard: see [../architecture/authentication.md](../architecture/authentication.md#admins).

## Email webhooks locally

Brevo's delivery-status and inbound webhooks need a public HTTPS URL. Use a Cloudflare quick tunnel (free, no account; install with `winget install Cloudflare.cloudflared`):

```sh
cloudflared tunnel --url http://localhost:8000                        # prints https://<random>.trycloudflare.com
uv run python manage.py configure_brevo_webhooks https://<random>.trycloudflare.com
```

Add `.trycloudflare.com` to `DJANGO_ALLOWED_HOSTS`. The tunnel URL changes on every start, so run the command again each time; it updates the existing webhooks instead of adding new ones. `ANYMAIL_WEBHOOK_SECRET` must be set.

Brevo has one set of webhooks per account, so while they point at your tunnel, production gets no delivery status or replies. At deploy, run the same command with the production backend URL, and don't run it against a tunnel afterwards.

## Production image

```sh
docker build -t towncrier-backend:dev .
docker run --rm -p 8000:8080 -e PORT=8080 --env-file .env towncrier-backend:dev
```

The image runs gunicorn with threaded workers (`gunicorn.conf.py`); `PORT` comes from the environment as on Cloud Run.

## Gotchas

- Moving the project folder breaks `.venv` launchers (they store absolute paths). Run `rm -rf .venv && uv sync`.
- The test suite talks to Neon; see [testing.md](testing.md) for speed and database notes.
