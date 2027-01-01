# 0006. Backend on Google Cloud Run, frontend stays on Vercel

- Status: Replaced by [0008](0008-render.md)
- Date: 2026-11-28

## Context
The backend needs an HTTP service now and background jobs and schedules later (bulk email, retries). Render's free tier sleeps for 30 to 60 seconds; Cloud Run's free tier wakes in seconds.

## Decision
Run the backend as a container on Cloud Run in `europe-west3` (Frankfurt, next to Neon). Use Cloud Tasks for background jobs and Cloud Scheduler for schedules instead of Celery workers and beat. The frontend stays on Vercel.

## Consequences
- No Redis or always-on worker to pay for.
- Background jobs are HTTP endpoints called by Cloud Tasks, so they follow the same view/service rules.
- Cold starts of a few seconds after idle unless a minimum instance is paid for.
- Not deployed yet; deployment docs come with the first deploy.
