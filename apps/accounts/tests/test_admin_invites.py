import json
import re
from datetime import timedelta

import httpx
import pytest
from django.db import connection
from django.utils import timezone

from apps.accounts.models import Admin, AdminInvite
from apps.messaging.models import OutboxEmail
from conftest import ADMIN_EMAIL

INVITE_LINK = re.compile(r"https://site\.test/admin/invite/([\w-]+)")
PASSWORD = "a-long-password"


def email_is_verified(email="new@x.co"):
    with connection.cursor() as cursor:
        cursor.execute('SELECT "emailVerified" FROM neon_auth."user" WHERE email = %s', [email])
        return cursor.fetchone()[0]


@pytest.fixture
def invite(super_admin_client, sent_emails):
    """Invite new@x.co through the API and return the secret from the email, as the invitee would get it."""
    super_admin_client.post("/api/admins/", {"email": "New@x.co", "name": "Nia", "role": "admin"}, format="json")
    return INVITE_LINK.search(sent_emails()[0]["html"]).group(1)


def accept(api_client, token, password=PASSWORD, **extra):
    return api_client.post(f"/api/admin-invites/{token}/accept/", {"password": password, **extra}, format="json")


def test_adding_an_admin_emails_a_one_time_link_to_them(super_admin_client, sent_emails):
    response = super_admin_client.post(
        "/api/admins/", {"email": "New@x.co", "name": "Nia", "role": "admin"}, format="json"
    )

    [email] = sent_emails()
    assert response.status_code == 201
    assert email["to"] == ["new@x.co"]
    assert email["subject"] == "You've been invited to the Towncrier Admin Console"
    assert "Nia" in email["html"]
    assert INVITE_LINK.search(email["html"])
    assert INVITE_LINK.search(email["text"])


def test_the_secret_is_never_stored_or_returned(invite, super_admin_client):
    stored = AdminInvite.objects.get()

    assert invite not in stored.token_hash
    assert invite not in json.dumps(super_admin_client.get("/api/admins/").json())


def test_a_verified_account_becomes_an_admin_with_no_invite(neon_auth_users, super_admin_client, sent_emails):
    neon_auth_users("new@x.co", verified=True)

    response = super_admin_client.post("/api/admins/", {"email": "new@x.co", "name": "Nia"}, format="json")

    [email] = sent_emails()
    assert response.status_code == 201
    assert response.json()["invite_status"] is None
    assert not AdminInvite.objects.exists()
    assert email["subject"] == "You now have access to the Towncrier Admin Console"
    assert "https://site.test/admin/login" in email["text"]
    assert "/admin/invite/" not in email["html"]


def test_an_unverified_account_still_gets_an_invite(neon_auth_users, super_admin_client, sent_emails):
    neon_auth_users("new@x.co", verified=False)

    response = super_admin_client.post("/api/admins/", {"email": "new@x.co", "name": "Nia"}, format="json")

    assert response.json()["invite_status"] == "pending"
    assert INVITE_LINK.search(sent_emails()[0]["html"])


def test_sending_to_an_admin_who_now_has_an_account_drops_the_invite(
    invite, neon_auth_users, super_admin_client, sent_emails
):
    neon_auth_users("new@x.co", verified=True)

    response = super_admin_client.post(f"/api/admins/{Admin.objects.get(email='new@x.co').id}/invite/")

    assert response.json()["invite_status"] is None
    assert sent_emails()[-1]["subject"] == "You now have access to the Towncrier Admin Console"
    assert not AdminInvite.objects.exists()


def test_the_outbox_log_never_holds_the_secret(invite):
    row = OutboxEmail.objects.get()

    assert row.template_id == "admin-invite"
    assert invite not in (row.body_preview or "")


def test_anyone_with_the_link_can_see_who_it_is_for(invite, api_client):
    response = api_client.get(f"/api/admin-invites/{invite}/")

    assert response.status_code == 200
    assert response.json() == {"email": "new@x.co", "name": "Nia", "role": "admin"}


def test_an_unknown_link_is_a_404(db, api_client):
    response = api_client.get("/api/admin-invites/not-a-real-secret/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "invite_not_found"


def test_an_expired_link_says_so(invite, api_client):
    AdminInvite.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

    response = api_client.get(f"/api/admin-invites/{invite}/")

    assert response.status_code == 410
    assert response.json()["error"]["code"] == "invite_expired"
    assert accept(api_client, invite).status_code == 410


def test_accepting_signs_the_account_up_verified_and_uses_up_the_link(invite, api_client, mock_http, neon_auth_users):
    neon_auth_users("new@x.co", verified=False)
    requests = mock_http(lambda request: httpx.Response(200, json={"user": {"id": "u1"}}))

    response = accept(api_client, invite, email="attacker@x.co")

    [request] = requests
    assert response.status_code == 200
    assert response.json() == {"email": "new@x.co"}
    assert request.url.path.endswith("/sign-up/email")
    assert json.loads(request.content) == {"email": "new@x.co", "password": PASSWORD, "name": "Nia"}
    assert email_is_verified()
    assert AdminInvite.objects.get().accepted_at is not None


def test_a_used_link_cannot_be_used_again(invite, api_client, mock_http):
    mock_http(lambda request: httpx.Response(200, json={"user": {"id": "u1"}}))
    accept(api_client, invite)

    for response in (accept(api_client, invite), api_client.get(f"/api/admin-invites/{invite}/")):
        assert response.status_code == 410
        assert response.json()["error"]["code"] == "invite_used"


def test_an_existing_account_is_never_marked_verified_by_a_link(invite, api_client, mock_http, neon_auth_users):
    neon_auth_users("new@x.co", verified=False)
    mock_http(lambda request: httpx.Response(422, json={"code": "USER_ALREADY_EXISTS", "message": "exists"}))

    response = accept(api_client, invite)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_exists"
    assert not email_is_verified()
    assert AdminInvite.objects.get().accepted_at is None


def test_a_short_password_is_refused_before_anything_is_created(invite, api_client, mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={}))

    response = accept(api_client, invite, password="short")

    assert response.status_code == 400
    assert requests == []
    assert AdminInvite.objects.get().accepted_at is None


def test_resending_replaces_the_link(super_admin_client, invite, api_client, sent_emails):
    response = super_admin_client.post(f"/api/admins/{Admin.objects.get(email='new@x.co').id}/invite/")

    new_link = INVITE_LINK.search(sent_emails()[-1]["html"]).group(1)
    assert response.status_code == 200
    assert new_link != invite
    assert api_client.get(f"/api/admin-invites/{invite}/").status_code == 404
    assert api_client.get(f"/api/admin-invites/{new_link}/").status_code == 200


def test_resending_needs_a_super_admin(admin_client):
    admin = Admin.objects.create(email="new@x.co")

    assert admin_client.post(f"/api/admins/{admin.id}/invite/").status_code == 403


def test_an_admin_who_already_accepted_cannot_be_invited_again(invite, super_admin_client, api_client, mock_http):
    mock_http(lambda request: httpx.Response(200, json={"user": {"id": "u1"}}))
    accept(api_client, invite)

    response = super_admin_client.post(f"/api/admins/{Admin.objects.get(email='new@x.co').id}/invite/")

    assert response.status_code == 410
    assert response.json()["error"]["code"] == "invite_used"


def test_the_admin_list_shows_where_each_invite_stands(invite, super_admin_client):
    def statuses():
        return {row["email"]: row["invite_status"] for row in super_admin_client.get("/api/admins/").json()}

    assert statuses() == {ADMIN_EMAIL: None, "new@x.co": "pending"}

    AdminInvite.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert statuses()["new@x.co"] == "expired"

    AdminInvite.objects.update(accepted_at=timezone.now())
    assert statuses()["new@x.co"] == "accepted"


def test_removing_an_admin_kills_their_link(invite, super_admin_client, api_client):
    super_admin_client.delete(f"/api/admins/{Admin.objects.get(email='new@x.co').id}/")

    assert api_client.get(f"/api/admin-invites/{invite}/").status_code == 404
