from rest_framework import status

from apps.core.exceptions import ApplicationError


class InvalidWebhookSignatureError(ApplicationError):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "invalid_signature"
    default_message = "The webhook signature is not valid."


class InvalidCancelLinkError(ApplicationError):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "invalid_cancel_link"
    default_message = "This cancel link is not valid."


class SubscriptionNotFoundError(ApplicationError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "subscription_not_found"
    default_message = "No monthly gift matches this reference."
