from rest_framework import status

from apps.core.exceptions import ApplicationError


class InvalidUnsubscribeLinkError(ApplicationError):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "invalid_unsubscribe_link"
    default_message = "This unsubscribe link is not valid. Use the link from one of our emails."
