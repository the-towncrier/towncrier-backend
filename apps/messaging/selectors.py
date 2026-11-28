from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.messaging.models import InboxMessage, OutboxEmail

OUTBOX_LIST_LIMIT = 100


def list_inbox_messages() -> QuerySet[InboxMessage]:
    return InboxMessage.objects.order_by("-created_at")


def get_inbox_message(*, message_id) -> InboxMessage:
    return get_object_or_404(InboxMessage, id=message_id)


def list_outbox_emails() -> QuerySet[OutboxEmail]:
    return OutboxEmail.objects.order_by("-created_at")[:OUTBOX_LIST_LIMIT]


def get_outbox_email(*, email_id) -> OutboxEmail:
    return get_object_or_404(OutboxEmail, id=email_id)
