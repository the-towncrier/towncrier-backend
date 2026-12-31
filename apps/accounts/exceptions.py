from rest_framework import status

from apps.core.exceptions import ApplicationError


class AdminAlreadyExistsError(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "admin_exists"
    default_message = "An admin with this email already exists."


class InviteNotFoundError(ApplicationError):
    status_code = status.HTTP_404_NOT_FOUND
    default_code = "invite_not_found"
    default_message = "This invite link is not valid."


class InviteExpiredError(ApplicationError):
    status_code = status.HTTP_410_GONE
    default_code = "invite_expired"
    default_message = "This invite link has expired. Ask a super admin to send a new one."


class InviteUsedError(ApplicationError):
    status_code = status.HTTP_410_GONE
    default_code = "invite_used"
    default_message = "This invite has already been used. Sign in instead."


class InviteAccountExistsError(ApplicationError):
    status_code = status.HTTP_409_CONFLICT
    default_code = "account_exists"
    default_message = "An account with this email already exists. Sign in, or reset your password."


class InsufficientTokensError(ApplicationError):
    status_code = status.HTTP_402_PAYMENT_REQUIRED
    default_code = "insufficient_tokens"
    default_message = "You are out of tokens."


class TokenBalanceForbiddenError(ApplicationError):
    status_code = status.HTTP_403_FORBIDDEN
    default_code = "token_balance_forbidden"
    default_message = "Only an admin can change a token balance."
