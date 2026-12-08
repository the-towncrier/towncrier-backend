from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.stories.models import StoryUnlock, UserStory


def list_user_stories(*, viewer_id: str | None, is_admin: bool, author_id=None) -> QuerySet[UserStory]:
    stories = _visible_stories(viewer_id=viewer_id, is_admin=is_admin).order_by("-updated_at")
    if author_id:
        stories = stories.filter(author_id=author_id)
    return stories


def get_visible_user_story(*, slug: str, viewer_id: str | None, is_admin: bool) -> UserStory:
    return get_object_or_404(_visible_stories(viewer_id=viewer_id, is_admin=is_admin), slug=slug)


def get_user_story(*, slug: str, for_update: bool = False) -> UserStory:
    stories = UserStory.objects.select_for_update() if for_update else UserStory.objects
    return get_object_or_404(stories, slug=slug)


def get_published_story_by_slug(*, slug: str) -> UserStory | None:
    return UserStory.objects.filter(slug=slug, is_published=True, is_archived=False).first()


def _visible_stories(*, viewer_id: str | None, is_admin: bool) -> QuerySet[UserStory]:
    if is_admin:
        return UserStory.objects.all()
    # Editorial rows carry "coming soon" and unpublish overrides that every visitor needs.
    visible = Q(is_published=True) | Q(content__story__isEditorial=True)
    if viewer_id:
        visible |= Q(author_id=viewer_id)
    return UserStory.objects.filter(visible)


def get_story_by_slug(*, slug: str) -> UserStory | None:
    return UserStory.objects.filter(slug=slug).first()


def list_published_story_slugs() -> list[str]:
    return list(
        UserStory.objects.filter(is_published=True, is_archived=False, slug__isnull=False)
        .order_by("created_at")
        .values_list("slug", flat=True)
    )


def list_unlocked_slugs(*, user_id) -> list[str]:
    return list(StoryUnlock.objects.filter(user_id=user_id).values_list("story__slug", flat=True))
