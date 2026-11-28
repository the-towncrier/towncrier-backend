import hashlib
import uuid

import pytest

from apps.accounts import services
from apps.accounts.exceptions import AdminAlreadyExistsError, InvalidAdminCredentialsError
from apps.accounts.models import Admin, UserProfile

pytestmark = pytest.mark.django_db


def sha256(value):
    return hashlib.sha256(value.encode()).hexdigest()


def test_authenticate_admin_matches_email_and_password_hash():
    admin = Admin.objects.create(email="editor@thetowncrier.fyi", password_hash=sha256("secret"), name="Ed")

    assert services.authenticate_admin(email=" Editor@TheTowncrier.fyi ", password=" secret ") == admin


@pytest.mark.parametrize(
    ("email", "password"),
    [("editor@thetowncrier.fyi", "wrong"), ("other@thetowncrier.fyi", "secret")],
)
def test_authenticate_admin_rejects_bad_credentials(email, password):
    Admin.objects.create(email="editor@thetowncrier.fyi", password_hash=sha256("secret"))

    with pytest.raises(InvalidAdminCredentialsError):
        services.authenticate_admin(email=email, password=password)


def test_create_admin_hashes_the_password_and_normalises_fields():
    admin = services.create_admin(email=" New@Example.com", password=" pw ", name="  ", role=Admin.Role.SUPER_ADMIN)

    assert admin.email == "new@example.com"
    assert admin.password_hash == sha256("pw")
    assert admin.name == "Admin"
    assert admin.role == "super_admin"


def test_create_admin_rejects_duplicates():
    Admin.objects.create(email="new@example.com", password_hash="x")

    with pytest.raises(AdminAlreadyExistsError):
        services.create_admin(email="new@example.com", password="pw", name="New", role=Admin.Role.ADMIN)


def test_sync_profile_creates_then_updates_without_touching_created_at():
    user_id = uuid.uuid4()
    created = services.sync_user_profile(
        user_id=user_id, email="Reader@Example.com", name="Reader", token_balance=2, referral_code="ABC"
    )
    first_created_at = created.created_at

    updated = services.sync_user_profile(user_id=user_id, email="reader@example.com", name="Renamed", token_balance=5)

    assert UserProfile.objects.count() == 1
    assert updated.email == "reader@example.com"
    assert updated.name == "Renamed"
    assert updated.token_balance == 5
    assert updated.created_at == first_created_at
    assert updated.updated_at >= first_created_at


def test_update_profile_changes_only_given_fields():
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=2, status="active")

    services.update_user_profile(user_id=profile.id, token_balance=9)

    profile.refresh_from_db()
    assert profile.token_balance == 9
    assert profile.status == "active"
