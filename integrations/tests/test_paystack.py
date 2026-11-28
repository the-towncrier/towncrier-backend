import json

import httpx
import pytest

from integrations import paystack
from integrations.exceptions import IntegrationError


@pytest.fixture(autouse=True)
def paystack_key(settings):
    settings.PAYSTACK_SECRET_KEY = "sk_test_x"


def test_create_refund_posts_transaction_and_returns_body(mock_http):
    body = {"status": True, "message": "Refund has been queued", "data": {"id": 1}}
    requests = mock_http(lambda request: httpx.Response(200, json=body))

    assert paystack.create_refund(transaction="T1", amount_kobo=50000, merchant_note="dup") == body
    request = requests[0]
    assert request.url == "https://api.paystack.co/refund"
    assert request.headers["Authorization"] == "Bearer sk_test_x"
    assert json.loads(request.content) == {"transaction": "T1", "amount": 50000, "merchant_note": "dup"}


def test_create_refund_omits_optional_fields(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"status": True}))

    paystack.create_refund(transaction="T1")

    assert json.loads(requests[0].content) == {"transaction": "T1"}


@pytest.mark.parametrize(
    "response",
    [
        pytest.param(httpx.Response(400, json={"status": False, "message": "Bad"}), id="error-status"),
        pytest.param(httpx.Response(200, json={"status": False}), id="status-false"),
    ],
)
def test_failed_refund_raises(mock_http, response):
    mock_http(lambda request: response)

    with pytest.raises(IntegrationError):
        paystack.create_refund(transaction="T1")


def test_is_configured_follows_the_key(settings):
    assert paystack.is_configured()

    settings.PAYSTACK_SECRET_KEY = ""

    assert not paystack.is_configured()
