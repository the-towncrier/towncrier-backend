from dataclasses import dataclass
from datetime import timedelta

from django.db import models

GRACE_PERIOD = timedelta(days=4)
EXPIRE_GRACE_TASK_PATH = "/api/tasks/expire-subscription-grace/"
CURRENCY = "NGN"
SUBSCRIPTION_CANCEL_SALT = "donation-subscription-cancel"
MIN_DONATION = 500
MIN_STORY_REQUEST_FEE = 5000


class BillingAction(models.TextChoices):
    REFUND = "refund", "Refund"
    CANCEL_SUBSCRIPTION = "cancel_subscription", "Cancel subscription"


class TokenPack(models.TextChoices):
    STARTER = "starter", "Starter Pack"
    STORYTELLER = "storyteller", "Storyteller Pack"
    PATRON = "patron", "Archive Patron"


@dataclass(frozen=True)
class TokenPackPrice:
    tokens: int
    price: int


TOKEN_PACKS = {
    TokenPack.STARTER: TokenPackPrice(tokens=3, price=3000),
    TokenPack.STORYTELLER: TokenPackPrice(tokens=5, price=4500),
    TokenPack.PATRON: TokenPackPrice(tokens=10, price=8000),
}
