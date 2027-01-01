import base64
import logging
import re
from datetime import datetime
from email.utils import formataddr, parseaddr
from urllib.parse import quote

import sentry_sdk
from anymail.exceptions import AnymailConfigurationError, AnymailError
from django.conf import settings
from django.core import signing
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import escape

from apps.accounts import selectors as accounts_selectors
from apps.accounts.models import STARTING_TOKENS
from apps.core import background
from apps.messaging import selectors
from apps.messaging.exceptions import InvalidUnsubscribeLinkError
from apps.messaging.models import Broadcast, InboxMessage, OutboxEmail
from apps.subscribers import selectors as subscriber_selectors
from integrations import brevo
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

logger = logging.getLogger(__name__)

WELCOME_SENDER_NAME = "Gangan from The Towncrier"
# Replies land on the reply subdomain, whose MX points at Brevo's inbound parser; the root domain stays on Zoho.
REPLY_DOMAIN = "reply.thetowncrier.fyi"
REPLY_TO = f"inbox@{REPLY_DOMAIN}"
TRACKING_WEBHOOK_NAME = "Towncrier delivery status"
INBOUND_WEBHOOK_NAME = "Towncrier inbound replies"
TRACKING_EVENTS = ["delivered", "hardBounce", "softBounce", "blocked", "invalid"]
BODY_PREVIEW_LENGTH = 3000
DEFAULT_INBOUND_RECIPIENT = REPLY_TO
UNSUBSCRIBE_SALT = "messaging.unsubscribe"
MAX_SEND_ATTEMPTS = 3
QUEUE_BATCH_SIZE = 50
# One background run: Brevo's free daily allowance.
BACKGROUND_SEND_LIMIT = 300
UNSUBSCRIBED_BEFORE_SENDING = "Unsubscribed before sending"
SUBSCRIBERS_AUDIENCE = "subscribers"
OPTIONAL_BLOCK = re.compile(r"<!--tc:if (\w+)-->(.*?)<!--tc:endif \1-->", re.DOTALL)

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
    headers: dict | None = None,
) -> dict:
    """Send through Brevo (Anymail). Attachments are {"filename", "content": base64}, as the admin console sends."""
    message = EmailMultiAlternatives(
        subject=subject,
        body=_email_body_text(text="", html=html),
        from_email=_sender(sender),
        to=to,
        reply_to=[reply_to or REPLY_TO],
        headers=headers or None,
    )
    message.attach_alternative(html, "text/html")
    for attachment in attachments or []:
        message.attach(attachment.get("filename") or "attachment", base64.b64decode(attachment.get("content") or ""))
    try:
        message.send()
    except AnymailConfigurationError as exc:
        raise IntegrationNotConfiguredError("Email sending is not configured on the server") from exc
    except AnymailError as exc:
        raise IntegrationError(str(exc).splitlines()[0] or "The email provider refused the message.") from exc
    return {"id": message.anymail_status.message_id}


def send_admin_email(
    *,
    to: list[str],
    subject: str,
    html: str,
    sender: str | None = None,
    reply_to: str | None = None,
    attachments: list[dict] | None = None,
    in_reply_to=None,
    template_id: str = "custom",
    template_name: str | None = None,
    category: str = "dispatch",
    admin_name: str | None = None,
) -> list[OutboxEmail]:
    """Send now, one message per recipient so nobody sees anyone else's address."""
    headers = _thread_headers(inbox_message_id=in_reply_to)
    return [
        _deliver(
            outbox=OutboxEmail(
                recipient_email=email.strip().lower(),
                admin_name=admin_name,
                subject=subject,
                template_id=template_id,
                template_name=template_name,
                category=category,
            ),
            html=html,
            sender=sender,
            reply_to=reply_to,
            attachments=attachments,
            headers=headers,
        )
        for email in dict.fromkeys(to)
    ]


def queue_broadcast(
    *,
    subject: str,
    html: str,
    audience: str | None = None,
    recipients: list[str] | None = None,
    sender: str | None = None,
    attachments: list[dict] | None = None,
    template_id: str = "custom",
    template_name: str | None = None,
    category: str = "dispatch",
    admin_name: str | None = None,
) -> tuple[Broadcast, int]:
    """Queue one row per reader and start sending in the background. Opted-out readers are never queued."""
    if audience == SUBSCRIBERS_AUDIENCE:
        emails = subscriber_selectors.list_active_subscriber_emails()
    else:
        emails = list(dict.fromkeys(email.strip().lower() for email in recipients or [] if email.strip()))
        opted_out = subscriber_selectors.opted_out_emails(emails=emails)
        emails = [email for email in emails if email not in opted_out]
    with transaction.atomic():
        broadcast = Broadcast.objects.create(
            subject=subject,
            html=html,
            sender=sender,
            attachments=attachments or [],
            template_id=template_id,
            template_name=template_name,
            category=category,
            admin_name=admin_name,
        )
        OutboxEmail.objects.bulk_create(
            OutboxEmail(
                broadcast=broadcast,
                recipient_email=email,
                admin_name=admin_name,
                subject=subject,
                template_id=template_id,
                template_name=template_name,
                category=category,
                status=OutboxEmail.Status.QUEUED,
            )
            for email in emails
        )
        transaction.on_commit(lambda: background.run_in_background(send_queued_emails, limit=BACKGROUND_SEND_LIMIT))
    return broadcast, len(emails)


def send_queued_emails(*, limit: int = QUEUE_BATCH_SIZE) -> int:
    """Deliver up to `limit` queued rows. Each row is locked while it sends, so several workers can run at once."""
    handled = []
    for _ in range(limit):
        with transaction.atomic():
            outbox = (
                OutboxEmail.objects.select_for_update(skip_locked=True)
                .filter(status=OutboxEmail.Status.QUEUED)
                .exclude(id__in=handled)
                .order_by("attempts", "created_at")
                .first()
            )
            if outbox is None:
                break
            handled.append(outbox.id)
            if subscriber_selectors.opted_out_emails(emails=[outbox.recipient_email]):
                outbox.status = OutboxEmail.Status.FAILED
                outbox.error = UNSUBSCRIBED_BEFORE_SENDING
                outbox.save(update_fields=["status", "error"])
                continue
            broadcast = outbox.broadcast
            _deliver(
                outbox=outbox,
                html=broadcast.html,
                sender=broadcast.sender,
                attachments=broadcast.attachments,
                list_unsubscribe=True,
            )
    return len(handled)


def unsubscribe_token(*, email: str) -> str:
    return signing.dumps(email.strip().lower(), salt=UNSUBSCRIBE_SALT)


def email_from_unsubscribe_token(*, token: str) -> str:
    try:
        return signing.loads(token, salt=UNSUBSCRIBE_SALT)
    except signing.BadSignature as exc:
        raise InvalidUnsubscribeLinkError from exc


def unsubscribe_url(*, email: str) -> str:
    return f"{settings.SITE_URL}/unsubscribe?token={quote(unsubscribe_token(email=email))}"


def reader_values(*, email: str, name: str | None) -> dict[str, str | None]:
    """The merge-tag values for one reader. Account values are None for readers without an account."""
    profile = accounts_selectors.find_profile_by_email(email=email)
    code = profile.referral_code if profile else None
    return {
        "recipient_email": email,
        "recipient_name": _first_name(name or (profile.name if profile else None), email),
        "unsubscribe_url": unsubscribe_url(email=email),
        "referral_code": code,
        "referral_url": f"{settings.SITE_URL}/?ref={quote(code)}" if code else None,
        "friends_count": str(accounts_selectors.count_referrals_by(profile=profile)) if profile else None,
        "tokens_left": str(profile.token_balance) if profile else None,
    }


def personalize(html: str, *, email: str, name: str | None) -> str:
    """Fill the admin console's merge tags for one reader, escaped. A `<!--tc:if tag-->…<!--tc:endif tag-->`
    block is kept only when the reader has that value, so readers without an account never see made-up ones."""
    values = reader_values(email=email, name=name)
    html = OPTIONAL_BLOCK.sub(lambda match: match.group(2) if values.get(match.group(1)) else "", html)
    for tag, value in values.items():
        html = html.replace(f"{{{{{tag}}}}}", escape(value or ""))
    return html


def _deliver(
    *,
    outbox: OutboxEmail,
    html: str,
    sender: str | None = None,
    reply_to: str | None = None,
    attachments: list[dict] | None = None,
    headers: dict | None = None,
    list_unsubscribe: bool = False,
) -> OutboxEmail:
    """Send one outbox row and record the result. A queued row that fails is retried until MAX_SEND_ATTEMPTS."""
    html = personalize(html, email=outbox.recipient_email, name=outbox.recipient_name)
    headers = dict(headers or {})
    if list_unsubscribe:
        token = quote(unsubscribe_token(email=outbox.recipient_email))
        headers["List-Unsubscribe"] = f"<{settings.API_URL}/api/subscribers/unsubscribe/?token={token}>"
        headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    outbox.attempts += 1
    outbox.body_preview = outbox.body_preview or _email_body_text(text="", html=html)[:BODY_PREVIEW_LENGTH]
    try:
        result = send_email(
            to=[outbox.recipient_email],
            subject=outbox.subject,
            html=html,
            sender=sender,
            reply_to=reply_to,
            attachments=attachments,
            headers=headers,
        )
    except (IntegrationError, IntegrationNotConfiguredError) as exc:
        logger.warning("Could not send %s email to %s: %s", outbox.template_id, outbox.recipient_email, exc.message)
        outbox.error = exc.message
        retry = outbox.broadcast_id is not None and outbox.attempts < MAX_SEND_ATTEMPTS
        outbox.status = OutboxEmail.Status.QUEUED if retry else OutboxEmail.Status.FAILED
    else:
        outbox.provider_message_id = result.get("id")
        outbox.status = OutboxEmail.Status.SENT
        outbox.sent_at = timezone.now()
        outbox.error = None
    outbox.save()
    if outbox.status == OutboxEmail.Status.SENT:
        _alert_when_daily_threshold_is_crossed()
    return outbox


def _alert_when_daily_threshold_is_crossed() -> None:
    """Alert once, on the email that takes today's count over EMAIL_DAILY_ALERT_THRESHOLD (Brevo's free plan: 300)."""
    threshold = settings.EMAIL_DAILY_ALERT_THRESHOLD
    sent_today = OutboxEmail.objects.filter(sent_at__date=timezone.now().date()).count()
    if sent_today == threshold + 1:
        message = f"{sent_today} emails sent today (UTC), over EMAIL_DAILY_ALERT_THRESHOLD={threshold}."
        logger.warning(message)
        sentry_sdk.capture_message(message, level="warning")


def _thread_headers(*, inbox_message_id) -> dict:
    if not inbox_message_id:
        return {}
    original = selectors.get_inbox_message(message_id=inbox_message_id).provider_message_id or ""
    # Brevo's event id stands in when an email had no Message-ID; only a real Message-ID can be threaded on.
    return {"In-Reply-To": original, "References": original} if original.startswith("<") else {}


def receive_inbound_email(*, message, event_id: str | None = None) -> InboxMessage:
    """Save one inbound email (an AnymailInboundMessage). Brevo retries, so a repeated message is ignored."""
    provider_message_id = message["Message-ID"] or event_id
    existing = InboxMessage.objects.filter(provider_message_id=provider_message_id).first()
    if provider_message_id and existing:
        return existing

    sender = message.from_email
    sender_email = (sender.addr_spec if sender else "").lower()
    sender_name = (sender.display_name if sender else "") or sender_email.split("@")[0] or "Reader"
    recipient = ", ".join(address.addr_spec for address in message.to) or DEFAULT_INBOUND_RECIPIENT
    content = (message.stripped_text or "").strip() or _email_body_text(
        text=message.text or "", html=message.html or ""
    )

    return InboxMessage.objects.create(
        provider_message_id=provider_message_id,
        sender_name=re.sub(r"[\"']", "", sender_name).strip() or "Reader",
        sender_email=sender_email,
        subject=message.subject or "(no subject)",
        content=content or "(empty email body)",
        message_type=InboxMessage.MessageType.EMAIL_REPLY,
        source_context=f"Email reply to {recipient}",
    )


def record_delivery_event(*, message_id: str | None, event_type: str) -> None:
    """Brevo sends events out of order; delivered always wins, and a failure never overwrites a delivery."""
    if not message_id:
        return
    emails = OutboxEmail.objects.filter(provider_message_id=message_id)
    if event_type == "delivered":
        emails.update(status=OutboxEmail.Status.DELIVERED)
    elif event_type in ("bounced", "rejected", "failed"):
        emails.exclude(status=OutboxEmail.Status.DELIVERED).update(status=OutboxEmail.Status.FAILED)


def configure_brevo_webhooks(*, base_url: str) -> list[tuple[str, str]]:
    """Point Brevo's tracking and inbound webhooks at base_url, creating them the first time."""
    secret = settings.ANYMAIL.get("WEBHOOK_SECRET") or ""
    if ":" not in secret:
        raise IntegrationNotConfiguredError("ANYMAIL_WEBHOOK_SECRET is not configured on the server")
    user, password = (quote(part, safe="") for part in secret.split(":", 1))
    scheme, _, host = base_url.rstrip("/").partition("://")
    webhooks = [
        (TRACKING_WEBHOOK_NAME, "transactional", "tracking", {"events": TRACKING_EVENTS}),
        (INBOUND_WEBHOOK_NAME, "inbound", "inbound", {"events": ["inboundEmailProcessed"], "domain": REPLY_DOMAIN}),
    ]
    results = []
    for name, webhook_type, path, fields in webhooks:
        payload = {**fields, "description": name, "url": f"{scheme}://{user}:{password}@{host}/anymail/brevo/{path}/"}
        existing = next((w for w in brevo.list_webhooks(type=webhook_type) if w.get("description") == name), None)
        if existing:
            brevo.update_webhook(webhook_id=existing["id"], payload=payload)
            results.append((name, "updated"))
        else:
            brevo.create_webhook(payload={"type": webhook_type, **payload})
            results.append((name, "created"))
    return results


def _sender(sender: str | None) -> str:
    """Keep the caller's display name, but always send from the one real, authenticated mailbox."""
    sender = (sender or "").strip()
    name = parseaddr(sender)[0] if "<" in sender else ("" if "@" in sender else sender)
    name = name or settings.BREVO_SENDER_NAME
    return formataddr((name, settings.BREVO_SENDER_EMAIL))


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
        sender=WELCOME_SENDER_NAME,
        subject="Hear ye, hear ye! You're in.",
        template="welcome",
        template_id="welcome-youre-in",
        template_name="Welcome: You're In",
        category="welcome",
        admin_name="Automated · Sign Up Welcome",
        context={"recipient_name": _first_name(name, email), "starting_tokens": STARTING_TOKENS},
    )


def send_admin_access_email(*, email: str, name: str | None, role: str) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="You now have access to the Towncrier Admin Console",
        template="admin_invite",
        template_id="admin-access",
        template_name="Admin: Access Granted",
        category="dispatch",
        admin_name="Automated · Admin Access",
        context={
            "recipient_name": _first_name(name, email),
            "recipient_email": email,
            "role_label": _admin_role_label(role),
            "login_url": f"{settings.SITE_URL}/admin/login",
        },
    )


def send_admin_invite_email(*, email: str, name: str | None, role: str, token: str, valid_days: int) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="You've been invited to the Towncrier Admin Console",
        template="admin_invite",
        template_id="admin-invite",
        template_name="Admin: Console Invite",
        category="dispatch",
        admin_name="Automated · Admin Invite",
        body_preview="Admin console invite. The one-time link is not kept in this log.",
        context={
            "recipient_name": _first_name(name, email),
            "recipient_email": email,
            "role_label": _admin_role_label(role),
            "invite_url": f"{settings.SITE_URL}/admin/invite/{token}",
            "valid_days": valid_days,
        },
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
    *, email: str, request_text: str, category: str, request_id: str, requested_on: datetime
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
            "requested_on": requested_on,
        },
    )


def send_donation_thank_you_email(*, email: str, amount: str, cancel_url: str | None = None) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="You keep the drum beating",
        template="donation_thank_you",
        template_id="donation-thank-you",
        template_name="Donation: Keep Drum Beating",
        category="thank_you",
        admin_name="Automated · Support Page",
        context={"recipient_name": _first_name(None, email), "amount": amount, "cancel_url": cancel_url},
    )


def send_subscription_payment_failed_email(*, email: str, amount: str, cancel_url: str) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="Your monthly gift did not go through",
        template="subscription_notice",
        template_id="subscription-payment-failed",
        template_name="Monthly gift: payment failed",
        category="thank_you",
        admin_name="Automated · Monthly gifts",
        context={
            "heading": "Your card was declined.",
            "message": f"Your monthly gift of ₦{amount} did not go through. Paystack will try again. "
            "If you would rather stop, you can cancel with one click.",
            "button_label": "Cancel my monthly gift",
            "button_url": cancel_url,
        },
    )


def send_subscription_cancelled_email(*, email: str, amount: str) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="Your monthly gift is cancelled",
        template="subscription_notice",
        template_id="subscription-cancelled",
        template_name="Monthly gift: cancelled",
        category="thank_you",
        admin_name="Automated · Monthly gifts",
        context={
            "heading": "Your monthly gift is cancelled.",
            "message": f"Your monthly gift of ₦{amount} will not be charged again. Thank you for every month you gave.",
            "button_label": "Give again",
            "button_url": f"{settings.SITE_URL}/support",
        },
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


def send_story_failed_email(
    *, email: str, name: str | None, story_prompt: str, reason: str, suggestions: list[str], refunded: bool
) -> OutboxEmail:
    return _send_template_email(
        to=email,
        subject="We couldn't finish your story",
        template="story_failed",
        template_id="ai-studio-story-failed",
        template_name="AI Studio: Story Failed",
        category="studio",
        admin_name="Automated · Story Failed",
        context={
            "recipient_name": _first_name(name, email),
            "story_prompt": story_prompt,
            "reason": reason,
            "suggestions": suggestions,
            "refunded": refunded,
            "studio_url": f"{settings.SITE_URL}/studio",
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
    body_preview: str | None = None,
) -> OutboxEmail:
    html = render_to_string(
        f"messaging/emails/{template}.html",
        {"site_url": settings.SITE_URL, "unsubscribe_url": unsubscribe_url(email=to), **context},
    )
    outbox = OutboxEmail(
        recipient_email=to,
        admin_name=admin_name,
        subject=subject,
        template_id=template_id,
        template_name=template_name,
        category=category,
        body_preview=body_preview,
    )
    return _deliver(outbox=outbox, html=html, sender=sender)


def _admin_role_label(role: str) -> str:
    return "Super admin" if role == "super_admin" else "Admin"


def _first_name(name: str | None, email: str) -> str:
    return (name or "").strip() or email.split("@")[0]
