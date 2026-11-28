import pytest

from apps.subscribers.models import NewsletterSubscriber

pytestmark = pytest.mark.django_db


def test_subscribe_creates_an_active_subscriber(api_client):
    response = api_client.post("/api/subscribers/", {"email": "  Reader@Example.com "}, format="json")

    assert response.status_code == 201
    assert response.json()["email"] == "reader@example.com"
    assert NewsletterSubscriber.objects.get().status == "active"


def test_subscribing_twice_keeps_the_existing_row(api_client):
    NewsletterSubscriber.objects.create(email="reader@example.com", status="unsubscribed")

    response = api_client.post("/api/subscribers/", {"email": "reader@example.com"}, format="json")

    assert response.status_code == 200
    assert NewsletterSubscriber.objects.get().status == "unsubscribed"


def test_subscribe_validates_email(api_client):
    response = api_client.post("/api/subscribers/", {"email": "nope"}, format="json")

    assert response.status_code == 400


def test_list_returns_newest_first(api_client):
    NewsletterSubscriber.objects.create(email="old@example.com")
    NewsletterSubscriber.objects.create(email="new@example.com")

    response = api_client.get("/api/subscribers/")

    assert [row["email"] for row in response.json()] == ["new@example.com", "old@example.com"]
    assert set(response.json()[0]) == {"id", "email", "status", "created_at"}


def test_status_change_updates_by_email(api_client):
    NewsletterSubscriber.objects.create(email="reader@example.com")

    response = api_client.patch(
        "/api/subscribers/status/", {"email": "Reader@example.com", "status": "unsubscribed"}, format="json"
    )

    assert response.status_code == 200
    assert response.json() == {"updated": 1}
    assert NewsletterSubscriber.objects.get().status == "unsubscribed"


def test_status_change_for_unknown_email_updates_nothing(api_client):
    response = api_client.patch(
        "/api/subscribers/status/", {"email": "ghost@example.com", "status": "inactive"}, format="json"
    )

    assert response.json() == {"updated": 0}


def test_status_change_rejects_unknown_status(api_client):
    response = api_client.patch(
        "/api/subscribers/status/", {"email": "reader@example.com", "status": "deleted"}, format="json"
    )

    assert response.status_code == 400
