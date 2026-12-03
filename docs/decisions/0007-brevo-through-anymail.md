# 0007. Email through Brevo, using django-anymail

- Status: Accepted
- Date: 2026-11-29

## Context
Email ran on Resend through a hand-written client in `integrations/resend.py`. The mailing pass needs sending, delivery status and inbound replies to work end to end, and we chose Brevo as the provider. The root domain's mail is hosted on Zoho, and Brevo only parses inbound mail on a domain other than the sending one.

## Decision
Send with Django's mail API and the Anymail Brevo backend (`EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"`). Receive Brevo's tracking and inbound webhooks through Anymail's views at `/anymail/brevo/tracking/` and `/anymail/brevo/inbound/`, handled by signal receivers in `apps/messaging/receivers.py` that call services. Everything is sent from one real mailbox (`BREVO_SENDER_EMAIL`); callers choose only the display name. Replies go to `inbox@reply.thetowncrier.fyi`, whose MX points at Brevo; the root domain stays on Zoho.

## Consequences
- Email is the one provider not reached through `integrations/http.py`: Anymail does the HTTP. `services.send_email` translates Anymail errors into `IntegrationError` and `IntegrationNotConfiguredError`, so callers see the same exceptions as before.
- Tests use Anymail's test backend and Django's `mail.outbox` instead of mocked HTTP.
- Brevo does not sign webhooks. Anymail checks HTTP basic auth from `ANYMAIL_WEBHOOK_SECRET`, and the receivers refuse every event while it is unset.
- The outbox shows real delivery: rows start as `sent` and the tracking webhook moves them to `delivered` or `failed`.
- Switching provider again is a settings change plus the webhook URL, as long as Anymail supports it.
