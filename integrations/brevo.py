from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

BASE_URL = "https://api.brevo.com/v3"
TIMEOUT_SECONDS = 15


def list_webhooks(*, type: str) -> list[dict]:
    response = _request("GET", "/webhooks", params={"type": type})
    body = http.json_or_empty(response)
    # Brevo answers an empty list with 400 document_not_found.
    if response.status_code == 400 and body.get("code") == "document_not_found":
        return []
    _raise_for_error(response, body)
    return body.get("webhooks", [])


def create_webhook(*, payload: dict) -> int:
    response = _request("POST", "/webhooks", json=payload)
    body = http.json_or_empty(response)
    _raise_for_error(response, body)
    return body.get("id")


def update_webhook(*, webhook_id: int, payload: dict) -> None:
    response = _request("PUT", f"/webhooks/{webhook_id}", json=payload)
    _raise_for_error(response, http.json_or_empty(response))


def _raise_for_error(response, body: dict) -> None:
    if response.is_error:
        raise IntegrationError(
            body.get("message") or f"Brevo returned {response.status_code}.", upstream_status=response.status_code
        )


def _request(method: str, path: str, **kwargs):
    api_key = settings.ANYMAIL.get("BREVO_API_KEY")
    if not api_key:
        raise IntegrationNotConfiguredError("BREVO_API_KEY is not configured on the server")
    return http.request(method, f"{BASE_URL}{path}", headers={"api-key": api_key}, timeout=TIMEOUT_SECONDS, **kwargs)
