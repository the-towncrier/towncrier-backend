import base64
import re
import uuid
from datetime import UTC, datetime
from urllib.parse import unquote

import pytest
from anymail.exceptions import AnymailAPIError
from anymail.inbound import AnymailInboundMessage

from apps.accounts.models import STARTING_TOKENS, Referral, UserProfile
from apps.messaging import services
from apps.messaging.exceptions import InvalidUnsubscribeLinkError
from apps.messaging.models import InboxMessage, OutboxEmail
from apps.subscribers.models import NewsletterSubscriber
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


@pytest.mark.django_db
def test_automatic_emails_carry_a_signed_unsubscribe_link(sent_emails):
    services.send_welcome_email(email="a@b.co", name="Ada")

    html = sent_emails()[0]["html"]
    token = re.search(r"/unsubscribe\?token=([^\"&]+)", html).group(1)
    assert "a@b.co" not in token
    assert services.email_from_unsubscribe_token(token=unquote(token)) == "a@b.co"


def test_a_tampered_unsubscribe_token_is_refused():
    token = services.unsubscribe_token(email="a@b.co")

    with pytest.raises(InvalidUnsubscribeLinkError):
        services.email_from_unsubscribe_token(token=token.replace("a", "b", 1) + "x")


@pytest.mark.django_db
def test_merge_tags_are_filled_and_escaped():
    html = services.personalize(
        "<p>{{recipient_name}} {{recipient_email}}</p><a href='{{unsubscribe_url}}'>",
        email="o'neil@b.co",
        name="<b>Ada</b>",
    )

    assert html.startswith(
        "<p>&lt;b&gt;Ada&lt;/b&gt; o&#x27;neil@b.co</p><a href='https://site.test/unsubscribe?token="
    )


@pytest.fixture
def queued(db):
    def make(*emails, **fields):
        services.queue_broadcast(recipients=list(emails), subject="News", html="<p>Hi {{recipient_name}}</p>", **fields)

    return make


def test_queued_emails_are_sent_one_per_reader_with_one_click_unsubscribe(queued, sent_emails):
    queued("ada@x.co", "bola@x.co")

    assert services.send_queued_emails() == 2

    first, second = sent_emails()
    assert (first["to"], first["html"]) == (["ada@x.co"], "<p>Hi ada</p>")
    assert second["to"] == ["bola@x.co"]
    assert first["headers"]["List-Unsubscribe"].startswith("<http://localhost:8000/api/subscribers/unsubscribe/?token=")
    assert first["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert set(OutboxEmail.objects.values_list("status", flat=True)) == {"sent"}
    assert services.send_queued_emails() == 0


def test_send_queued_emails_stops_at_the_limit(queued, sent_emails):
    queued("a@x.co", "b@x.co", "c@x.co")

    assert services.send_queued_emails(limit=2) == 2
    assert OutboxEmail.objects.filter(status="queued").count() == 1


def test_a_failed_queued_email_is_retried_then_given_up(queued, failing_send):
    queued("ada@x.co")

    for attempt in range(1, services.MAX_SEND_ATTEMPTS + 1):
        services.send_queued_emails()
        outbox = OutboxEmail.objects.get()
        assert outbox.attempts == attempt

    assert outbox.status == "failed"
    assert outbox.error == "Brevo API response 400: invalid sender"
    assert services.send_queued_emails() == 0


def test_a_reader_who_unsubscribes_while_queued_is_skipped(queued, sent_emails):
    queued("ada@x.co")
    NewsletterSubscriber.objects.create(email="ada@x.co", status="unsubscribed")

    services.send_queued_emails()

    assert sent_emails() == []
    outbox = OutboxEmail.objects.get()
    assert (outbox.status, outbox.error) == ("failed", services.UNSUBSCRIBED_BEFORE_SENDING)


def test_the_daily_threshold_alerts_once_when_crossed(queued, settings, monkeypatch, caplog):
    settings.EMAIL_DAILY_ALERT_THRESHOLD = 2
    alerts = []
    monkeypatch.setattr(services.sentry_sdk, "capture_message", lambda message, level: alerts.append(level))
    queued("a@x.co", "b@x.co", "c@x.co", "d@x.co")

    services.send_queued_emails()

    assert alerts == ["warning"]
    assert "3 emails sent today (UTC), over EMAIL_DAILY_ALERT_THRESHOLD=2." in caplog.text


READER_TEMPLATE = (
    "Hi {{recipient_name}}."
    "<!--tc:if referral_code--> Code {{referral_code}} at {{referral_url}}.<!--tc:endif referral_code-->"
    "<!--tc:if friends_count--> {{friends_count}} friends.<!--tc:endif friends_count-->"
    "<!--tc:if tokens_left--> {{tokens_left}} tokens.<!--tc:endif tokens_left-->"
)


@pytest.mark.django_db
def test_a_reader_with_an_account_gets_their_own_real_values():
    profile = UserProfile.objects.create(
        id=uuid.uuid4(), email="ada@x.co", name="Ada Obi", token_balance=4, referral_code="AB12CD34"
    )
    Referral.objects.create(referrer_code="AB12CD34", referrer_user_id=str(profile.id), referred_email="b@x.co")

    html = services.personalize(READER_TEMPLATE, email="ada@x.co", name=None)

    assert html == "Hi Ada Obi. Code AB12CD34 at https://site.test/?ref=AB12CD34. 1 friends. 4 tokens."


@pytest.mark.django_db
def test_a_reader_without_an_account_gets_no_made_up_values():
    html = services.personalize(READER_TEMPLATE, email="kemi@x.co", name=None)

    assert html == "Hi kemi."


@pytest.mark.django_db
def test_zero_friends_is_still_shown():
    UserProfile.objects.create(id=uuid.uuid4(), email="ada@x.co", name="Ada", referral_code="C0DE")

    assert "0 friends." in services.personalize(READER_TEMPLATE, email="ada@x.co", name=None)


@pytest.mark.django_db
def test_the_request_confirmation_shows_when_the_reader_asked(sent_emails):
    services.send_story_request_confirmation_email(
        email="a@b.co",
        request_text="Who built Zuma?",
        category="Places",
        request_id="ABC123",
        requested_on=datetime(2026, 12, 2, tzinfo=UTC),
    )

    assert "REQUEST #ABC123 · Places · 2 Dec 2026" in sent_emails()[0]["html"]


@pytest.mark.django_db
def test_the_donation_thank_you_makes_no_budget_claims(sent_emails):
    services.send_donation_thank_you_email(email="a@b.co", amount="5,000")

    html = sent_emails()[0]["html"]
    assert "₦5,000" in html
    assert "45%" not in html
    assert "exactly where it goes" not in html


@pytest.mark.django_db
def test_the_welcome_email_states_the_real_starting_tokens(sent_emails):
    services.send_welcome_email(email="a@b.co", name="Ada")

    assert f"Your first {STARTING_TOKENS} tokens are on us." in sent_emails()[0]["text"]


def test_a_broadcast_starts_sending_in_the_background(db, mailoutbox, django_capture_on_commit_callbacks):
    count = services.QUEUE_BATCH_SIZE + 1

    with django_capture_on_commit_callbacks(execute=True):
        services.queue_broadcast(subject="News", html="<p>Hi</p>", recipients=[f"r{i}@b.co" for i in range(count)])

    assert len(mailoutbox) == count
