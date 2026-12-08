from django.db import models

from apps.core.models import BaseModel
from apps.payments.constants import TokenPack


class StoryRequest(BaseModel):
    class Status(models.TextChoices):
        REQUESTED = "Requested", "Requested"
        IN_RESEARCH = "In Research", "In research"
        PUBLISHED = "Published", "Published"
        ARCHIVED = "Archived", "Archived"
        REFUNDED = "Refunded", "Refunded"

    class Category(models.TextChoices):
        GENERAL = "General", "General"
        EVENT = "Event", "Event"
        PERSON = "Person", "Person"
        PLACE = "Place", "Place"
        CULTURE = "Culture", "Culture"

    topic = models.TextField()
    why = models.TextField(null=True, blank=True)
    category = models.TextField(choices=Category.choices, null=True, blank=True, default=Category.GENERAL)
    email = models.TextField(null=True, blank=True)
    votes = models.IntegerField(null=True, blank=True, default=1)
    fee_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, default=0)
    payment_ref = models.TextField(null=True, blank=True)
    status = models.TextField(choices=Status.choices, default=Status.REQUESTED)

    class Meta:
        db_table = "story_requests"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(category__in=["General", "Event", "Person", "Place", "Culture"]),
                name="story_requests_category_check",
            ),
        ]

    def __str__(self):
        return self.topic


class Donation(BaseModel):
    class Frequency(models.TextChoices):
        ONCE = "once", "Once"
        MONTHLY = "monthly", "Monthly"

    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"
        REFUNDED = "refunded", "Refunded"
        CANCELLED = "cancelled", "Cancelled"

    email = models.TextField(null=True, blank=True)
    is_anonymous = models.BooleanField(default=False)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    frequency = models.TextField(choices=Frequency.choices, default=Frequency.ONCE)
    status = models.TextField(choices=Status.choices, default=Status.COMPLETED)
    payment_ref = models.TextField(null=True, blank=True)
    subscription = models.ForeignKey(
        "DonationSubscription", null=True, blank=True, on_delete=models.SET_NULL, related_name="donations"
    )

    class Meta:
        db_table = "donations"

    def __str__(self):
        return f"{self.amount} ({self.frequency})"


class DonationSubscription(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACTIVE = "active", "Active"
        ATTENTION = "attention", "Attention"
        NON_RENEWING = "non_renewing", "Non-renewing"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    LEGAL_TRANSITIONS = {
        Status.PENDING: {Status.ACTIVE, Status.CANCELLED},
        Status.ACTIVE: {Status.ATTENTION, Status.NON_RENEWING, Status.CANCELLED},
        Status.ATTENTION: {Status.ACTIVE, Status.NON_RENEWING, Status.CANCELLED},
        Status.NON_RENEWING: {Status.COMPLETED, Status.CANCELLED},
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
    }

    email = models.TextField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    is_anonymous = models.BooleanField(default=False)
    status = models.TextField(choices=Status.choices, default=Status.PENDING)
    paystack_plan_code = models.TextField(null=True, blank=True)
    paystack_subscription_code = models.TextField(null=True, blank=True, unique=True)
    email_token = models.TextField(null=True, blank=True)
    grace_period_ends_at = models.DateTimeField(null=True, blank=True)
    last_applied_occurrence_at = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "donation_subscriptions"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=["pending", "active", "attention", "non_renewing", "completed", "cancelled"]
                ),
                name="donation_subscriptions_status_check",
            ),
        ]

    @property
    def is_terminal(self) -> bool:
        return not self.LEGAL_TRANSITIONS[self.status]

    def __str__(self):
        return f"{self.email} ({self.amount} monthly)"


class Payment(BaseModel):
    class Kind(models.TextChoices):
        TOKENS = "tokens", "Tokens"
        DONATION = "donation", "Donation"
        STORY_REQUEST = "story_request", "Story request"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        AMOUNT_MISMATCH = "amount_mismatch", "Amount mismatch"
        REFUNDED = "refunded", "Refunded"

    reference = models.TextField(unique=True)
    kind = models.TextField(choices=Kind.choices)
    status = models.TextField(choices=Status.choices, default=Status.PENDING)
    email = models.TextField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    user = models.ForeignKey("accounts.UserProfile", null=True, blank=True, on_delete=models.SET_NULL)
    token_pack = models.TextField(choices=TokenPack.choices, null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)
    donation = models.OneToOneField(Donation, null=True, blank=True, on_delete=models.SET_NULL, related_name="payment")
    story_request = models.OneToOneField(
        StoryRequest, null=True, blank=True, on_delete=models.SET_NULL, related_name="payment"
    )
    subscription = models.ForeignKey(
        "DonationSubscription", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments"
    )
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=["tokens", "donation", "story_request"]), name="payments_kind_check"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "paid", "amount_mismatch", "refunded"]),
                name="payments_status_check",
            ),
            models.CheckConstraint(
                condition=models.Q(token_pack__isnull=True)
                | models.Q(token_pack__in=["starter", "storyteller", "patron"]),
                name="payments_token_pack_check",
            ),
        ]

    def __str__(self):
        return f"{self.reference} ({self.kind}, {self.status})"


class PaystackEvent(BaseModel):
    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        PROCESSED = "processed", "Processed"
        SKIPPED = "skipped", "Skipped"
        FAILED = "failed", "Failed"

    event_type = models.TextField()
    reference = models.TextField(null=True, blank=True, db_index=True)
    payload = models.JSONField()
    payload_hash = models.TextField(unique=True)
    status = models.TextField(choices=Status.choices, default=Status.RECEIVED)
    error = models.TextField(null=True, blank=True)
    occurrence_at = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "paystack_events"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["received", "processed", "skipped", "failed"]),
                name="paystack_events_status_check",
            ),
        ]

    def __str__(self):
        return f"{self.event_type} ({self.status})"


class DonationPlan(BaseModel):
    amount = models.PositiveIntegerField(unique=True)
    paystack_plan_code = models.TextField(unique=True)

    class Meta:
        db_table = "donation_plans"

    def __str__(self):
        return f"{self.amount} monthly ({self.paystack_plan_code})"
