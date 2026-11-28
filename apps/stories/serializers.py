from rest_framework import serializers

from apps.stories.models import UserStory


class UserStoryInputSerializer(serializers.ModelSerializer):
    author_id = serializers.UUIDField(required=False, allow_null=True)

    class Meta:
        model = UserStory
        fields = (
            "author_id",
            "author_name",
            "author_avatar",
            "title",
            "prompt",
            "content",
            "cover_image",
            "is_published",
            "is_archived",
        )


class UserStoryStatusInputSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["draft", "published"])


class UserStoryListInputSerializer(serializers.Serializer):
    author_id = serializers.UUIDField(required=False)


class UserStoryOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserStory
        fields = (
            "id",
            "slug",
            "author_id",
            "author_name",
            "author_avatar",
            "title",
            "prompt",
            "content",
            "cover_image",
            "is_published",
            "is_archived",
            "views",
            "created_at",
            "updated_at",
        )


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
