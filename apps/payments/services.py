import hashlib
import json
import logging
import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import NotAuthenticated, ValidationError

from apps.accounts import selectors as accounts_selectors
from apps.accounts import services as accounts_services
from apps.messaging import services as messaging
from apps.payments import selectors
from apps.payments.constants import (
    CURRENCY,
    EXPIRE_GRACE_TASK_PATH,
    GRACE_PERIOD,
    SUBSCRIPTION_CANCEL_SALT,
    TOKEN_PACKS,
    BillingAction,
)
from apps.payments.exceptions import InvalidCancelLinkError, InvalidWebhookSignatureError, SubscriptionNotFoundError
from apps.payments.models import (
    Donation,
    DonationPlan,
    DonationSubscription,
    Payment,
    PaystackEvent,
    StoryRequest,
)
from integrations import cloud_tasks, paystack
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

logger = logging.getLogger(__name__)


def update_story_request_status(*, story_request_id, status: str) -> StoryRequest:
    story_request = selectors.get_story_request(story_request_id=story_request_id)
    story_request.status = status
    story_request.save(update_fields=["status"])
    return story_request


def update_donation_status(*, donation_id, status: str) -> Donation:
    donation = selectors.get_donation(donation_id=donation_id)
    donation.status = status
    donation.save(update_fields=["status"])
    return donation


LEDGER_MESSAGES = {
    BillingAction.REFUND: "Refund processed and recorded in Towncrier ledger.",
    BillingAction.CANCEL_SUBSCRIPTION: "Monthly subscription cancelled and recorded.",
}


def process_billing_action(*, action: str, reference: str = "", amount: Decimal | None = None, note: str = "") -> dict:
    gateway_configured = paystack.is_configured()

    if gateway_configured and reference and action == BillingAction.REFUND:
        refund = paystack.create_refund(transaction=reference, amount_kobo=_to_kobo(amount), merchant_note=note or None)
        _mark_refunded(reference=reference, amount=amount)
        return {
            "success": True,
            "gateway": "paystack_live",
            "message": refund.get("message") or "Refund initiated on Paystack",
            "data": refund.get("data"),
        }

    if gateway_configured and reference and action == BillingAction.CANCEL_SUBSCRIPTION:
        subscription = selectors.find_subscription_by_payment_reference(reference=reference)
        if subscription is None:
            raise SubscriptionNotFoundError
        _disable_on_paystack(subscription)
        return {"success": True, "gateway": "paystack_live", "message": "Monthly subscription cancelled on Paystack."}

    return {
        "success": True,
        "gateway": "ledger_recorded" if gateway_configured else "ledger_only",
        "message": LEDGER_MESSAGES[action],
    }


def _to_kobo(amount: Decimal | None) -> int | None:
    if not amount or amount <= 0:
        return None
    return int((amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def apply_subscription_event(
    *, subscription: DonationSubscription, target_status: str, occurrence_at: datetime, **field_changes
) -> bool:
    """Move a subscription along a legal path. The caller holds the row lock. False means the event was refused."""
    last_applied = subscription.last_applied_occurrence_at
    legal_targets = subscription.LEGAL_TRANSITIONS[subscription.status]
    if subscription.is_terminal:
        reason = "finished"
    elif last_applied is not None and occurrence_at < last_applied:
        reason = "older than the last applied event"
    elif target_status != subscription.status and target_status not in legal_targets:
        reason = "illegal move"
    else:
        for name, value in field_changes.items():
            setattr(subscription, name, value)
        subscription.status = target_status
        subscription.last_applied_occurrence_at = occurrence_at
        subscription.save(update_fields=[*field_changes, "status", "last_applied_occurrence_at"])
        return True

    logger.info("Subscription %s refused a %s event: %s", subscription.id, target_status, reason)
    return False


def start_grace_period(*, subscription: DonationSubscription, occurrence_at: datetime) -> bool:
    """A charge failed. The first failure starts the grace period and queues its expiry; later ones keep it."""
    was_in_grace = subscription.status == DonationSubscription.Status.ATTENTION
    changes = {} if was_in_grace else {"grace_period_ends_at": occurrence_at + GRACE_PERIOD}
    applied = apply_subscription_event(
        subscription=subscription,
        target_status=DonationSubscription.Status.ATTENTION,
        occurrence_at=occurrence_at,
        **changes,
    )
    if applied and not was_in_grace:
        subscription_id, grace_ends_at = subscription.id, subscription.grace_period_ends_at
        transaction.on_commit(lambda: _queue_grace_expiry(subscription_id=subscription_id, grace_ends_at=grace_ends_at))
    return applied


def _queue_grace_expiry(*, subscription_id, grace_ends_at: datetime) -> None:
    if not cloud_tasks.is_configured():
        logger.warning(
            "Cloud Tasks is not configured; subscription %s will not expire after its grace period", subscription_id
        )
        return
    try:
        cloud_tasks.enqueue_http_task(
            path=EXPIRE_GRACE_TASK_PATH,
            payload={"subscription_id": str(subscription_id)},
            name=f"expire-grace-{subscription_id}-{int(grace_ends_at.timestamp())}",
            schedule_time=grace_ends_at,
        )
    except IntegrationError:
        logger.exception("Could not queue the grace-period expiry of subscription %s", subscription_id)


def _grace_is_over(subscription: DonationSubscription, now: datetime) -> bool:
    return (
        subscription.status == DonationSubscription.Status.ATTENTION
        and subscription.grace_period_ends_at is not None
        and subscription.grace_period_ends_at <= now
    )


def expire_subscription_grace(*, subscription_id) -> bool:
    """The Cloud Task at the end of a grace period. Safe to run twice; a Paystack failure raises so the task retries."""
    now = timezone.now()
    subscription = selectors.get_donation_subscription(subscription_id=subscription_id)
    if not _grace_is_over(subscription, now):
        return False

    if paystack.is_configured() and subscription.paystack_subscription_code and subscription.email_token:
        paystack.disable_subscription(code=subscription.paystack_subscription_code, token=subscription.email_token)

    with transaction.atomic():
        locked = DonationSubscription.objects.select_for_update().get(id=subscription.id)
        return _grace_is_over(locked, now) and apply_subscription_event(
            subscription=locked, target_status=DonationSubscription.Status.CANCELLED, occurrence_at=now, end_date=now
        )


DETAIL_FIELDS = {
    Payment.Kind.DONATION: ("is_anonymous", "frequency"),
    Payment.Kind.STORY_REQUEST: ("topic", "why", "category"),
}


def start_checkout(*, user, kind: str, pack=None, email=None, amount=None, **details) -> Payment:
    """Record what the server expects to be paid before the browser opens Paystack."""
    reference = f"TC-{uuid.uuid4().hex}"
    if kind == Payment.Kind.TOKENS:
        if user is None:
            raise NotAuthenticated()
        profile = accounts_selectors.get_user_profile(user_id=user.id)
        return Payment.objects.create(
            reference=reference,
            kind=kind,
            email=profile.email,
            amount=TOKEN_PACKS[pack].price,
            user=profile,
            token_pack=pack,
        )
    details = {name: details[name] for name in DETAIL_FIELDS[kind] if name in details}
    if kind == Payment.Kind.DONATION and details.get("frequency") == Donation.Frequency.MONTHLY:
        plan_code = _plan_code_for(amount=amount)
        with transaction.atomic():
            subscription = DonationSubscription.objects.create(
                email=email, amount=amount, is_anonymous=details["is_anonymous"], paystack_plan_code=plan_code
            )
            return Payment.objects.create(
                reference=reference, kind=kind, email=email, amount=amount, details=details, subscription=subscription
            )
    return Payment.objects.create(reference=reference, kind=kind, email=email, amount=amount, details=details)


def _plan_code_for(*, amount: int) -> str:
    """One Paystack plan per monthly amount, made the first time someone gives that amount."""
    plan = selectors.find_donation_plan(amount=amount)
    if plan is None:
        if not paystack.is_configured():
            raise IntegrationNotConfiguredError("Paystack is not configured.")
        plan_code = paystack.create_plan(name=f"Towncrier monthly gift {CURRENCY} {amount}", amount_kobo=amount * 100)
        plan, _ = DonationPlan.objects.get_or_create(amount=amount, defaults={"paystack_plan_code": plan_code})
    return plan.paystack_plan_code


def fulfil_payment(*, reference: str, paystack_data: dict) -> Payment:
    """Deliver what a payment bought, once. The webhook and the verify call both end here."""
    with transaction.atomic():
        payment = selectors.get_payment_for_update(reference=reference)
        if payment.status != Payment.Status.PENDING or paystack_data.get("status") != "success":
            return payment
        if paystack_data.get("currency") != CURRENCY or paystack_data.get("amount") != _to_kobo(payment.amount):
            logger.error(
                "Payment %s was paid as %s %s, expected %s",
                reference,
                paystack_data.get("amount"),
                paystack_data.get("currency"),
                payment.amount,
            )
            payment.status = Payment.Status.AMOUNT_MISMATCH
            payment.save(update_fields=["status"])
            return payment
        _deliver(payment)
        payment.status = Payment.Status.PAID
        payment.paid_at = timezone.now()
        payment.save()
    return payment


def _deliver(payment: Payment) -> None:
    if payment.kind == Payment.Kind.TOKENS:
        accounts_services.credit_tokens(user_id=payment.user_id, tokens=TOKEN_PACKS[payment.token_pack].tokens)
    elif payment.kind == Payment.Kind.DONATION:
        subscription = payment.subscription
        first_gift = subscription is None or not subscription.donations.exists()
        donation = Donation.objects.create(
            email=payment.email,
            is_anonymous=payment.details.get("is_anonymous", False),
            amount=payment.amount,
            frequency=payment.details.get("frequency", Donation.Frequency.ONCE),
            payment_ref=payment.reference,
            subscription=subscription,
        )
        payment.donation = donation
        if first_gift and not donation.is_anonymous:
            cancel_url = _cancel_url(subscription) if subscription else None
            transaction.on_commit(
                lambda: messaging.send_donation_thank_you_email(
                    email=donation.email, amount=_naira(donation.amount), cancel_url=cancel_url
                )
            )
    else:
        story_request = StoryRequest.objects.create(
            topic=payment.details["topic"],
            why=payment.details.get("why"),
            category=payment.details.get("category", StoryRequest.Category.GENERAL),
            email=payment.email,
            fee_amount=payment.amount,
            payment_ref=payment.reference,
        )
        payment.story_request = story_request
        transaction.on_commit(
            lambda: messaging.send_story_request_confirmation_email(
                email=story_request.email,
                request_text=story_request.topic,
                category=story_request.category,
                request_id=str(story_request.id)[-6:].upper(),
                requested_on=story_request.created_at,
            )
        )


def verify_payment(*, reference: str) -> Payment:
    """The browser's side of the same delivery: ask Paystack, then fulfil. Does nothing if already settled."""
    payment = selectors.get_payment(reference=reference)
    if payment.status != Payment.Status.PENDING:
        return payment
    if not paystack.is_configured():
        raise IntegrationNotConfiguredError("Paystack is not configured.")
    return fulfil_payment(reference=reference, paystack_data=paystack.verify_transaction(reference=reference))


def handle_paystack_webhook(*, raw_body: bytes, signature: str) -> PaystackEvent:
    if not paystack.verify_signature(body=raw_body, signature=signature):
        raise InvalidWebhookSignatureError
    try:
        payload = json.loads(raw_body)
    except ValueError as exc:
        raise ValidationError("The webhook body is not JSON.") from exc
    data = payload.get("data") or {}
    event, _ = PaystackEvent.objects.get_or_create(
        payload_hash=hashlib.sha256(raw_body).hexdigest(),
        defaults={
            "event_type": payload.get("event", ""),
            "reference": data.get("reference"),
            "payload": payload,
            "occurrence_at": _occurrence_at(data),
        },
    )
    if event.status in (PaystackEvent.Status.PROCESSED, PaystackEvent.Status.SKIPPED):
        return event

    handler = EVENT_HANDLERS.get(event.event_type)
    try:
        handled = handler is not None and handler(event)
    except Exception as exc:
        event.status = PaystackEvent.Status.FAILED
        event.error = f"{type(exc).__name__}: {exc}"
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "error", "processed_at"])
        raise
    event.status = PaystackEvent.Status.PROCESSED if handled else PaystackEvent.Status.SKIPPED
    event.error = None if handled else "Nothing to do for this event."
    event.processed_at = timezone.now()
    event.save(update_fields=["status", "error", "processed_at"])
    return event


def _occurrence_at(data: dict) -> datetime | None:
    for key in ("paid_at", "createdAt", "created_at"):
        if isinstance(data.get(key), str) and (parsed := parse_datetime(data[key])):
            return parsed
    return None


def _naira(amount: Decimal) -> str:
    return f"{amount:,.0f}"


def _when(event: PaystackEvent) -> datetime:
    return event.occurrence_at or timezone.now()


def _subscription_code(data: dict) -> str | None:
    return (data.get("subscription") or {}).get("subscription_code") or data.get("subscription_code")


def _on_charge_success(event: PaystackEvent) -> bool:
    data = event.payload["data"]
    if not selectors.payment_exists(reference=data.get("reference")):
        return _record_renewal(event, data)
    fulfil_payment(reference=data["reference"], paystack_data=data)
    return True


def _record_renewal(event: PaystackEvent, data: dict) -> bool:
    """A monthly charge Paystack made by itself: no browser, so no Payment exists until now."""
    subscription = selectors.find_renewable_subscription(
        email=(data.get("customer") or {}).get("email"), plan_code=(data.get("plan") or {}).get("plan_code")
    )
    if subscription is None or not data.get("reference"):
        return False
    Payment.objects.get_or_create(
        reference=data["reference"],
        defaults={
            "kind": Payment.Kind.DONATION,
            "email": subscription.email,
            "amount": subscription.amount,
            "details": {"is_anonymous": subscription.is_anonymous, "frequency": Donation.Frequency.MONTHLY},
            "subscription": subscription,
        },
    )
    fulfil_payment(reference=data["reference"], paystack_data=data)
    with transaction.atomic():
        locked = DonationSubscription.objects.select_for_update().get(id=subscription.id)
        if locked.status == DonationSubscription.Status.ATTENTION:
            apply_subscription_event(
                subscription=locked,
                target_status=DonationSubscription.Status.ACTIVE,
                occurrence_at=_when(event),
                grace_period_ends_at=None,
            )
    return True


def _on_subscription_create(event: PaystackEvent) -> bool:
    data = event.payload["data"]
    with transaction.atomic():
        subscription = selectors.get_pending_subscription_for_update(
            email=data["customer"]["email"], plan_code=data["plan"]["plan_code"]
        )
        return subscription is not None and apply_subscription_event(
            subscription=subscription,
            target_status=DonationSubscription.Status.ACTIVE,
            occurrence_at=_when(event),
            paystack_subscription_code=data["subscription_code"],
            email_token=data["email_token"],
        )


def _on_payment_failed(event: PaystackEvent) -> bool:
    with transaction.atomic():
        subscription = selectors.get_subscription_for_update(code=_subscription_code(event.payload["data"]))
        if subscription is None:
            return False
        first_failure = subscription.status != DonationSubscription.Status.ATTENTION
        applied = start_grace_period(subscription=subscription, occurrence_at=_when(event))
        if applied and first_failure:
            email, amount, cancel_url = subscription.email, _naira(subscription.amount), _cancel_url(subscription)
            transaction.on_commit(
                lambda: messaging.send_subscription_payment_failed_email(
                    email=email, amount=amount, cancel_url=cancel_url
                )
            )
        return applied


def _on_subscription_end(event: PaystackEvent) -> bool:
    """Paystack says the monthly gift is cancelled (`not_renew`) or over (`disable`)."""
    with transaction.atomic():
        subscription = selectors.get_subscription_for_update(code=_subscription_code(event.payload["data"]))
        if subscription is None:
            return False
        was_cancelled_by_donor = subscription.status == DonationSubscription.Status.NON_RENEWING
        if event.event_type == "subscription.not_renew":
            target, changes = DonationSubscription.Status.NON_RENEWING, {}
        elif was_cancelled_by_donor:
            target, changes = DonationSubscription.Status.COMPLETED, {"end_date": _when(event)}
        else:
            target, changes = DonationSubscription.Status.CANCELLED, {"end_date": _when(event)}
        applied = apply_subscription_event(
            subscription=subscription, target_status=target, occurrence_at=_when(event), **changes
        )
        if applied and target != DonationSubscription.Status.COMPLETED:
            email, amount = subscription.email, _naira(subscription.amount)
            transaction.on_commit(lambda: messaging.send_subscription_cancelled_email(email=email, amount=amount))
        return applied


EVENT_HANDLERS = {
    "charge.success": _on_charge_success,
    "subscription.create": _on_subscription_create,
    "invoice.payment_failed": _on_payment_failed,
    "subscription.not_renew": _on_subscription_end,
    "subscription.disable": _on_subscription_end,
}


def subscription_cancel_token(*, subscription: DonationSubscription) -> str:
    return signing.dumps(str(subscription.id), salt=SUBSCRIPTION_CANCEL_SALT)


def _cancel_url(subscription: DonationSubscription) -> str:
    return f"{settings.SITE_URL}/cancel-monthly?token={quote(subscription_cancel_token(subscription=subscription))}"


def cancel_subscription_from_link(*, token: str) -> DonationSubscription:
    """Ask Paystack to stop the monthly gift. The webhook then moves the status, so we never disagree with Paystack."""
    try:
        subscription_id = signing.loads(token, salt=SUBSCRIPTION_CANCEL_SALT)
    except signing.BadSignature as exc:
        raise InvalidCancelLinkError from exc
    subscription = selectors.get_donation_subscription(subscription_id=subscription_id)
    if subscription.status in (DonationSubscription.Status.ACTIVE, DonationSubscription.Status.ATTENTION):
        _disable_on_paystack(subscription)
    return subscription


def _disable_on_paystack(subscription: DonationSubscription) -> None:
    if not paystack.is_configured():
        raise IntegrationNotConfiguredError("Paystack is not configured.")
    paystack.disable_subscription(code=subscription.paystack_subscription_code, token=subscription.email_token)


def _mark_refunded(*, reference: str, amount: Decimal | None) -> None:
    payment = Payment.objects.filter(reference=reference, status=Payment.Status.PAID).first()
    if payment and (amount is None or amount >= payment.amount):
        payment.status = Payment.Status.REFUNDED
        payment.save(update_fields=["status"])
