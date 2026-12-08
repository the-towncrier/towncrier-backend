import json

import httpx
import pytest

from integrations import paystack
from integrations.exceptions import IntegrationError


@pytest.fixture(autouse=True)
def paystack_key(settings):
    settings.PAYSTACK_TEST_SECRET_KEY = "sk_test_x"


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

    settings.PAYSTACK_TEST_SECRET_KEY = ""

    assert not paystack.is_configured()


def test_production_uses_the_live_key(mock_http, settings):
    settings.ENVIRONMENT = "production"
    settings.PAYSTACK_LIVE_SECRET_KEY = "sk_live_x"
    requests = mock_http(lambda request: httpx.Response(200, json={"status": True}))

    paystack.create_refund(transaction="T1")

    assert requests[0].headers["Authorization"] == "Bearer sk_live_x"


def test_production_without_a_live_key_is_not_configured(settings):
    settings.ENVIRONMENT = "production"
    settings.PAYSTACK_LIVE_SECRET_KEY = ""

    assert not paystack.is_configured()


def test_disable_subscription_posts_the_code_and_token(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"status": True, "message": "Subscription disabled"}))

    paystack.disable_subscription(code="SUB_1", token="tok")

    request = requests[0]
    assert str(request.url) == "https://api.paystack.co/subscription/disable"
    assert request.headers["Authorization"] == "Bearer sk_test_x"
    assert json.loads(request.content) == {"code": "SUB_1", "token": "tok"}


def test_failed_disable_raises(mock_http):
    mock_http(lambda request: httpx.Response(400, json={"status": False, "message": "Bad token"}))

    with pytest.raises(IntegrationError):
        paystack.disable_subscription(code="SUB_1", token="tok")


def test_create_plan_posts_a_monthly_plan_and_returns_its_code(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"status": True, "data": {"plan_code": "PLN_1"}}))

    assert paystack.create_plan(name="Gift", amount_kobo=150000) == "PLN_1"

    assert str(requests[0].url) == "https://api.paystack.co/plan"
    assert json.loads(requests[0].content) == {
        "name": "Gift",
        "amount": 150000,
        "interval": "monthly",
        "currency": "NGN",
    }
