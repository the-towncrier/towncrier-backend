from django.db import connection
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.exceptions import InviteNotFoundError
from apps.accounts.models import Admin, AdminInvite, Referral, UserProfile, hash_invite_token


def list_admins() -> QuerySet[Admin]:
    return Admin.objects.select_related("invite").order_by("created_at")


def has_verified_account(*, email: str) -> bool:
    with connection.cursor() as cursor:
        cursor.execute(
            'SELECT 1 FROM neon_auth."user" WHERE lower(email) = %s AND "emailVerified" = true LIMIT 1', [email.lower()]
        )
        return cursor.fetchone() is not None


def get_invite_by_token(*, token: str, for_update: bool = False) -> AdminInvite:
    invites = AdminInvite.objects.select_related("admin")
    invite = (
        (invites.select_for_update() if for_update else invites).filter(token_hash=hash_invite_token(token)).first()
    )
    if invite is None:
        raise InviteNotFoundError
    return invite


def get_admin(*, admin_id) -> Admin:
    return get_object_or_404(Admin, id=admin_id)


def get_admin_for_user(*, user) -> Admin | None:
    if user is None or not user.email or not user.claims.get("emailVerified"):
        return None
    return Admin.objects.filter(email=user.email.strip().lower()).first()


def find_user_profile(*, user_id) -> UserProfile | None:
    return UserProfile.objects.filter(id=user_id).first()


def is_admin(*, user) -> bool:
    return get_admin_for_user(user=user) is not None


def get_profile_by_referral_code(*, referral_code: str) -> UserProfile | None:
    return UserProfile.objects.filter(referral_code=referral_code).first()


def is_email_referred(*, email: str) -> bool:
    return Referral.objects.filter(referred_email=email).exists()


def list_user_profiles(*, referral_code: str | None = None) -> QuerySet[UserProfile]:
    profiles = UserProfile.objects.order_by("-created_at")
    if referral_code:
        profiles = profiles.filter(referral_code=referral_code)
    return profiles


def get_user_profile(*, user_id) -> UserProfile:
    return get_object_or_404(UserProfile, id=user_id)


def list_referrals() -> QuerySet[Referral]:
    return Referral.objects.order_by("-created_at")


def find_profile_by_email(*, email: str) -> UserProfile | None:
    return UserProfile.objects.filter(email__iexact=email.strip()).order_by("-created_at").first()


def count_referrals_by(*, profile: UserProfile) -> int:
    return Referral.objects.filter(referrer_user_id=str(profile.id)).count()


def has_tokens(*, user_id) -> bool:
    return UserProfile.objects.filter(id=user_id, token_balance__gte=1).exists()
