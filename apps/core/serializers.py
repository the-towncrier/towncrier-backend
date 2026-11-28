from rest_framework import serializers


class HealthOutputSerializer(serializers.Serializer):
    status = serializers.CharField()
