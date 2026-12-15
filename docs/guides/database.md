# Database

Postgres on Neon. Decision record: [ADR 0002](../decisions/0002-neon-postgres.md).

## Branches

| Branch | Used by |
|---|---|
| `production` | production backend |
| `staging` | local development, tests, staging backend |

Each branch has its own data and its own Neon Auth users. Create throwaway branches for risky migrations or experiments and delete them afterwards.

## Connections

- The app uses the **pooled** connection string (host contains `-pooler`). PgBouncer runs in transaction mode, so server-side cursors are disabled in settings and `CONN_MAX_AGE` defaults to 60 seconds. Connections are reused: a new one to Neon costs about 1.2 s, a reused one about 0.15 s.
- Tests switch to the direct host automatically; see [testing.md](testing.md).

## Migrations

- Django migrations are the only way the schema changes. No SQL run by hand, no dashboard edits.
- After changing models: `uv run python manage.py makemigrations`, review the file, commit it with the model change.
- Never edit a migration that has been applied to `production`; add a new one.
- `makemigrations --check --dry-run` must report no changes before a commit.

## Ported tables

The nine tables ported from Supabase keep their names (`admins`, `newsletter_subscribers`, `story_requests`, `donations`, `user_profiles`, `user_stories`, `inbox_messages`, `outbox_emails`, `referrals`) so data can be copied across with plain SQL.

| Former Supabase feature | Now |
|---|---|
| `generate_story_slug()` trigger | `UserStory.save()` |
| `handle_new_user()` trigger on `auth.users` | the frontend upserts the profile after sign-in (`PUT /api/profiles/{id}/`) |
| Foreign keys to `auth.users` | plain UUID columns holding the Neon Auth user id |
| Row level security policies | replaced by API permissions |
| Realtime publication | not ported |
