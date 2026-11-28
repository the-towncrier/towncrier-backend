import json

import httpx
import pytest

from integrations import resend
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError


def test_send_email_posts_payload_and_returns_body(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"id": "email-1"}))

    assert resend.send_email(payload={"to": ["a@b.co"], "subject": "Hi"}) == {"id": "email-1"}
    request = requests[0]
    assert request.url == "https://api.resend.com/emails"
    assert request.headers["Authorization"] == "Bearer test-resend-key"
    assert json.loads(request.content) == {"to": ["a@b.co"], "subject": "Hi"}


def test_send_email_error_keeps_upstream_message(mock_http):
    mock_http(lambda request: httpx.Response(422, json={"message": "Invalid `to` field."}))

    with pytest.raises(IntegrationError) as exc_info:
        resend.send_email(payload={})

    assert exc_info.value.upstream_status == 422
    assert exc_info.value.message == "Invalid `to` field."


def test_get_received_email_fetches_by_id(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"text": "Hello"}))

    assert resend.get_received_email(email_id="abc") == {"text": "Hello"}
    assert requests[0].url == "https://api.resend.com/emails/receiving/abc"


def test_missing_key_raises_not_configured(settings):
    settings.RESEND_API_KEY = ""

    with pytest.raises(IntegrationNotConfiguredError):
        resend.send_email(payload={})
