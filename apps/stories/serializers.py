from rest_framework import serializers

from apps.stories import constants
from apps.stories.models import StoryGeneration, UserStory, is_editorial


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
            "is_coming_soon",
            "is_archived",
        )


class StoryNewsletterInputSerializer(serializers.Serializer):
    subject = serializers.CharField()
    html = serializers.CharField()
    template_id = serializers.CharField(required=False, default="custom")
    template_name = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class UserStoryStatusInputSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["draft", "coming-soon", "published"])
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
            "is_coming_soon",
            "is_archived",
            "views",
            "newsletter_sent_at",
            "created_at",
            "updated_at",
        )

    def to_representation(self, story):
        data = super().to_representation(story)
        viewer = self.context.get("viewer")
        unlocked = self.context.get("unlocked_slugs", ())
        if viewer and not _can_read_in_full(story=story, viewer=viewer, unlocked=unlocked):
            meta = story.content.get("story") if isinstance(story.content, dict) else None
            teaser = {key: meta[key] for key in constants.COMING_SOON_TEASER_FIELDS if key in (meta or {})}
            if story.is_published:
                # Chapter titles are part of what a reader pays to unlock.
                teaser.pop("chapters", None)
            data["prompt"] = ""
            data["content"] = {"story": teaser} if teaser else {}
        return data


def _can_read_in_full(*, story, viewer, unlocked) -> bool:
    if viewer["is_admin"] or str(story.author_id) == str(viewer["viewer_id"]):
        return True
    return story.slug in unlocked or (story.is_published and is_editorial(story.content))


class StoryUnlockOutputSerializer(serializers.Serializer):
    unlocked = serializers.BooleanField()
    token_balance = serializers.IntegerField(allow_null=True)


class StoryUnlockListOutputSerializer(serializers.Serializer):
    slugs = serializers.ListField(child=serializers.CharField())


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


class GeneratedTermSerializer(serializers.Serializer):
    term = serializers.CharField()
    meaning = serializers.CharField()


class GeneratedLegacySerializer(serializers.Serializer):
    title = serializers.CharField()
    body = serializers.CharField()
    when = serializers.CharField(required=False, allow_blank=True)


class GeneratedJourneyStopSerializer(serializers.Serializer):
    name = serializers.CharField()
    note = serializers.CharField(required=False, allow_blank=True)
    x = serializers.FloatField(required=False)
    y = serializers.FloatField(required=False)


class GeneratedStorySerializer(serializers.Serializer):
    """The shape the model must return. Optional sections may be missing, but one that is there must be well formed."""

    title = serializers.CharField()
    hook = serializers.CharField()
    summary = serializers.CharField()
    body = serializers.ListField(child=serializers.CharField(), min_length=2)
    chapters = GeneratedChapterSerializer(many=True, allow_empty=False)
    quote = GeneratedQuoteSerializer(required=False)
    timeline = GeneratedTimelineItemSerializer(many=True, required=False)
    stats = GeneratedStatSerializer(many=True, required=False)
    people = GeneratedPersonSerializer(many=True, required=False)
    facts = GeneratedFactSerializer(many=True, required=False)
    claims = GeneratedClaimSerializer(many=True, required=False)
    takeaways = serializers.ListField(child=serializers.CharField(), required=False)
    terms = GeneratedTermSerializer(many=True, required=False)
    legacy = GeneratedLegacySerializer(many=True, required=False)
    mediaTranscript = serializers.ListField(child=serializers.CharField(), required=False)  # noqa: N815
    quiz = GeneratedQuizQuestionSerializer(many=True, required=False)
    imageSearchKeywords = serializers.ListField(child=serializers.CharField(), required=False)  # noqa: N815
    hasJourney = serializers.BooleanField(required=False)  # noqa: N815
    journeyStops = GeneratedJourneyStopSerializer(many=True, required=False)  # noqa: N815
    hasContrast = serializers.BooleanField(required=False)  # noqa: N815


class StoryGenerationInputSerializer(serializers.Serializer):
    topic = serializers.CharField(max_length=200)
    era = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    tone = serializers.ChoiceField(choices=StoryGeneration.Tone.choices, default=StoryGeneration.Tone.DRAMATIC)
    region = serializers.ChoiceField(choices=StoryGeneration.Region.choices, default=StoryGeneration.Region.NIGERIA)
    editorial = serializers.BooleanField(default=False)
    target_slug = serializers.CharField(required=False, allow_blank=True, default="")
    story_request_id = serializers.UUIDField(required=False, allow_null=True, default=None)


class StoryGenerationOutputSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    status = serializers.CharField()
    step = serializers.IntegerField()
    topic = serializers.CharField()
    era = serializers.CharField()
    tone = serializers.CharField()
    region = serializers.CharField()
    editorial = serializers.BooleanField()
    failure_reason = serializers.CharField()
    suggestions = serializers.ListField(child=serializers.CharField())
    story_slug = serializers.CharField(source="story.slug", allow_null=True, default=None)
    created_at = serializers.DateTimeField()
    finished_at = serializers.DateTimeField(allow_null=True)


class StoryGenerationTaskInputSerializer(serializers.Serializer):
    generation_id = serializers.UUIDField()


class MediaUploadInputSerializer(serializers.Serializer):
    content_type = serializers.ChoiceField(choices=list(constants.MEDIA_UPLOAD_TYPES))
    size = serializers.IntegerField(min_value=1)

    def validate(self, attrs):
        limit = constants.MEDIA_UPLOAD_TYPES[attrs["content_type"]][2]
        if attrs["size"] > limit:
            raise serializers.ValidationError({"size": f"The file must be {limit // constants.MB} MB or smaller."})
        return attrs


class MediaUploadOutputSerializer(serializers.Serializer):
    upload_url = serializers.URLField()
    headers = serializers.DictField(child=serializers.CharField())
    path = serializers.CharField()
