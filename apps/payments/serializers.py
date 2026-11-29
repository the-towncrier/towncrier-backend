from rest_framework import serializers

from apps.payments.constants import BillingAction
from apps.payments.models import Donation, StoryRequest


class StoryRequestInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoryRequest
        fields = ("topic", "why", "category", "email", "votes", "fee_amount", "payment_ref", "status")


class StoryRequestStatusInputSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=StoryRequest.Status.choices)


class StoryRequestOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoryRequest
        fields = (
            "id",
            "topic",
            "why",
            "category",
            "email",
            "votes",
            "fee_amount",
            "payment_ref",
            "status",
            "created_at",
        )


class PublicStoryRequestOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoryRequest
        fields = ("id", "topic", "category", "votes", "status", "created_at")


class DonationInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Donation
        fields = ("email", "is_anonymous", "amount", "frequency", "status", "payment_ref")


class DonationStatusInputSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Donation.Status.choices)


class DonationOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Donation
        fields = ("id", "email", "is_anonymous", "amount", "frequency", "status", "payment_ref", "created_at")


class BillingActionInputSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=BillingAction.choices, default=BillingAction.REFUND)
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    amount = serializers.DecimalField(max_digits=14, decimal_places=3, required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default="")


class BillingActionOutputSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    gateway = serializers.CharField()
    message = serializers.CharField()
    data = serializers.JSONField(required=False)
