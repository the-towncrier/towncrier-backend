import logging
import re

from apps.messaging import selectors
from apps.messaging.models import InboxMessage, OutboxEmail
from integrations import resend
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

logger = logging.getLogger(__name__)

VERIFIED_DOMAIN = "thetowncrier.fyi"
DEFAULT_SENDER = f"Towncrier Editorial <dispatch@{VERIFIED_DOMAIN}>"
UNVERIFIED_DOMAINS = re.compile(r"@(towncrier\.ng|resend\.dev)", re.IGNORECASE)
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
