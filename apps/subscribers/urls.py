from django.urls import path

from apps.subscribers.views import SubscriberListView, SubscriberStatusView

app_name = "subscribers"

urlpatterns = [
    path("subscribers/", SubscriberListView.as_view(), name="subscriber-list"),
    path("subscribers/status/", SubscriberStatusView.as_view(), name="subscriber-status"),
]
