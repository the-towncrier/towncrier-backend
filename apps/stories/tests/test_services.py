import json
import uuid

import pytest

from apps.stories import services
from apps.stories.exceptions import StoryGenerationFailedError
from apps.stories.models import UserStory
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

VALID_STORY = '{"title": "Festac", "chapters": [{"title": "One", "body": "Text"}]}'


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(services.time, "sleep", lambda _seconds: None)


@pytest.fixture
def gemini_calls(monkeypatch):
    """Queue of results for successive Gemini calls: a string is returned, an exception is raised."""
    queue, calls = [], []

    def fake_generate_text(**kwargs):
        calls.append(kwargs)
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(services.gemini, "generate_text", fake_generate_text)
    return queue, calls


@pytest.fixture
def groq_calls(monkeypatch):
    queue, calls = [], []

    def fake_chat_completion_text(**kwargs):
        calls.append(kwargs)
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(services.groq, "chat_completion_text", fake_chat_completion_text)
    return queue, calls


def test_analyze_topic_returns_parsed_analysis(gemini_calls):
    queue, calls = gemini_calls
    queue.append('```json\n{"isValid": true, "canonicalTitle": "Festac 77"}\n```')

    assert services.analyze_topic(topic="Festac") == {"isValid": True, "canonicalTitle": "Festac 77"}
    assert calls[0]["model"] == services.GEMINI_MODELS[0]
    assert calls[0]["temperature"] == 0.2
    assert calls[0]["prompt"].endswith('Prompt to analyze: "Festac"')


def test_retryable_status_is_retried_once_on_the_same_model(gemini_calls):
    queue, calls = gemini_calls
    queue.extend([IntegrationError(upstream_status=503), '{"isValid": true}'])

    assert services.analyze_topic(topic="Festac") == {"isValid": True}
    assert [call["model"] for call in calls] == [services.GEMINI_MODELS[0]] * 2


def test_failed_model_moves_on_to_the_next(gemini_calls):
    queue, calls = gemini_calls
    queue.extend([IntegrationError(upstream_status=400), "not json", '{"isValid": true}'])

    assert services.analyze_topic(topic="Festac") == {"isValid": True}
    assert [call["model"] for call in calls] == services.GEMINI_MODELS[:3]


def test_synthesis_skips_stories_without_title_or_chapters(gemini_calls):
    queue, calls = gemini_calls
    queue.extend(['{"title": "Festac", "chapters": []}', VALID_STORY])

    story = services.synthesize_story(topic="Festac", context_extract="Notes")

    assert story["title"] == "Festac"
    assert calls[0]["temperature"] == 0.65
    assert "Historical Notes & Records:\nNotes" in calls[0]["prompt"]


def test_synthesis_without_context_asks_for_research(gemini_calls):
    queue, calls = gemini_calls
    queue.append(VALID_STORY)

    services.synthesize_story(topic="Festac")

    assert "None provided. Research the authentic historical record." in calls[0]["prompt"]


def test_falls_over_to_groq_when_gemini_fails(gemini_calls, groq_calls):
    gemini_queue, _ = gemini_calls
    gemini_queue.extend([IntegrationError(upstream_status=400)] * len(services.GEMINI_MODELS))
    groq_queue, groq_requests = groq_calls
    groq_queue.extend([IntegrationError(upstream_status=500), '{"isValid": false}'])

    assert services.analyze_topic(topic="Festac") == {"isValid": False}
    assert [call["model"] for call in groq_requests] == services.GROQ_MODELS[:2]
    assert groq_requests[0]["system_prompt"] == services.prompts.TOPIC_ANALYSIS_INSTRUCTION


def test_raises_when_every_model_fails(gemini_calls, groq_calls, settings):
    gemini_queue, _ = gemini_calls
    gemini_queue.extend([IntegrationError(upstream_status=400)] * len(services.GEMINI_MODELS))
    groq_queue, _ = groq_calls
    groq_queue.extend([IntegrationError(upstream_status=400)] * len(services.GROQ_MODELS))

    with pytest.raises(StoryGenerationFailedError):
        services.synthesize_story(topic="Festac")


def test_groq_is_skipped_when_not_configured(gemini_calls, groq_calls, settings):
    settings.GROQ_API_KEY = ""
    gemini_queue, _ = gemini_calls
    gemini_queue.extend([IntegrationError(upstream_status=400)] * len(services.GEMINI_MODELS))
    _, groq_requests = groq_calls

    with pytest.raises(StoryGenerationFailedError):
        services.analyze_topic(topic="Festac")
    assert groq_requests == []


def test_missing_gemini_key_is_not_swallowed(settings):
    settings.GEMINI_API_KEY = ""

    with pytest.raises(IntegrationNotConfiguredError):
        services.analyze_topic(topic="Festac")


def test_search_story_images_cleans_the_query(monkeypatch):
    calls = []
    monkeypatch.setattr(services.unsplash, "search_photos", lambda **kwargs: calls.append(kwargs) or [{"id": "a"}])

    assert services.search_story_images(query="Fela's (Shrine)!", max_results=3) == [{"id": "a"}]
    assert calls == [{"query": "Fela s  Shrine", "per_page": 3}]


def test_social_preview_for_a_static_story():
    preview = services.build_social_preview(slug="festac-77")

    assert preview["title"].startswith("FESTAC")
    assert preview["image_url"] == "https://site.test/images/festac/festac-durbar-hero.jpg"
    assert preview["page_url"] == "https://site.test/story/festac-77"
    assert preview["og_type"] == "article"


@pytest.mark.django_db
def test_social_preview_for_a_user_story():
    UserStory.objects.create(
        author_id=uuid.uuid4(),
        title="Zuma Rock",
        prompt="Tell me about Zuma Rock",
        slug="zuma-rock",
        cover_image="/images/zuma.jpg",
        content={"story": {"hook": "A giant face in the stone."}},
        is_published=True,
    )

    preview = services.build_social_preview(slug="zuma-rock")

    assert preview["title"] == "Zuma Rock — Towncrier"
    assert preview["description"] == "A giant face in the stone."
    assert preview["image_url"] == "https://site.test/images/zuma.jpg"


@pytest.mark.django_db
def test_social_preview_defaults_when_story_is_unknown():
    preview = services.build_social_preview(slug="missing")

    assert preview["title"] == services.constants.DEFAULT_PREVIEW_TITLE
    assert preview["image_url"] == "https://site.test/og-preview.jpg"
    assert preview["page_url"] == "https://site.test/story/missing"


def test_social_preview_for_the_home_page():
    preview = services.build_social_preview(slug="")

    assert preview["page_url"] == "https://site.test/"
    assert preview["og_type"] == "website"


@pytest.mark.django_db
def test_sitemap_lists_static_routes_default_stories_and_published_user_stories():
    UserStory.objects.create(author_id=uuid.uuid4(), title="A", prompt="p", slug="published", is_published=True)
    UserStory.objects.create(
        author_id=uuid.uuid4(), title="B", prompt="p", slug="archived", is_published=True, is_archived=True
    )
    UserStory.objects.create(author_id=uuid.uuid4(), title="C", prompt="p", slug="draft")

    locations = [entry["loc"] for entry in services.build_sitemap_entries()]

    assert "https://site.test/" in locations
    assert "https://site.test/story/festac-77" in locations
    assert "https://site.test/story/published" in locations
    assert "https://site.test/story/archived" not in locations
    assert "https://site.test/story/draft" not in locations
    assert len(locations) == len(set(locations))


@pytest.mark.parametrize(
    "story",
    [
        {"title": "Festac", "chapters": [{"title": "One"}]},
        {"title": "Festac", "chapters": ["One"]},
        {"title": "Festac", "chapters": [{"title": "One", "body": "Text"}], "stats": [{"value": "1977"}]},
        {
            "title": "Festac",
            "chapters": [{"title": "One", "body": "Text"}],
            "quiz": [{"q": "Q", "options": ["a", "b"], "answer": 5}],
        },
        {
            "title": "Festac",
            "chapters": [{"title": "One", "body": "Text"}],
            "claims": [{"text": "T", "real": "maybe", "why": "W"}],
        },
    ],
    ids=[
        "chapter-without-body",
        "chapter-not-an-object",
        "stat-without-label",
        "quiz-answer-out-of-range",
        "claim-not-boolean",
    ],
)
def test_synthesis_rejects_stories_with_broken_shapes(gemini_calls, story):
    queue, calls = gemini_calls
    queue.extend([json.dumps(story), VALID_STORY])

    assert services.synthesize_story(topic="Festac")["title"] == "Festac"
    assert len(calls) == 2


def test_synthesis_accepts_a_complete_story(gemini_calls):
    queue, _ = gemini_calls
    complete = {
        "title": "Festac",
        "short": "Festac",
        "kicker": "Culture - Lagos",
        "hook": "A festival.",
        "summary": "A festival of Black art.",
        "year": 1977,
        "period": "1970s",
        "place": "Lagos, Nigeria",
        "chapters": [{"title": "One", "body": "Text"}],
        "quote": {"text": "Q", "by": "Someone", "note": "N"},
        "timeline": [{"year": "1977", "title": "Opens", "body": "It opens."}],
        "stats": [{"value": "60K", "label": "People"}],
        "people": [{"name": "A", "role": "Artist", "line": "A line."}],
        "facts": [{"hook": "H", "reveal": "R"}],
        "claims": [{"text": "T", "real": True, "why": "W"}],
        "takeaways": ["One"],
        "quiz": [{"q": "Q", "options": ["a", "b", "c"], "answer": 1, "why": "W"}],
        "imageSearchKeywords": ["Festac 77"],
        "hasJourney": False,
        "journeyStops": [],
        "hasContrast": False,
    }
    queue.append(json.dumps(complete))

    assert services.synthesize_story(topic="Festac") == complete


def test_a_topic_check_that_does_not_say_valid_or_not_fails_closed(gemini_calls, groq_calls):
    queue, _ = gemini_calls
    queue.extend(['{"reason": "unsure"}'] * len(services.GEMINI_MODELS))
    groq_queue, _ = groq_calls
    groq_queue.extend(['{"reason": "unsure"}'] * len(services.GROQ_MODELS))

    with pytest.raises(StoryGenerationFailedError):
        services.analyze_topic(topic="Festac")


def test_groq_output_is_checked_too(gemini_calls, groq_calls):
    gemini_queue, _ = gemini_calls
    gemini_queue.extend([IntegrationError(upstream_status=400)] * len(services.GEMINI_MODELS))
    groq_queue, _ = groq_calls
    groq_queue.extend(['{"title": "Festac", "chapters": []}', VALID_STORY])

    assert services.synthesize_story(topic="Festac")["title"] == "Festac"
