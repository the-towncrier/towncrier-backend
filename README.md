# towncrier-backend

Django API for [Towncrier](../towncrier). The frontend lives in the sibling `towncrier` folder and talks to this over HTTP.

## Run locally

```sh
uv sync
cp .env.example .env   # then set DJANGO_SECRET_KEY and DATABASE_URL (Neon staging)
uv run python manage.py migrate
uv run python manage.py runserver 8000
```

- Health check: http://localhost:8000/api/health/
- API docs (OpenAPI/Swagger): http://localhost:8000/api/docs/

## Checks

```sh
uv run pytest
uv run ruff check .
```

## Deploy

The `Dockerfile` builds an image for Google Cloud Run (gunicorn, threaded workers, `PORT` from the environment).
All config comes from environment variables listed in `.env.example`.

## Layout

- `config/`: settings, root URLs, WSGI
- `apps/<domain>/`: one Django app per domain (core, accounts, subscribers, payments, stories, messaging, ai, seo)
