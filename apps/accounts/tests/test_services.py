import uuid

import httpx
import pytest
from django.db import connection

from apps.accounts import selectors, services
from apps.accounts.exceptions import AdminAlreadyExistsError, InsufficientTokensError, TokenBalanceForbiddenError
from apps.accounts.models import Admin, Referral, UserProfile
from apps.core.authentication import NeonUser
from apps.messaging.models import OutboxEmail

pytestmark = pytest.mark.django_db


def neon_user(email="editor@thetowncrier.fyi", verified=True):
    return NeonUser(id=str(uuid.uuid4()), email=email, name="Ed", claims={"emailVerified": verified})


def test_admin_for_user_matches_a_verified_email_case_insensitively():
    admin = Admin.objects.create(email="editor@thetowncrier.fyi")

    assert selectors.get_admin_for_user(user=neon_user(email="Editor@TheTowncrier.fyi")) == admin
    assert selectors.get_admin_for_user(user=neon_user(verified=False)) is None
    assert selectors.get_admin_for_user(user=None) is None


def test_create_admin_normalises_fields():
    admin = services.create_admin(email=" New@Example.com", name="  ", role=Admin.Role.SUPER_ADMIN)

    assert admin.email == "new@example.com"
    assert admin.name == "Admin"
    assert admin.role == "super_admin"


def test_create_admin_rejects_duplicates():
    Admin.objects.create(email="new@example.com")

    with pytest.raises(AdminAlreadyExistsError):
        services.create_admin(email="new@example.com", name="New", role=Admin.Role.ADMIN)


def test_sync_profile_creates_then_updates_without_touching_created_at(sent_emails):
    user_id = uuid.uuid4()
    created = services.sync_user_profile(user_id=user_id, email="Reader@Example.com", name="Reader", token_balance=2)
    first_created_at = created.created_at

    updated = services.sync_user_profile(user_id=user_id, email="reader@example.com", name="Renamed", token_balance=5)

    assert UserProfile.objects.count() == 1
    assert updated.email == "reader@example.com"
    assert updated.name == "Renamed"
    assert updated.token_balance == 5
    assert updated.created_at == first_created_at
    assert updated.updated_at >= first_created_at


def test_sync_profile_derives_the_referral_code_from_the_id(sent_emails):
    profile = services.sync_user_profile(user_id=uuid.UUID("abcdef12-3456-0000-0000-000000000000"), email="a@b.co")

    assert profile.referral_code == "ABCDEF12"


def test_new_profile_gets_a_welcome_email_once(sent_emails):
    user_id = uuid.uuid4()
    services.sync_user_profile(user_id=user_id, email="new@reader.co", name="Ada")
    services.sync_user_profile(user_id=user_id, email="new@reader.co", name="Ada")

    [email] = sent_emails()
    assert email["to"] == ["new@reader.co"]
    assert email["subject"] == "Hear ye, hear ye! You're in."
    assert email["from"] == "Gangan from The Towncrier <info@thetowncrier.fyi>"
    assert "Ada" in email["html"]
    assert OutboxEmail.objects.get().template_id == "welcome-youre-in"


def test_welcome_email_escapes_the_name(sent_emails):
    services.sync_user_profile(user_id=uuid.uuid4(), email="x@y.co", name='<a href="https://evil.test">win</a>')

    [email] = sent_emails()
    assert '<a href="https://evil.test">' not in email["html"]
    assert "&lt;a href=&quot;https://evil.test&quot;&gt;" in email["html"]


def make_referrer(balance=2):
    return UserProfile.objects.create(
        id=uuid.uuid4(), email="referrer@x.co", name="Rita", referral_code="RITA1234", token_balance=balance
    )


def test_new_profile_with_a_referral_code_credits_the_referrer(sent_emails):
    referrer = make_referrer(balance=2)

    services.sync_user_profile(user_id=uuid.uuid4(), email="friend@x.co", referred_by=" rita1234 ")

    referrer.refresh_from_db()
    assert referrer.token_balance == 3
    referral = Referral.objects.get()
    assert (referral.referrer_code, referral.referrer_user_id, referral.referred_email) == (
        "RITA1234",
        str(referrer.id),
        "friend@x.co",
    )
    reward = next(email for email in sent_emails() if email["to"] == ["referrer@x.co"])
    assert reward["subject"] == "+1 Token Earned: A friend just joined Towncrier!"


def test_referral_credit_happens_only_when_the_profile_is_new(sent_emails):
    referrer = make_referrer()
    user_id = uuid.uuid4()
    services.sync_user_profile(user_id=user_id, email="friend@x.co")

    services.sync_user_profile(user_id=user_id, email="friend@x.co", referred_by="RITA1234")

    referrer.refresh_from_db()
    assert referrer.token_balance == 2
    assert not Referral.objects.exists()


def test_an_email_is_referred_only_once(sent_emails):
    referrer = make_referrer()
    Referral.objects.create(referrer_code="OTHER", referred_email="friend@x.co")

    services.sync_user_profile(user_id=uuid.uuid4(), email="Friend@x.co", referred_by="RITA1234")

    referrer.refresh_from_db()
    assert referrer.token_balance == 2


def test_nobody_can_refer_themselves(sent_emails):
    referrer = make_referrer()

    services.sync_user_profile(user_id=uuid.uuid4(), email="referrer@x.co", referred_by="RITA1234")

    referrer.refresh_from_db()
    assert referrer.token_balance == 2
    assert not Referral.objects.exists()


def test_unknown_referral_codes_are_ignored(sent_emails):
    profile = services.sync_user_profile(user_id=uuid.uuid4(), email="friend@x.co", referred_by="NOPE")

    assert profile.referred_by == "NOPE"
    assert not Referral.objects.exists()


def test_update_profile_changes_only_given_fields():
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=2, status="active")

    services.update_user_profile(user_id=profile.id, is_admin=True, token_balance=9)

    profile.refresh_from_db()
    assert profile.token_balance == 9
    assert profile.status == "active"


@pytest.fixture
def neon_auth_users_table():
    with connection.cursor() as cursor:
        cursor.execute(
            'CREATE SCHEMA IF NOT EXISTS neon_auth; CREATE TABLE neon_auth."user" (email text, "emailVerified" boolean)'
        )
        cursor.execute('INSERT INTO neon_auth."user" VALUES (%s, false)', ["boss@x.co"])


def test_seed_super_admin_signs_up_verifies_and_records_the_admin(mock_http, neon_auth_users_table):
    requests = mock_http(lambda request: httpx.Response(200, json={"user": {"id": "u1"}}))

    admin = services.seed_super_admin(email=" Boss@x.co ", password="long-password", name="Boss")

    [request] = requests
    assert request.url.path.endswith("/sign-up/email")
    assert admin.role == "super_admin"
    assert admin.email == "boss@x.co"
    with connection.cursor() as cursor:
        cursor.execute('SELECT "emailVerified" FROM neon_auth."user" WHERE email = %s', ["boss@x.co"])
        assert cursor.fetchone() == (True,)


def test_seed_super_admin_accepts_an_existing_account_and_promotes_the_admin(mock_http, neon_auth_users_table):
    mock_http(lambda request: httpx.Response(422, json={"code": "USER_ALREADY_EXISTS", "message": "exists"}))
    Admin.objects.create(email="boss@x.co", role="admin")

    admin = services.seed_super_admin(email="boss@x.co", password="long-password", name="Boss")

    assert admin.role == "super_admin"
    assert Admin.objects.count() == 1


def test_seed_super_admin_command_needs_the_env_settings(settings):
    from django.core.management import CommandError, call_command

    settings.SUPER_ADMIN_EMAIL = ""

    with pytest.raises(CommandError):
        call_command("seed_super_admin")


def test_spending_a_token_takes_exactly_one(db):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=2)

    assert services.spend_token(user_id=profile.id) == 1

    profile.refresh_from_db()
    assert profile.token_balance == 1


def test_spending_with_no_tokens_is_refused_and_the_balance_never_goes_negative(db):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=1)
    services.spend_token(user_id=profile.id)

    with pytest.raises(InsufficientTokensError):
        services.spend_token(user_id=profile.id)

    profile.refresh_from_db()
    assert profile.token_balance == 0


def test_spending_without_a_profile_is_refused(db):
    with pytest.raises(InsufficientTokensError):
        services.spend_token(user_id=uuid.uuid4())


def test_only_an_admin_can_change_a_token_balance(db):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co", token_balance=2)

    with pytest.raises(TokenBalanceForbiddenError):
        services.update_user_profile(user_id=profile.id, is_admin=False, token_balance=99)

    profile.refresh_from_db()
    assert profile.token_balance == 2


def test_an_owner_can_still_change_their_other_fields(db):
    profile = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co")

    services.update_user_profile(user_id=profile.id, is_admin=False, status="inactive")

    profile.refresh_from_db()
    assert profile.status == "inactive"
