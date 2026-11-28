from django.urls import path

from apps.payments.views import (
    BillingActionView,
    DonationDetailView,
    DonationListView,
    StoryRequestDetailView,
    StoryRequestListView,
)

app_name = "payments"

urlpatterns = [
    path("story-requests/", StoryRequestListView.as_view(), name="story-request-list"),
    path("story-requests/<uuid:pk>/", StoryRequestDetailView.as_view(), name="story-request-detail"),
    path("donations/", DonationListView.as_view(), name="donation-list"),
    path("donations/<uuid:pk>/", DonationDetailView.as_view(), name="donation-detail"),
    path("payments/billing-actions/", BillingActionView.as_view(), name="billing-action"),
]
