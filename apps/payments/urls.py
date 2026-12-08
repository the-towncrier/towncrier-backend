from django.urls import path

from apps.payments.views import (
    BillingActionView,
    CancelSubscriptionView,
    CheckoutView,
    DonationDetailView,
    DonationListView,
    ExpireSubscriptionGraceView,
    PaystackWebhookView,
    PriceListView,
    StoryRequestDetailView,
    StoryRequestListView,
    VerifyPaymentView,
)

app_name = "payments"

urlpatterns = [
    path("story-requests/", StoryRequestListView.as_view(), name="story-request-list"),
    path("story-requests/<uuid:pk>/", StoryRequestDetailView.as_view(), name="story-request-detail"),
    path("donations/", DonationListView.as_view(), name="donation-list"),
    path("donations/subscriptions/cancel/", CancelSubscriptionView.as_view(), name="cancel-subscription"),
    path("donations/<uuid:pk>/", DonationDetailView.as_view(), name="donation-detail"),
    path("tasks/expire-subscription-grace/", ExpireSubscriptionGraceView.as_view(), name="expire-subscription-grace"),
    path("payments/billing-actions/", BillingActionView.as_view(), name="billing-action"),
    path("payments/prices/", PriceListView.as_view(), name="price-list"),
    path("payments/checkout/", CheckoutView.as_view(), name="checkout"),
    path("payments/paystack/webhook/", PaystackWebhookView.as_view(), name="paystack-webhook"),
    path("payments/<str:reference>/verify/", VerifyPaymentView.as_view(), name="verify-payment"),
]
