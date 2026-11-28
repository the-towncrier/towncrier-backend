from django.urls import path

from apps.payments.views import BillingActionView

app_name = "payments"

urlpatterns = [
    path("payments/billing-actions/", BillingActionView.as_view(), name="billing-action"),
]
