import hashlib
import hmac
from urllib.parse import quote

from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError

BASE_URL = "https://api.paystack.co"
TIMEOUT_SECONDS = 15


def secret_key() -> str:
    if settings.ENVIRONMENT == "production":
        return settings.PAYSTACK_LIVE_SECRET_KEY
    return settings.PAYSTACK_TEST_SECRET_KEY


def is_configured() -> bool:
    return bool(secret_key())


def create_refund(*, transaction: str, amount_kobo: int | None = None, merchant_note: str | None = None) -> dict:
    payload = {"transaction": transaction}
    if amount_kobo:
        payload["amount"] = amount_kobo
    if merchant_note:
        payload["merchant_note"] = merchant_note

    return _call("POST", "/refund", json=payload)


def disable_subscription(*, code: str, token: str) -> dict:
    return _call("POST", "/subscription/disable", json={"code": code, "token": token})


def create_plan(*, name: str, amount_kobo: int, interval: str = "monthly") -> str:
    body = _call("POST", "/plan", json={"name": name, "amount": amount_kobo, "interval": interval, "currency": "NGN"})
    return body["data"]["plan_code"]


def verify_transaction(*, reference: str) -> dict:
    return _call("GET", f"/transaction/verify/{quote(reference, safe='')}")["data"]


def verify_signature(*, body: bytes, signature: str) -> bool:
    key = secret_key()
    if not key:
        return False
    expected = hmac.new(key.encode(), body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


def _call(method: str, path: str, **kwargs) -> dict:
    response = http.request(
        method,
        f"{BASE_URL}{path}",
        headers={"Authorization": f"Bearer {secret_key()}"},
        timeout=TIMEOUT_SECONDS,
        **kwargs,
    )
    body = http.json_or_empty(response)
    if response.is_error or not body.get("status"):
        raise IntegrationError(
            body.get("message") or f"Paystack returned {response.status_code}.", upstream_status=response.status_code
        )
    return body
