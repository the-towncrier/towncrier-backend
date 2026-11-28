from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

BASE_URL = "https://api.resend.com"
TIMEOUT_SECONDS = 15


def send_email(*, payload: dict) -> dict:
    response = _request("POST", "/emails", json=payload)
    body = http.json_or_empty(response)
    if response.is_error:
        raise IntegrationError(
            body.get("message") or f"Resend returned {response.status_code}.",
            upstream_status=response.status_code,
            details=body or None,
        )
    return body


def get_received_email(*, email_id: str) -> dict:
    response = _request("GET", f"/emails/receiving/{email_id}")
    if response.is_error:
        raise IntegrationError(f"Resend returned {response.status_code}.", upstream_status=response.status_code)
    return http.json_or_empty(response)


def _request(method: str, path: str, **kwargs):
    if not settings.RESEND_API_KEY:
        raise IntegrationNotConfiguredError("RESEND_API_KEY is not configured on the server")
    return http.request(
        method,
        f"{BASE_URL}{path}",
        headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
        timeout=TIMEOUT_SECONDS,
        **kwargs,
    )
