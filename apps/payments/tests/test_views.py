import uuid

import pytest

from apps.payments.models import Donation, StoryRequest
from integrations import paystack


def test_billing_action_defaults_to_refund(api_client):
    response = api_client.post("/api/payments/billing-actions/", {"reference": "T1"}, format="json")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "gateway": "ledger_only",
        "message": "Refund processed and recorded in Towncrier ledger.",
    }


def test_billing_action_returns_paystack_data(api_client, monkeypatch, settings):
    settings.PAYSTACK_SECRET_KEY = "sk_test_x"
    monkeypatch.setattr(paystack, "create_refund", lambda **kwargs: {"status": True, "message": "Queued", "data": {}})

    response = api_client.post(
        "/api/payments/billing-actions/",
        {"action": "refund", "reference": "T1", "amount": "500", "note": "dup"},
        format="json",
    )

    assert response.json() == {"success": True, "gateway": "paystack_live", "message": "Queued", "data": {}}


def test_billing_action_rejects_unknown_actions(api_client):
    response = api_client.post("/api/payments/billing-actions/", {"action": "chargeback"}, format="json")

    assert response.status_code == 400
    assert "action" in response.json()["error"]["details"]


@pytest.mark.django_db
def test_create_story_request_returns_the_row(api_client):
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
def test_list_story_requests_newest_first(api_client):
    StoryRequest.objects.create(topic="Old")
    StoryRequest.objects.create(topic="New")

    response = api_client.get("/api/story-requests/")

    assert [row["topic"] for row in response.json()] == ["New", "Old"]


@pytest.mark.django_db
def test_update_story_request_status(api_client):
    request = StoryRequest.objects.create(topic="Zuma Rock")

    response = api_client.patch(f"/api/story-requests/{request.id}/", {"status": "In Research"}, format="json")

    assert response.status_code == 200
    assert response.json()["status"] == "In Research"


@pytest.mark.django_db
def test_update_unknown_story_request_is_404(api_client):
    response = api_client.patch(f"/api/story-requests/{uuid.uuid4()}/", {"status": "Published"}, format="json")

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
def test_list_donations_newest_first(api_client):
    Donation.objects.create(amount=1)
    Donation.objects.create(amount=2)

    response = api_client.get("/api/donations/")

    assert [row["amount"] for row in response.json()] == [2, 1]


@pytest.mark.django_db
def test_update_donation_status(api_client):
    donation = Donation.objects.create(amount=1000)

    response = api_client.patch(f"/api/donations/{donation.id}/", {"status": "refunded"}, format="json")

    assert response.json()["status"] == "refunded"
    donation.refresh_from_db()
    assert donation.status == "refunded"
