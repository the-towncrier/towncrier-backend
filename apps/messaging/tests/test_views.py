import base64
import hashlib
import hmac
import json
import time
import uuid

import pytest

from apps.messaging.models import InboxMessage, OutboxEmail
from integrations import resend
from integrations.exceptions import IntegrationError


def test_send_email_returns_the_resend_id(admin_client, monkeypatch):
    payloads = []
    monkeypatch.setattr(resend, "send_email", lambda *, payload: payloads.append(payload) or {"id": "e1"})

    response = admin_client.post(
        "/api/emails/",
        {"from": "Ed <ed@thetowncrier.fyi>", "to": ["a@b.co"], "subject": "Hi", "html": "<p>Hi</p>"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json() == {"id": "e1"}
    assert payloads[0]["from"] == "Ed <ed@thetowncrier.fyi>"


def test_send_email_validates_input(admin_client):
    response = admin_client.post("/api/emails/", {"to": [], "subject": "Hi"}, format="json")

    assert response.status_code == 400
    assert set(response.json()["error"]["details"]) == {"to", "html"}


def test_send_email_failure_carries_the_resend_message(admin_client, monkeypatch):
    def fail(*, payload):
        raise IntegrationError("Invalid `to` field.", upstream_status=422)

    monkeypatch.setattr(resend, "send_email", fail)

    response = admin_client.post("/api/emails/", {"to": ["x"], "subject": "Hi", "html": "x"}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["message"] == "Invalid `to` field."


WEBHOOK_KEY = b"webhook-signing-key"


@pytest.fixture(autouse=True)
def webhook_secret(settings):
    settings.RESEND_WEBHOOK_SECRET = "whsec_" + base64.b64encode(WEBHOOK_KEY).decode()


def post_webhook(api_client, payload, *, key=WEBHOOK_KEY, timestamp=None):
    body = json.dumps(payload)
    message_id = "msg_1"
    timestamp = str(timestamp or int(time.time()))
    digest = hmac.new(key, f"{message_id}.{timestamp}.{body}".encode(), hashlib.sha256).digest()
    return api_client.post(
        "/api/webhooks/resend/inbound/",
        body,
        content_type="application/json",
        HTTP_SVIX_ID=message_id,
        HTTP_SVIX_TIMESTAMP=timestamp,
        HTTP_SVIX_SIGNATURE=f"v1,{base64.b64encode(digest).decode()}",
    )


@pytest.mark.django_db
def test_inbound_webhook_saves_the_message(api_client):
    response = post_webhook(api_client, {"data": {"from": "Ada <ada@example.com>", "subject": "Hi", "text": "Hello"}})

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Inbound email received and saved to inbox_messages"
    assert body["record"]["sender_email"] == "ada@example.com"


def test_inbound_webhook_rejects_non_object_bodies(api_client):
    response = post_webhook(api_client, [1, 2])

    assert response.status_code == 400


@pytest.mark.django_db
def test_create_inbox_message_keeps_a_client_supplied_id(admin_client):
    message_id = uuid.uuid4()

    response = admin_client.post(
        "/api/inbox/",
        {
            "id": str(message_id),
            "sender_name": "Amina",
            "sender_email": "amina@x.co",
            "subject": "Archive",
            "content": "Hello",
            "message_type": "direct_message",
            "source_context": "Contact form",
            "starred": True,
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["id"] == str(message_id)
    assert InboxMessage.objects.get().starred is True


@pytest.mark.django_db
def test_list_inbox_newest_first(admin_client):
    InboxMessage.objects.create(sender_email="old@x.co", content="a")
    InboxMessage.objects.create(sender_email="new@x.co", content="b")

    response = admin_client.get("/api/inbox/")

    assert [row["sender_email"] for row in response.json()] == ["new@x.co", "old@x.co"]


@pytest.mark.django_db
def test_get_and_patch_inbox_message(admin_client):
    message = InboxMessage.objects.create(sender_email="a@x.co", content="a")
    reply = {"id": "r1", "admin_email": "ed@x.co", "subject": "Re", "body_html": "<p>Hi</p>", "sent_at": "now"}

    patched = admin_client.patch(
        f"/api/inbox/{message.id}/", {"status": "replied", "starred": True, "replies": [reply]}, format="json"
    )
    fetched = admin_client.get(f"/api/inbox/{message.id}/")

    assert patched.status_code == 200
    assert fetched.json()["status"] == "replied"
    assert fetched.json()["replies"] == [reply]


@pytest.mark.django_db
def test_patch_inbox_rejects_unknown_status(admin_client):
    message = InboxMessage.objects.create(sender_email="a@x.co", content="a")

    response = admin_client.patch(f"/api/inbox/{message.id}/", {"status": "spam"}, format="json")

    assert response.status_code == 400


@pytest.mark.django_db
def test_delete_one_and_all_inbox_messages(admin_client):
    keep = InboxMessage.objects.create(sender_email="a@x.co", content="a")
    remove = InboxMessage.objects.create(sender_email="b@x.co", content="b")

    assert admin_client.delete(f"/api/inbox/{remove.id}/").status_code == 204
    assert list(InboxMessage.objects.values_list("id", flat=True)) == [keep.id]
    assert admin_client.delete("/api/inbox/").status_code == 204
    assert not InboxMessage.objects.exists()


@pytest.mark.django_db
def test_record_and_list_outbox_emails(admin_client):
    response = admin_client.post(
        "/api/outbox/",
        {
            "recipient_email": "a@x.co",
            "recipient_name": "a",
            "admin_name": "Ed",
            "subject": "Hi",
            "template_id": "welcome",
            "template_name": "Welcome",
            "category": "dispatch",
            "status": "delivered",
            "resend_id": "e1",
            "body_preview": "Hello",
        },
        format="json",
    )

    assert response.status_code == 201
    assert [row["resend_id"] for row in admin_client.get("/api/outbox/").json()] == ["e1"]


@pytest.mark.django_db
def test_outbox_list_is_capped_at_100(admin_client):
    OutboxEmail.objects.bulk_create(
        OutboxEmail(recipient_email=f"r{i}@x.co", subject="s", template_id="t") for i in range(101)
    )

    assert len(admin_client.get("/api/outbox/").json()) == 100


@pytest.mark.django_db
def test_delete_one_and_all_outbox_emails(admin_client):
    first = OutboxEmail.objects.create(recipient_email="a@x.co", subject="s", template_id="t")
    OutboxEmail.objects.create(recipient_email="b@x.co", subject="s", template_id="t")

    assert admin_client.delete(f"/api/outbox/{first.id}/").status_code == 204
    assert OutboxEmail.objects.count() == 1
    assert admin_client.delete("/api/outbox/").status_code == 204
    assert not OutboxEmail.objects.exists()


@pytest.mark.django_db
def test_inbound_webhook_rejects_a_bad_signature(api_client):
    response = post_webhook(api_client, {"data": {"text": "forged"}}, key=b"wrong-key")

    assert response.status_code == 401
    assert not InboxMessage.objects.exists()


@pytest.mark.django_db
def test_inbound_webhook_rejects_an_old_timestamp(api_client):
    response = post_webhook(api_client, {"data": {"text": "replayed"}}, timestamp=int(time.time()) - 600)

    assert response.status_code == 401


@pytest.mark.django_db
def test_inbound_webhook_rejects_unsigned_requests(api_client):
    response = api_client.post("/api/webhooks/resend/inbound/", {"data": {"text": "x"}}, format="json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_inbound_webhook_fails_closed_without_a_secret(api_client, settings):
    settings.RESEND_WEBHOOK_SECRET = ""

    assert post_webhook(api_client, {"data": {"text": "x"}}).status_code == 500


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/api/emails/"), ("get", "/api/inbox/"), ("get", "/api/outbox/"), ("delete", "/api/outbox/")],
)
def test_email_and_mailboxes_are_admin_only(api_client, authenticated_client, method, path):
    assert getattr(api_client, method)(path, {}, format="json").status_code == 401
    assert getattr(authenticated_client, method)(path, {}, format="json").status_code == 403
