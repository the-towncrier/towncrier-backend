from django.contrib import admin

from .models import InboxMessage, OutboxEmail


@admin.register(InboxMessage)
class InboxMessageAdmin(admin.ModelAdmin):
    list_display = ("sender_email", "subject", "message_type", "status", "starred", "created_at")
    search_fields = ("sender_email", "subject")
    list_filter = ("status", "message_type", "starred")


@admin.register(OutboxEmail)
class OutboxEmailAdmin(admin.ModelAdmin):
    list_display = ("recipient_email", "subject", "template_id", "status", "created_at")
    search_fields = ("recipient_email", "subject")
    list_filter = ("status", "category")
