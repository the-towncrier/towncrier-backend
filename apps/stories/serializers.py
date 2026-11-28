from rest_framework import serializers


class TopicAnalysisInputSerializer(serializers.Serializer):
    topic = serializers.CharField()


class TopicAnalysisOutputSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    analysis = serializers.JSONField()


class StorySynthesisInputSerializer(serializers.Serializer):
    topic = serializers.CharField()
    context_extract = serializers.CharField(required=False, allow_blank=True, default="")


class StorySynthesisOutputSerializer(serializers.Serializer):
    success = serializers.BooleanField()
    story = serializers.JSONField()


class StoryImageSearchInputSerializer(serializers.Serializer):
    query = serializers.CharField()
    max_results = serializers.IntegerField(min_value=1, max_value=30, default=4)


class StoryImageSearchOutputSerializer(serializers.Serializer):
    results = serializers.ListField(child=serializers.JSONField())


class SocialPreviewInputSerializer(serializers.Serializer):
    slug = serializers.CharField(required=False, allow_blank=True, default="")
