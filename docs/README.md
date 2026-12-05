# Documentation

| Section | Contents |
|---|---|
| [architecture/](architecture/) | How the system and this codebase are built |
| [guides/](guides/) | How to do a specific job |
| [reference/](reference/) | Lookup tables |
| [decisions/](decisions/README.md) | Architecture decision records (why) |
| [port/](port/status.md) | Progress of moving server-side work out of the frontend |

## Architecture

- [overview.md](architecture/overview.md): system context, hosting, request flow
- [backend-structure.md](architecture/backend-structure.md): apps, layers, naming, dependency rules
- [authentication.md](architecture/authentication.md): Neon Auth and JWT verification
- [errors.md](architecture/errors.md): exceptions and the error envelope

## Guides

- [local-development.md](guides/local-development.md)
- [testing.md](guides/testing.md)
- [adding-an-endpoint.md](guides/adding-an-endpoint.md)
- [database.md](guides/database.md)

## Reference

- [environment.md](reference/environment.md)

## Project-wide plans (in the frontend repository)

- [launch.md](../../towncrier-frontend/docs/launch.md): launch checklist (deploy, settings, webhooks, monitoring)
- [audit-2026-11.md](../../towncrier-frontend/docs/audit-2026-11.md): audit and phased plan
- [known-gaps.md](../../towncrier-frontend/docs/known-gaps.md): known problems outside the plan

## Writing docs

- One topic per file. Link instead of repeating.
- Add new files to this index and, if agents need them for a task, to the table in [AGENTS.md](../AGENTS.md).
- Record decisions as new ADRs in [decisions/](decisions/README.md); never rewrite an accepted one, supersede it.
- Keep docs true: a change that makes a doc wrong updates the doc in the same commit.
