import pytest
from django.db import IntegrityError, transaction

from apps.payments.models import DonationSubscription, Payment, PaystackEvent, StoryRequest


def test_story_request_category_defaults_to_general(db):
    assert StoryRequest.objects.create(topic="Zuma Rock").category == StoryRequest.Category.GENERAL


def test_the_database_rejects_an_unknown_story_request_category(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        StoryRequest.objects.create(topic="Zuma Rock", category="Banana")


def test_a_subscription_starts_pending(db):
    subscription = DonationSubscription.objects.create(email="a@b.co", amount=2000)

    assert subscription.status == DonationSubscription.Status.PENDING


def test_the_database_rejects_an_unknown_subscription_status(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        DonationSubscription.objects.create(email="a@b.co", amount=2000, status="banana")


def test_a_payment_starts_pending(db):
    payment = Payment.objects.create(reference="TC-1", kind=Payment.Kind.DONATION, email="a@b.co", amount=500)

    assert payment.status == Payment.Status.PENDING


def test_a_payment_reference_is_unique(db):
    Payment.objects.create(reference="TC-1", kind=Payment.Kind.DONATION, email="a@b.co", amount=500)

    with pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.create(reference="TC-1", kind=Payment.Kind.DONATION, email="a@b.co", amount=500)


@pytest.mark.parametrize("field", ["kind", "status", "token_pack"])
def test_the_database_rejects_an_unknown_payment_choice(db, field):
    fields = {"reference": "TC-1", "kind": Payment.Kind.TOKENS, "email": "a@b.co", "amount": 500, field: "banana"}

    with pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.create(**fields)


def test_a_paystack_event_starts_received(db):
    event = PaystackEvent.objects.create(event_type="charge.success", payload={}, payload_hash="h1")

    assert event.status == PaystackEvent.Status.RECEIVED


def test_the_database_rejects_an_unknown_paystack_event_status(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        PaystackEvent.objects.create(event_type="charge.success", payload={}, payload_hash="h1", status="banana")
