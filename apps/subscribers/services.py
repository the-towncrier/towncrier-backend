from apps.messaging import services as messaging
from apps.subscribers.models import NewsletterSubscriber


def subscribe(*, email: str) -> tuple[NewsletterSubscriber, bool]:
    subscriber, created = NewsletterSubscriber.objects.get_or_create(email=email.strip().lower())
    if created:
        messaging.send_welcome_email(email=subscriber.email, name=None)
    return subscriber, created


def set_subscriber_status(*, email: str, status: str) -> int:
    return NewsletterSubscriber.objects.filter(email=email.strip().lower()).update(status=status)
