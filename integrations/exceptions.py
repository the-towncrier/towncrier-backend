from rest_framework import status

from apps.core.exceptions import ApplicationError


class IntegrationError(ApplicationError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_code = "integration_error"
    default_message = "An external service failed."

    def __init__(self, message=None, *, upstream_status: int | None = None, code=None, details=None):
        super().__init__(message, code=code, details=details)
        self.upstream_status = upstream_status


class IntegrationNotConfiguredError(ApplicationError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_code = "integration_not_configured"
    default_message = "An external service is not configured."
