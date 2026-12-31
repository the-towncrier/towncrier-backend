import uuid

import pytest

from apps.accounts.models import Admin, Referral, UserProfile
from conftest import ADMIN_EMAIL, READER_ID

ADMIN_FIELDS = {"id", "email", "name", "role", "created_at", "invite_status"}


def test_me_returns_the_signed_in_user(db, authenticated_client):
    response = authenticated_client.get("/api/me/")

    assert response.status_code == 200
    assert response.json() == {
        "id": READER_ID,
        "email": "reader@example.com",
        "name": "Reader",
        "admin_role": None,
    }


def test_me_requires_authentication(api_client):
    response = api_client.get("/api/me/")

    assert response.status_code == 401


def test_me_reports_the_admin_role(admin_client):
    assert admin_client.get("/api/me/").json()["admin_role"] == "admin"


@pytest.mark.django_db
def test_an_unverified_email_is_never_an_admin(api_client, make_token):
    Admin.objects.create(email=ADMIN_EMAIL, role="super_admin")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(email=ADMIN_EMAIL, emailVerified=False)}")

    assert api_client.get("/api/me/").json()["admin_role"] is None
    assert api_client.get("/api/admins/").status_code == 403


@pytest.mark.parametrize("path", ["/api/admins/login/", "/api/admins/role/"])
def test_password_login_and_role_lookup_are_gone(api_client, path):
    assert api_client.post(path, {}, format="json").status_code == 404


def test_listing_admins_needs_an_admin(api_client, authenticated_client):
    assert api_client.get("/api/admins/").status_code == 401
    assert authenticated_client.get("/api/admins/").status_code == 403


def test_list_admins_oldest_first(admin_client):
    Admin.objects.create(email="second@x.co")

    response = admin_client.get("/api/admins/")

    assert [row["email"] for row in response.json()] == [ADMIN_EMAIL, "second@x.co"]
    assert set(response.json()[0]) == ADMIN_FIELDS


def test_create_admin_needs_a_super_admin(admin_client):
    response = admin_client.post("/api/admins/", {"email": "new@x.co", "name": "New"}, format="json")

    assert response.status_code == 403


def test_create_admin_takes_no_password(super_admin_client, sent_emails):
    response = super_admin_client.post(
        "/api/admins/", {"email": "New@x.co", "name": "New", "role": "admin"}, format="json"
    )

    assert response.status_code == 201
    assert response.json()["email"] == "new@x.co"


def test_create_duplicate_admin_is_a_409(super_admin_client):
    response = super_admin_client.post("/api/admins/", {"email": ADMIN_EMAIL, "name": "Again"}, format="json")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "An admin with this email already exists."


def test_update_admin_role(super_admin_client):
    admin = Admin.objects.create(email="a@x.co")

    response = super_admin_client.patch(f"/api/admins/{admin.id}/", {"role": "super_admin"}, format="json")

    assert response.status_code == 200
    assert response.json()["role"] == "super_admin"


def test_delete_admin(super_admin_client):
    admin = Admin.objects.create(email="a@x.co")

    response = super_admin_client.delete(f"/api/admins/{admin.id}/")

    assert response.status_code == 204
    assert not Admin.objects.filter(email="a@x.co").exists()


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_changing_admins_needs_a_super_admin(admin_client, method):
    admin = Admin.objects.create(email="a@x.co")

    assert (
        getattr(admin_client, method)(f"/api/admins/{admin.id}/", {"role": "admin"}, format="json").status_code == 403
    )


@pytest.mark.django_db
def test_sync_profile_creates_the_callers_own_profile_from_the_token(authenticated_client, sent_emails):
    response = authenticated_client.put(
        f"/api/profiles/{READER_ID}/", {"email": "someone-else@x.co", "name": "A", "token_balance": 2}, format="json"
    )

    assert response.status_code == 200
    profile = UserProfile.objects.get()
    assert str(profile.id) == READER_ID
    assert profile.email == "reader@example.com"
    assert profile.referral_code == "00000000"


@pytest.mark.django_db
def test_sync_profile_upserts_by_id(authenticated_client, sent_emails):
    authenticated_client.put(f"/api/profiles/{READER_ID}/", {"name": "A"}, format="json")
    second = authenticated_client.put(f"/api/profiles/{READER_ID}/", {"name": "B"}, format="json")

    assert second.json()["name"] == "B"
    assert UserProfile.objects.count() == 1


def test_sync_someone_elses_profile_is_forbidden(admin_client):
    response = admin_client.put(f"/api/profiles/{READER_ID}/", {"name": "A"}, format="json")

    assert response.status_code == 403


def test_sync_profile_needs_sign_in(api_client):
    assert api_client.put(f"/api/profiles/{READER_ID}/", {"name": "A"}, format="json").status_code == 401


@pytest.mark.django_db
def test_owner_reads_their_profile_and_others_cannot(authenticated_client):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=4)
    other = UserProfile.objects.create(id=uuid.uuid4(), email="c@d.co")

    assert authenticated_client.get(f"/api/profiles/{READER_ID}/").json()["token_balance"] == 4
    assert authenticated_client.get(f"/api/profiles/{other.id}/").status_code == 403


def test_admin_reads_and_edits_any_profile(admin_client):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=2)

    assert admin_client.get(f"/api/profiles/{profile.id}/").status_code == 200
    assert (
        admin_client.patch(f"/api/profiles/{profile.id}/", {"token_balance": 7}, format="json").json()["token_balance"]
        == 7
    )


def test_get_unknown_profile_is_404(admin_client):
    assert admin_client.get(f"/api/profiles/{uuid.uuid4()}/").status_code == 404


def test_listing_profiles_needs_an_admin(authenticated_client):
    assert authenticated_client.get("/api/profiles/").status_code == 403


def test_list_profiles_and_filter_by_referral_code(admin_client):
    UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", referral_code="AAA")
    UserProfile.objects.create(id=uuid.uuid4(), email="c@d.co", referral_code="CCC")

    assert len(admin_client.get("/api/profiles/").json()) == 2
    assert [row["email"] for row in admin_client.get("/api/profiles/", {"referral_code": "CCC"}).json()] == ["c@d.co"]


def test_referrals_are_admin_only_and_read_only(authenticated_client, admin_client):
    Referral.objects.create(referrer_code="ABC", referred_email="friend@x.co")

    assert authenticated_client.get("/api/referrals/").status_code == 403
    assert [row["referred_email"] for row in admin_client.get("/api/referrals/").json()] == ["friend@x.co"]
    assert admin_client.post("/api/referrals/", {}, format="json").status_code == 405


def test_admin_sets_a_profile_status_from_the_known_choices(admin_client):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co")

    ok = admin_client.patch(f"/api/profiles/{profile.id}/", {"status": "inactive"}, format="json")
    bad = admin_client.patch(f"/api/profiles/{profile.id}/", {"status": "banana"}, format="json")

    assert ok.json()["status"] == "inactive"
    assert bad.status_code == 400
    profile.refresh_from_db()
    assert profile.status == UserProfile.Status.INACTIVE


def test_the_owner_cannot_set_their_own_token_balance(authenticated_client):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=2)

    response = authenticated_client.patch(f"/api/profiles/{READER_ID}/", {"token_balance": 999}, format="json")

    assert response.status_code == 403
    assert UserProfile.objects.get().token_balance == 2


def test_profile_sync_ignores_a_token_balance_from_the_browser(authenticated_client, sent_emails):
    authenticated_client.put(f"/api/profiles/{READER_ID}/", {"name": "A", "token_balance": 999}, format="json")

    assert UserProfile.objects.get().token_balance == 2
