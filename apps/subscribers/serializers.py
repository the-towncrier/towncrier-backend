from rest_framework import serializers

from apps.subscribers.models import NewsletterSubscriber


class SubscriberInputSerializer(serializers.Serializer):
    email = serializers.EmailField()


class SubscriberOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsletterSubscriber
        fields = ("id", "email", "status", "created_at")


class SubscriberStatusInputSerializer(serializers.Serializer):
    email = serializers.EmailField()
    status = serializers.ChoiceField(choices=NewsletterSubscriber.Status.choices)


class SubscriberStatusOutputSerializer(serializers.Serializer):
    updated = serializers.IntegerField()


class SubscriberLinkInputSerializer(serializers.Serializer):
    token = serializers.CharField()


class SubscriberLinkOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsletterSubscriber
        fields = ("email", "status")
