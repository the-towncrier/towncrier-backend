import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.utils import timezone

from apps.accounts.models import UserProfile
from apps.payments import services
from apps.payments.constants import TokenPack
from apps.payments.models import Donation, DonationSubscription, Payment, PaystackEvent, StoryRequest
from conftest import READER_ID
from integrations import paystack


def test_billing_action_defaults_to_refund(admin_client):
    response = admin_client.post("/api/payments/billing-actions/", {"reference": "T1"}, format="json")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "gateway": "ledger_only",
        "message": "Refund processed and recorded in Towncrier ledger.",
    }


def test_billing_action_returns_paystack_data(admin_client, monkeypatch, settings):
    settings.PAYSTACK_TEST_SECRET_KEY = "sk_test_x"
    monkeypatch.setattr(paystack, "create_refund", lambda **kwargs: {"status": True, "message": "Queued", "data": {}})

    response = admin_client.post(
        "/api/payments/billing-actions/",
        {"action": "refund", "reference": "T1", "amount": "500", "note": "dup"},
        format="json",
    )

    assert response.json() == {"success": True, "gateway": "paystack_live", "message": "Queued", "data": {}}


def test_billing_action_rejects_unknown_actions(admin_client):
    response = admin_client.post("/api/payments/billing-actions/", {"action": "chargeback"}, format="json")

    assert response.status_code == 400
    assert "action" in response.json()["error"]["details"]


@pytest.mark.django_db
def test_list_story_requests_newest_first(admin_client):
    StoryRequest.objects.create(topic="Old")
    StoryRequest.objects.create(topic="New")

    response = admin_client.get("/api/story-requests/")

    assert [row["topic"] for row in response.json()] == ["New", "Old"]


@pytest.mark.django_db
def test_update_story_request_status(admin_client):
    request = StoryRequest.objects.create(topic="Zuma Rock")

    response = admin_client.patch(f"/api/story-requests/{request.id}/", {"status": "In Research"}, format="json")

    assert response.status_code == 200
    assert response.json()["status"] == "In Research"


@pytest.mark.django_db
def test_update_unknown_story_request_is_404(admin_client):
    response = admin_client.patch(f"/api/story-requests/{uuid.uuid4()}/", {"status": "Published"}, format="json")

    assert response.status_code == 404


@pytest.mark.django_db
def test_list_donations_newest_first(admin_client):
    Donation.objects.create(amount=1)
    Donation.objects.create(amount=2)

    response = admin_client.get("/api/donations/")

    assert [row["amount"] for row in response.json()] == [2, 1]


@pytest.mark.django_db
def test_update_donation_status(admin_client):
    donation = Donation.objects.create(amount=1000)

    response = admin_client.patch(f"/api/donations/{donation.id}/", {"status": "refunded"}, format="json")

    assert response.json()["status"] == "refunded"
    donation.refresh_from_db()
    assert donation.status == "refunded"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/donations/"),
        ("patch", f"/api/story-requests/{uuid.uuid4()}/"),
        ("patch", f"/api/donations/{uuid.uuid4()}/"),
        ("post", "/api/payments/billing-actions/"),
    ],
)
def test_payment_records_and_billing_are_admin_only(api_client, authenticated_client, method, path):
    assert getattr(api_client, method)(path, {}, format="json").status_code == 401
    assert getattr(authenticated_client, method)(path, {}, format="json").status_code == 403


@pytest.mark.django_db
def test_the_public_request_queue_hides_contact_and_payment_details(api_client):
    StoryRequest.objects.create(topic="Zuma Rock", email="a@b.co", payment_ref="TC-9", category="Place", votes=3)

    [row] = api_client.get("/api/story-requests/").json()

    assert set(row) == {"id", "topic", "category", "votes", "status", "created_at"}
    assert row["topic"] == "Zuma Rock"


def test_admins_see_the_full_request_rows(admin_client):
    StoryRequest.objects.create(topic="Zuma Rock", email="a@b.co", payment_ref="TC-9")

    [row] = admin_client.get("/api/story-requests/").json()

    assert row["email"] == "a@b.co"
    assert row["payment_ref"] == "TC-9"


TASK_URL = "/api/tasks/expire-subscription-grace/"


@pytest.fixture
def overdue_subscription(db):
    return DonationSubscription.objects.create(
        email="a@b.co",
        amount=2000,
        status=DonationSubscription.Status.ATTENTION,
        grace_period_ends_at=timezone.now() - timedelta(minutes=1),
    )


def test_cloud_tasks_expires_an_overdue_subscription(task_client, overdue_subscription):
    response = task_client.post(TASK_URL, {"subscription_id": str(overdue_subscription.id)}, format="json")

    assert response.status_code == 204
    overdue_subscription.refresh_from_db()
    assert overdue_subscription.status == DonationSubscription.Status.CANCELLED


def test_the_task_rejects_bad_input(task_client):
    response = task_client.post(TASK_URL, {"subscription_id": "nope"}, format="json")

    assert response.status_code == 400


@pytest.mark.parametrize(
    "claims",
    [
        pytest.param({"exp": int(time.time()) - 120}, id="expired"),
        pytest.param({"aud": "https://evil.example"}, id="wrong-audience"),
        pytest.param({"iss": "https://evil.example"}, id="wrong-issuer"),
        pytest.param({"email": "someone@else.iam.gserviceaccount.com"}, id="other-service-account"),
        pytest.param({"email_verified": False}, id="unverified-email"),
    ],
)
def test_the_task_rejects_a_token_that_is_not_ours(
    cloud_tasks, make_task_token, api_client, overdue_subscription, claims
):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_task_token(**claims)}")

    response = api_client.post(TASK_URL, {"subscription_id": str(overdue_subscription.id)}, format="json")

    assert response.status_code == 401
    overdue_subscription.refresh_from_db()
    assert overdue_subscription.status == DonationSubscription.Status.ATTENTION


def test_the_task_rejects_a_forged_signature(cloud_tasks, make_task_token, api_client, overdue_subscription):
    forged = make_task_token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048))
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {forged}")

    assert (
        api_client.post(TASK_URL, {"subscription_id": str(overdue_subscription.id)}, format="json").status_code == 401
    )


def test_the_task_rejects_callers_without_a_token(api_client, overdue_subscription):
    assert (
        api_client.post(TASK_URL, {"subscription_id": str(overdue_subscription.id)}, format="json").status_code == 401
    )


def test_the_task_rejects_every_token_until_the_service_account_is_configured(
    make_task_token, api_client, overdue_subscription
):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_task_token()}")

    assert (
        api_client.post(TASK_URL, {"subscription_id": str(overdue_subscription.id)}, format="json").status_code == 401
    )


def test_an_admin_cannot_call_the_task(admin_client, overdue_subscription):
    assert (
        admin_client.post(TASK_URL, {"subscription_id": str(overdue_subscription.id)}, format="json").status_code == 401
    )


def test_the_price_list_comes_from_the_server(api_client):
    response = api_client.get("/api/payments/prices/")

    assert response.status_code == 200
    assert response.json() == {
        "token_packs": [
            {"id": "starter", "label": "Starter Pack", "tokens": 3, "price": 3000},
            {"id": "storyteller", "label": "Storyteller Pack", "tokens": 5, "price": 4500},
            {"id": "patron", "label": "Archive Patron", "tokens": 10, "price": 8000},
        ],
        "min_donation": 500,
        "min_story_request_fee": 5000,
    }


CHECKOUT_URL = "/api/payments/checkout/"


def test_a_token_checkout_returns_the_servers_price_and_reference(authenticated_client):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com")

    response = authenticated_client.post(CHECKOUT_URL, {"kind": "tokens", "pack": "patron", "amount": 1}, format="json")

    payment = Payment.objects.get()
    assert response.status_code == 201
    assert response.json() == {
        "reference": payment.reference,
        "amount": 8000,
        "email": "reader@example.com",
        "plan_code": None,
    }


def test_a_token_checkout_needs_sign_in(api_client):
    response = api_client.post(CHECKOUT_URL, {"kind": "tokens", "pack": "patron"}, format="json")

    assert response.status_code == 401


@pytest.mark.parametrize("body", [{"kind": "tokens"}, {"kind": "tokens", "pack": "banana"}])
def test_a_token_checkout_needs_a_known_pack(authenticated_client, body):
    assert authenticated_client.post(CHECKOUT_URL, body, format="json").status_code == 400


def test_a_donation_checkout_creates_a_pending_payment(db, api_client):
    body = {"kind": "donation", "email": "a@b.co", "amount": 500, "is_anonymous": True}

    response = api_client.post(CHECKOUT_URL, body, format="json")

    payment = Payment.objects.get()
    assert response.status_code == 201
    assert response.json() == {"reference": payment.reference, "amount": 500, "email": "a@b.co", "plan_code": None}
    assert payment.status == Payment.Status.PENDING


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"kind": "donation", "email": "a@b.co", "amount": 499}, id="donation-under-minimum"),
        pytest.param({"kind": "donation", "amount": 500}, id="donation-without-email"),
        pytest.param(
            {"kind": "story_request", "email": "a@b.co", "amount": 4999, "topic": "T"}, id="fee-under-minimum"
        ),
        pytest.param({"kind": "story_request", "email": "a@b.co", "amount": 5000}, id="request-without-topic"),
        pytest.param(
            {"kind": "story_request", "email": "a@b.co", "amount": 5000, "topic": "T", "category": "Banana"},
            id="unknown-category",
        ),
        pytest.param({"kind": "banana"}, id="unknown-kind"),
    ],
)
def test_a_bad_checkout_is_rejected_and_creates_nothing(db, api_client, body):
    assert api_client.post(CHECKOUT_URL, body, format="json").status_code == 400
    assert Payment.objects.count() == 0


def test_a_story_request_checkout_keeps_the_request_until_it_is_paid(db, api_client):
    body = {"kind": "story_request", "email": "a@b.co", "amount": 5000, "topic": "Zuma Rock", "category": "Place"}

    response = api_client.post(CHECKOUT_URL, body, format="json")

    assert response.status_code == 201
    assert StoryRequest.objects.count() == 0
    assert Payment.objects.get().details["topic"] == "Zuma Rock"


WEBHOOK_URL = "/api/payments/paystack/webhook/"
SECRET = "sk_test_x"


@pytest.fixture
def paystack_key(settings):
    settings.PAYSTACK_TEST_SECRET_KEY = SECRET


@pytest.fixture
def token_payment(db):
    profile = UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=2)
    return Payment.objects.create(
        reference="TC-1",
        kind=Payment.Kind.TOKENS,
        email=profile.email,
        amount=4500,
        user=profile,
        token_pack=TokenPack.STORYTELLER,
    )


def charge_event(reference="TC-1", **data):
    return {
        "event": "charge.success",
        "data": {
            "reference": reference,
            "status": "success",
            "currency": "NGN",
            "amount": 450000,
            "paid_at": "2026-12-08T10:00:00.000Z",
            **data,
        },
    }


def post_webhook(client, body, secret=SECRET):
    raw = json.dumps(body).encode()
    signature = hmac.new(secret.encode(), raw, hashlib.sha512).hexdigest()
    return client.generic(
        "POST", WEBHOOK_URL, raw, content_type="application/json", HTTP_X_PAYSTACK_SIGNATURE=signature
    )


@pytest.mark.usefixtures("paystack_key")
def test_a_paid_charge_event_credits_the_tokens(api_client, token_payment):
    response = post_webhook(api_client, charge_event())

    assert response.status_code == 200
    token_payment.refresh_from_db()
    assert token_payment.status == Payment.Status.PAID
    assert UserProfile.objects.get().token_balance == 2 + 5
    event = PaystackEvent.objects.get()
    assert (event.event_type, event.reference, event.status) == (
        "charge.success",
        "TC-1",
        PaystackEvent.Status.PROCESSED,
    )
    assert event.occurrence_at is not None


@pytest.mark.usefixtures("paystack_key")
def test_an_event_with_a_bad_signature_is_refused_and_not_stored(api_client, token_payment):
    response = post_webhook(api_client, charge_event(), secret="sk_test_other")

    assert response.status_code == 401
    assert PaystackEvent.objects.count() == 0
    assert UserProfile.objects.get().token_balance == 2


def test_every_event_is_refused_until_the_paystack_key_is_set(api_client, token_payment):
    assert post_webhook(api_client, charge_event(), secret="").status_code == 401


@pytest.mark.usefixtures("paystack_key")
def test_a_replayed_event_changes_nothing(api_client, token_payment):
    post_webhook(api_client, charge_event())

    response = post_webhook(api_client, charge_event())

    assert response.status_code == 200
    assert PaystackEvent.objects.count() == 1
    assert UserProfile.objects.get().token_balance == 2 + 5


@pytest.mark.usefixtures("paystack_key")
def test_an_event_for_an_unknown_reference_is_skipped_with_a_200(api_client, db):
    response = post_webhook(api_client, charge_event(reference="TC-nope"))

    assert response.status_code == 200
    assert PaystackEvent.objects.get().status == PaystackEvent.Status.SKIPPED


@pytest.mark.usefixtures("paystack_key")
def test_an_event_we_do_not_handle_is_skipped_with_a_200(api_client, db):
    response = post_webhook(api_client, {"event": "transfer.success", "data": {"reference": "x"}})

    assert response.status_code == 200
    assert PaystackEvent.objects.get().status == PaystackEvent.Status.SKIPPED


@pytest.mark.usefixtures("paystack_key")
def test_a_failed_event_is_kept_and_processed_on_the_retry(api_client, token_payment, monkeypatch):
    real = services.fulfil_payment
    calls = []

    def flaky(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("database hiccup")
        return real(**kwargs)

    monkeypatch.setattr(services, "fulfil_payment", flaky)

    with pytest.raises(RuntimeError):
        post_webhook(api_client, charge_event())
    failed = PaystackEvent.objects.get()
    assert failed.status == PaystackEvent.Status.FAILED
    assert "database hiccup" in failed.error

    response = post_webhook(api_client, charge_event())

    assert response.status_code == 200
    assert PaystackEvent.objects.get().status == PaystackEvent.Status.PROCESSED
    assert UserProfile.objects.get().token_balance == 2 + 5


def verify_url(reference="TC-1"):
    return f"/api/payments/{reference}/verify/"


@pytest.mark.usefixtures("paystack_key")
def test_verifying_asks_paystack_and_delivers(api_client, token_payment, mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"status": True, "data": charge_event()["data"]}))

    response = api_client.post(verify_url())

    assert str(requests[0].url) == "https://api.paystack.co/transaction/verify/TC-1"
    assert requests[0].headers["Authorization"] == f"Bearer {SECRET}"
    assert response.status_code == 200
    assert response.json() == {"reference": "TC-1", "status": "paid"}
    assert UserProfile.objects.get().token_balance == 2 + 5


@pytest.mark.usefixtures("paystack_key")
def test_verifying_after_the_webhook_changes_nothing(api_client, token_payment, mock_http):
    mock_http(lambda request: httpx.Response(200, json={"status": True, "data": charge_event()["data"]}))
    post_webhook(api_client, charge_event())

    response = api_client.post(verify_url())

    assert response.json()["status"] == "paid"
    assert UserProfile.objects.get().token_balance == 2 + 5


@pytest.mark.usefixtures("paystack_key")
def test_verifying_a_payment_paystack_has_not_confirmed_stays_pending(api_client, token_payment, mock_http):
    abandoned = charge_event(status="abandoned")["data"]
    mock_http(lambda request: httpx.Response(200, json={"status": True, "data": abandoned}))

    response = api_client.post(verify_url())

    assert response.json() == {"reference": "TC-1", "status": "pending"}
    assert UserProfile.objects.get().token_balance == 2


@pytest.mark.usefixtures("paystack_key")
def test_verifying_an_unknown_reference_is_a_404(api_client, db):
    assert api_client.post(verify_url("TC-nope")).status_code == 404


@pytest.mark.usefixtures("paystack_key")
def test_a_paystack_failure_while_verifying_is_a_502(api_client, token_payment, mock_http):
    mock_http(lambda request: httpx.Response(500, json={"status": False, "message": "down"}))

    assert api_client.post(verify_url()).status_code == 502


def test_verifying_without_a_paystack_key_is_reported(api_client, token_payment):
    assert api_client.post(verify_url()).status_code == 500


@pytest.mark.parametrize("path", ["/api/donations/", "/api/story-requests/"])
def test_the_browser_can_no_longer_write_donations_or_requests(db, api_client, path):
    response = api_client.post(path, {"topic": "Zuma Rock", "amount": 500}, format="json")

    assert response.status_code in (401, 405)
    assert Donation.objects.count() == 0
    assert StoryRequest.objects.count() == 0


@pytest.fixture
def plans(db, monkeypatch, settings):
    settings.PAYSTACK_TEST_SECRET_KEY = SECRET
    created = []

    def create_plan(**kwargs):
        created.append(kwargs)
        return f"PLN_{len(created)}"

    monkeypatch.setattr(services.paystack, "create_plan", create_plan)
    return created


def test_a_monthly_checkout_makes_a_paystack_plan_once_per_amount(api_client, plans):
    body = {"kind": "donation", "email": "a@b.co", "amount": 1500, "frequency": "monthly"}

    first = api_client.post(CHECKOUT_URL, body, format="json")
    second = api_client.post(CHECKOUT_URL, {**body, "email": "c@d.co"}, format="json")
    other = api_client.post(CHECKOUT_URL, {**body, "amount": 2500}, format="json")

    assert first.status_code == 201
    assert [r.json()["plan_code"] for r in (first, second, other)] == ["PLN_1", "PLN_1", "PLN_2"]
    assert plans == [
        {"name": "Towncrier monthly gift NGN 1500", "amount_kobo": 150000},
        {"name": "Towncrier monthly gift NGN 2500", "amount_kobo": 250000},
    ]
    subscription = DonationSubscription.objects.get(email="a@b.co", amount=1500)
    assert (subscription.status, subscription.amount, subscription.paystack_plan_code) == (
        DonationSubscription.Status.PENDING,
        1500,
        "PLN_1",
    )
    assert Payment.objects.filter(subscription=subscription).count() == 1


def test_a_one_time_checkout_has_no_plan(db, api_client):
    response = api_client.post(CHECKOUT_URL, {"kind": "donation", "email": "a@b.co", "amount": 500}, format="json")

    assert response.json()["plan_code"] is None
    assert DonationSubscription.objects.count() == 0


def test_a_monthly_checkout_needs_paystack_to_be_configured(db, api_client):
    body = {"kind": "donation", "email": "a@b.co", "amount": 1500, "frequency": "monthly"}

    assert api_client.post(CHECKOUT_URL, body, format="json").status_code == 500
    assert Payment.objects.count() == 0


@pytest.fixture
def monthly(api_client, plans, paystack_key):
    body = {"kind": "donation", "email": "a@b.co", "amount": 1500, "frequency": "monthly"}
    reference = api_client.post(CHECKOUT_URL, body, format="json").json()["reference"]
    return DonationSubscription.objects.get(), reference


def first_charge(reference, **data):
    return charge_event(reference, amount=150000, plan={"plan_code": "PLN_1"}, customer={"email": "a@b.co"}, **data)


def subscription_created():
    return {
        "event": "subscription.create",
        "data": {
            "subscription_code": "SUB_1",
            "email_token": "tok",
            "createdAt": "2026-12-08T10:00:00.000Z",
            "plan": {"plan_code": "PLN_1"},
            "customer": {"email": "a@b.co"},
        },
    }


def renewal_charge(reference="ren-1", paid_at="2026-12-09T10:00:00.000Z"):
    return charge_event(
        reference, amount=150000, plan={"plan_code": "PLN_1"}, customer={"email": "a@b.co"}, paid_at=paid_at
    )


def notice(event, **data):
    return {
        "event": event,
        "data": {"created_at": "2026-12-10T10:00:00.000Z", "subscription": {"subscription_code": "SUB_1"}, **data},
    }


def test_the_first_monthly_charge_is_recorded_and_thanked_with_a_cancel_link(
    api_client, monthly, sent_emails, django_capture_on_commit_callbacks
):
    subscription, reference = monthly

    with django_capture_on_commit_callbacks(execute=True):
        post_webhook(api_client, first_charge(reference))
        post_webhook(api_client, subscription_created())

    subscription.refresh_from_db()
    donation = Donation.objects.get()
    assert (donation.frequency, donation.amount, donation.subscription) == ("monthly", 1500, subscription)
    assert (subscription.status, subscription.paystack_subscription_code, subscription.email_token) == (
        DonationSubscription.Status.ACTIVE,
        "SUB_1",
        "tok",
    )
    [email] = sent_emails()
    assert "https://site.test/cancel-monthly?token=" in email["html"]


def test_the_subscription_event_can_arrive_before_the_charge(api_client, monthly):
    subscription, reference = monthly

    post_webhook(api_client, subscription_created())
    post_webhook(api_client, first_charge(reference))

    subscription.refresh_from_db()
    assert subscription.status == DonationSubscription.Status.ACTIVE
    assert Donation.objects.count() == 1


@pytest.fixture
def active(api_client, monthly):
    subscription, reference = monthly
    post_webhook(api_client, first_charge(reference))
    post_webhook(api_client, subscription_created())
    return subscription


def test_a_renewal_is_recorded_without_another_thank_you(
    api_client, active, sent_emails, django_capture_on_commit_callbacks
):
    sent_before = len(sent_emails())

    with django_capture_on_commit_callbacks(execute=True):
        response = post_webhook(api_client, renewal_charge())

    assert response.status_code == 200
    assert Donation.objects.count() == 2
    renewal = Donation.objects.get(payment_ref="ren-1")
    assert (renewal.subscription, renewal.frequency, renewal.amount) == (active, "monthly", 1500)
    assert len(sent_emails()) == sent_before


def test_a_replayed_renewal_is_recorded_once(api_client, active):
    post_webhook(api_client, renewal_charge())
    post_webhook(api_client, renewal_charge("ren-1", paid_at="2026-12-09T10:00:01.000Z"))

    assert Donation.objects.filter(payment_ref="ren-1").count() == 1


def test_a_renewal_charge_for_an_unknown_plan_is_skipped(api_client, active):
    event = charge_event("ren-9", plan={"plan_code": "PLN_other"}, customer={"email": "a@b.co"})

    assert post_webhook(api_client, event).status_code == 200
    assert Donation.objects.count() == 1


@pytest.fixture
def queued_tasks(monkeypatch, cloud_tasks):
    tasks = []
    monkeypatch.setattr(services.cloud_tasks, "enqueue_http_task", lambda **kwargs: tasks.append(kwargs))
    return tasks


def test_a_failed_charge_starts_the_grace_period_once_and_tells_the_donor(
    api_client, active, queued_tasks, sent_emails, django_capture_on_commit_callbacks
):
    sent_before = len(sent_emails())

    with django_capture_on_commit_callbacks(execute=True):
        post_webhook(api_client, notice("invoice.payment_failed"))
        post_webhook(api_client, notice("invoice.payment_failed", created_at="2026-12-11T10:00:00.000Z"))

    active.refresh_from_db()
    assert active.status == DonationSubscription.Status.ATTENTION
    assert active.grace_period_ends_at is not None
    assert len(queued_tasks) == 1
    [email] = sent_emails()[sent_before:]
    assert email["to"] == ["a@b.co"]
    assert "cancel-monthly?token=" in email["html"]


def test_a_charge_that_succeeds_during_grace_ends_it(api_client, active, queued_tasks):
    post_webhook(api_client, notice("invoice.payment_failed"))

    post_webhook(api_client, renewal_charge(paid_at="2026-12-12T10:00:00.000Z"))

    active.refresh_from_db()
    assert active.status == DonationSubscription.Status.ACTIVE
    assert active.grace_period_ends_at is None


def test_cancelling_is_mirrored_from_paystack(api_client, active, sent_emails, django_capture_on_commit_callbacks):
    sent_before = len(sent_emails())

    with django_capture_on_commit_callbacks(execute=True):
        post_webhook(api_client, notice("subscription.not_renew"))
    active.refresh_from_db()
    assert active.status == DonationSubscription.Status.NON_RENEWING
    assert len(sent_emails()) == sent_before + 1

    post_webhook(api_client, notice("subscription.disable", created_at="2027-01-08T10:00:00.000Z"))
    active.refresh_from_db()
    assert active.status == DonationSubscription.Status.COMPLETED


def test_a_disabled_subscription_that_was_still_active_is_cancelled(api_client, active):
    post_webhook(api_client, notice("subscription.disable"))

    active.refresh_from_db()
    assert active.status == DonationSubscription.Status.CANCELLED
    assert active.end_date is not None


def test_an_event_for_an_unknown_subscription_is_skipped(api_client, active):
    event = notice("subscription.disable", subscription={"subscription_code": "SUB_other"})

    assert post_webhook(api_client, event).status_code == 200
    assert PaystackEvent.objects.get(event_type="subscription.disable").status == PaystackEvent.Status.SKIPPED


def cancel_token(subscription):
    return services.subscription_cancel_token(subscription=subscription)


CANCEL_URL = "/api/donations/subscriptions/cancel/"


@pytest.fixture
def disables(monkeypatch):
    calls = []
    monkeypatch.setattr(services.paystack, "disable_subscription", lambda **kwargs: calls.append(kwargs))
    return calls


def test_a_donor_cancels_from_the_link_in_their_email(api_client, active, disables):
    response = api_client.post(CANCEL_URL, {"token": cancel_token(active)}, format="json")

    assert response.status_code == 200
    assert response.json() == {"status": "active"}
    assert disables == [{"code": "SUB_1", "token": "tok"}]


def test_cancelling_twice_asks_paystack_once(api_client, active, disables):
    post_webhook(api_client, notice("subscription.not_renew"))

    response = api_client.post(CANCEL_URL, {"token": cancel_token(active)}, format="json")

    assert response.json() == {"status": "non_renewing"}
    assert disables == []


def test_a_forged_cancel_link_is_rejected(api_client, active, disables):
    response = api_client.post(CANCEL_URL, {"token": "nope"}, format="json")

    assert response.status_code == 400
    assert disables == []


def test_the_admin_cancels_a_monthly_gift_from_a_payment_reference(admin_client, active, disables):
    reference = Payment.objects.get(subscription=active).reference

    response = admin_client.post(
        "/api/payments/billing-actions/", {"action": "cancel_subscription", "reference": reference}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["gateway"] == "paystack_live"
    assert disables == [{"code": "SUB_1", "token": "tok"}]


def test_cancelling_an_unknown_monthly_gift_is_a_404_when_paystack_is_live(admin_client, paystack_key, disables):
    response = admin_client.post(
        "/api/payments/billing-actions/", {"action": "cancel_subscription", "reference": "TC-nope"}, format="json"
    )

    assert response.status_code == 404
    assert disables == []


def test_the_admin_cancels_a_monthly_gift_from_a_renewal_reference(admin_client, active, disables):
    post_webhook(admin_client, renewal_charge())

    response = admin_client.post(
        "/api/payments/billing-actions/", {"action": "cancel_subscription", "reference": "ren-1"}, format="json"
    )

    assert response.status_code == 200
    assert disables == [{"code": "SUB_1", "token": "tok"}]
