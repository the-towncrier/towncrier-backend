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

## Background work

Nothing extra to run: a new AI Studio story or broadcast starts on a thread inside `runserver`. The 15-minute sweeper (retries, stuck jobs, ended grace periods) starts only under gunicorn, as in the production image. Calling the services from `manage.py shell` does the same work by hand.

## Production image

```sh
docker build -t towncrier-backend:dev .
docker run --rm -p 8000:8080 -e PORT=8080 --env-file .env towncrier-backend:dev
```

The image runs gunicorn with threaded workers (`gunicorn.conf.py`); `PORT` comes from the environment as on Render. **The container applies migrations when it starts**, to whatever database `DATABASE_URL` names, and seeds the super admin if both `SUPER_ADMIN_*` values are set.

## Gotchas

- Moving the project folder breaks `.venv` launchers (they store absolute paths). Run `rm -rf .venv && uv sync`.
- The test suite talks to Neon; see [testing.md](testing.md) for speed and database notes.
