from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.payments.constants import MIN_DONATION, MIN_STORY_REQUEST_FEE, TOKEN_PACKS
from apps.payments.models import Donation, DonationPlan, DonationSubscription, Payment, StoryRequest


def list_story_requests() -> QuerySet[StoryRequest]:
    return StoryRequest.objects.order_by("-created_at")


def get_story_request(*, story_request_id) -> StoryRequest:
    return get_object_or_404(StoryRequest, id=story_request_id)


def list_donations() -> QuerySet[Donation]:
    return Donation.objects.order_by("-created_at")


def get_donation(*, donation_id) -> Donation:
    return get_object_or_404(Donation, id=donation_id)


def get_donation_subscription(*, subscription_id) -> DonationSubscription:
    return get_object_or_404(DonationSubscription, id=subscription_id)


def get_payment(*, reference: str) -> Payment:
    return get_object_or_404(Payment, reference=reference)


def get_payment_for_update(*, reference: str) -> Payment:
    return get_object_or_404(Payment.objects.select_for_update(), reference=reference)


def payment_exists(*, reference: str | None) -> bool:
    return bool(reference) and Payment.objects.filter(reference=reference).exists()


def get_price_list() -> dict:
    return {
        "token_packs": [
            {"id": pack.value, "label": pack.label, "tokens": price.tokens, "price": price.price}
            for pack, price in TOKEN_PACKS.items()
        ],
        "min_donation": MIN_DONATION,
        "min_story_request_fee": MIN_STORY_REQUEST_FEE,
    }


def find_donation_plan(*, amount: int):
    return DonationPlan.objects.filter(amount=amount).first()


def get_pending_subscription_for_update(*, email: str, plan_code: str) -> DonationSubscription | None:
    return (
        DonationSubscription.objects.select_for_update()
        .filter(email__iexact=email, paystack_plan_code=plan_code, status=DonationSubscription.Status.PENDING)
        .order_by("-created_at")
        .first()
    )


def get_subscription_for_update(*, code: str | None) -> DonationSubscription | None:
    if not code:
        return None
    return DonationSubscription.objects.select_for_update().filter(paystack_subscription_code=code).first()


def find_renewable_subscription(*, email: str | None, plan_code: str | None) -> DonationSubscription | None:
    if not email or not plan_code:
        return None
    return (
        DonationSubscription.objects.filter(
            email__iexact=email,
            paystack_plan_code=plan_code,
            status__in=[
                DonationSubscription.Status.ACTIVE,
                DonationSubscription.Status.ATTENTION,
                DonationSubscription.Status.NON_RENEWING,
            ],
        )
        .order_by("-created_at")
        .first()
    )


def find_subscription_by_payment_reference(*, reference: str) -> DonationSubscription | None:
    by_reference = Q(payments__reference=reference) | Q(donations__payment_ref=reference)
    return DonationSubscription.objects.filter(by_reference).distinct().first()


def list_overdue_subscription_ids(*, now) -> list:
    return list(
        DonationSubscription.objects.filter(
            status=DonationSubscription.Status.ATTENTION, grace_period_ends_at__lte=now
        ).values_list("id", flat=True)
    )
