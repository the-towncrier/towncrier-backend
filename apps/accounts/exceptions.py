from rest_framework import status

from apps.core.exceptions import ApplicationError


class AdminAlreadyExistsError(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "admin_exists"
    default_message = "An admin with this email already exists."
