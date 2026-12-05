from django.db.models import QuerySet

from apps.subscribers.models import NewsletterSubscriber

OPTED_OUT_STATUSES = (NewsletterSubscriber.Status.UNSUBSCRIBED, NewsletterSubscriber.Status.INACTIVE)


def list_subscribers() -> QuerySet[NewsletterSubscriber]:
    return NewsletterSubscriber.objects.order_by("-created_at")


def list_active_subscriber_emails() -> list[str]:
    return list(
        NewsletterSubscriber.objects.filter(status=NewsletterSubscriber.Status.ACTIVE)
        .order_by("created_at")
        .values_list("email", flat=True)
    )


def opted_out_emails(*, emails: list[str]) -> set[str]:
    return set(
        NewsletterSubscriber.objects.filter(email__in=emails, status__in=OPTED_OUT_STATUSES).values_list(
            "email", flat=True
        )
    )
