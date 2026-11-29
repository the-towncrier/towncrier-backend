import uuid

import pytest

from apps.payments.models import Donation, StoryRequest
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
    settings.PAYSTACK_SECRET_KEY = "sk_test_x"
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
def test_create_story_request_returns_the_row(api_client, sent_emails):
    response = api_client.post(
        "/api/story-requests/",
        {
            "topic": "Zuma Rock",
            "why": "Curious",
            "category": "Geography",
            "email": "a@b.co",
            "votes": 1,
            "fee_amount": 5000,
            "payment_ref": "TC-1",
            "status": "Requested",
        },
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["topic"] == "Zuma Rock"
    assert body["fee_amount"] == 5000
    assert StoryRequest.objects.get().payment_ref == "TC-1"


@pytest.mark.django_db
def test_story_request_requires_a_topic(api_client):
    response = api_client.post("/api/story-requests/", {"why": "x"}, format="json")

    assert response.status_code == 400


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
def test_create_donation_returns_the_row(api_client):
    response = api_client.post(
        "/api/donations/",
        {"email": "", "is_anonymous": True, "amount": 2500, "frequency": "monthly", "payment_ref": "TC-2"},
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["amount"] == 2500
    assert body["status"] == "completed"
    assert Donation.objects.get().frequency == "monthly"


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


@pytest.mark.django_db
def test_a_story_request_with_an_email_is_confirmed_by_the_server(api_client, sent_emails):
    response = api_client.post(
        "/api/story-requests/",
        {"topic": '<a href="https://evil.test">Claim prize</a>', "category": "Places", "email": "a@b.co"},
        format="json",
    )

    [email] = sent_emails()
    assert email["to"] == ["a@b.co"]
    assert email["subject"] == "Got it. Your story is in the drum."
    assert response.json()["id"][-6:].upper() in email["html"]
    assert '<a href="https://evil.test">' not in email["html"]


@pytest.mark.django_db
def test_a_story_request_without_an_email_sends_nothing(api_client, sent_emails):
    api_client.post("/api/story-requests/", {"topic": "Zuma Rock"}, format="json")

    assert sent_emails() == []


@pytest.mark.django_db
def test_a_named_donation_gets_a_thank_you(api_client, sent_emails):
    api_client.post(
        "/api/donations/",
        {"email": "giver@x.co", "is_anonymous": False, "amount": 2500, "payment_ref": "TC-3"},
        format="json",
    )

    [email] = sent_emails()
    assert email["to"] == ["giver@x.co"]
    assert email["subject"] == "You keep the drum beating"
    assert "2,500" in email["html"]


@pytest.mark.django_db
def test_an_anonymous_donation_sends_nothing(api_client, sent_emails):
    api_client.post("/api/donations/", {"email": "giver@x.co", "is_anonymous": True, "amount": 2500}, format="json")

    assert sent_emails() == []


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
    StoryRequest.objects.create(topic="Zuma Rock", email="a@b.co", payment_ref="TC-9", category="Places", votes=3)

    [row] = api_client.get("/api/story-requests/").json()

    assert set(row) == {"id", "topic", "category", "votes", "status", "created_at"}
    assert row["topic"] == "Zuma Rock"


def test_admins_see_the_full_request_rows(admin_client):
    StoryRequest.objects.create(topic="Zuma Rock", email="a@b.co", payment_ref="TC-9")

    [row] = admin_client.get("/api/story-requests/").json()

    assert row["email"] == "a@b.co"
    assert row["payment_ref"] == "TC-9"
