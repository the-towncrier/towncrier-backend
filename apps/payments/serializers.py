from rest_framework import serializers

from apps.payments.constants import MIN_DONATION, MIN_STORY_REQUEST_FEE, BillingAction, TokenPack
from apps.payments.models import Donation, DonationSubscription, Payment, StoryRequest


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


class SubscriptionTaskInputSerializer(serializers.Serializer):
    subscription_id = serializers.UUIDField()


class TokenPackPriceSerializer(serializers.Serializer):
    id = serializers.ChoiceField(choices=TokenPack.choices)
    label = serializers.CharField()
    tokens = serializers.IntegerField()
    price = serializers.IntegerField()


class PriceListOutputSerializer(serializers.Serializer):
    token_packs = TokenPackPriceSerializer(many=True)
    min_donation = serializers.IntegerField()
    min_story_request_fee = serializers.IntegerField()


class CheckoutInputSerializer(serializers.Serializer):
    REQUIRED_FIELDS = {
        Payment.Kind.TOKENS: ("pack",),
        Payment.Kind.DONATION: ("email", "amount"),
        Payment.Kind.STORY_REQUEST: ("email", "amount", "topic"),
    }
    MINIMUMS = {Payment.Kind.DONATION: MIN_DONATION, Payment.Kind.STORY_REQUEST: MIN_STORY_REQUEST_FEE}

    kind = serializers.ChoiceField(choices=Payment.Kind.choices)
    pack = serializers.ChoiceField(choices=TokenPack.choices, required=False)
    email = serializers.EmailField(required=False)
    amount = serializers.IntegerField(required=False)
    frequency = serializers.ChoiceField(
        choices=Donation.Frequency.choices, required=False, default=Donation.Frequency.ONCE
    )
    is_anonymous = serializers.BooleanField(required=False, default=False)
    topic = serializers.CharField(required=False)
    why = serializers.CharField(required=False, allow_blank=True)
    category = serializers.ChoiceField(
        choices=StoryRequest.Category.choices, required=False, default=StoryRequest.Category.GENERAL
    )

    def validate(self, attrs):
        missing = {
            name: ["This field is required."] for name in self.REQUIRED_FIELDS[attrs["kind"]] if name not in attrs
        }
        if missing:
            raise serializers.ValidationError(missing)
        minimum = self.MINIMUMS.get(attrs["kind"])
        if minimum and attrs["amount"] < minimum:
            raise serializers.ValidationError({"amount": [f"The minimum is {minimum}."]})
        return attrs


class CheckoutOutputSerializer(serializers.ModelSerializer):
    plan_code = serializers.CharField(source="subscription.paystack_plan_code", default=None, read_only=True)

    class Meta:
        model = Payment
        fields = ("reference", "amount", "email", "plan_code")


class PaymentStatusOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("reference", "status")


class CancelSubscriptionInputSerializer(serializers.Serializer):
    token = serializers.CharField()


class CancelSubscriptionOutputSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=DonationSubscription.Status.choices)
