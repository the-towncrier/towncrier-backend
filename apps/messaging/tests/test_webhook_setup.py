from io import StringIO

import pytest
from django.core.management import call_command

from apps.messaging import services


@pytest.fixture
def brevo_calls(monkeypatch):
    calls = []
    existing = {"transactional": [{"id": 5, "description": services.TRACKING_WEBHOOK_NAME}], "inbound": []}
    monkeypatch.setattr(services.brevo, "list_webhooks", lambda *, type: existing[type])
    monkeypatch.setattr(services.brevo, "update_webhook", lambda **kwargs: calls.append(("update", kwargs)))
    monkeypatch.setattr(services.brevo, "create_webhook", lambda **kwargs: calls.append(("create", kwargs)) or 9)
    return calls


def test_webhooks_are_updated_or_created_with_the_secret_in_the_url(brevo_calls, settings):
    settings.ANYMAIL = {**settings.ANYMAIL, "WEBHOOK_SECRET": "hook:p@ss"}

    result = services.configure_brevo_webhooks(base_url="https://abc.trycloudflare.com/")

    assert result == [(services.TRACKING_WEBHOOK_NAME, "updated"), (services.INBOUND_WEBHOOK_NAME, "created")]
    (_, update), (_, create) = brevo_calls
    assert update["webhook_id"] == 5
    assert update["payload"]["url"] == "https://hook:p%40ss@abc.trycloudflare.com/anymail/brevo/tracking/"
    assert "delivered" in update["payload"]["events"]
    assert create["payload"] == {
        "type": "inbound",
        "events": ["inboundEmailProcessed"],
        "domain": "reply.thetowncrier.fyi",
        "description": services.INBOUND_WEBHOOK_NAME,
        "url": "https://hook:p%40ss@abc.trycloudflare.com/anymail/brevo/inbound/",
    }


def test_webhooks_are_not_set_up_without_a_secret(brevo_calls, settings):
    settings.ANYMAIL = {"BREVO_API_KEY": "k"}

    with pytest.raises(services.IntegrationNotConfiguredError):
        services.configure_brevo_webhooks(base_url="https://abc.trycloudflare.com")
    assert brevo_calls == []


def test_command_reports_without_printing_the_secret(brevo_calls):
    out = StringIO()

    call_command("configure_brevo_webhooks", "https://abc.trycloudflare.com", stdout=out)

    assert "updated" in out.getvalue()
    assert "created" in out.getvalue()
    assert "secret" not in out.getvalue()
