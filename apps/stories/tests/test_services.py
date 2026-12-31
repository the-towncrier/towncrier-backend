import json
import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.exceptions import InsufficientTokensError
from apps.accounts.models import Admin, UserProfile
from apps.core.authentication import NeonUser
from apps.payments.models import StoryRequest
from apps.stories import services
from apps.stories.exceptions import StoryForbiddenError, StoryGenerationFailedError, StoryGenerationInProgressError
from apps.stories.models import StoryGeneration, UserStory
from conftest import ADMIN_EMAIL, ADMIN_ID, READER_ID
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

STORY_BASICS = {"hook": "A festival.", "summary": "A festival of Black art.", "body": ["One.", "Two."]}
VALID_STORY = json.dumps({"title": "Festac", "chapters": [{"title": "One", "body": "Text"}], **STORY_BASICS})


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
    queue.extend([json.dumps({"title": "Festac", "chapters": [], **STORY_BASICS}), VALID_STORY])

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
        {"title": "Festac", "chapters": [{"title": "One", "body": "Text"}], "body": ["Only one."]},
        {"title": "Festac", "chapters": [{"title": "One", "body": "Text"}], "hook": ""},
        {"title": "Festac", "chapters": [{"title": "One", "body": "Text"}], "terms": [{"term": "Durbar"}]},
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
        "one-paragraph-body",
        "empty-hook",
        "term-without-meaning",
        "quiz-answer-out-of-range",
        "claim-not-boolean",
    ],
)
def test_synthesis_rejects_stories_with_broken_shapes(gemini_calls, story):
    queue, calls = gemini_calls
    queue.extend([json.dumps({**STORY_BASICS, **story}), VALID_STORY])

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
        "body": ["One.", "Two."],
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
        "terms": [{"term": "Durbar", "meaning": "A royal parade."}],
        "legacy": [{"title": "Still held", "body": "It still runs.", "when": "Today"}],
        "mediaTranscript": ["One.", "Two."],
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
    groq_queue.extend([json.dumps({"title": "Festac", "chapters": [], **STORY_BASICS}), VALID_STORY])

    assert services.synthesize_story(topic="Festac")["title"] == "Festac"


READER = NeonUser(id=READER_ID, email="reader@example.com", name="Ada", claims={"emailVerified": True})
EDITOR = NeonUser(id=ADMIN_ID, email=ADMIN_EMAIL, name="Editor", claims={"emailVerified": True})

ANALYSIS = {
    "isValid": True,
    "canonicalTitle": "FESTAC 77",
    "archetype": "cultural_renaissance",
    "subjectContext": "A festival of Black art in Lagos.",
    "imageSearchKeywords": ["National Theatre Lagos"],
}
WRITTEN = {
    "title": "FESTAC 77",
    "short": "Festac",
    "kicker": "Culture · 1977",
    "hook": "Lagos threw a party for the Black world.",
    "summary": "In 1977 Lagos hosted the Second World Black and African Festival of Arts and Culture.",
    "year": "1977",
    "period": "1970s",
    "place": "Lagos, Nigeria",
    "body": ["Lagos opened its doors.", "Artists came from 56 countries.", "The festival still echoes."],
    "chapters": [
        {"title": "The Call", "body": "Invitations went out."},
        {"title": "The Stage", "body": "The National Theatre opened."},
        {"title": "The Echo", "body": "It is still remembered."},
    ],
    "timeline": [
        {"year": "1966", "title": "Dakar", "body": "The first festival."},
        {"year": "1977", "title": "Lagos", "body": "The second festival."},
        {"year": "Today", "title": "Memory", "body": "Still studied."},
    ],
    "terms": [{"term": "Durbar", "meaning": "A royal parade."}, {"term": "FESTAC", "meaning": "The festival."}],
    "people": [{"name": "Olusegun Obasanjo", "role": "Head of state", "line": "He opened the festival."}],
    "imageSearchKeywords": ["FESTAC 1977"],
    "hasJourney": False,
    "hasContrast": False,
}


def commons_file(name: str, *, width: int = 2000, mime: str = "image/jpeg", license_name: str = "CC BY-SA 4.0"):
    meta = {"Artist": {"value": "<a href='//x'>Ola</a>"}, "ImageDescription": {"value": f"<p>{name}</p>"}}
    if license_name:
        meta["LicenseShortName"] = {"value": license_name}
    return {
        "title": f"File:{name}.jpg",
        "imageinfo": [
            {
                "url": f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{name}.jpg",
                "thumburl": f"https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/{name}.jpg/1600px-{name}.jpg",
                "descriptionurl": f"https://commons.wikimedia.org/wiki/File:{name}.jpg",
                "width": width,
                "mime": mime,
                "extmetadata": meta,
            }
        ],
    }


@pytest.fixture
def reader_profile(db):
    return UserProfile.objects.create(id=READER_ID, email="reader@example.com", name="Ada", token_balance=2)


@pytest.fixture
def editor(db):
    Admin.objects.create(email=ADMIN_EMAIL, name="Editor", role=Admin.Role.ADMIN)
    return EDITOR


@pytest.fixture
def research(monkeypatch):
    """Fake Wikipedia, Wikimedia Commons, Openverse and Unsplash; tests change the dict to change the world."""
    world = {
        "summaries": {
            "FESTAC 77": {
                "title": "FESTAC 77",
                "extract": "FESTAC 77 was a festival held in Lagos in 1977.",
                "originalimage": {"source": "https://upload.wikimedia.org/wikipedia/commons/1/1a/Festac_stage.jpg"},
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/FESTAC_77"}},
            },
            "Olusegun Obasanjo": {
                "title": "Olusegun Obasanjo",
                "originalimage": {"source": "https://upload.wikimedia.org/wikipedia/commons/2/2b/Obasanjo.jpg"},
            },
        },
        "commons": {"FESTAC 77": [commons_file("Festac_crowd"), commons_file("Festac_poster")]},
        "openverse": {
            "National Theatre Lagos": [
                {
                    "url": "https://live.staticflickr.com/1/theatre.jpg",
                    "title": "National Theatre, Lagos",
                    "creator": "Kemi",
                    "license": "by",
                    "license_version": "2.0",
                    "license_url": "https://creativecommons.org/licenses/by/2.0/",
                    "source": "flickr",
                    "foreign_landing_url": "https://www.flickr.com/photos/1",
                    "filetype": "jpg",
                    "width": 1200,
                }
            ]
        },
        "europeana": {},
        "unsplash": [],
        "searches": [],
    }
    monkeypatch.setattr(services.wikipedia, "page_summary", lambda *, title: world["summaries"].get(title))
    monkeypatch.setattr(services.wikipedia, "search_pages", lambda *, query, limit: [])

    def search_commons(*, query, limit):
        world["searches"].append(("commons", query))
        return world["commons"].get(query, [])

    def search_openverse(*, query, page_size):
        world["searches"].append(("openverse", query))
        return world["openverse"].get(query, [])

    monkeypatch.setattr(services.wikipedia, "search_commons_images", search_commons)

    def search_europeana(*, query, rows):
        world["searches"].append(("europeana", query))
        return world["europeana"].get(query, [])

    monkeypatch.setattr(services.openverse, "search_images", search_openverse)
    monkeypatch.setattr(services.europeana, "search_images", search_europeana)
    monkeypatch.setattr(services.unsplash, "search_photos", lambda *, query, per_page: world["unsplash"])
    return world


def queued_job(user=READER, **fields) -> StoryGeneration:
    return services.start_story_generation(user=user, topic="Festac", **fields)


def run(generation: StoryGeneration) -> StoryGeneration:
    services.run_story_generation(generation_id=generation.id)
    generation.refresh_from_db()
    return generation


def test_starting_a_story_job_takes_one_token(reader_profile, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        generation = queued_job(era="1970s", tone="solemn", region="Global")

    reader_profile.refresh_from_db()
    assert reader_profile.token_balance == 1
    assert generation.status == StoryGeneration.Status.QUEUED
    assert generation.charged is True
    assert (generation.topic, generation.era, generation.tone, generation.region) == (
        "Festac",
        "1970s",
        "solemn",
        "Global",
    )
    assert generation.author_email == "reader@example.com"


def test_a_reader_without_tokens_cannot_start_a_job(reader_profile):
    reader_profile.token_balance = 0
    reader_profile.save()

    with pytest.raises(InsufficientTokensError):
        queued_job()

    assert not StoryGeneration.objects.exists()


def test_a_second_job_while_one_is_running_is_refused_and_costs_nothing(reader_profile):
    queued_job()

    with pytest.raises(StoryGenerationInProgressError):
        queued_job()

    reader_profile.refresh_from_db()
    assert reader_profile.token_balance == 1


def test_admins_write_for_free(editor):
    generation = queued_job(user=EDITOR)

    assert generation.charged is False


def test_readers_cannot_start_editorial_jobs(reader_profile):
    with pytest.raises(StoryForbiddenError):
        queued_job(editorial=True)


def test_a_job_is_queued_on_cloud_tasks_when_configured(
    reader_profile, cloud_tasks, monkeypatch, django_capture_on_commit_callbacks
):
    queued = []
    monkeypatch.setattr(services.cloud_tasks, "enqueue_http_task", lambda **task: queued.append(task))

    with django_capture_on_commit_callbacks(execute=True):
        generation = queued_job()

    assert queued == [
        {
            "path": "/api/tasks/run-story-generation/",
            "payload": {"generation_id": str(generation.id)},
            "name": f"story-generation-{generation.id}",
        }
    ]


def test_a_finished_job_saves_a_draft_story_from_real_material(reader_profile, research, gemini_calls, sent_emails):
    queue, calls = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    generation = run(queued_job())

    assert generation.status == StoryGeneration.Status.SUCCEEDED
    assert generation.step == services.STEP_LAYING_OUT
    story = generation.story
    assert story.is_published is False
    assert story.is_coming_soon is False
    assert story.prompt == "Festac"
    assert story.title == "FESTAC 77"
    meta = story.content["story"]
    ai_story = meta["aiStoryData"]
    assert "FESTAC 77 was a festival held in Lagos in 1977." in calls[1]["prompt"]
    assert ai_story["image"] == "https://upload.wikimedia.org/wikipedia/commons/1/1a/Festac_stage.jpg"
    assert [photo["credit"]["source"] for photo in ai_story["photos"]] == [
        "Wikimedia Commons",
        "Wikimedia Commons",
        "Flickr",
        "Wikimedia Commons",
    ]
    assert ai_story["photos"][1]["credit"] == {
        "creator": "Ola",
        "license": "CC BY-SA 4.0",
        "licenseUrl": "",
        "source": "Wikimedia Commons",
        "sourceUrl": "https://commons.wikimedia.org/wiki/File:Festac_crowd.jpg",
    }
    assert ai_story["photos"][2]["credit"]["license"] == "CC BY 2.0"
    assert ai_story["people"][0]["image"] == "https://upload.wikimedia.org/wikipedia/commons/2/2b/Obasanjo.jpg"
    assert ai_story["sources"][0] == "Wikipedia: FESTAC 77 (https://en.wikipedia.org/wiki/FESTAC_77)"
    assert meta["templatePlan"]["archetype"] == "cultural_renaissance"
    assert meta["templatePlan"]["sequence"] == [
        "hero",
        "media",
        "chapter",
        "prose",
        "gallery",
        "timeline",
        "glossary",
        "ending",
    ]
    assert meta["year"] == 1977
    assert meta["isUserStory"] is True
    assert story.content["script"] is None
    assert [email["subject"] for email in sent_emails()] == ["Your story is ready. Hot off the drum."]
    reader_profile.refresh_from_db()
    assert reader_profile.token_balance == 1


def test_research_falls_back_to_what_the_reader_typed(reader_profile, research, gemini_calls):
    research["summaries"]["Festac"] = research["summaries"].pop("FESTAC 77")
    queue, calls = gemini_calls
    queue.extend(
        [json.dumps({**ANALYSIS, "canonicalTitle": "FESTAC 77: Pan-African Renaissance"}), json.dumps(WRITTEN)]
    )

    run(queued_job())

    assert "FESTAC 77 was a festival held in Lagos in 1977." in calls[1]["prompt"]


def test_sections_without_material_are_left_out_not_invented(reader_profile, research, gemini_calls):
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps({**WRITTEN, "timeline": [], "terms": [], "people": []})])

    ai_story = run(queued_job()).story.content["story"]["aiStoryData"]

    for key in ("quote", "stats", "facts", "claims", "quiz", "people", "timeline", "terms", "compare", "places"):
        assert key not in ai_story


def test_a_story_without_any_photo_keeps_an_empty_cover(reader_profile, research, gemini_calls):
    research["summaries"]["FESTAC 77"].pop("originalimage")
    research["commons"] = {}
    research["openverse"] = {}
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    story = run(queued_job()).story

    assert story.cover_image is None
    assert story.content["story"]["aiStoryData"]["photos"] == []
    assert "gallery" not in story.content["story"]["templatePlan"]["sequence"]


def test_photos_that_are_small_unlicensed_drawings_or_fair_use_are_skipped(reader_profile, research, gemini_calls):
    research["summaries"]["FESTAC 77"]["originalimage"] = {
        "source": "https://upload.wikimedia.org/wikipedia/en/3/3c/Festac_logo.png"
    }
    research["commons"] = {
        "FESTAC 77": [
            commons_file("Small", width=300),
            commons_file("Unlicensed", license_name=""),
            commons_file("Drawing", mime="image/svg+xml"),
            commons_file("Kept"),
        ]
    }
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    photos = run(queued_job()).story.content["story"]["aiStoryData"]["photos"]

    assert [photo["caption"] for photo in photos] == ["Kept", "National Theatre, Lagos"]


def test_a_failed_photo_source_does_not_fail_the_story(reader_profile, research, gemini_calls, monkeypatch):
    def broken(**kwargs):
        raise IntegrationError(upstream_status=504)

    monkeypatch.setattr(services.openverse, "search_images", broken)
    monkeypatch.setattr(services.europeana, "search_images", broken)
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    assert run(queued_job()).status == StoryGeneration.Status.SUCCEEDED


def test_europeana_photos_are_credited_and_unusable_files_skipped(reader_profile, research, gemini_calls):
    def item(**fields):
        return {
            "title": ["Bronze head"],
            "rights": ["http://creativecommons.org/licenses/by/4.0/"],
            "edmIsShownBy": ["https://iiif.example.org/image/head.jpg/full/512,/0/default.jpg"],
            "dataProvider": ["Wellcome Collection"],
            "guid": "https://www.europeana.eu/item/92/head?utm_source=api",
            **fields,
        }

    research["commons"] = {}
    research["openverse"] = {}
    research["europeana"] = {
        "FESTAC 77": [
            item(dcCreator=["Ola Bello"]),
            item(title=["Scan"], edmIsShownBy=["https://example.org/scan.tif"]),
            item(title=["No licence"], rights=[]),
            item(
                title=["Mask"],
                rights=["http://creativecommons.org/publicdomain/zero/1.0/"],
                edmIsShownBy=["https://example.org/media/mask"],
                dataProvider=[],
            ),
        ]
    }
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    photos = run(queued_job()).story.content["story"]["aiStoryData"]["photos"]

    europeana_photos = [photo for photo in photos if photo["credit"]["source"].startswith("Europeana")]
    assert [photo["caption"] for photo in europeana_photos] == ["Bronze head", "Mask"]
    assert europeana_photos[0]["credit"] == {
        "creator": "Ola Bello",
        "license": "CC BY 4.0",
        "licenseUrl": "http://creativecommons.org/licenses/by/4.0/",
        "source": "Europeana (Wellcome Collection)",
        "sourceUrl": "https://www.europeana.eu/item/92/head",
    }
    assert europeana_photos[1]["credit"]["license"] == "CC0 1.0"
    assert europeana_photos[1]["credit"]["creator"] == "Unknown"
    assert europeana_photos[1]["credit"]["source"] == "Europeana"


def test_a_rejected_topic_gives_the_token_back_and_says_why(reader_profile, research, gemini_calls, sent_emails):
    queue, _ = gemini_calls
    queue.append(
        json.dumps({"isValid": False, "reason": "That is a maths question.", "suggestions": ["Zuma Rock", "FESTAC 77"]})
    )

    generation = run(queued_job())

    assert generation.status == StoryGeneration.Status.REJECTED
    assert generation.failure_reason == "That is a maths question."
    assert generation.suggestions == ["Zuma Rock", "FESTAC 77"]
    reader_profile.refresh_from_db()
    assert reader_profile.token_balance == 2
    email = sent_emails()[0]
    assert email["subject"] == "We couldn't finish your story"
    assert "Zuma Rock" in email["html"]
    assert "Your token is back." in email["html"]


def test_a_failed_job_gives_the_token_back(reader_profile, research, gemini_calls, groq_calls, sent_emails):
    queue, _ = gemini_calls
    queue.append(json.dumps(ANALYSIS))
    queue.extend([IntegrationError(upstream_status=400)] * len(services.GEMINI_MODELS))
    groq_queue, _ = groq_calls
    groq_queue.extend([IntegrationError(upstream_status=400)] * len(services.GROQ_MODELS))

    generation = run(queued_job())

    assert generation.status == StoryGeneration.Status.FAILED
    assert generation.story is None
    assert not UserStory.objects.exists()
    reader_profile.refresh_from_db()
    assert reader_profile.token_balance == 2
    assert [email["subject"] for email in sent_emails()] == ["We couldn't finish your story"]


def test_running_a_job_twice_does_nothing_the_second_time(reader_profile, research, gemini_calls):
    queue, calls = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])
    generation = run(queued_job())

    services.run_story_generation(generation_id=generation.id)

    assert len(calls) == 2
    assert UserStory.objects.count() == 1


def test_stuck_jobs_are_failed_and_refunded(reader_profile, sent_emails):
    generation = queued_job()
    StoryGeneration.objects.filter(id=generation.id).update(
        status=StoryGeneration.Status.RUNNING, started_at=timezone.now() - timedelta(minutes=11)
    )

    assert services.fail_stale_story_generations() == 1

    generation.refresh_from_db()
    assert generation.status == StoryGeneration.Status.FAILED
    reader_profile.refresh_from_db()
    assert reader_profile.token_balance == 2


def test_recent_jobs_are_not_stuck(reader_profile):
    queued_job()

    assert services.fail_stale_story_generations() == 0


def test_rewriting_a_coming_soon_story_keeps_it_coming_soon(editor, research, gemini_calls):
    UserStory.objects.create(
        author_id=ADMIN_ID, title="Old", prompt="Old", slug="amina", is_coming_soon=True, content={"story": {}}
    )
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    story = run(queued_job(user=EDITOR, target_slug="amina")).story

    assert (story.is_published, story.is_coming_soon) == (False, True)


def test_an_editorial_job_rewrites_the_chosen_story_without_emailing(editor, research, gemini_calls, sent_emails):
    UserStory.objects.create(author_id=ADMIN_ID, title="Old", prompt="Old", slug="festac-77", is_published=True)
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    story = run(queued_job(user=EDITOR, target_slug="festac-77")).story

    assert story.slug == "festac-77"
    assert story.is_published is True
    assert story.author_name == "Towncrier Editorial"
    assert story.content["story"]["isEditorial"] is True
    assert story.content["story"]["isUserStory"] is False
    assert sent_emails() == []


def test_a_draft_for_a_story_request_carries_the_requester(editor, research, gemini_calls):
    request = StoryRequest.objects.create(topic="Festac", email="asker@example.com")
    queue, _ = gemini_calls
    queue.extend([json.dumps(ANALYSIS), json.dumps(WRITTEN)])

    meta = run(queued_job(user=EDITOR, story_request_id=request.id)).story.content["story"]

    assert meta["requestId"] == str(request.id)
    assert meta["requesterEmail"] == "asker@example.com"
    assert meta["isEditorial"] is True


def test_a_route_map_needs_a_real_expedition(reader_profile, research, gemini_calls):
    stops = [{"name": "Niani", "note": "Start", "x": 20, "y": 60}, {"name": "Mecca", "note": "End", "x": 80, "y": 30}]
    queue, _ = gemini_calls
    queue.extend(
        [
            json.dumps({**ANALYSIS, "canonicalTitle": "Mansa Musa's pilgrimage to Mecca"}),
            json.dumps({**WRITTEN, "title": "Mansa Musa's pilgrimage", "hasJourney": True, "journeyStops": stops}),
        ]
    )

    meta = run(queued_job()).story.content["story"]

    assert "map" in meta["templatePlan"]["sequence"]
    assert meta["aiStoryData"]["places"] == stops
