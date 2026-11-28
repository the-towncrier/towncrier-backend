from django.urls import path

from apps.messaging.views import EmailSendView, ResendInboundWebhookView

app_name = "messaging"

urlpatterns = [
    path("emails/", EmailSendView.as_view(), name="email-send"),
    path("webhooks/resend/inbound/", ResendInboundWebhookView.as_view(), name="resend-inbound-webhook"),
]
