import base64

import pytest
from anymail.exceptions import AnymailAPIError
from anymail.inbound import AnymailInboundMessage

from apps.messaging import services
from apps.messaging.models import InboxMessage, OutboxEmail
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError


def inbound(*, text="", html="", stripped=None, **headers):
    headers = {"From": "Ada <ada@example.com>", "To": "inbox@reply.thetowncrier.fyi", **headers}
    message = AnymailInboundMessage.construct(headers=list(headers.items()), text=text, html=html)
    message.stripped_text = stripped
    return message


@pytest.fixture
def failing_send(monkeypatch):
    def fail(self, *args, **kwargs):
        raise AnymailAPIError("Brevo API response 400: invalid sender\nmore detail")

    monkeypatch.setattr("django.core.mail.EmailMessage.send", fail)


def test_send_email_sends_html_with_a_plain_text_part_and_replies_to_the_inbox(sent_emails):
    result = services.send_email(to=["a@b.co"], subject="Hi", html="<p>Hello <b>there</b></p>")

    [email] = sent_emails()
    assert result == {"id": 0}
    assert email["to"] == ["a@b.co"]
    assert email["subject"] == "Hi"
    assert email["html"] == "<p>Hello <b>there</b></p>"
    assert email["text"] == "Hello there"
    assert email["reply_to"] == ["inbox@reply.thetowncrier.fyi"]


@pytest.mark.parametrize(
    ("sender", "expected"),
    [
        pytest.param("Ed <ed@towncrier.ng>", "Ed <info@thetowncrier.fyi>", id="name-kept-address-replaced"),
        pytest.param("Gangan from The Towncrier", "Gangan from The Towncrier <info@thetowncrier.fyi>", id="name-only"),
        pytest.param("ed@gmail.com", "The Towncrier <info@thetowncrier.fyi>", id="bare-address-defaulted"),
        pytest.param(None, "The Towncrier <info@thetowncrier.fyi>", id="missing-sender-defaulted"),
    ],
)
def test_send_email_always_sends_from_the_real_mailbox(sent_emails, sender, expected):
    services.send_email(sender=sender, to=["a@b.co"], subject="Hi", html="x")

    assert sent_emails()[0]["from"] == expected


def test_send_email_keeps_an_explicit_reply_to(sent_emails):
    services.send_email(to=["a@b.co"], subject="Hi", html="x", reply_to="ed@thetowncrier.fyi")

    assert sent_emails()[0]["reply_to"] == ["ed@thetowncrier.fyi"]


def test_send_email_decodes_base64_attachments(sent_emails):
    content = base64.b64encode(b"%PDF-1").decode()

    services.send_email(to=["a@b.co"], subject="Hi", html="x", attachments=[{"filename": "a.pdf", "content": content}])

    assert sent_emails()[0]["attachments"] == [("a.pdf", b"%PDF-1")]


def test_send_email_provider_failure_becomes_an_integration_error(failing_send):
    with pytest.raises(IntegrationError) as exc:
        services.send_email(to=["a@b.co"], subject="Hi", html="x")

    assert exc.value.message == "Brevo API response 400: invalid sender"


def test_send_email_without_an_api_key_is_not_configured(settings):
    settings.EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"
    settings.ANYMAIL = {}

    with pytest.raises(IntegrationNotConfiguredError):
        services.send_email(to=["a@b.co"], subject="Hi", html="x")


@pytest.mark.django_db
def test_inbound_email_is_saved_with_parsed_sender():
    message = services.receive_inbound_email(
        message=inbound(
            text="Great story&nbsp;&amp; photos\r\nThanks", From='"Ada Obi" <Ada@Example.com>', Subject="Loved Festac"
        )
    )

    assert InboxMessage.objects.get() == message
    assert message.sender_name == "Ada Obi"
    assert message.sender_email == "ada@example.com"
    assert message.subject == "Loved Festac"
    assert message.content == "Great story & photos\nThanks"
    assert message.message_type == InboxMessage.MessageType.EMAIL_REPLY
    assert message.source_context == "Email reply to inbox@reply.thetowncrier.fyi"
    assert message.status == InboxMessage.Status.UNREAD


@pytest.mark.django_db
def test_inbound_email_prefers_the_reply_without_quoted_history():
    message = services.receive_inbound_email(
        message=inbound(text="Thanks!\n\n> On Monday you wrote", stripped="Thanks!")
    )

    assert message.content == "Thanks!"


@pytest.mark.django_db
def test_inbound_email_without_name_uses_the_address_local_part():
    message = services.receive_inbound_email(message=inbound(text="Hi", From="kemi@example.com"))

    assert message.sender_name == "kemi"
    assert message.sender_email == "kemi@example.com"
    assert message.subject == "(no subject)"


@pytest.mark.django_db
def test_inbound_email_html_is_converted_to_text():
    html = "<style>p{}</style><p>Hello <b>there</b></p><p>Line&nbsp;two<br>three</p><script>x()</script>"

    message = services.receive_inbound_email(message=inbound(html=html))

    assert message.content == "Hello there \n\n Line two\nthree"


@pytest.mark.django_db
def test_a_repeated_inbound_email_is_saved_once():
    first = services.receive_inbound_email(message=inbound(text="Hi", **{"Message-ID": "<m1@example.com>"}))
    again = services.receive_inbound_email(message=inbound(text="Hi", **{"Message-ID": "<m1@example.com>"}))

    assert again == first
    assert InboxMessage.objects.count() == 1


@pytest.mark.django_db
def test_inbound_emails_without_ids_are_all_saved():
    services.receive_inbound_email(message=inbound(text="one"))
    services.receive_inbound_email(message=inbound(text="two"))

    assert InboxMessage.objects.count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("events", "expected"),
    [
        pytest.param(["delivered"], "delivered", id="delivered"),
        pytest.param(["bounced"], "failed", id="bounced"),
        pytest.param(["rejected"], "failed", id="rejected"),
        pytest.param(["delivered", "bounced"], "delivered", id="failure-after-delivery-ignored"),
        pytest.param(["bounced", "delivered"], "delivered", id="soft-bounce-then-delivered"),
        pytest.param(["queued", "opened"], "sent", id="other-events-ignored"),
    ],
)
def test_delivery_events_update_the_outbox(events, expected):
    email = OutboxEmail.objects.create(
        recipient_email="a@b.co", subject="s", template_id="t", provider_message_id="<m1>"
    )
    other = OutboxEmail.objects.create(
        recipient_email="c@d.co", subject="s", template_id="t", provider_message_id="<m2>"
    )

    for event in events:
        services.record_delivery_event(message_id="<m1>", event_type=event)

    email.refresh_from_db()
    other.refresh_from_db()
    assert email.status == expected
    assert other.status == "sent"


@pytest.mark.django_db
def test_an_automatic_email_is_logged_as_sent_with_the_provider_id(sent_emails):
    outbox = services.send_welcome_email(email="a@b.co", name="Ada")

    assert outbox.status == "sent"
    assert OutboxEmail.objects.get().provider_message_id == "0"
    assert sent_emails()[0]["from"] == "Gangan from The Towncrier <info@thetowncrier.fyi>"


@pytest.mark.django_db
def test_an_automatic_email_that_fails_is_logged_as_failed_without_raising(failing_send):
    outbox = services.send_welcome_email(email="a@b.co", name="Ada")

    assert outbox.status == "failed"
    assert OutboxEmail.objects.get().recipient_email == "a@b.co"
