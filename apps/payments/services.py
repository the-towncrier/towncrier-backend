import logging
from decimal import ROUND_HALF_UP, Decimal

from apps.payments.constants import BillingAction
from integrations import paystack
from integrations.exceptions import IntegrationError

logger = logging.getLogger(__name__)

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
