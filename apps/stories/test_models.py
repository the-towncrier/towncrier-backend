import uuid

import pytest

from .models import UserStory, default_slug


def test_default_slug_matches_old_trigger():
    story_id = uuid.UUID("12345678-aaaa-bbbb-cccc-1234567890ab")
    assert default_slug("Fela & the Shrine!", story_id) == "fela---the-shrine--12345678"


@pytest.mark.django_db
def test_save_fills_slug_and_keeps_explicit_one():
    auto = UserStory.objects.create(author_id=uuid.uuid4(), title="Lagos 1977", prompt="p")
    assert auto.slug == f"lagos-1977-{str(auto.id)[:8]}"
    given = UserStory.objects.create(author_id=uuid.uuid4(), title="X", prompt="p", slug="custom")
    assert given.slug == "custom"
