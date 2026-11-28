from django.db import models

from apps.core.models import BaseModel


class NewsletterSubscriber(BaseModel):
    email = models.TextField(unique=True)
    status = models.TextField(default="active")

    class Meta:
        db_table = "newsletter_subscribers"

    def __str__(self):
        return self.email
