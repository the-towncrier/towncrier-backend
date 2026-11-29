from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError

TIMEOUT_SECONDS = 15
USER_ALREADY_EXISTS = "USER_ALREADY_EXISTS"


def sign_up(*, email: str, password: str, name: str) -> bool:
    """Create a Neon Auth email/password account; returns False when the account already exists."""
    response = http.request(
        "POST",
        f"{settings.NEON_AUTH_URL}/sign-up/email",
        headers={"Origin": settings.SITE_URL},
        json={"email": email, "password": password, "name": name},
        timeout=TIMEOUT_SECONDS,
    )
    body = http.json_or_empty(response)
    if response.is_error and body.get("code") == USER_ALREADY_EXISTS:
        return False
    if response.is_error:
        raise IntegrationError(
            body.get("message") or f"Neon Auth returned {response.status_code}.", upstream_status=response.status_code
        )
    return True
