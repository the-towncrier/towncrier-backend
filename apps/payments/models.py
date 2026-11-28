from django.db import models

from apps.core.models import BaseModel


class StoryRequest(BaseModel):
    class Status(models.TextChoices):
        REQUESTED = "Requested", "Requested"
        IN_RESEARCH = "In Research", "In research"
        PUBLISHED = "Published", "Published"
        ARCHIVED = "Archived", "Archived"
        REFUNDED = "Refunded", "Refunded"

    topic = models.TextField()
    why = models.TextField(null=True, blank=True)
    category = models.TextField(null=True, blank=True, default="General")
    email = models.TextField(null=True, blank=True)
    votes = models.IntegerField(null=True, blank=True, default=1)
    fee_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, default=0)
    payment_ref = models.TextField(null=True, blank=True)
    status = models.TextField(choices=Status.choices, default=Status.REQUESTED)

    class Meta:
        db_table = "story_requests"

    def __str__(self):
        return self.topic


class Donation(BaseModel):
    class Frequency(models.TextChoices):
        ONCE = "once", "Once"
        MONTHLY = "monthly", "Monthly"

    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"
        REFUNDED = "refunded", "Refunded"
        CANCELLED = "cancelled", "Cancelled"

    email = models.TextField(null=True, blank=True)
    is_anonymous = models.BooleanField(default=False)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    frequency = models.TextField(choices=Frequency.choices, default=Frequency.ONCE)
    status = models.TextField(choices=Status.choices, default=Status.COMPLETED)
    payment_ref = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "donations"

    def __str__(self):
        return f"{self.amount} ({self.frequency})"
