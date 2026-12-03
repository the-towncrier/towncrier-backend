import base64
import uuid

import pytest

from apps.messaging.models import InboxMessage, OutboxEmail

BASIC_AUTH = "Basic " + base64.b64encode(b"hook:secret").decode()


def test_send_email_returns_the_provider_id(admin_client, sent_emails):
    response = admin_client.post(
        "/api/emails/",
        {"from": "Ed <ed@thetowncrier.fyi>", "to": ["a@b.co"], "subject": "Hi", "html": "<p>Hi</p>"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json() == {"id": "0"}
    assert sent_emails()[0]["from"] == "Ed <info@thetowncrier.fyi>"


def test_send_email_validates_input(admin_client):
    response = admin_client.post("/api/emails/", {"to": [], "subject": "Hi"}, format="json")

    assert response.status_code == 400
    assert set(response.json()["error"]["details"]) == {"to", "html"}


def brevo_inbound(**headers):
    headers = {
        "Message-ID": "<m1@example.com>",
        "From": "Ada <ada@example.com>",
        "To": "inbox@reply.thetowncrier.fyi",
        "Subject": "Hi",
        **headers,
    }
    return {
        "items": [
            {
                "Uuid": ["u1"],
                "Headers": headers,
                "RawTextBody": "Hello\n\n> quoted",
                "ExtractedMarkdownMessage": "Hello",
            }
        ]
    }


def post_webhook(api_client, path, payload, *, auth=BASIC_AUTH):
    extra = {"HTTP_AUTHORIZATION": auth} if auth else {}
    return api_client.post(f"/anymail/brevo/{path}/", payload, format="json", **extra)


@pytest.mark.django_db
def test_inbound_webhook_saves_the_reply_once(api_client):
    first = post_webhook(api_client, "inbound", brevo_inbound())
    retry = post_webhook(api_client, "inbound", brevo_inbound())

    assert first.status_code == retry.status_code == 200
    message = InboxMessage.objects.get()
    assert message.sender_email == "ada@example.com"
    assert message.content == "Hello"
    assert message.provider_message_id == "<m1@example.com>"


@pytest.mark.django_db
def test_tracking_webhook_marks_the_outbox_email_delivered(api_client):
    email = OutboxEmail.objects.create(
        recipient_email="a@b.co", subject="s", template_id="t", provider_message_id="<m1>"
    )

    response = post_webhook(
        api_client, "tracking", {"event": "delivered", "message-id": "<m1>", "email": "a@b.co", "ts_epoch": 1}
    )

    assert response.status_code == 200
    email.refresh_from_db()
    assert email.status == "delivered"


@pytest.mark.django_db
@pytest.mark.parametrize("auth", [None, "Basic " + base64.b64encode(b"hook:wrong").decode()], ids=["none", "wrong"])
@pytest.mark.parametrize("path", ["inbound", "tracking"])
def test_webhooks_reject_missing_or_wrong_credentials(api_client, auth, path):
    response = post_webhook(api_client, path, brevo_inbound(), auth=auth)

    assert response.status_code == 400
    assert not InboxMessage.objects.exists()


@pytest.mark.django_db
@pytest.mark.filterwarnings("ignore::anymail.exceptions.AnymailInsecureWebhookWarning")
def test_webhooks_refuse_everything_without_a_secret(api_client, settings):
    settings.ANYMAIL = {"BREVO_API_KEY": "test-brevo-key"}

    response = post_webhook(api_client, "inbound", brevo_inbound(), auth=None)

    assert response.status_code == 400
    assert not InboxMessage.objects.exists()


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
            "provider_message_id": "e1",
            "body_preview": "Hello",
        },
        format="json",
    )

    assert response.status_code == 201
    assert [row["provider_message_id"] for row in admin_client.get("/api/outbox/").json()] == ["e1"]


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


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/api/emails/"), ("get", "/api/inbox/"), ("get", "/api/outbox/"), ("delete", "/api/outbox/")],
)
def test_email_and_mailboxes_are_admin_only(api_client, authenticated_client, method, path):
    assert getattr(api_client, method)(path, {}, format="json").status_code == 401
    assert getattr(authenticated_client, method)(path, {}, format="json").status_code == 403
