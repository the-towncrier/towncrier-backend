import pytest

from apps.subscribers.models import NewsletterSubscriber

pytestmark = pytest.mark.django_db


def test_subscribe_creates_an_active_subscriber(api_client, sent_emails):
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


def test_list_returns_newest_first(admin_client):
    NewsletterSubscriber.objects.create(email="old@example.com")
    NewsletterSubscriber.objects.create(email="new@example.com")

    response = admin_client.get("/api/subscribers/")

    assert [row["email"] for row in response.json()] == ["new@example.com", "old@example.com"]
    assert set(response.json()[0]) == {"id", "email", "status", "created_at"}


def test_status_change_updates_by_email(admin_client):
    NewsletterSubscriber.objects.create(email="reader@example.com")

    response = admin_client.patch(
        "/api/subscribers/status/", {"email": "Reader@example.com", "status": "unsubscribed"}, format="json"
    )

    assert response.status_code == 200
    assert response.json() == {"updated": 1}
    assert NewsletterSubscriber.objects.get().status == "unsubscribed"


def test_status_change_for_unknown_email_updates_nothing(admin_client):
    response = admin_client.patch(
        "/api/subscribers/status/", {"email": "ghost@example.com", "status": "inactive"}, format="json"
    )

    assert response.json() == {"updated": 0}


def test_status_change_rejects_unknown_status(admin_client):
    response = admin_client.patch(
        "/api/subscribers/status/", {"email": "reader@example.com", "status": "deleted"}, format="json"
    )

    assert response.status_code == 400


def test_a_new_subscriber_gets_one_welcome_email(api_client, sent_emails):
    api_client.post("/api/subscribers/", {"email": "reader@example.com"}, format="json")
    api_client.post("/api/subscribers/", {"email": "reader@example.com"}, format="json")

    [email] = sent_emails()
    assert email["to"] == ["reader@example.com"]
    assert email["subject"] == "Hear ye, hear ye! You're in."


@pytest.mark.parametrize(("method", "path"), [("get", "/api/subscribers/"), ("patch", "/api/subscribers/status/")])
def test_subscriber_list_and_status_are_admin_only(api_client, authenticated_client, method, path):
    assert getattr(api_client, method)(path, {}, format="json").status_code == 401
    assert getattr(authenticated_client, method)(path, {}, format="json").status_code == 403
