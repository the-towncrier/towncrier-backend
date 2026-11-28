import pytest

from integrations import resend
from integrations.exceptions import IntegrationError


def test_send_email_returns_the_resend_id(api_client, monkeypatch):
    payloads = []
    monkeypatch.setattr(resend, "send_email", lambda *, payload: payloads.append(payload) or {"id": "e1"})

    response = api_client.post(
        "/api/emails/",
        {"from": "Ed <ed@thetowncrier.fyi>", "to": ["a@b.co"], "subject": "Hi", "html": "<p>Hi</p>"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json() == {"id": "e1"}
    assert payloads[0]["from"] == "Ed <ed@thetowncrier.fyi>"


def test_send_email_validates_input(api_client):
    response = api_client.post("/api/emails/", {"to": [], "subject": "Hi"}, format="json")

    assert response.status_code == 400
    assert set(response.json()["error"]["details"]) == {"to", "html"}


def test_send_email_failure_carries_the_resend_message(api_client, monkeypatch):
    def fail(*, payload):
        raise IntegrationError("Invalid `to` field.", upstream_status=422)

    monkeypatch.setattr(resend, "send_email", fail)

    response = api_client.post("/api/emails/", {"to": ["x"], "subject": "Hi", "html": "x"}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["message"] == "Invalid `to` field."


@pytest.mark.django_db
def test_inbound_webhook_saves_the_message(api_client):
    response = api_client.post(
        "/api/webhooks/resend/inbound/",
        {"data": {"from": "Ada <ada@example.com>", "subject": "Hi", "text": "Hello"}},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Inbound email received and saved to inbox_messages"
    assert body["record"]["sender_email"] == "ada@example.com"


def test_inbound_webhook_rejects_non_object_bodies(api_client):
    response = api_client.post("/api/webhooks/resend/inbound/", [1, 2], format="json")

    assert response.status_code == 400
