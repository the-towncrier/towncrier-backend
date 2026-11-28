# 0001. Separate Django REST backend

- Status: Accepted
- Date: 2026-11-28

## Context
The original app runs nearly all business logic in the browser: database writes with the public Supabase key, admin login, token balances, payment confirmation and email sending. A handful of Vercel functions only proxy secret keys. The audit (`../towncrier-frontend/docs/audit-2026-11.md`) shows this is the root of most security and reliability problems.

## Decision
Build a standalone Django REST Framework backend in its own repository. Everything that should run on a server moves there; the frontend only renders and calls the API over HTTP.

## Consequences
- One place for business rules, validation, secrets and data access.
- The frontend's data functions keep their signatures but call the API, so components do not change during the port.
- Two deployables and an HTTP contract to keep in sync; OpenAPI (`/api/docs/`) is the contract.
