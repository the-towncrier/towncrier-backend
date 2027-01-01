# AGENTS.md

Instructions for anyone (human or AI agent) changing this repository. Read this first, then the docs it links to for the task at hand.

## What this is

The Django REST backend for Towncrier. The React frontend lives in the sibling folder `../towncrier-frontend` and talks to this API over HTTP. We are porting everything server-side out of the frontend into this backend; see [docs/port/status.md](docs/port/status.md) for where that stands.

## Non-negotiables

1. **TDD.** Write or change a failing test first, make it pass, then refactor. No behaviour change lands without a test. See [docs/guides/testing.md](docs/guides/testing.md).
2. **Layers, every time.** Thin views, fat services, selectors for reads, serializers for validation and output, integrations for outbound HTTP, typed exceptions. Each has exactly one home. See [docs/architecture/backend-structure.md](docs/architecture/backend-structure.md).
3. **Uniformity over cleverness.** Do things the way the existing code already does them. If a pattern needs to change, change it everywhere and update the docs in the same change.
4. **No noise.** No narrative comments, no commented-out code, no unused files, modules or apps. A comment is allowed only for a *why* the code cannot express.
5. **Faithful port first.** While porting, reproduce current behaviour (including known bugs) unless told otherwise; record any deliberate difference in [docs/port/status.md](docs/port/status.md).
6. **Secrets stay in `.env`.** Never commit them, print them, or put them in docs or tests.
7. **Authorship.** Commits, PRs and files carry only the human author. No AI attribution of any kind.

## Commands

```sh
uv sync                                         # install
uv run python manage.py runserver 8000          # run
uv run pytest                                   # tests (reuses the test DB; add --create-db after model changes)
uv run ruff check . && uv run ruff format .     # lint + format
uv run python manage.py makemigrations          # after model changes
uv run python manage.py spectacular --validate --fail-on-warn > /dev/null   # OpenAPI schema check
```

## Definition of done

- Tests written first and passing: `uv run pytest`
- `uv run ruff check .` and `uv run ruff format --check .` clean
- `uv run python manage.py makemigrations --check --dry-run` reports no changes
- OpenAPI schema validates (command above)
- Docs updated when behaviour, structure, env vars or decisions change

## Where to look

| Task | Read |
|---|---|
| Understand the system | [docs/architecture/overview.md](docs/architecture/overview.md) |
| Where code goes, naming, layer rules | [docs/architecture/backend-structure.md](docs/architecture/backend-structure.md) |
| Add an endpoint | [docs/guides/adding-an-endpoint.md](docs/guides/adding-an-endpoint.md) |
| Errors and the response envelope | [docs/architecture/errors.md](docs/architecture/errors.md) |
| Auth (Neon Auth JWTs) | [docs/architecture/authentication.md](docs/architecture/authentication.md) |
| Tests | [docs/guides/testing.md](docs/guides/testing.md) |
| Database, migrations, Neon branches | [docs/guides/database.md](docs/guides/database.md) |
| Run locally | [docs/guides/local-development.md](docs/guides/local-development.md) |
| Point Paystack at the backend | [docs/guides/paystack-webhook.md](docs/guides/paystack-webhook.md) |
| Environment variables | [docs/reference/environment.md](docs/reference/environment.md) |
| Why things are the way they are | [docs/decisions/](docs/decisions/README.md) |
| Port progress and known ported bugs | [docs/port/status.md](docs/port/status.md) |
| Deploying or anything that only matters at launch | [../towncrier-frontend/docs/launch.md](../towncrier-frontend/docs/launch.md) (add to it when your change needs a launch step) |
