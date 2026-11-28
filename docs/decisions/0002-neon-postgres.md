# 0002. Neon Postgres instead of Supabase

- Status: Accepted
- Date: 2026-11-28

## Context
Once the backend owns data access, Supabase's browser-facing features (PostgREST, row level security, realtime) are no longer used. The Supabase free plan also blocked creating a staging project. There are no real users or data to migrate.

## Decision
Use Neon Postgres (AWS `eu-central-1`, Frankfurt) with a `production` and a `staging` branch. Django migrations own the schema.

## Consequences
- Free, instant branches for staging and experiments.
- Scale-to-zero; the first query after idle is slower.
- Connections go through Neon's PgBouncer pooler (transaction mode): no server-side cursors, tests use the direct host.
- Supabase auth, triggers and realtime must be replaced (see [0003](0003-neon-auth-with-bearer-jwt.md) and [../guides/database.md](../guides/database.md)).
