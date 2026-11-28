"""Ported 1:1 from the Supabase schema (supabase_schema.sql). Table and column names are unchanged."""

import uuid

from django.db import models
from django.utils import timezone


class NewsletterSubscriber(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.TextField(unique=True)
    status = models.TextField(default="active")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "newsletter_subscribers"

    def __str__(self):
        return self.email
