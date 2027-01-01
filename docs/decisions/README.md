# Architecture decision records

Short records of decisions that shape the codebase and why they were made. Accepted records are not rewritten; a later record supersedes them.

| # | Decision | Status |
|---|---|---|
| [0001](0001-separate-django-backend.md) | Separate Django REST backend; frontend only renders | Accepted |
| [0002](0002-neon-postgres.md) | Neon Postgres instead of Supabase | Accepted |
| [0003](0003-neon-auth-with-bearer-jwt.md) | Neon Auth, verified by Django as Bearer JWTs | Accepted |
| [0004](0004-faithful-port-first.md) | Port behaviour as-is before improving it | Accepted |
| [0005](0005-layered-apps.md) | Services, selectors, serializers, thin views | Accepted |
| [0006](0006-gcp-cloud-run.md) | Backend on Google Cloud Run, frontend stays on Vercel | Replaced by 0008 |
| [0007](0007-brevo-through-anymail.md) | Email through Brevo, using django-anymail | Accepted |
| [0008](0008-render.md) | Backend on Render, background work inside the web process | Accepted |

## Adding a record

Copy this template to `NNNN-short-title.md` with the next number and add it to the table.

```markdown
# NNNN. Title

- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD

## Context
What forces the decision.

## Decision
What we do.

## Consequences
What gets easier, what gets harder, what we must now do.
```
