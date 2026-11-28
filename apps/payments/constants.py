from django.db import models


class BillingAction(models.TextChoices):
    REFUND = "refund", "Refund"
    CANCEL_SUBSCRIPTION = "cancel_subscription", "Cancel subscription"
