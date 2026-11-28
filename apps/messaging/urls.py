from django.urls import path

from apps.messaging.views import (
    EmailSendView,
    InboxMessageDetailView,
    InboxMessageListView,
    OutboxEmailDetailView,
    OutboxEmailListView,
    ResendInboundWebhookView,
)

app_name = "messaging"

urlpatterns = [
    path("emails/", EmailSendView.as_view(), name="email-send"),
    path("inbox/", InboxMessageListView.as_view(), name="inbox-list"),
    path("inbox/<uuid:pk>/", InboxMessageDetailView.as_view(), name="inbox-detail"),
    path("outbox/", OutboxEmailListView.as_view(), name="outbox-list"),
    path("outbox/<uuid:pk>/", OutboxEmailDetailView.as_view(), name="outbox-detail"),
    path("webhooks/resend/inbound/", ResendInboundWebhookView.as_view(), name="resend-inbound-webhook"),
]
