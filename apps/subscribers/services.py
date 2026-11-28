from apps.subscribers.models import NewsletterSubscriber


def subscribe(*, email: str) -> tuple[NewsletterSubscriber, bool]:
    return NewsletterSubscriber.objects.get_or_create(email=email.strip().lower())


def set_subscriber_status(*, email: str, status: str) -> int:
    return NewsletterSubscriber.objects.filter(email=email.strip().lower()).update(status=status)
