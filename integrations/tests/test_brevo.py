import json

import httpx
import pytest

from integrations import brevo
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError


def test_list_webhooks_returns_the_webhooks_of_a_type(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"webhooks": [{"id": 1}]}))

    assert brevo.list_webhooks(type="inbound") == [{"id": 1}]
    assert requests[0].url == "https://api.brevo.com/v3/webhooks?type=inbound"
    assert requests[0].headers["api-key"] == "test-brevo-key"


def test_list_webhooks_treats_brevos_not_found_as_empty(mock_http):
    mock_http(lambda request: httpx.Response(400, json={"code": "document_not_found", "message": "none"}))

    assert brevo.list_webhooks(type="inbound") == []


def test_create_webhook_posts_and_returns_the_id(mock_http):
    requests = mock_http(lambda request: httpx.Response(201, json={"id": 7}))

    assert brevo.create_webhook(payload={"url": "https://x"}) == 7
    assert requests[0].method == "POST"
    assert json.loads(requests[0].content) == {"url": "https://x"}


def test_update_webhook_puts_to_the_webhook(mock_http):
    requests = mock_http(lambda request: httpx.Response(204))

    brevo.update_webhook(webhook_id=7, payload={"url": "https://y"})

    assert requests[0].method == "PUT"
    assert requests[0].url == "https://api.brevo.com/v3/webhooks/7"


def test_errors_carry_brevos_message(mock_http):
    mock_http(lambda request: httpx.Response(400, json={"code": "invalid_parameter", "message": "Bad url"}))

    with pytest.raises(IntegrationError, match="Bad url"):
        brevo.create_webhook(payload={})


def test_missing_key_is_not_configured(settings):
    settings.ANYMAIL = {}

    with pytest.raises(IntegrationNotConfiguredError):
        brevo.list_webhooks(type="inbound")
