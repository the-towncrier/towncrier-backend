from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.http import Http404
from django.utils import timezone
from rest_framework.exceptions import NotAuthenticated

from apps.accounts.models import UserProfile
from apps.payments import services
from apps.payments.constants import BillingAction, TokenPack
from apps.payments.exceptions import SubscriptionNotFoundError
from apps.payments.models import Donation, DonationSubscription, Payment, StoryRequest
from conftest import READER_ID
from integrations.exceptions import IntegrationError


@pytest.fixture
def refunds(db, monkeypatch, settings):
    settings.PAYSTACK_TEST_SECRET_KEY = "sk_test_x"
    calls = []

    def fake_create_refund(**kwargs):
        calls.append(kwargs)
        return {"status": True, "message": "Refund has been queued", "data": {"id": 7}}

    monkeypatch.setattr(services.paystack, "create_refund", fake_create_refund)
    return calls


def test_refund_without_paystack_key_is_recorded_in_the_ledger_only():
    result = services.process_billing_action(action=BillingAction.REFUND, reference="T1", amount=Decimal(500))

    assert result == {
        "success": True,
        "gateway": "ledger_only",
        "message": "Refund processed and recorded in Towncrier ledger.",
    }


def test_refund_with_paystack_key_calls_paystack(refunds):
    result = services.process_billing_action(
        action=BillingAction.REFUND, reference="T1", amount=Decimal("500.005"), note="Duplicate"
    )

    assert refunds == [{"transaction": "T1", "amount_kobo": 50001, "merchant_note": "Duplicate"}]
    assert result == {
        "success": True,
        "gateway": "paystack_live",
        "message": "Refund has been queued",
        "data": {"id": 7},
    }


def test_refund_without_amount_refunds_in_full(refunds):
    services.process_billing_action(action=BillingAction.REFUND, reference="T1")

    assert refunds == [{"transaction": "T1", "amount_kobo": None, "merchant_note": None}]


def test_a_failed_paystack_refund_is_reported_and_the_payment_stays_paid(db, monkeypatch, settings):
    settings.PAYSTACK_TEST_SECRET_KEY = "sk_test_x"
    payment = Payment.objects.create(
        reference="T1", kind=Payment.Kind.DONATION, email="a@b.co", amount=500, status=Payment.Status.PAID
    )

    def fail(**kwargs):
        raise IntegrationError(upstream_status=400)

    monkeypatch.setattr(services.paystack, "create_refund", fail)

    with pytest.raises(IntegrationError):
        services.process_billing_action(action=BillingAction.REFUND, reference="T1")

    payment.refresh_from_db()
    assert payment.status == Payment.Status.PAID


def test_a_full_refund_marks_the_payment_refunded(db, refunds):
    payment = Payment.objects.create(
        reference="T1", kind=Payment.Kind.DONATION, email="a@b.co", amount=500, status=Payment.Status.PAID
    )

    services.process_billing_action(action=BillingAction.REFUND, reference="T1")

    payment.refresh_from_db()
    assert payment.status == Payment.Status.REFUNDED


def test_a_partial_refund_leaves_the_payment_paid(db, refunds):
    payment = Payment.objects.create(
        reference="T1", kind=Payment.Kind.DONATION, email="a@b.co", amount=500, status=Payment.Status.PAID
    )

    services.process_billing_action(action=BillingAction.REFUND, reference="T1", amount=Decimal(100))

    payment.refresh_from_db()
    assert payment.status == Payment.Status.PAID


def test_refund_without_reference_skips_paystack(refunds):
    result = services.process_billing_action(action=BillingAction.REFUND)

    assert refunds == []
    assert result["gateway"] == "ledger_recorded"


def test_subscription_cancellation_without_paystack_is_recorded_in_the_ledger():
    result = services.process_billing_action(action=BillingAction.CANCEL_SUBSCRIPTION, reference="T1")

    assert result["message"] == "Monthly subscription cancelled and recorded."


def test_cancelling_a_monthly_gift_nobody_has_is_not_reported_as_done(refunds):
    with pytest.raises(SubscriptionNotFoundError):
        services.process_billing_action(action=BillingAction.CANCEL_SUBSCRIPTION, reference="T1")


Status = DonationSubscription.Status


@pytest.fixture
def subscription(db):
    return DonationSubscription.objects.create(
        email="a@b.co", amount=2000, status=Status.ACTIVE, paystack_subscription_code="SUB_1", email_token="tok"
    )


def test_an_event_moves_the_subscription_along_a_legal_path(subscription):
    when = timezone.now()

    applied = services.apply_subscription_event(
        subscription=subscription, target_status=Status.NON_RENEWING, occurrence_at=when, end_date=when
    )

    subscription.refresh_from_db()
    assert applied
    assert subscription.status == Status.NON_RENEWING
    assert subscription.end_date == when
    assert subscription.last_applied_occurrence_at == when


def test_an_event_for_the_current_status_still_updates_its_fields(subscription):
    applied = services.apply_subscription_event(
        subscription=subscription, target_status=Status.ACTIVE, occurrence_at=timezone.now(), email_token="new"
    )

    subscription.refresh_from_db()
    assert applied
    assert subscription.email_token == "new"


@pytest.mark.parametrize("final", [Status.COMPLETED, Status.CANCELLED])
def test_a_finished_subscription_never_moves_again(subscription, final):
    subscription.status = final
    subscription.save()

    applied = services.apply_subscription_event(
        subscription=subscription, target_status=Status.ACTIVE, occurrence_at=timezone.now()
    )

    subscription.refresh_from_db()
    assert not applied
    assert subscription.status == final


def test_an_illegal_move_is_refused(subscription):
    subscription.status = Status.PENDING
    subscription.save()

    applied = services.apply_subscription_event(
        subscription=subscription, target_status=Status.NON_RENEWING, occurrence_at=timezone.now()
    )

    subscription.refresh_from_db()
    assert not applied
    assert subscription.status == Status.PENDING


def test_an_older_event_does_not_overwrite_a_newer_one(subscription):
    now = timezone.now()
    services.apply_subscription_event(subscription=subscription, target_status=Status.ATTENTION, occurrence_at=now)

    applied = services.apply_subscription_event(
        subscription=subscription, target_status=Status.ACTIVE, occurrence_at=now - timedelta(hours=1)
    )

    subscription.refresh_from_db()
    assert not applied
    assert subscription.status == Status.ATTENTION


@pytest.fixture
def queued_tasks(monkeypatch, cloud_tasks):
    tasks = []
    monkeypatch.setattr(services.cloud_tasks, "enqueue_http_task", lambda **kwargs: tasks.append(kwargs))
    return tasks


def test_a_failed_payment_starts_the_grace_period_and_queues_its_expiry(
    subscription, queued_tasks, django_capture_on_commit_callbacks
):
    failed_at = timezone.now()

    with django_capture_on_commit_callbacks(execute=True):
        applied = services.start_grace_period(subscription=subscription, occurrence_at=failed_at)

    subscription.refresh_from_db()
    grace_ends = failed_at + services.GRACE_PERIOD
    assert applied
    assert subscription.status == Status.ATTENTION
    assert subscription.grace_period_ends_at == grace_ends
    assert queued_tasks == [
        {
            "path": "/api/tasks/expire-subscription-grace/",
            "payload": {"subscription_id": str(subscription.id)},
            "name": f"expire-grace-{subscription.id}-{int(grace_ends.timestamp())}",
            "schedule_time": grace_ends,
        }
    ]


def test_a_second_failed_payment_keeps_the_original_grace_deadline(
    subscription, queued_tasks, django_capture_on_commit_callbacks
):
    first = timezone.now()
    with django_capture_on_commit_callbacks(execute=True):
        services.start_grace_period(subscription=subscription, occurrence_at=first)

    with django_capture_on_commit_callbacks(execute=True):
        services.start_grace_period(subscription=subscription, occurrence_at=first + timedelta(days=1))

    subscription.refresh_from_db()
    assert subscription.grace_period_ends_at == first + services.GRACE_PERIOD
    assert len(queued_tasks) == 1


def test_a_refused_failure_queues_nothing(subscription, queued_tasks, django_capture_on_commit_callbacks):
    subscription.status = Status.CANCELLED
    subscription.save()

    with django_capture_on_commit_callbacks(execute=True):
        applied = services.start_grace_period(subscription=subscription, occurrence_at=timezone.now())

    assert not applied
    assert queued_tasks == []


def test_a_queue_failure_does_not_undo_the_grace_period(
    subscription, cloud_tasks, monkeypatch, django_capture_on_commit_callbacks
):
    def refuse(**kwargs):
        raise IntegrationError("down")

    monkeypatch.setattr(services.cloud_tasks, "enqueue_http_task", refuse)

    with django_capture_on_commit_callbacks(execute=True):
        services.start_grace_period(subscription=subscription, occurrence_at=timezone.now())

    subscription.refresh_from_db()
    assert subscription.status == Status.ATTENTION


@pytest.fixture
def overdue(subscription):
    subscription.status = Status.ATTENTION
    subscription.grace_period_ends_at = timezone.now() - timedelta(minutes=1)
    subscription.save()
    return subscription


@pytest.fixture
def disables(monkeypatch, settings):
    settings.PAYSTACK_TEST_SECRET_KEY = "sk_test_x"
    calls = []
    monkeypatch.setattr(services.paystack, "disable_subscription", lambda **kwargs: calls.append(kwargs))
    return calls


def test_an_overdue_subscription_is_disabled_on_paystack_and_cancelled(overdue, disables):
    assert services.expire_subscription_grace(subscription_id=overdue.id)

    overdue.refresh_from_db()
    assert overdue.status == Status.CANCELLED
    assert overdue.end_date is not None
    assert disables == [{"code": "SUB_1", "token": "tok"}]


def test_a_subscription_still_inside_its_grace_period_is_left_alone(overdue, disables):
    overdue.grace_period_ends_at = timezone.now() + timedelta(days=1)
    overdue.save()

    assert not services.expire_subscription_grace(subscription_id=overdue.id)

    overdue.refresh_from_db()
    assert overdue.status == Status.ATTENTION
    assert disables == []


def test_a_subscription_that_recovered_is_left_alone(overdue, disables):
    overdue.status = Status.ACTIVE
    overdue.save()

    assert not services.expire_subscription_grace(subscription_id=overdue.id)

    assert disables == []


def test_expiring_twice_disables_once(overdue, disables):
    services.expire_subscription_grace(subscription_id=overdue.id)

    assert not services.expire_subscription_grace(subscription_id=overdue.id)

    assert len(disables) == 1


def test_a_paystack_failure_keeps_the_subscription_in_grace_so_the_task_retries(overdue, monkeypatch, settings):
    settings.PAYSTACK_TEST_SECRET_KEY = "sk_test_x"

    def refuse(**kwargs):
        raise IntegrationError("down")

    monkeypatch.setattr(services.paystack, "disable_subscription", refuse)

    with pytest.raises(IntegrationError):
        services.expire_subscription_grace(subscription_id=overdue.id)

    overdue.refresh_from_db()
    assert overdue.status == Status.ATTENTION


def test_without_paystack_the_subscription_is_still_cancelled(overdue, monkeypatch):
    monkeypatch.setattr(services.paystack, "disable_subscription", lambda **kwargs: pytest.fail("called"))

    assert services.expire_subscription_grace(subscription_id=overdue.id)

    overdue.refresh_from_db()
    assert overdue.status == Status.CANCELLED


def test_without_cloud_tasks_the_grace_period_still_starts(
    subscription, monkeypatch, django_capture_on_commit_callbacks
):
    monkeypatch.setattr(services.cloud_tasks, "enqueue_http_task", lambda **kwargs: pytest.fail("called"))

    with django_capture_on_commit_callbacks(execute=True):
        services.start_grace_period(subscription=subscription, occurrence_at=timezone.now())

    subscription.refresh_from_db()
    assert subscription.status == Status.ATTENTION


@pytest.fixture
def profile(db):
    return UserProfile.objects.create(id=READER_ID, email="reader@example.com", name="Reader", token_balance=2)


def test_a_token_purchase_is_priced_by_the_server(profile):
    payment = services.start_checkout(
        user=SimpleNamespace(id=str(profile.id)), kind=Payment.Kind.TOKENS, pack="storyteller"
    )

    assert payment.amount == Decimal(4500)
    assert payment.kind == Payment.Kind.TOKENS
    assert payment.token_pack == TokenPack.STORYTELLER
    assert str(payment.user_id) == READER_ID
    assert payment.email == "reader@example.com"
    assert payment.status == Payment.Status.PENDING
    assert payment.reference.startswith("TC-")


def test_a_token_purchase_needs_a_signed_in_reader(db):
    with pytest.raises(NotAuthenticated):
        services.start_checkout(user=None, kind=Payment.Kind.TOKENS, pack="starter")


def test_a_donation_checkout_records_what_to_deliver(db):
    payment = services.start_checkout(
        user=None, kind=Payment.Kind.DONATION, email="a@b.co", amount=1500, is_anonymous=True
    )

    assert payment.amount == Decimal(1500)
    assert payment.email == "a@b.co"
    assert payment.details == {"is_anonymous": True}


def test_a_story_request_checkout_records_what_to_deliver(db):
    payment = services.start_checkout(
        user=None,
        kind=Payment.Kind.STORY_REQUEST,
        email="a@b.co",
        amount=6000,
        topic="Zuma Rock",
        why="Curious",
        category="Place",
    )

    assert payment.amount == Decimal(6000)
    assert payment.details == {"topic": "Zuma Rock", "why": "Curious", "category": "Place"}


def paid_data(payment, **changes):
    return {
        "status": "success",
        "currency": "NGN",
        "amount": int(payment.amount * 100),
        "reference": payment.reference,
        **changes,
    }


@pytest.fixture
def token_payment(profile):
    return services.start_checkout(
        user=SimpleNamespace(id=str(profile.id)), kind=Payment.Kind.TOKENS, pack="storyteller"
    )


@pytest.fixture
def donation_payment(db):
    return services.start_checkout(
        user=None, kind=Payment.Kind.DONATION, email="a@b.co", amount=1500, is_anonymous=False
    )


@pytest.fixture
def request_payment(db):
    return services.start_checkout(
        user=None,
        kind=Payment.Kind.STORY_REQUEST,
        email="a@b.co",
        amount=6000,
        topic="Zuma Rock",
        why="Curious",
        category="Place",
    )


def test_a_paid_token_purchase_credits_the_pack(token_payment, profile):
    payment = services.fulfil_payment(reference=token_payment.reference, paystack_data=paid_data(token_payment))

    profile.refresh_from_db()
    assert payment.status == Payment.Status.PAID
    assert payment.paid_at is not None
    assert profile.token_balance == 2 + 5


def test_a_paid_donation_is_recorded_and_thanked(donation_payment, sent_emails, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        payment = services.fulfil_payment(
            reference=donation_payment.reference, paystack_data=paid_data(donation_payment)
        )

    donation = Donation.objects.get()
    assert payment.donation == donation
    assert (donation.email, donation.amount, donation.frequency, donation.payment_ref) == (
        "a@b.co",
        Decimal(1500),
        Donation.Frequency.ONCE,
        donation_payment.reference,
    )
    [email] = sent_emails()
    assert email["to"] == ["a@b.co"]


def test_an_anonymous_donation_is_recorded_without_a_thank_you(db, sent_emails, django_capture_on_commit_callbacks):
    payment = services.start_checkout(
        user=None, kind=Payment.Kind.DONATION, email="a@b.co", amount=1500, is_anonymous=True
    )

    with django_capture_on_commit_callbacks(execute=True):
        services.fulfil_payment(reference=payment.reference, paystack_data=paid_data(payment))

    assert Donation.objects.get().is_anonymous
    assert sent_emails() == []


def test_a_paid_story_request_is_recorded_and_confirmed(
    request_payment, sent_emails, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        payment = services.fulfil_payment(reference=request_payment.reference, paystack_data=paid_data(request_payment))

    story_request = StoryRequest.objects.get()
    assert payment.story_request == story_request
    assert (story_request.topic, story_request.why, story_request.category, story_request.email) == (
        "Zuma Rock",
        "Curious",
        "Place",
        "a@b.co",
    )
    assert (story_request.fee_amount, story_request.payment_ref) == (Decimal(6000), request_payment.reference)
    [email] = sent_emails()
    assert email["to"] == ["a@b.co"]


def test_paying_twice_delivers_once(token_payment, profile):
    services.fulfil_payment(reference=token_payment.reference, paystack_data=paid_data(token_payment))

    services.fulfil_payment(reference=token_payment.reference, paystack_data=paid_data(token_payment))

    profile.refresh_from_db()
    assert profile.token_balance == 2 + 5


def test_a_payment_that_did_not_succeed_stays_pending(token_payment, profile):
    payment = services.fulfil_payment(
        reference=token_payment.reference, paystack_data=paid_data(token_payment, status="abandoned")
    )

    profile.refresh_from_db()
    assert payment.status == Payment.Status.PENDING
    assert profile.token_balance == 2


@pytest.mark.parametrize("changes", [{"amount": 100}, {"currency": "USD"}], ids=["short-amount", "wrong-currency"])
def test_a_payment_that_does_not_match_what_was_expected_delivers_nothing(token_payment, profile, changes):
    payment = services.fulfil_payment(
        reference=token_payment.reference, paystack_data=paid_data(token_payment, **changes)
    )

    profile.refresh_from_db()
    assert payment.status == Payment.Status.AMOUNT_MISMATCH
    assert profile.token_balance == 2


def test_an_unknown_reference_is_not_found(db):
    with pytest.raises(Http404):
        services.fulfil_payment(reference="TC-nope", paystack_data={"status": "success"})
