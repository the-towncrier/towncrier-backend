import re
import uuid

from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel


def default_slug(title: str, story_id: uuid.UUID) -> str:
    base = re.sub(r"[^a-zA-Z0-9]", "-", title).lower()
    return f"{base}-{str(story_id)[:8]}"


def is_editorial(content) -> bool:
    return (
        isinstance(content, dict)
        and isinstance(content.get("story"), dict)
        and bool(content["story"].get("isEditorial"))
    )


class UserStory(BaseModel):
    author_id = models.UUIDField()
    author_name = models.TextField(default="Anonymous")
    author_avatar = models.TextField(null=True, blank=True)
    title = models.TextField()
    prompt = models.TextField()
    content = models.JSONField(default=list)
    cover_image = models.TextField(null=True, blank=True)
    is_published = models.BooleanField(default=False)
    is_coming_soon = models.BooleanField(default=False)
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


class StoryGeneration(BaseModel):
    """One AI Studio job: a reader's topic, turned into a draft story on the server."""

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"
        REJECTED = "rejected"

    class Tone(models.TextChoices):
        DRAMATIC = "dramatic"
        CHEEKY = "cheeky"
        SOLEMN = "solemn"
        INVESTIGATIVE = "investigative"

    class Region(models.TextChoices):
        NIGERIA = "Nigeria"
        GLOBAL = "Global"

    ACTIVE_STATUSES = (Status.QUEUED, Status.RUNNING)

    author_id = models.UUIDField()
    author_email = models.EmailField()
    author_name = models.TextField(blank=True, default="")
    author_avatar = models.TextField(blank=True, default="")
    topic = models.TextField()
    era = models.TextField(blank=True, default="")
    tone = models.TextField(choices=Tone.choices, default=Tone.DRAMATIC)
    region = models.TextField(choices=Region.choices, default=Region.NIGERIA)
    editorial = models.BooleanField(default=False)
    target_slug = models.TextField(blank=True, default="")
    story_request = models.ForeignKey(
        "payments.StoryRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="story_generations"
    )
    status = models.TextField(choices=Status.choices, default=Status.QUEUED)
    step = models.PositiveSmallIntegerField(default=0)
    failure_reason = models.TextField(blank=True, default="")
    suggestions = models.JSONField(default=list, blank=True)
    story = models.ForeignKey(UserStory, null=True, blank=True, on_delete=models.SET_NULL, related_name="generations")
    charged = models.BooleanField(default=False)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "story_generations"
        indexes = [models.Index(fields=["status", "created_at"], name="story_gen_status_created_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["queued", "running", "succeeded", "failed", "rejected"]),
                name="story_generations_status_check",
            ),
            models.CheckConstraint(
                condition=models.Q(tone__in=["dramatic", "cheeky", "solemn", "investigative"]),
                name="story_generations_tone_check",
            ),
            models.CheckConstraint(
                condition=models.Q(region__in=["Nigeria", "Global"]), name="story_generations_region_check"
            ),
            models.UniqueConstraint(
                fields=["author_id"],
                condition=models.Q(status__in=["queued", "running"]),
                name="story_generations_one_active_per_author",
            ),
        ]

    def __str__(self):
        return f"{self.topic} ({self.status})"
