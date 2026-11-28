from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel


class Admin(BaseModel):
    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super admin"
        ADMIN = "admin", "Admin"

    email = models.TextField(unique=True)
    password_hash = models.TextField()
    name = models.TextField(null=True, blank=True, default="Admin")
    role = models.TextField(choices=Role.choices, default=Role.ADMIN)

    class Meta:
        db_table = "admins"
        constraints = [
            models.CheckConstraint(condition=models.Q(role__in=["super_admin", "admin"]), name="admins_role_check"),
        ]

    def __str__(self):
        return self.email


class UserProfile(BaseModel):
    id = models.UUIDField(primary_key=True)
    email = models.TextField()
    name = models.TextField(default="Storyteller")
    avatar_url = models.TextField(null=True, blank=True)
    token_balance = models.IntegerField(default=2)
    referral_code = models.TextField(null=True, blank=True)
    referred_by = models.TextField(null=True, blank=True)
    status = models.TextField(default="active")
    last_active_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "user_profiles"

    def __str__(self):
        return self.email


class Referral(BaseModel):
    referrer_code = models.TextField()
    referrer_user_id = models.TextField(null=True, blank=True)
    referrer_email = models.TextField(null=True, blank=True)
    referred_email = models.TextField()
    tokens_awarded = models.IntegerField(default=1)
    status = models.TextField(default="completed")

    class Meta:
        db_table = "referrals"
        indexes = [models.Index(fields=["referrer_code"], name="referrals_code_idx")]

    def __str__(self):
        return f"{self.referrer_code} -> {self.referred_email}"
