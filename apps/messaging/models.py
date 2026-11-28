"""Ported 1:1 from the Supabase schema (supabase_schema.sql). Table and column names are unchanged."""

import uuid

from django.db import models
from django.utils import timezone


class InboxMessage(models.Model):
    TYPE_CHOICES = [
        ("email_reply", "Email reply"),
        ("direct_message", "Direct message"),
        ("story_feedback", "Story feedback"),
    ]
    STATUS_CHOICES = [("unread", "Unread"), ("read", "Read"), ("replied", "Replied"), ("archived", "Archived")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sender_name = models.TextField(default="Reader")
    sender_email = models.TextField()
    subject = models.TextField(default="(no subject)")
    content = models.TextField()
    message_type = models.TextField(choices=TYPE_CHOICES, default="direct_message")
    source_context = models.TextField(null=True, blank=True)
    status = models.TextField(choices=STATUS_CHOICES, default="unread")
    starred = models.BooleanField(default=False)
    replies = models.JSONField(default=list)
    created_at = models.DateTimeField(default=timezone.now)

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


class OutboxEmail(models.Model):
    STATUS_CHOICES = [("sent", "Sent"), ("failed", "Failed"), ("delivered", "Delivered")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient_email = models.TextField()
    recipient_name = models.TextField(null=True, blank=True)
    admin_name = models.TextField(null=True, blank=True)
    subject = models.TextField()
    template_id = models.TextField()
    template_name = models.TextField(null=True, blank=True)
    category = models.TextField(null=True, blank=True, default="general")
    status = models.TextField(choices=STATUS_CHOICES, default="sent")
    resend_id = models.TextField(null=True, blank=True)
    body_preview = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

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
