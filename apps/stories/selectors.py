from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from apps.stories.models import StoryGeneration, StoryUnlock, UserStory


def list_user_stories(*, viewer_id: str | None, is_admin: bool, author_id=None) -> QuerySet[UserStory]:
    stories = _visible_stories(viewer_id=viewer_id, is_admin=is_admin).order_by("-updated_at")
    if author_id:
        stories = stories.filter(author_id=author_id)
    return stories


def get_visible_user_story(*, slug: str, viewer_id: str | None, is_admin: bool) -> UserStory:
    stories = _visible_stories(viewer_id=viewer_id, is_admin=is_admin)
    if viewer_id:
        # A reader keeps what they paid for after it is unpublished or archived.
        stories |= UserStory.objects.filter(pk__in=StoryUnlock.objects.filter(user_id=viewer_id).values("story_id"))
    return get_object_or_404(stories, slug=slug)


def get_user_story(*, slug: str, for_update: bool = False) -> UserStory:
    stories = UserStory.objects.select_for_update() if for_update else UserStory.objects
    return get_object_or_404(stories, slug=slug)


def get_published_story_by_slug(*, slug: str) -> UserStory | None:
    return UserStory.objects.filter(slug=slug, is_published=True, is_archived=False).first()


def _visible_stories(*, viewer_id: str | None, is_admin: bool) -> QuerySet[UserStory]:
    if is_admin:
        return UserStory.objects.all()
    visible = Q(is_published=True) | Q(is_coming_soon=True, content__story__isEditorial=True)
    visible &= Q(is_archived=False)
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


def get_story_generation(*, generation_id, viewer_id: str, is_admin: bool) -> StoryGeneration:
    generations = StoryGeneration.objects.all() if is_admin else StoryGeneration.objects.filter(author_id=viewer_id)
    return get_object_or_404(generations.select_related("story"), id=generation_id)


def list_story_generations(*, author_id: str, limit: int) -> QuerySet[StoryGeneration]:
    return StoryGeneration.objects.filter(author_id=author_id).select_related("story").order_by("-created_at")[:limit]


def find_queued_story_generation_for_update(*, generation_id) -> StoryGeneration | None:
    return (
        StoryGeneration.objects.select_for_update(skip_locked=True)
        .filter(id=generation_id, status=StoryGeneration.Status.QUEUED)
        .first()
    )


def list_queued_story_generation_ids() -> list:
    return list(
        StoryGeneration.objects.filter(status=StoryGeneration.Status.QUEUED)
        .order_by("created_at")
        .values_list("id", flat=True)
    )


def list_stale_story_generation_ids(*, started_before, queued_before) -> list:
    return list(
        StoryGeneration.objects.filter(
            Q(status=StoryGeneration.Status.RUNNING, started_at__lt=started_before)
            | Q(status=StoryGeneration.Status.QUEUED, created_at__lt=queued_before)
        ).values_list("id", flat=True)
    )


def story_slug_exists(*, slug: str) -> bool:
    return UserStory.objects.filter(slug=slug).exists()
