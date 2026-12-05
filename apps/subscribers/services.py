from apps.messaging import services as messaging
from apps.subscribers.models import NewsletterSubscriber


def subscribe(*, email: str) -> tuple[NewsletterSubscriber, bool]:
    subscriber, created = NewsletterSubscriber.objects.get_or_create(email=email.strip().lower())
    if created:
        messaging.send_welcome_email(email=subscriber.email, name=None)
    elif subscriber.status == NewsletterSubscriber.Status.UNSUBSCRIBED:
        subscriber.status = NewsletterSubscriber.Status.ACTIVE
        subscriber.save(update_fields=["status"])
    return subscriber, created


def set_subscriber_status(*, email: str, status: str) -> int:
    return NewsletterSubscriber.objects.filter(email=email.strip().lower()).update(status=status)


def set_status_from_unsubscribe_link(*, token: str, status: str) -> NewsletterSubscriber:
    """Readers who were never subscribers (requesters, donors) get a row too, so their choice is remembered."""
    email = messaging.email_from_unsubscribe_token(token=token)
    subscriber, _ = NewsletterSubscriber.objects.update_or_create(email=email, defaults={"status": status})
    return subscriber
