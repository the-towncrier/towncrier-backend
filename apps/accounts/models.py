"""Ported 1:1 from the Supabase schema (supabase_schema.sql). Table and column names are unchanged."""

import uuid

from django.db import models
from django.utils import timezone


class Admin(models.Model):
    # Ported as-is: the frontend compares an unsalted sha256 of the password against password_hash.
    ROLE_CHOICES = [("super_admin", "Super admin"), ("admin", "Admin")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.TextField(unique=True)
    password_hash = models.TextField()
    name = models.TextField(null=True, blank=True, default="Admin")
    role = models.TextField(choices=ROLE_CHOICES, default="admin")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "admins"
        constraints = [
            models.CheckConstraint(condition=models.Q(role__in=["super_admin", "admin"]), name="admins_role_check"),
        ]

    def __str__(self):
        return self.email


class UserProfile(models.Model):
    # id is the auth provider's user id (Supabase auth.users before, Neon Auth next). No DB foreign key:
    # the auth tables live in a schema Django doesn't manage.
    id = models.UUIDField(primary_key=True)
    email = models.TextField()
    name = models.TextField(default="Storyteller")
    avatar_url = models.TextField(null=True, blank=True)
    token_balance = models.IntegerField(default=2)
    referral_code = models.TextField(null=True, blank=True)
    referred_by = models.TextField(null=True, blank=True)
    status = models.TextField(default="active")
    last_active_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "user_profiles"

    def __str__(self):
        return self.email


class Referral(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    referrer_code = models.TextField()
    referrer_user_id = models.TextField(null=True, blank=True)
    referrer_email = models.TextField(null=True, blank=True)
    referred_email = models.TextField()
    tokens_awarded = models.IntegerField(default=1)
    status = models.TextField(default="completed")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "referrals"
        indexes = [models.Index(fields=["referrer_code"], name="referrals_code_idx")]

    def __str__(self):
        return f"{self.referrer_code} -> {self.referred_email}"
