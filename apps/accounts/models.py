import hashlib

from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel

STARTING_TOKENS = 2


class Admin(BaseModel):
    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super admin"
        ADMIN = "admin", "Admin"

    email = models.TextField(unique=True)
    name = models.TextField(null=True, blank=True, default="Admin")
    role = models.TextField(choices=Role.choices, default=Role.ADMIN)

    class Meta:
        db_table = "admins"
        constraints = [
            models.CheckConstraint(condition=models.Q(role__in=["super_admin", "admin"]), name="admins_role_check"),
        ]

    def __str__(self):
        return self.email


def hash_invite_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AdminInvite(BaseModel):
    admin = models.OneToOneField(Admin, on_delete=models.CASCADE, related_name="invite")
    token_hash = models.TextField(unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "admin_invites"

    @property
    def status(self) -> str:
        if self.accepted_at:
            return "accepted"
        return "expired" if self.expires_at <= timezone.now() else "pending"

    def __str__(self):
        return f"{self.admin.email} ({self.status})"


class UserProfile(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    id = models.UUIDField(primary_key=True)
    email = models.TextField()
    name = models.TextField(default="Storyteller")
    avatar_url = models.TextField(null=True, blank=True)
    token_balance = models.IntegerField(default=STARTING_TOKENS)
    referral_code = models.TextField(null=True, blank=True)
    referred_by = models.TextField(null=True, blank=True)
    status = models.TextField(choices=Status.choices, default=Status.ACTIVE)
    last_active_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "user_profiles"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]), name="user_profiles_status_check"
            ),
        ]

    def __str__(self):
        return self.email


class Referral(BaseModel):
    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"

    referrer_code = models.TextField()
    referrer_user_id = models.TextField(null=True, blank=True)
    referrer_email = models.TextField(null=True, blank=True)
    referred_email = models.TextField()
    tokens_awarded = models.IntegerField(default=1)
    status = models.TextField(choices=Status.choices, default=Status.COMPLETED)

    class Meta:
        db_table = "referrals"
        indexes = [models.Index(fields=["referrer_code"], name="referrals_code_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=["completed"]), name="referrals_status_check")
        ]

    def __str__(self):
        return f"{self.referrer_code} -> {self.referred_email}"
