# 0008. Backend on Render, background work inside the web process

- Status: Accepted
- Date: 2027-01-01
- Replaces: [0006](0006-gcp-cloud-run.md)

## Context
Launch must cost nothing. Google Cloud asked for a prepayment before its free trial. Render's free web service needs none, but has no worker, no scheduled jobs and no one-off jobs, and sleeps after 15 idle minutes.

## Decision
Run the container on a free Render web service in Frankfurt. The web process does its own background work: a new story or broadcast starts on a thread once its row is committed, and a sweeper thread cleans up every 15 minutes (`apps/core/sweeper.py`). The start command applies migrations. An outside monitor requests `/api/health/` every 10 minutes so the service stays awake. The database is the queue; there is no Redis.

## Consequences
- No Google Cloud, no task endpoints, no scheduler credentials.
- A restart stops work in progress. Queued rows are picked up by the sweeper; a story that was half written is failed and its token refunded after 10 minutes.
- Render says free instances are not for production. Moving to a paid instance needs no code change.
- The sweeper wakes the Neon compute; a shorter interval uses more of the free compute hours.
