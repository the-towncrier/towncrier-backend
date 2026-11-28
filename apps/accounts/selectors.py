from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.accounts.models import Admin, Referral, UserProfile


def list_admins() -> QuerySet[Admin]:
    return Admin.objects.order_by("created_at")


def get_admin(*, admin_id) -> Admin:
    return get_object_or_404(Admin, id=admin_id)


def get_admin_role(*, email: str) -> str | None:
    return Admin.objects.filter(email=email.strip().lower()).values_list("role", flat=True).first()


def list_user_profiles(*, referral_code: str | None = None) -> QuerySet[UserProfile]:
    profiles = UserProfile.objects.order_by("-created_at")
    if referral_code:
        profiles = profiles.filter(referral_code=referral_code)
    return profiles


def get_user_profile(*, user_id) -> UserProfile:
    return get_object_or_404(UserProfile, id=user_id)


def list_referrals() -> QuerySet[Referral]:
    return Referral.objects.order_by("-created_at")
