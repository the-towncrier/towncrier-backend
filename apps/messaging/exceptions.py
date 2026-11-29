from rest_framework import status

from apps.core.exceptions import ApplicationError


class InvalidWebhookSignatureError(ApplicationError):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "invalid_webhook_signature"
    default_message = "The webhook signature is missing or invalid."
