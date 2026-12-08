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
    token_balance = serializers.IntegerField(allow_null=True)


class StoryUnlockOutputSerializer(serializers.Serializer):
    unlocked = serializers.BooleanField()
    token_balance = serializers.IntegerField(allow_null=True)


class StoryUnlockListOutputSerializer(serializers.Serializer):
    slugs = serializers.ListField(child=serializers.CharField())


class StoryImageSearchInputSerializer(serializers.Serializer):
    query = serializers.CharField()
    max_results = serializers.IntegerField(min_value=1, max_value=30, default=4)


class StoryImageSearchOutputSerializer(serializers.Serializer):
    results = serializers.ListField(child=serializers.JSONField())


class SocialPreviewInputSerializer(serializers.Serializer):
    slug = serializers.CharField(required=False, allow_blank=True, default="")


class GeneratedChapterSerializer(serializers.Serializer):
    title = serializers.CharField()
    body = serializers.CharField()


class GeneratedQuoteSerializer(serializers.Serializer):
    text = serializers.CharField()
    by = serializers.CharField()
    note = serializers.CharField(required=False, allow_blank=True)


class GeneratedTimelineItemSerializer(serializers.Serializer):
    year = serializers.CharField()
    title = serializers.CharField()
    body = serializers.CharField()


class GeneratedStatSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class GeneratedPersonSerializer(serializers.Serializer):
    name = serializers.CharField()
    role = serializers.CharField()
    line = serializers.CharField()


class GeneratedFactSerializer(serializers.Serializer):
    hook = serializers.CharField()
    reveal = serializers.CharField()


class GeneratedClaimSerializer(serializers.Serializer):
    text = serializers.CharField()
    real = serializers.BooleanField()
    why = serializers.CharField()


class GeneratedQuizQuestionSerializer(serializers.Serializer):
    q = serializers.CharField()
    options = serializers.ListField(child=serializers.CharField(), min_length=2)
    answer = serializers.IntegerField(min_value=0)
    why = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["answer"] >= len(attrs["options"]):
            raise serializers.ValidationError({"answer": ["The answer must be one of the options."]})
        return attrs


class GeneratedJourneyStopSerializer(serializers.Serializer):
    name = serializers.CharField()
    note = serializers.CharField(required=False, allow_blank=True)
    x = serializers.FloatField(required=False)
    y = serializers.FloatField(required=False)


class GeneratedStorySerializer(serializers.Serializer):
    """The shape the model must return. Sections may be missing, but a section that is there must be well formed."""

    title = serializers.CharField()
    chapters = GeneratedChapterSerializer(many=True, allow_empty=False)
    quote = GeneratedQuoteSerializer(required=False)
    timeline = GeneratedTimelineItemSerializer(many=True, required=False)
    stats = GeneratedStatSerializer(many=True, required=False)
    people = GeneratedPersonSerializer(many=True, required=False)
    facts = GeneratedFactSerializer(many=True, required=False)
    claims = GeneratedClaimSerializer(many=True, required=False)
    takeaways = serializers.ListField(child=serializers.CharField(), required=False)
    quiz = GeneratedQuizQuestionSerializer(many=True, required=False)
    imageSearchKeywords = serializers.ListField(child=serializers.CharField(), required=False)  # noqa: N815
    hasJourney = serializers.BooleanField(required=False)  # noqa: N815
    journeyStops = GeneratedJourneyStopSerializer(many=True, required=False)  # noqa: N815
    hasContrast = serializers.BooleanField(required=False)  # noqa: N815
