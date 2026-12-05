from django.urls import path

from apps.subscribers.views import (
    SubscriberListView,
    SubscriberResubscribeView,
    SubscriberStatusView,
    SubscriberUnsubscribeView,
)

app_name = "subscribers"

urlpatterns = [
    path("subscribers/", SubscriberListView.as_view(), name="subscriber-list"),
    path("subscribers/status/", SubscriberStatusView.as_view(), name="subscriber-status"),
    path("subscribers/unsubscribe/", SubscriberUnsubscribeView.as_view(), name="subscriber-unsubscribe"),
    path("subscribers/resubscribe/", SubscriberResubscribeView.as_view(), name="subscriber-resubscribe"),
]
