# Testing

We work test-first. Every behaviour change starts with a failing test.

## Workflow

1. Write the test that describes the behaviour. Run it and watch it fail for the right reason.
2. Write the least code that makes it pass.
3. Refactor with the tests green.
4. Run the full checks from the "Definition of done" in [AGENTS.md](../../AGENTS.md).

## Layout

Tests live in `apps/<domain>/tests/`, one module per layer:

| Module | Tests | Style |
|---|---|---|
| `test_models.py` | model invariants (`save`, constraints) | create instances directly |
| `test_selectors.py` | queries return the right rows | create rows, call the selector |
| `test_services.py` | business rules and side effects | call the service, assert state and raised errors |
| `test_views.py` | the HTTP contract: status, body, auth | `api_client` against literal URLs |

Integrations have their own tests in `integrations/tests/test_<provider>.py`.

Views are tested through HTTP with literal paths (`/api/me/`) because the URL is part of the contract with the frontend. Business rules are tested at the service level, not through views.

## Conventions

- Name tests after the outcome: `test_unsubscribed_readers_are_excluded_from_broadcasts`.
- Arrange / act / assert, separated by blank lines.
- One behaviour per test; use `pytest.mark.parametrize` for variations.
- Use `@pytest.mark.django_db` only on tests that touch the database.
- Mock at the boundary only: integrations (outbound HTTP) and the JWKS client. Never mock our own services or selectors.
- Integration tests use `mock_http` to assert the exact request sent. Service and view tests replace integration functions with `monkeypatch.setattr(<provider module>, "<function>", fake)`.

## Fixtures (`conftest.py`)

| Fixture | Gives you |
|---|---|
| `api_client` | DRF `APIClient` |
| `make_token(**claims)` | a signed Neon Auth-style JWT; override any claim, or `key=` to forge a signature |
| `authenticated_client` | a client signed in as a verified reader (`READER_ID`, not an admin) |
| `admin_client` / `super_admin_client` | a client signed in as `ADMIN_EMAIL`, with an `admins` row of that role |
| `sent_emails` | call it to get every email sent so far as dicts (`from`, `to`, `reply_to`, `subject`, `text`, `html`, `attachments`); emails go to Anymail's test backend |
| `clear_throttle_history` (autouse) | clears rate-limit counters between tests |
| `neon_auth` (autouse) | JWKS replaced by a local key, so no test calls Neon Auth |
| `integration_settings` (autouse) | fake provider keys, Anymail's test email backend, webhook secret `hook:secret`, and `SITE_URL=https://site.test` |
| `block_outbound_http` (autouse) | any real outbound HTTP request fails the test |
| `mock_http(handler)` | routes outbound HTTP to `handler(request) -> httpx.Response`; returns the recorded requests |

Add a fixture to `conftest.py` only when two or more apps need it; otherwise keep it in that app's `tests/conftest.py`.

## Database

- Tests run against a local Postgres 18 when `TEST_DATABASE_URL` is set (the full suite takes about 5 seconds). Start it once; it restarts with Docker:

  ```sh
  docker run -d --name towncrier-test-db --restart unless-stopped -e POSTGRES_USER=towncrier -e POSTGRES_PASSWORD=towncrier -e POSTGRES_DB=towncrier -p 5434:5432 postgres:18
  ```

- Without `TEST_DATABASE_URL`, tests create a `test_<db>` database on the Neon branch in `DATABASE_URL`, through the **direct** host (the pooler leaves sessions open; see `conftest.py`). This takes minutes because every query crosses the internet.
- CI uses its own Postgres 18 service container.
- `--reuse-db` is on by default. After changing models run `uv run pytest --create-db` once.
- If a run is interrupted and the next one says the test database "already exists" or "is being accessed by other users", run with `--create-db`.
