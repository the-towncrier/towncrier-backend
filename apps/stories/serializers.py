from rest_framework import serializers

from apps.stories.models import UserStory


class UserStoryInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserStory
        fields = (
            "author_name",
            "author_avatar",
            "title",
            "prompt",
            "content",
            "cover_image",
            "is_published",
            "is_archived",
        )


class StoryNewsletterInputSerializer(serializers.Serializer):
    subject = serializers.CharField()
    html = serializers.CharField()
    template_id = serializers.CharField(required=False, default="custom")
    template_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class UserStoryStatusInputSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["draft", "published"])
    newsletter = StoryNewsletterInputSerializer(required=False)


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
            "newsletter_sent_at",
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
