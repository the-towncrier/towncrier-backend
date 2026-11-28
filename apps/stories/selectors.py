from apps.stories.models import UserStory


def get_story_by_slug(*, slug: str) -> UserStory | None:
    return UserStory.objects.filter(slug=slug).first()


def list_published_story_slugs() -> list[str]:
    return list(
        UserStory.objects.filter(is_published=True, is_archived=False, slug__isnull=False)
        .order_by("created_at")
        .values_list("slug", flat=True)
    )
