import httpx
import pytest

from apps.messaging import services
from apps.messaging.models import InboxMessage, OutboxEmail
from integrations.exceptions import IntegrationError


@pytest.fixture
def sent_payloads(monkeypatch):
    payloads = []
    monkeypatch.setattr(services.resend, "send_email", lambda *, payload: payloads.append(payload) or {"id": "e1"})
    return payloads


def test_send_email_passes_the_message_to_resend(sent_payloads):
    result = services.send_email(
        sender="Editor <editor@thetowncrier.fyi>",
        to=["a@b.co"],
        subject="Hi",
        html="<p>Hi</p>",
        reply_to="inbox@thetowncrier.fyi",
    )

    assert result == {"id": "e1"}
    assert sent_payloads == [
        {
            "from": "Editor <editor@thetowncrier.fyi>",
            "to": ["a@b.co"],
            "subject": "Hi",
            "html": "<p>Hi</p>",
            "reply_to": "inbox@thetowncrier.fyi",
        }
    ]


@pytest.mark.parametrize(
    ("sender", "expected"),
    [
        pytest.param("Ed <ed@towncrier.ng>", "Ed <ed@thetowncrier.fyi>", id="old-domain-rewritten"),
        pytest.param("Ed <ed@resend.dev>", "Ed <ed@thetowncrier.fyi>", id="sandbox-domain-rewritten"),
        pytest.param("Ed <ed@gmail.com>", services.DEFAULT_SENDER, id="foreign-domain-replaced"),
        pytest.param(None, services.DEFAULT_SENDER, id="missing-sender-defaulted"),
    ],
)
def test_send_email_only_sends_from_the_verified_domain(sent_payloads, sender, expected):
    services.send_email(sender=sender, to=["a@b.co"], subject="Hi", html="x")

    assert sent_payloads[0]["from"] == expected


def test_send_email_includes_attachments_only_when_given(sent_payloads):
    services.send_email(to=["a@b.co"], subject="Hi", html="x", attachments=[{"filename": "a.pdf"}])
    services.send_email(to=["a@b.co"], subject="Hi", html="x")

    assert sent_payloads[0]["attachments"] == [{"filename": "a.pdf"}]
    assert "attachments" not in sent_payloads[1]
    assert "reply_to" not in sent_payloads[1]


@pytest.mark.django_db
def test_inbound_email_is_saved_with_parsed_sender():
    message = services.receive_inbound_email(
        event={
            "data": {
                "from": '"Ada Obi" <Ada@Example.com>',
                "to": ["inbox@thetowncrier.fyi"],
                "subject": "Loved Festac",
                "text": "Great story&nbsp;&amp; photos\r\nThanks",
            }
        }
    )

    assert InboxMessage.objects.get() == message
    assert message.sender_name == "Ada Obi"
    assert message.sender_email == "ada@example.com"
    assert message.subject == "Loved Festac"
    assert message.content == "Great story & photos\nThanks"
    assert message.message_type == InboxMessage.MessageType.EMAIL_REPLY
    assert message.source_context == "Email reply to inbox@thetowncrier.fyi"
    assert message.status == InboxMessage.Status.UNREAD


@pytest.mark.django_db
def test_inbound_email_without_name_uses_the_address_local_part():
    message = services.receive_inbound_email(event={"from": "kemi@example.com", "text": "Hi"})

    assert message.sender_name == "kemi"
    assert message.sender_email == "kemi@example.com"
    assert message.subject == "(no subject)"


@pytest.mark.django_db
def test_inbound_email_html_is_converted_to_text():
    message = services.receive_inbound_email(
        event={
            "from": "a@b.co",
            "html": "<style>p{}</style><p>Hello <b>there</b></p><p>Line&nbsp;two<br>three</p><script>x()</script>",
        }
    )

    assert message.content == "Hello there \n\n Line two\nthree"


@pytest.mark.django_db
def test_inbound_email_body_is_fetched_when_only_an_id_is_sent(monkeypatch):
    monkeypatch.setattr(
        services.resend,
        "get_received_email",
        lambda *, email_id: {"text": f"Body of {email_id}", "subject": "Fetched", "from": "Bo <bo@x.co>"},
    )

    message = services.receive_inbound_email(event={"type": "email.received", "data": {"email_id": "abc"}})

    assert message.content == "Body of abc"
    assert message.subject == "Fetched"
    assert message.sender_email == "bo@x.co"


@pytest.mark.django_db
def test_inbound_email_is_saved_even_when_fetching_the_body_fails(monkeypatch):
    def fail(*, email_id):
        raise IntegrationError(upstream_status=404)

    monkeypatch.setattr(services.resend, "get_received_email", fail)

    message = services.receive_inbound_email(event={"data": {"email_id": "abc"}})

    assert message.content == "(empty email body)"
    assert message.sender_email == "reader@example.com"


@pytest.mark.django_db
def test_an_automatic_email_that_fails_is_logged_as_failed_without_raising(mock_http):
    mock_http(lambda request: httpx.Response(500, json={"message": "down"}))

    outbox = services.send_welcome_email(email="a@b.co", name="Ada")

    assert outbox.status == "failed"
    assert OutboxEmail.objects.get().recipient_email == "a@b.co"
