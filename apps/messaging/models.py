from django.db import models

from apps.core.models import BaseModel


class InboxMessage(BaseModel):
    class MessageType(models.TextChoices):
        EMAIL_REPLY = "email_reply", "Email reply"
        DIRECT_MESSAGE = "direct_message", "Direct message"
        STORY_FEEDBACK = "story_feedback", "Story feedback"

    class Status(models.TextChoices):
        UNREAD = "unread", "Unread"
        READ = "read", "Read"
        REPLIED = "replied", "Replied"
        ARCHIVED = "archived", "Archived"

    sender_name = models.TextField(default="Reader")
    sender_email = models.TextField()
    subject = models.TextField(default="(no subject)")
    content = models.TextField()
    message_type = models.TextField(choices=MessageType.choices, default=MessageType.DIRECT_MESSAGE)
    source_context = models.TextField(null=True, blank=True)
    status = models.TextField(choices=Status.choices, default=Status.UNREAD)
    starred = models.BooleanField(default=False)
    replies = models.JSONField(default=list)
    provider_message_id = models.TextField(null=True, blank=True, unique=True)

    class Meta:
        db_table = "inbox_messages"
        indexes = [
            models.Index(fields=["-created_at"], name="inbox_messages_created_idx"),
            models.Index(fields=["status"], name="inbox_messages_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(message_type__in=["email_reply", "direct_message", "story_feedback"]),
                name="inbox_messages_message_type_check",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["unread", "read", "replied", "archived"]),
                name="inbox_messages_status_check",
            ),
        ]

    def __str__(self):
        return f"{self.sender_email}: {self.subject}"


class OutboxEmail(BaseModel):
    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"
        DELIVERED = "delivered", "Delivered"

    recipient_email = models.TextField()
    recipient_name = models.TextField(null=True, blank=True)
    admin_name = models.TextField(null=True, blank=True)
    subject = models.TextField()
    template_id = models.TextField()
    template_name = models.TextField(null=True, blank=True)
    category = models.TextField(null=True, blank=True, default="general")
    status = models.TextField(choices=Status.choices, default=Status.SENT)
    provider_message_id = models.TextField(null=True, blank=True, db_index=True)
    body_preview = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "outbox_emails"
        indexes = [models.Index(fields=["-created_at"], name="outbox_emails_created_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=["sent", "failed", "delivered"]),
                name="outbox_emails_status_check",
            ),
        ]

    def __str__(self):
        return f"{self.recipient_email}: {self.subject}"
