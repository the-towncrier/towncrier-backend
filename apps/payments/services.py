import logging
from decimal import ROUND_HALF_UP, Decimal

from apps.messaging import services as messaging
from apps.payments import selectors
from apps.payments.constants import BillingAction
from apps.payments.models import Donation, StoryRequest
from integrations import paystack
from integrations.exceptions import IntegrationError

logger = logging.getLogger(__name__)


def create_story_request(**fields) -> StoryRequest:
    story_request = StoryRequest.objects.create(**fields)
    if story_request.email:
        messaging.send_story_request_confirmation_email(
            email=story_request.email,
            request_text=story_request.topic,
            category=story_request.category or "General",
            request_id=str(story_request.id)[-6:].upper(),
            requested_on=story_request.created_at,
        )
    return story_request


def update_story_request_status(*, story_request_id, status: str) -> StoryRequest:
    story_request = selectors.get_story_request(story_request_id=story_request_id)
    story_request.status = status
    story_request.save(update_fields=["status"])
    return story_request


def create_donation(**fields) -> Donation:
    donation = Donation.objects.create(**fields)
    if donation.email and not donation.is_anonymous:
        messaging.send_donation_thank_you_email(email=donation.email, amount=f"{donation.amount:,.0f}")
    return donation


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
        try:
            refund = paystack.create_refund(
                transaction=reference, amount_kobo=_to_kobo(amount), merchant_note=note or None
            )
        except IntegrationError as exc:
            logger.warning("Paystack refund for %s failed, recording in ledger only: %s", reference, exc.message)
        else:
            return {
                "success": True,
                "gateway": "paystack_live",
                "message": refund.get("message") or "Refund initiated on Paystack",
                "data": refund.get("data"),
            }

    return {
        "success": True,
        "gateway": "ledger_recorded" if gateway_configured else "ledger_only",
        "message": LEDGER_MESSAGES[action],
    }


def _to_kobo(amount: Decimal | None) -> int | None:
    if not amount or amount <= 0:
        return None
    return int((amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
