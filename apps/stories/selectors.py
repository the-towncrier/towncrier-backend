from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.stories.models import UserStory


def list_user_stories(*, author_id=None) -> QuerySet[UserStory]:
    stories = UserStory.objects.order_by("-updated_at")
    if author_id:
        stories = stories.filter(author_id=author_id)
    return stories


def get_user_story(*, slug: str) -> UserStory:
    return get_object_or_404(UserStory, slug=slug)


def get_story_by_slug(*, slug: str) -> UserStory | None:
    return UserStory.objects.filter(slug=slug).first()


def list_published_story_slugs() -> list[str]:
    return list(
        UserStory.objects.filter(is_published=True, is_archived=False, slug__isnull=False)
        .order_by("created_at")
        .values_list("slug", flat=True)
    )
