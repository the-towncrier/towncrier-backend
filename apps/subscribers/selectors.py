from django.db.models import QuerySet

from apps.subscribers.models import NewsletterSubscriber


def list_subscribers() -> QuerySet[NewsletterSubscriber]:
    return NewsletterSubscriber.objects.order_by("-created_at")
