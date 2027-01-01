import base64
import uuid

import pytest

from apps.messaging import services
from apps.messaging.models import InboxMessage, OutboxEmail
from apps.subscribers.models import NewsletterSubscriber

BASIC_AUTH = "Basic " + base64.b64encode(b"hook:secret").decode()


def test_send_email_sends_one_message_per_recipient_and_logs_each(admin_client, sent_emails):
    response = admin_client.post(
        "/api/emails/",
        {
            "from": "Ed <ed@thetowncrier.fyi>",
            "to": ["a@b.co", "c@d.co"],
            "subject": "Hi",
            "html": "<p>Hi {{recipient_name}}</p>",
            "template_id": "talk-of-the-town",
            "admin_name": "Ed",
        },
        format="json",
    )

    assert response.status_code == 200
    assert [(row["recipient_email"], row["status"]) for row in response.json()] == [
        ("a@b.co", "sent"),
        ("c@d.co", "sent"),
    ]
    assert [(email["to"], email["html"]) for email in sent_emails()] == [
        (["a@b.co"], "<p>Hi a</p>"),
        (["c@d.co"], "<p>Hi c</p>"),
    ]
    assert sent_emails()[0]["from"] == "Ed <info@thetowncrier.fyi>"
    assert OutboxEmail.objects.filter(template_id="talk-of-the-town", admin_name="Ed").count() == 2


@pytest.mark.django_db
def test_a_reply_threads_on_the_readers_message(admin_client, sent_emails):
    message = InboxMessage.objects.create(sender_email="ada@x.co", content="Hi", provider_message_id="<m1@x.co>")

    admin_client.post(
        "/api/emails/",
        {"to": ["ada@x.co"], "subject": "Re: Hi", "html": "Thanks", "in_reply_to": str(message.id)},
        format="json",
    )

    headers = sent_emails()[0]["headers"]
    assert headers["In-Reply-To"] == "<m1@x.co>"
    assert headers["References"] == "<m1@x.co>"


@pytest.mark.django_db
def test_a_reply_to_a_message_without_a_message_id_is_sent_unthreaded(admin_client, sent_emails):
    message = InboxMessage.objects.create(sender_email="ada@x.co", content="Hi", provider_message_id="brevo-uuid")

    admin_client.post(
        "/api/emails/",
        {"to": ["ada@x.co"], "subject": "Re: Hi", "html": "Thanks", "in_reply_to": str(message.id)},
        format="json",
    )

    assert "In-Reply-To" not in sent_emails()[0]["headers"]


@pytest.mark.django_db
def test_broadcast_to_subscribers_queues_only_active_ones(admin_client, sent_emails):
    NewsletterSubscriber.objects.create(email="on@x.co")
    NewsletterSubscriber.objects.create(email="off@x.co", status="unsubscribed")
    NewsletterSubscriber.objects.create(email="paused@x.co", status="inactive")

    response = admin_client.post(
        "/api/broadcasts/", {"audience": "subscribers", "subject": "News", "html": "<p>Hi</p>"}, format="json"
    )

    assert response.status_code == 201
    assert response.json()["queued"] == 1
    assert list(OutboxEmail.objects.values_list("recipient_email", "status")) == [("on@x.co", "queued")]
    assert sent_emails() == []


@pytest.mark.django_db
def test_broadcast_to_chosen_readers_skips_opted_out_ones(admin_client):
    NewsletterSubscriber.objects.create(email="off@x.co", status="unsubscribed")

    response = admin_client.post(
        "/api/broadcasts/",
        {"recipients": ["A@x.co", "a@x.co", "off@x.co"], "subject": "News", "html": "x"},
        format="json",
    )

    assert response.json()["queued"] == 1
    assert list(OutboxEmail.objects.values_list("recipient_email", flat=True)) == ["a@x.co"]


@pytest.mark.django_db
def test_broadcast_needs_an_audience_or_recipients(admin_client):
    response = admin_client.post("/api/broadcasts/", {"subject": "News", "html": "x"}, format="json")

    assert response.status_code == 400
    assert set(response.json()["error"]["details"]) == {"recipients"}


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
def test_outbox_lists_what_the_server_sent(admin_client, sent_emails):
    admin_client.post("/api/emails/", {"to": ["a@x.co"], "subject": "Hi", "html": "<p>Hi</p>"}, format="json")

    [row] = admin_client.get("/api/outbox/").json()
    assert row["recipient_email"] == "a@x.co"
    assert row["status"] == "sent"
    assert row["provider_message_id"] == "0"
    assert row["sent_at"]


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
    [
        ("post", "/api/emails/"),
        ("post", "/api/broadcasts/"),
        ("get", "/api/inbox/"),
        ("get", "/api/outbox/"),
        ("delete", "/api/outbox/"),
    ],
)
def test_email_and_mailboxes_are_admin_only(api_client, authenticated_client, method, path):
    assert getattr(api_client, method)(path, {}, format="json").status_code == 401
    assert getattr(authenticated_client, method)(path, {}, format="json").status_code == 403


SEND_QUEUED_URL = "/api/tasks/send-queued-emails/"


@pytest.mark.django_db
def test_the_scheduler_sends_more_than_one_batch_of_queued_emails(task_client, mailoutbox):
    count = services.QUEUE_BATCH_SIZE + 1
    services.queue_broadcast(subject="News", html="<p>Hi</p>", recipients=[f"r{i}@b.co" for i in range(count)])

    response = task_client.post(SEND_QUEUED_URL)

    assert response.status_code == 204
    assert len(mailoutbox) == count


def test_only_the_scheduler_can_send_queued_emails(authenticated_client, cloud_tasks):
    response = authenticated_client.post(SEND_QUEUED_URL)

    assert response.status_code in (401, 403)
