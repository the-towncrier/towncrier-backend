from rest_framework import serializers

from apps.messaging.models import InboxMessage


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


class InboundEmailEventInputSerializer(serializers.Serializer):
    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError({"non_field_errors": ["Expected a JSON object."]})
        return data


class InboxMessageOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = InboxMessage
        fields = (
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
            "created_at",
        )


class InboundEmailOutputSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    message = serializers.CharField()
    record = InboxMessageOutputSerializer()
