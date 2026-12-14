import uuid

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.models import UserProfile
from apps.stories.models import StoryGeneration, StoryUnlock, UserStory, default_slug


def test_default_slug_replaces_non_alphanumerics_and_appends_id_prefix():
    story_id = uuid.UUID("12345678-aaaa-bbbb-cccc-1234567890ab")

    assert default_slug("Fela & the Shrine!", story_id) == "fela---the-shrine--12345678"


@pytest.mark.django_db
def test_save_generates_slug_when_missing():
    story = UserStory.objects.create(author_id=uuid.uuid4(), title="Lagos 1977", prompt="p")

    assert story.slug == f"lagos-1977-{str(story.id)[:8]}"


@pytest.mark.django_db
def test_save_keeps_explicit_slug():
    story = UserStory.objects.create(author_id=uuid.uuid4(), title="Lagos 1977", prompt="p", slug="custom")

    assert story.slug == "custom"


@pytest.mark.django_db
def test_save_refreshes_updated_at():
    story = UserStory.objects.create(author_id=uuid.uuid4(), title="Lagos 1977", prompt="p")
    first_updated_at = story.updated_at

    story.title = "Lagos 1978"
    story.save(update_fields=["title"])
    story.refresh_from_db()

    assert story.updated_at > first_updated_at


def test_a_story_can_be_unlocked_by_a_reader_only_once(db):
    reader = UserProfile.objects.create(id=uuid.uuid4(), email="a@b.co")
    story = UserStory.objects.create(author_id=uuid.uuid4(), title="Zuma", prompt="Zuma")
    StoryUnlock.objects.create(user=reader, story=story)

    with pytest.raises(IntegrityError), transaction.atomic():
        StoryUnlock.objects.create(user=reader, story=story)


def test_a_reader_can_have_only_one_story_job_in_progress(db):
    author_id = uuid.uuid4()
    StoryGeneration.objects.create(author_id=author_id, author_email="a@b.co", topic="Festac")

    with pytest.raises(IntegrityError), transaction.atomic():
        StoryGeneration.objects.create(
            author_id=author_id, author_email="a@b.co", topic="Zuma", status=StoryGeneration.Status.RUNNING
        )


def test_finished_story_jobs_do_not_block_a_new_one(db):
    author_id = uuid.uuid4()
    StoryGeneration.objects.create(
        author_id=author_id, author_email="a@b.co", topic="Festac", status=StoryGeneration.Status.FAILED
    )

    StoryGeneration.objects.create(author_id=author_id, author_email="a@b.co", topic="Zuma")

    assert StoryGeneration.objects.filter(author_id=author_id).count() == 2


def test_story_job_status_is_checked_by_the_database(db):
    with pytest.raises(IntegrityError), transaction.atomic():
        StoryGeneration.objects.create(author_id=uuid.uuid4(), author_email="a@b.co", topic="Festac", status="done")
