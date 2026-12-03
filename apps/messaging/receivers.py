from anymail.exceptions import AnymailWebhookValidationFailure
from anymail.signals import inbound, tracking
from django.conf import settings
from django.dispatch import receiver

from apps.messaging import services


def _require_webhook_secret():
    # Anymail accepts unauthenticated webhooks (with a warning) when no secret is set; refuse instead.
    if not settings.ANYMAIL.get("WEBHOOK_SECRET"):
        raise AnymailWebhookValidationFailure("ANYMAIL_WEBHOOK_SECRET is not configured on the server")


@receiver(inbound, dispatch_uid="messaging_inbound_email")
def handle_inbound(sender, event, esp_name, **kwargs):
    _require_webhook_secret()
    services.receive_inbound_email(message=event.message, event_id=event.event_id)


@receiver(tracking, dispatch_uid="messaging_delivery_event")
def handle_tracking(sender, event, esp_name, **kwargs):
    _require_webhook_secret()
    services.record_delivery_event(message_id=event.message_id, event_type=event.event_type)
