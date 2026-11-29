import base64
import hashlib
import hmac
import logging
import re
import time
from urllib.parse import quote

from django.conf import settings
from django.template.loader import render_to_string

from apps.messaging import selectors
from apps.messaging.exceptions import InvalidWebhookSignatureError
from apps.messaging.models import InboxMessage, OutboxEmail
from integrations import resend
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

logger = logging.getLogger(__name__)

VERIFIED_DOMAIN = "thetowncrier.fyi"
DEFAULT_SENDER = f"Towncrier Editorial <dispatch@{VERIFIED_DOMAIN}>"
UNVERIFIED_DOMAINS = re.compile(r"@(towncrier\.ng|resend\.dev)", re.IGNORECASE)
WELCOME_SENDER = f"Gangan at Towncrier <hello@{VERIFIED_DOMAIN}>"
REPLY_TO = f"inbox@{VERIFIED_DOMAIN}"
BODY_PREVIEW_LENGTH = 3000
WEBHOOK_TOLERANCE_SECONDS = 300
DEFAULT_INBOUND_SENDER = "Reader <reader@example.com>"
DEFAULT_INBOUND_RECIPIENT = f"inbox@{VERIFIED_DOMAIN}"
NAMED_ADDRESS = re.compile(r"^(.*?)\s*<(.+?)>$")

HTML_ENTITIES = [
    (re.compile(r"&nbsp;?", re.IGNORECASE), " "),
    (re.compile(r"&amp;?", re.IGNORECASE), "&"),
    (re.compile(r"&quot;?", re.IGNORECASE), '"'),
    (re.compile(r"&#39;?", re.IGNORECASE), "'"),
    (re.compile(r"&lt;?", re.IGNORECASE), "<"),
    (re.compile(r"&gt;?", re.IGNORECASE), ">"),
]
PLACEHOLDER_WORDS = [re.compile(r"\bundefine[d]?\b", re.IGNORECASE), re.compile(r"\bnull\b", re.IGNORECASE)]


def create_inbox_message(**fields) -> InboxMessage:
    return InboxMessage.objects.create(**fields)


def update_inbox_message(*, message_id, **fields) -> InboxMessage:
    message = selectors.get_inbox_message(message_id=message_id)
    for name, value in fields.items():
        setattr(message, name, value)
    message.save(update_fields=list(fields))
    return message


def delete_inbox_message(*, message_id) -> None:
    selectors.get_inbox_message(message_id=message_id).delete()


def delete_all_inbox_messages() -> None:
    InboxMessage.objects.all().delete()


def record_outbox_email(**fields) -> OutboxEmail:
    return OutboxEmail.objects.create(**fields)


def delete_outbox_email(*, email_id) -> None:
    selectors.get_outbox_email(email_id=email_id).delete()


def delete_all_outbox_emails() -> None:
    OutboxEmail.objects.all().delete()


def send_email(
    *,
    to: list[str],
    subject: str,
    html: str,
    sender: str | None = None,
    reply_to: str | None = None,
    attachments: list[dict] | None = None,
) -> dict:
    payload = {"from": _verified_sender(sender), "to": to, "subject": subject, "html": html}
    if reply_to:
        payload["reply_to"] = reply_to
    if attachments:
        payload["attachments"] = attachments
    return resend.send_email(payload=payload)


def verify_resend_webhook(*, headers, body: bytes) -> None:
    """Resend signs webhooks with Svix: base64 HMAC-SHA256 of "{id}.{timestamp}.{body}"."""
    if not settings.RESEND_WEBHOOK_SECRET:
        raise IntegrationNotConfiguredError("RESEND_WEBHOOK_SECRET is not configured on the server")
    message_id = headers.get("svix-id", "")
    timestamp = headers.get("svix-timestamp", "")
    if not message_id or not timestamp.isdigit() or abs(time.time() - int(timestamp)) > WEBHOOK_TOLERANCE_SECONDS:
        raise InvalidWebhookSignatureError
    key = base64.b64decode(settings.RESEND_WEBHOOK_SECRET.removeprefix("whsec_"))
    signed = f"{message_id}.{timestamp}.".encode() + body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    signatures = [part.partition(",")[2] for part in headers.get("svix-signature", "").split()]
    if not any(hmac.compare_digest(expected, signature) for signature in signatures):
        raise InvalidWebhookSignatureError


def receive_inbound_email(*, event: dict) -> InboxMessage:
    email = event.get("data") or event
    text = email.get("text") or ""
    html = email.get("html") or ""
    subject = email.get("subject") or "(no subject)"
    sender = email.get("from") or DEFAULT_INBOUND_SENDER

    email_id = email.get("email_id") or email.get("id")
    if email_id and not text and not html:
        received = _fetch_received_email(email_id=email_id)
        text = received.get("text") or text
        html = received.get("html") or html
        subject = received.get("subject") or subject
        sender = received.get("from") or sender

    sender_name, sender_email = _parse_sender(sender)
    recipients = email.get("to")
    recipient = ", ".join(recipients) if isinstance(recipients, list) else recipients or DEFAULT_INBOUND_RECIPIENT

    return InboxMessage.objects.create(
        sender_name=sender_name,
        sender_email=sender_email,
        subject=subject,
        content=_email_body_text(text=text, html=html) or "(empty email body)",
        message_type=InboxMessage.MessageType.EMAIL_REPLY,
        source_context=f"Email reply to {recipient}",
    )


def _verified_sender(sender: str | None) -> str:
    if not sender:
        return DEFAULT_SENDER
    sender = UNVERIFIED_DOMAINS.sub(f"@{VERIFIED_DOMAIN}", sender)
    return sender if f"@{VERIFIED_DOMAIN}" in sender else DEFAULT_SENDER


def _fetch_received_email(*, email_id: str) -> dict:
    try:
        return resend.get_received_email(email_id=email_id)
    except (IntegrationError, IntegrationNotConfiguredError) as exc:
        logger.warning("Could not fetch inbound email %s: %s", email_id, exc.message)
        return {}


def _parse_sender(sender: str) -> tuple[str, str]:
    if match := NAMED_ADDRESS.match(sender):
        return re.sub(r"[\"']", "", match[1]).strip() or "Reader", match[2].strip().lower()
    address = sender.strip().lower()
    return address.split("@")[0] or "Reader", address


def _email_body_text(*, text: str, html: str) -> str:
    if text.strip():
        return _strip_placeholders(_decode_entities(text.replace("\r\n", "\n"))).strip()
    if not html.strip():
        return ""
    body = re.sub(r"<style[^>]*>[\s\S]*?</style>", "", html, flags=re.IGNORECASE)
    body = re.sub(r"<script[^>]*>[\s\S]*?</script>", "", body, flags=re.IGNORECASE)
    body = re.sub(r"<br\s*/?>", "\n", body, flags=re.IGNORECASE)
    body = re.sub(r"</p>", "\n\n", body, flags=re.IGNORECASE)
    body = re.sub(r"<[^>]+>", " ", body)
    body = _strip_placeholders(_decode_entities(body))
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n\s*\n\s*\n+", "\n\n", body)
    return body.strip()


def _decode_entities(value: str) -> str:
    for pattern, replacement in HTML_ENTITIES:
        value = pattern.sub(replacement, value)
    return value


def _strip_placeholders(value: str) -> str:
    for pattern in PLACEHOLDER_WORDS:
        value = pattern.sub("", value)
    return value


def send_welcome_email(*, email: str, name: str | None) -> OutboxEmail:
    return _send_template_email(
        to=email,
        sender=WELCOME_SENDER,
        subject="Hear ye, hear ye! You're in.",
        template="welcome",
        template_id="welcome-youre-in",
        template_name="Welcome: You're In",
        category="welcome",
        admin_name="Automated · Sign Up Welcome",
        context={"recipient_name": _first_name(name, email)},
    )


def send_referral_reward_email(
    *, email: str, name: str | None, referral_code: str, tokens_awarded: int, total_tokens: int
) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject=f"+{tokens_awarded} Token Earned: A friend just joined Towncrier!",
        template="referral_reward",
        template_id="referral-reward",
        template_name="Referral: Token Reward Earned",
        category="referral",
        admin_name="Automated · Referral Reward",
        context={
            "recipient_name": _first_name(name, email),
            "referral_code": referral_code,
            "tokens_awarded": tokens_awarded,
            "total_tokens": total_tokens,
        },
    )


def send_story_request_confirmation_email(
    *, email: str, request_text: str, category: str, request_id: str
) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="Got it. Your story is in the drum.",
        template="story_request_confirmation",
        template_id="story-in-the-drum",
        template_name="Story Request: In The Drum",
        category="request",
        admin_name="Automated · Story Request",
        context={
            "recipient_name": _first_name(None, email),
            "request_text": request_text,
            "category": category,
            "request_id": request_id,
        },
    )


def send_donation_thank_you_email(*, email: str, amount: str) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="You keep the drum beating",
        template="donation_thank_you",
        template_id="donation-thank-you",
        template_name="Donation: Keep Drum Beating",
        category="thank_you",
        admin_name="Automated · Support Page",
        context={"recipient_name": _first_name(None, email), "amount": amount},
    )


def send_story_ready_email(
    *,
    email: str,
    name: str | None,
    story_prompt: str,
    story_title: str,
    story_slug: str,
    chapters: list[str],
    tokens_left: int,
    story_image_url: str,
) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="Your story is ready. Hot off the drum.",
        template="story_ready",
        template_id="ai-studio-story-ready",
        template_name="AI Studio: Your Story Is Ready",
        category="studio",
        admin_name="Automated · Story Generated",
        context={
            "recipient_name": _first_name(name, email),
            "story_prompt": story_prompt,
            "story_title": story_title,
            "story_url": f"{settings.SITE_URL}/story/{quote(story_slug)}",
            "chapters": chapters,
            "tokens_left": tokens_left,
            "story_image_url": story_image_url,
        },
    )


def _send_template_email(
    *,
    to: str,
    subject: str,
    template: str,
    template_id: str,
    template_name: str,
    category: str,
    admin_name: str,
    context: dict,
    sender: str | None = None,
) -> OutboxEmail:
    html = render_to_string(
        f"messaging/emails/{template}.html",
        {
            "site_url": settings.SITE_URL,
            "unsubscribe_url": f"{settings.SITE_URL}/unsubscribe?email={quote(to)}",
            **context,
        },
    )
    outbox = OutboxEmail(
        recipient_email=to,
        admin_name=admin_name,
        subject=subject,
        template_id=template_id,
        template_name=template_name,
        category=category,
        status=OutboxEmail.Status.DELIVERED,
        body_preview=_email_body_text(text="", html=html)[:BODY_PREVIEW_LENGTH],
    )
    try:
        outbox.resend_id = send_email(to=[to], subject=subject, html=html, sender=sender, reply_to=REPLY_TO).get("id")
    except (IntegrationError, IntegrationNotConfiguredError) as exc:
        logger.warning("Could not send %s email to %s: %s", template_id, to, exc.message)
        outbox.status = OutboxEmail.Status.FAILED
    outbox.save()
    return outbox


def _first_name(name: str | None, email: str) -> str:
    return (name or "").strip() or email.split("@")[0]
