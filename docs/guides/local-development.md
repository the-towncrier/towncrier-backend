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

## Sending queued email

Newsletters and admin broadcasts are queued, one outbox row per reader (status `queued`). A separate process sends them. Locally, run it next to `runserver`:

```sh
uv run python manage.py send_queued_emails --watch
```

It sends up to 50 at a time, retries a failed email up to 3 times, and skips readers who unsubscribed after it was queued. Without it, queued emails just wait. In production it runs as a scheduled job (see the audit's Phase 5).

## Running story jobs

AI Studio stories are written by a background job (`StoryGeneration`). In production Cloud Tasks runs each job; locally there is no Cloud Tasks, so run the worker next to `runserver`:

```sh
uv run python manage.py run_story_generations --watch
```

It also ends jobs stuck for more than 10 minutes and gives their token back. Without it, a story started in the Studio stays "queued".

## Email webhooks locally

Brevo's delivery-status and inbound webhooks need a public HTTPS URL. Use a Cloudflare quick tunnel (free, no account; install with `winget install Cloudflare.cloudflared`):

```sh
cloudflared tunnel --url http://localhost:8000                        # prints https://<random>.trycloudflare.com
uv run python manage.py configure_brevo_webhooks https://<random>.trycloudflare.com
```

Add `.trycloudflare.com` to `DJANGO_ALLOWED_HOSTS`. The tunnel URL changes on every start, so run the command again each time; it updates the existing webhooks instead of adding new ones. `ANYMAIL_WEBHOOK_SECRET` must be set.

With the webhooks pointed at the tunnel, an email in the admin outbox moves from `sent` to `delivered` within about a minute, and replies reach the admin inbox.

To test one-click unsubscribe (the `List-Unsubscribe` header newsletters carry), also set `API_URL` in `.env` to the tunnel URL and restart `runserver`. Queued emails then carry an unsubscribe address that mail apps can reach. Gmail only shows its own Unsubscribe button for some senders; to check the endpoint either way, send the request a mail app would send:

```sh
curl -X POST "<the List-Unsubscribe URL>" -H "Content-Type: application/x-www-form-urlencoded" --data "List-Unsubscribe=One-Click"
```

Brevo has one set of webhooks per account, so while they point at your tunnel, production gets no delivery status or replies. At deploy, run the same command with the production backend URL, and don't run it against a tunnel afterwards.

## Openverse image search

Openverse works without credentials, at a lower rate limit. To register an application for a higher one, run this once (the name must be unique across Openverse; use a mailbox you read):

```sh
curl -X POST https://api.openverse.org/v1/auth_tokens/register/ \
  -H "Content-Type: application/json" \
  -d '{"name": "The Towncrier", "description": "Finds openly licensed historical photos for history stories on thetowncrier.fyi, shown with credit and licence.", "email": "<your mailbox>"}'
```

The answer holds `client_id` and `client_secret`; Openverse never shows them again. Put them in `.env` as `OPENVERSE_CLIENT_ID` and `OPENVERSE_CLIENT_SECRET`, then click the link in Openverse's email: until then the application has anonymous limits. The server exchanges them for an access token and caches it until shortly before it expires.

## Europeana image search

Request a key at https://pro.europeana.eu/page/get-api (a personal key is enough for development) and put it in `.env` as `EUROPEANA_API_KEY`. Without it the source is skipped. The server asks only for openly licensed images (CC0, public domain, CC BY, CC BY-SA) and credits the museum or archive on each photo.

## Production image

```sh
docker build -t towncrier-backend:dev .
docker run --rm -p 8000:8080 -e PORT=8080 --env-file .env towncrier-backend:dev
```

The image runs gunicorn with threaded workers (`gunicorn.conf.py`); `PORT` comes from the environment as on Cloud Run.

## Gotchas

- Moving the project folder breaks `.venv` launchers (they store absolute paths). Run `rm -rf .venv && uv sync`.
- The test suite talks to Neon; see [testing.md](testing.md) for speed and database notes.
