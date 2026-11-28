"""Ported 1:1 from the Supabase schema (supabase_schema.sql). Table and column names are unchanged."""

import re
import uuid

from django.db import models
from django.utils import timezone


def default_slug(title: str, story_id: uuid.UUID) -> str:
    """Same rule as the old generate_story_slug() trigger: non-alphanumerics become '-', plus 8 id chars."""
    base = re.sub(r"[^a-zA-Z0-9]", "-", title).lower()
    return f"{base}-{str(story_id)[:8]}"


class UserStory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Auth provider user id. NOT NULL as before (editorial saves without it fail, as they did on Supabase).
    author_id = models.UUIDField()
    author_name = models.TextField(default="Anonymous")
    author_avatar = models.TextField(null=True, blank=True)
    title = models.TextField()
    prompt = models.TextField()
    content = models.JSONField(default=list)
    cover_image = models.TextField(null=True, blank=True)
    is_published = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    slug = models.TextField(unique=True, null=True, blank=True)
    views = models.IntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "user_stories"
        verbose_name_plural = "user stories"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # Replaces the generate_story_slug() trigger, which ran on every insert and update.
        if not self.slug:
            self.slug = default_slug(self.title, self.id)
        self.updated_at = timezone.now()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = {*kwargs["update_fields"], "slug", "updated_at"}
        super().save(*args, **kwargs)
