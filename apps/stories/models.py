import re
import uuid

from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel


def default_slug(title: str, story_id: uuid.UUID) -> str:
    base = re.sub(r"[^a-zA-Z0-9]", "-", title).lower()
    return f"{base}-{str(story_id)[:8]}"


class UserStory(BaseModel):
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
    newsletter_sent_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "user_stories"
        verbose_name_plural = "user stories"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = default_slug(self.title, self.id)
        self.updated_at = timezone.now()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = {*kwargs["update_fields"], "slug", "updated_at"}
        super().save(*args, **kwargs)


class StoryUnlock(BaseModel):
    user = models.ForeignKey("accounts.UserProfile", on_delete=models.CASCADE, related_name="story_unlocks")
    story = models.ForeignKey(UserStory, on_delete=models.CASCADE, related_name="unlocks")

    class Meta:
        db_table = "story_unlocks"
        constraints = [models.UniqueConstraint(fields=["user", "story"], name="story_unlocks_user_story_uniq")]

    def __str__(self):
        return f"{self.user_id} unlocked {self.story_id}"
