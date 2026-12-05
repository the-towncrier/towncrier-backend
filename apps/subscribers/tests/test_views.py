import pytest

from apps.messaging import services as messaging
from apps.subscribers.models import NewsletterSubscriber

pytestmark = pytest.mark.django_db


def test_subscribe_creates_an_active_subscriber(api_client, sent_emails):
    response = api_client.post("/api/subscribers/", {"email": "  Reader@Example.com "}, format="json")

    assert response.status_code == 201
    assert response.json()["email"] == "reader@example.com"
    assert NewsletterSubscriber.objects.get().status == "active"


@pytest.mark.parametrize(("before", "after"), [("unsubscribed", "active"), ("inactive", "inactive")])
def test_subscribing_again_reactivates_only_an_unsubscribed_reader(api_client, sent_emails, before, after):
    NewsletterSubscriber.objects.create(email="reader@example.com", status=before)

    response = api_client.post("/api/subscribers/", {"email": "reader@example.com"}, format="json")

    assert response.status_code == 200
    assert NewsletterSubscriber.objects.get().status == after
    assert sent_emails() == []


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


def test_unsubscribe_link_unsubscribes_the_reader_it_was_sent_to(api_client):
    NewsletterSubscriber.objects.create(email="reader@example.com")
    token = messaging.unsubscribe_token(email="reader@example.com")

    response = api_client.post("/api/subscribers/unsubscribe/", {"token": token}, format="json")

    assert response.status_code == 200
    assert response.json() == {"email": "reader@example.com", "status": "unsubscribed"}


def test_one_click_unsubscribe_reads_the_token_from_the_url(api_client):
    token = messaging.unsubscribe_token(email="requester@example.com")

    response = api_client.post(
        f"/api/subscribers/unsubscribe/?token={token}",
        "List-Unsubscribe=One-Click",
        content_type="application/x-www-form-urlencoded",
    )

    assert response.status_code == 200
    assert NewsletterSubscriber.objects.get(email="requester@example.com").status == "unsubscribed"


def test_resubscribe_link_reactivates_the_reader(api_client):
    NewsletterSubscriber.objects.create(email="reader@example.com", status="unsubscribed")
    token = messaging.unsubscribe_token(email="reader@example.com")

    response = api_client.post("/api/subscribers/resubscribe/", {"token": token}, format="json")

    assert response.json()["status"] == "active"


@pytest.mark.parametrize("path", ["/api/subscribers/unsubscribe/", "/api/subscribers/resubscribe/"])
def test_a_forged_link_changes_nothing(api_client, path):
    NewsletterSubscriber.objects.create(email="reader@example.com")

    response = api_client.post(path, {"token": "reader@example.com"}, format="json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_unsubscribe_link"
    assert NewsletterSubscriber.objects.get().status == "active"
