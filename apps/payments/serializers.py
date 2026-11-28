from rest_framework import serializers

from apps.payments.constants import BillingAction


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
