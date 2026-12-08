from rest_framework import status

from apps.core.exceptions import ApplicationError


class AdminAlreadyExistsError(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "admin_exists"
    default_message = "An admin with this email already exists."


class InsufficientTokensError(ApplicationError):
    status_code = status.HTTP_402_PAYMENT_REQUIRED
    default_code = "insufficient_tokens"
    default_message = "You are out of tokens."


class TokenBalanceForbiddenError(ApplicationError):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "token_balance_forbidden"
    default_message = "Only an admin can change a token balance."
