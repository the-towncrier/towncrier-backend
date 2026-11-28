import hashlib

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts import selectors
from apps.accounts.exceptions import AdminAlreadyExistsError, InvalidAdminCredentialsError
from apps.accounts.models import Admin, Referral, UserProfile


def hash_admin_password(password: str) -> str:
    return hashlib.sha256(password.strip().encode()).hexdigest()


def authenticate_admin(*, email: str, password: str) -> Admin:
    admin = Admin.objects.filter(email=email.strip().lower(), password_hash=hash_admin_password(password)).first()
    if admin is None:
        raise InvalidAdminCredentialsError
    return admin


def create_admin(*, email: str, password: str, name: str, role: str) -> Admin:
    try:
        with transaction.atomic():
            return Admin.objects.create(
                email=email.strip().lower(),
                password_hash=hash_admin_password(password),
                name=name.strip() or "Admin",
                role=role,
            )
    except IntegrityError as exc:
        raise AdminAlreadyExistsError from exc


def update_admin_role(*, admin_id, role: str) -> Admin:
    admin = selectors.get_admin(admin_id=admin_id)
    admin.role = role
    admin.save(update_fields=["role"])
    return admin


def delete_admin(*, admin_id) -> None:
    selectors.get_admin(admin_id=admin_id).delete()


def sync_user_profile(*, user_id, email: str, **fields) -> UserProfile:
    now = timezone.now()
    profile, _ = UserProfile.objects.update_or_create(
        id=user_id,
        defaults={"email": email.strip().lower(), **fields, "last_active_at": now, "updated_at": now},
    )
    return profile


def update_user_profile(*, user_id, **fields) -> UserProfile:
    profile = selectors.get_user_profile(user_id=user_id)
    for name, value in fields.items():
        setattr(profile, name, value)
    profile.updated_at = timezone.now()
    profile.save(update_fields=[*fields, "updated_at"])
    return profile


def create_referral(**fields) -> Referral:
    return Referral.objects.create(**fields)
