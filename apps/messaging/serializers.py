from rest_framework import serializers

from apps.messaging.models import InboxMessage, OutboxEmail

INBOX_FIELDS = (
    "id",
    "sender_name",
    "sender_email",
    "subject",
    "content",
    "message_type",
    "source_context",
    "status",
    "starred",
    "replies",
)
OUTBOX_FIELDS = (
    "id",
    "recipient_email",
    "recipient_name",
    "admin_name",
    "subject",
    "template_id",
    "template_name",
    "category",
    "status",
    "provider_message_id",
    "body_preview",
    "attempts",
    "error",
    "sent_at",
)


class EmailDetailsInputSerializer(serializers.Serializer):
    subject = serializers.CharField()
    html = serializers.CharField()
    attachments = serializers.ListField(child=serializers.DictField(), required=False)
    template_id = serializers.CharField(required=False, default="custom")
    template_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    category = serializers.CharField(required=False, default="dispatch")
    admin_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)

    def get_fields(self):
        fields = super().get_fields()
        fields["from"] = serializers.CharField(source="sender", required=False, allow_blank=True)
        return fields


class EmailInputSerializer(EmailDetailsInputSerializer):
    to = serializers.ListField(child=serializers.EmailField(), allow_empty=False)
    reply_to = serializers.CharField(required=False, allow_blank=True)
    in_reply_to = serializers.UUIDField(required=False, allow_null=True)


class BroadcastInputSerializer(EmailDetailsInputSerializer):
    audience = serializers.ChoiceField(choices=["subscribers"], required=False)
    recipients = serializers.ListField(child=serializers.EmailField(), required=False)

    def validate(self, attrs):
        if not attrs.get("audience") and not attrs.get("recipients"):
            raise serializers.ValidationError({"recipients": "Choose the subscribers or at least one recipient."})
        return attrs


class BroadcastOutputSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    queued = serializers.IntegerField()


class InboxMessageInputSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)

    class Meta:
        model = InboxMessage
        fields = INBOX_FIELDS


class InboxMessageUpdateInputSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=InboxMessage.Status.choices, required=False)
    starred = serializers.BooleanField(required=False)
    replies = serializers.ListField(child=serializers.DictField(), required=False)


class InboxMessageOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = InboxMessage
        fields = (*INBOX_FIELDS, "created_at")


class OutboxEmailOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = OutboxEmail
        fields = (*OUTBOX_FIELDS, "created_at")
