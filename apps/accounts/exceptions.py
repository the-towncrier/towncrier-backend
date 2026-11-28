from rest_framework import status

from apps.core.exceptions import ApplicationError


class InvalidAdminCredentialsError(ApplicationError):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "invalid_admin_credentials"
    default_message = "Invalid admin credentials"


class AdminAlreadyExistsError(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "admin_exists"
    default_message = "An admin with this email already exists."
