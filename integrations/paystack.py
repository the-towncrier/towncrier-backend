from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError

BASE_URL = "https://api.paystack.co"
TIMEOUT_SECONDS = 15


def is_configured() -> bool:
    return bool(settings.PAYSTACK_SECRET_KEY)


def create_refund(*, transaction: str, amount_kobo: int | None = None, merchant_note: str | None = None) -> dict:
    payload = {"transaction": transaction}
    if amount_kobo:
        payload["amount"] = amount_kobo
    if merchant_note:
        payload["merchant_note"] = merchant_note

    response = http.request(
        "POST",
        f"{BASE_URL}/refund",
        headers={"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"},
        json=payload,
        timeout=TIMEOUT_SECONDS,
    )
    body = http.json_or_empty(response)
    if response.is_error or not body.get("status"):
        raise IntegrationError(
            body.get("message") or f"Paystack returned {response.status_code}.", upstream_status=response.status_code
        )
    return body
