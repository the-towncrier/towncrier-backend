import hashlib
import uuid

import pytest

from apps.accounts.models import Admin, Referral, UserProfile

ADMIN_FIELDS = {"id", "email", "name", "role", "created_at"}


def sha256(value):
    return hashlib.sha256(value.encode()).hexdigest()


def test_me_returns_the_signed_in_user(authenticated_client):
    response = authenticated_client.get("/api/me/")

    assert response.status_code == 200
    assert response.json() == {
        "id": "00000000-0000-0000-0000-000000000001",
        "email": "reader@example.com",
        "name": "Reader",
    }


def test_me_requires_authentication(api_client):
    response = api_client.get("/api/me/")

    assert response.status_code == 401


@pytest.mark.django_db
def test_admin_login_returns_the_admin_without_its_hash(api_client):
    Admin.objects.create(email="ed@thetowncrier.fyi", password_hash=sha256("pw"), name="Ed")

    response = api_client.post("/api/admins/login/", {"email": "ed@thetowncrier.fyi", "password": "pw"}, format="json")

    assert response.status_code == 200
    assert set(response.json()) == ADMIN_FIELDS


@pytest.mark.django_db
def test_admin_login_failure_is_a_401(api_client):
    response = api_client.post("/api/admins/login/", {"email": "ed@thetowncrier.fyi", "password": "x"}, format="json")

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "invalid_admin_credentials",
        "message": "Invalid admin credentials",
        "details": None,
    }


@pytest.mark.django_db
def test_list_admins_oldest_first(api_client):
    Admin.objects.create(email="first@x.co", password_hash="x")
    Admin.objects.create(email="second@x.co", password_hash="x")

    response = api_client.get("/api/admins/")

    assert [row["email"] for row in response.json()] == ["first@x.co", "second@x.co"]
    assert set(response.json()[0]) == ADMIN_FIELDS


@pytest.mark.django_db
def test_create_admin(api_client):
    response = api_client.post(
        "/api/admins/", {"email": "new@x.co", "password": "pw", "name": "New", "role": "admin"}, format="json"
    )

    assert response.status_code == 201
    assert response.json()["email"] == "new@x.co"


@pytest.mark.django_db
def test_create_duplicate_admin_is_a_409(api_client):
    Admin.objects.create(email="new@x.co", password_hash="x")

    response = api_client.post("/api/admins/", {"email": "new@x.co", "password": "pw", "name": "New"}, format="json")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "An admin with this email already exists."


@pytest.mark.django_db
def test_update_admin_role(api_client):
    admin = Admin.objects.create(email="a@x.co", password_hash="x")

    response = api_client.patch(f"/api/admins/{admin.id}/", {"role": "super_admin"}, format="json")

    assert response.status_code == 200
    assert response.json()["role"] == "super_admin"


@pytest.mark.django_db
def test_delete_admin(api_client):
    admin = Admin.objects.create(email="a@x.co", password_hash="x")

    response = api_client.delete(f"/api/admins/{admin.id}/")

    assert response.status_code == 204
    assert not Admin.objects.exists()


@pytest.mark.django_db
def test_admin_role_lookup(api_client):
    Admin.objects.create(email="boss@x.co", password_hash="x", role="super_admin")

    assert api_client.get("/api/admins/role/", {"email": "Boss@x.co"}).json() == {"role": "super_admin"}
    assert api_client.get("/api/admins/role/", {"email": "nobody@x.co"}).json() == {"role": None}


@pytest.mark.django_db
def test_sync_profile_upserts_by_id(api_client):
    user_id = uuid.uuid4()
    payload = {"email": "a@b.co", "name": "A", "token_balance": 2, "referral_code": "ABC", "status": "active"}

    first = api_client.put(f"/api/profiles/{user_id}/", payload, format="json")
    second = api_client.put(f"/api/profiles/{user_id}/", {**payload, "name": "B"}, format="json")

    assert first.status_code == 200
    assert second.json()["name"] == "B"
    assert UserProfile.objects.count() == 1


@pytest.mark.django_db
def test_list_profiles_and_filter_by_referral_code(api_client):
    UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", referral_code="AAA")
    UserProfile.objects.create(id=uuid.uuid4(), email="c@d.co", referral_code="CCC")

    assert len(api_client.get("/api/profiles/").json()) == 2
    assert [row["email"] for row in api_client.get("/api/profiles/", {"referral_code": "CCC"}).json()] == ["c@d.co"]


@pytest.mark.django_db
def test_get_profile(api_client):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=4)

    response = api_client.get(f"/api/profiles/{profile.id}/")

    assert response.json()["token_balance"] == 4


@pytest.mark.django_db
def test_get_unknown_profile_is_404(api_client):
    assert api_client.get(f"/api/profiles/{uuid.uuid4()}/").status_code == 404


@pytest.mark.django_db
def test_patch_profile_token_balance(api_client):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=2)

    response = api_client.patch(f"/api/profiles/{profile.id}/", {"token_balance": 7}, format="json")

    assert response.json()["token_balance"] == 7


@pytest.mark.django_db
def test_create_and_list_referrals(api_client):
    response = api_client.post(
        "/api/referrals/",
        {"referrer_code": "ABC", "referrer_user_id": None, "referred_email": "friend@x.co"},
        format="json",
    )

    assert response.status_code == 201
    assert Referral.objects.get().tokens_awarded == 1
    assert [row["referred_email"] for row in api_client.get("/api/referrals/").json()] == ["friend@x.co"]
