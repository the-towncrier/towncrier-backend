import secrets
from datetime import timedelta

from django.db import IntegrityError, connection, transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts import selectors
from apps.accounts.exceptions import (
    AdminAlreadyExistsError,
    InsufficientTokensError,
    InviteAccountExistsError,
    InviteExpiredError,
    InviteUsedError,
    TokenBalanceForbiddenError,
)
from apps.accounts.models import Admin, AdminInvite, Referral, UserProfile, hash_invite_token
from apps.messaging import services as messaging
from integrations import neon_auth

REFERRAL_REWARD_TOKENS = 1
INVITE_VALID_DAYS = 7


def create_admin(*, email: str, name: str, role: str) -> Admin:
    try:
        with transaction.atomic():
            admin = Admin.objects.create(email=email.strip().lower(), name=name.strip() or "Admin", role=role)
    except IntegrityError as exc:
        raise AdminAlreadyExistsError from exc
    _notify_new_admin(admin)
    return admin


def resend_admin_invite(*, admin_id) -> Admin:
    admin = selectors.get_admin(admin_id=admin_id)
    if AdminInvite.objects.filter(admin=admin, accepted_at__isnull=False).exists():
        raise InviteUsedError
    _notify_new_admin(admin)
    return admin


def accept_admin_invite(*, token: str, password: str) -> str:
    """Sign the invited person up as a verified Neon Auth user. The link proves the mailbox, so no code is sent."""
    with transaction.atomic():
        invite = selectors.get_invite_by_token(token=token, for_update=True)
        ensure_invite_usable(invite)
        admin = invite.admin
        # An existing account is never marked verified: whoever registered that email first could take it over.
        if not neon_auth.sign_up(email=admin.email, password=password, name=admin.name):
            raise InviteAccountExistsError
        _mark_email_verified(admin.email)
        invite.accepted_at = timezone.now()
        invite.save(update_fields=["accepted_at"])
    return admin.email


def ensure_invite_usable(invite: AdminInvite) -> None:
    if invite.status == "accepted":
        raise InviteUsedError
    if invite.status == "expired":
        raise InviteExpiredError


def _notify_new_admin(admin: Admin) -> None:
    """Someone with a verified account only needs to be told; anyone else gets a link to make one."""
    if selectors.has_verified_account(email=admin.email):
        AdminInvite.objects.filter(admin=admin).delete()
        messaging.send_admin_access_email(email=admin.email, name=admin.name, role=admin.role)
    else:
        _issue_and_send_invite(admin)


def _issue_and_send_invite(admin: Admin) -> None:
    token = secrets.token_urlsafe(32)
    AdminInvite.objects.update_or_create(
        admin=admin,
        defaults={
            "token_hash": hash_invite_token(token),
            "expires_at": timezone.now() + timedelta(days=INVITE_VALID_DAYS),
            "accepted_at": None,
        },
    )
    messaging.send_admin_invite_email(
        email=admin.email, name=admin.name, role=admin.role, token=token, valid_days=INVITE_VALID_DAYS
    )


def _mark_email_verified(email: str) -> None:
    # Neon Auth lives in the same database; an account made from a trusted link must not wait for a verification email.
    with connection.cursor() as cursor:
        cursor.execute('UPDATE neon_auth."user" SET "emailVerified" = true WHERE lower(email) = %s', [email])


def seed_super_admin(*, email: str, password: str, name: str) -> Admin:
    email = email.strip().lower()
    neon_auth.sign_up(email=email, password=password, name=name)
    _mark_email_verified(email)
    admin, _ = Admin.objects.update_or_create(email=email, defaults={"name": name, "role": Admin.Role.SUPER_ADMIN})
    return admin


def update_admin_role(*, admin_id, role: str) -> Admin:
    admin = selectors.get_admin(admin_id=admin_id)
    admin.role = role
    admin.save(update_fields=["role"])
    return admin


def delete_admin(*, admin_id) -> None:
    selectors.get_admin(admin_id=admin_id).delete()


def sync_user_profile(*, user_id, email: str, referred_by: str | None = None, **fields) -> UserProfile:
    email = email.strip().lower()
    now = timezone.now()
    with transaction.atomic():
        profile, created = UserProfile.objects.update_or_create(
            id=user_id, defaults={"email": email, **fields, "last_active_at": now, "updated_at": now}
        )
        if created:
            profile.referral_code = user_id.hex[:8].upper()
            profile.referred_by = referred_by
            profile.save(update_fields=["referral_code", "referred_by"])
            referrer = _credit_referrer(profile=profile)
    if created:
        messaging.send_welcome_email(email=email, name=profile.name)
        if referrer is not None:
            messaging.send_referral_reward_email(
                email=referrer.email,
                name=referrer.name,
                referral_code=referrer.referral_code,
                tokens_awarded=REFERRAL_REWARD_TOKENS,
                total_tokens=referrer.token_balance,
            )
    return profile


def _credit_referrer(*, profile: UserProfile) -> UserProfile | None:
    code = (profile.referred_by or "").strip().upper()
    referrer = selectors.get_profile_by_referral_code(referral_code=code) if code else None
    if referrer is None or referrer.email == profile.email or selectors.is_email_referred(email=profile.email):
        return None
    UserProfile.objects.filter(id=referrer.id).update(token_balance=F("token_balance") + REFERRAL_REWARD_TOKENS)
    Referral.objects.create(
        referrer_code=code,
        referrer_user_id=str(referrer.id),
        referrer_email=referrer.email,
        referred_email=profile.email,
        tokens_awarded=REFERRAL_REWARD_TOKENS,
    )
    referrer.refresh_from_db(fields=["token_balance"])
    return referrer


def credit_tokens(*, user_id, tokens: int) -> None:
    UserProfile.objects.filter(id=user_id).update(token_balance=F("token_balance") + tokens)


def spend_token(*, user_id) -> int:
    """Take one token in a single statement, so two requests at once cannot spend the same one."""
    spent = UserProfile.objects.filter(id=user_id, token_balance__gte=1).update(token_balance=F("token_balance") - 1)
    if not spent:
        raise InsufficientTokensError
    return UserProfile.objects.values_list("token_balance", flat=True).get(id=user_id)


def update_user_profile(*, user_id, is_admin: bool, **fields) -> UserProfile:
    if "token_balance" in fields and not is_admin:
        raise TokenBalanceForbiddenError
    profile = selectors.get_user_profile(user_id=user_id)
    for name, value in fields.items():
        setattr(profile, name, value)
    profile.updated_at = timezone.now()
    profile.save(update_fields=[*fields, "updated_at"])
    return profile
