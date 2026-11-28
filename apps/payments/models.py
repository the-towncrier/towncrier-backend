from django.db import models

from apps.core.models import BaseModel


class StoryRequest(BaseModel):
    topic = models.TextField()
    why = models.TextField(null=True, blank=True)
    category = models.TextField(null=True, blank=True, default="General")
    email = models.TextField(null=True, blank=True)
    votes = models.IntegerField(null=True, blank=True, default=1)
    fee_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, default=0)
    payment_ref = models.TextField(null=True, blank=True)
    status = models.TextField(default="Requested")

    class Meta:
        db_table = "story_requests"

    def __str__(self):
        return self.topic


class Donation(BaseModel):
    email = models.TextField(null=True, blank=True)
    is_anonymous = models.BooleanField(default=False)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    frequency = models.TextField(default="once")
    status = models.TextField(default="completed")
    payment_ref = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "donations"

    def __str__(self):
        return f"{self.amount} ({self.frequency})"
