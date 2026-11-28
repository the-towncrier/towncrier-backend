"""Ported 1:1 from the Supabase schema (supabase_schema.sql). Table and column names are unchanged."""

import uuid

from django.db import models
from django.utils import timezone


class StoryRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    topic = models.TextField()
    why = models.TextField(null=True, blank=True)
    category = models.TextField(null=True, blank=True, default="General")
    email = models.TextField(null=True, blank=True)
    votes = models.IntegerField(null=True, blank=True, default=1)
    fee_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, default=0)
    payment_ref = models.TextField(null=True, blank=True)
    status = models.TextField(default="Requested")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "story_requests"

    def __str__(self):
        return self.topic


class Donation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.TextField(null=True, blank=True)
    is_anonymous = models.BooleanField(default=False)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    frequency = models.TextField(default="once")
    status = models.TextField(default="completed")
    payment_ref = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "donations"

    def __str__(self):
        return f"{self.amount} ({self.frequency})"
