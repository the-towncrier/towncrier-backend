from django.urls import path

from apps.messaging.views import (
    BroadcastListView,
    EmailSendView,
    InboxMessageDetailView,
    InboxMessageListView,
    OutboxEmailDetailView,
    OutboxEmailListView,
    SendQueuedEmailsTaskView,
)

app_name = "messaging"

urlpatterns = [
    path("tasks/send-queued-emails/", SendQueuedEmailsTaskView.as_view(), name="send-queued-emails"),
    path("emails/", EmailSendView.as_view(), name="email-send"),
    path("broadcasts/", BroadcastListView.as_view(), name="broadcast-list"),
    path("inbox/", InboxMessageListView.as_view(), name="inbox-list"),
    path("inbox/<uuid:pk>/", InboxMessageDetailView.as_view(), name="inbox-detail"),
    path("outbox/", OutboxEmailListView.as_view(), name="outbox-list"),
    path("outbox/<uuid:pk>/", OutboxEmailDetailView.as_view(), name="outbox-detail"),
]
