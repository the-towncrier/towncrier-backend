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
)


class EmailInputSerializer(serializers.Serializer):
    to = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    subject = serializers.CharField()
    html = serializers.CharField()
    reply_to = serializers.CharField(required=False, allow_blank=True)
    attachments = serializers.ListField(child=serializers.DictField(), required=False)

    def get_fields(self):
        fields = super().get_fields()
        fields["from"] = serializers.CharField(source="sender", required=False, allow_blank=True)
        return fields


class EmailOutputSerializer(serializers.Serializer):
    id = serializers.CharField()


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


class OutboxEmailInputSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(required=False)

    class Meta:
        model = OutboxEmail
        fields = OUTBOX_FIELDS


class OutboxEmailOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = OutboxEmail
        fields = (*OUTBOX_FIELDS, "created_at")
