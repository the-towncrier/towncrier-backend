from django.db import models

from apps.core.models import BaseModel


class NewsletterSubscriber(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        UNSUBSCRIBED = "unsubscribed", "Unsubscribed"
        INACTIVE = "inactive", "Inactive"

    email = models.TextField(unique=True)
    status = models.TextField(choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        db_table = "newsletter_subscribers"

    def __str__(self):
        return self.email
