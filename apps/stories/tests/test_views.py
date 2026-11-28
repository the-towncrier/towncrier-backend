import json
import uuid

import pytest

from apps.stories.models import UserStory
from integrations import gemini, groq, unsplash
from integrations.exceptions import IntegrationError


@pytest.fixture
def gemini_returns(monkeypatch):
    def install(text):
        monkeypatch.setattr(gemini, "generate_text", lambda **kwargs: text)

    return install


@pytest.fixture
def every_model_fails(monkeypatch):
    def fail(**kwargs):
        raise IntegrationError(upstream_status=400)

    monkeypatch.setattr(gemini, "generate_text", fail)
    monkeypatch.setattr(groq, "chat_completion_text", fail)


def test_topic_analysis_returns_the_analysis(api_client, gemini_returns):
    gemini_returns('{"isValid": true, "canonicalTitle": "Festac 77"}')

    response = api_client.post("/api/stories/topic-analysis/", {"topic": "Festac"}, format="json")

    assert response.status_code == 200
    assert response.json() == {"success": True, "analysis": {"isValid": True, "canonicalTitle": "Festac 77"}}


def test_topic_analysis_requires_a_topic(api_client):
    response = api_client.post("/api/stories/topic-analysis/", {}, format="json")

    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"topic": ["This field is required."]}


def test_story_synthesis_returns_the_story(api_client, gemini_returns):
    story = {"title": "Festac", "chapters": [{"title": "One", "body": "Text"}]}
    gemini_returns(json.dumps(story))

    response = api_client.post(
        "/api/stories/synthesis/", {"topic": "Festac", "context_extract": "Notes"}, format="json"
    )

    assert response.status_code == 200
    assert response.json() == {"success": True, "story": story}


@pytest.mark.usefixtures("every_model_fails")
def test_story_synthesis_failure_is_a_502(api_client, monkeypatch):
    monkeypatch.setattr("apps.stories.services.time.sleep", lambda _seconds: None)

    response = api_client.post("/api/stories/synthesis/", {"topic": "Festac"}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "story_generation_failed"


def test_image_search_returns_results(api_client, monkeypatch):
    calls = []
    monkeypatch.setattr(unsplash, "search_photos", lambda **kwargs: calls.append(kwargs) or [{"id": "a"}])

    response = api_client.get("/api/stories/images/", {"query": "lagos", "max_results": 2})

    assert response.status_code == 200
    assert response.json() == {"results": [{"id": "a"}]}
    assert calls == [{"query": "lagos", "per_page": 2}]


def test_image_search_defaults_to_four_results(api_client, monkeypatch):
    calls = []
    monkeypatch.setattr(unsplash, "search_photos", lambda **kwargs: calls.append(kwargs) or [])

    api_client.get("/api/stories/images/", {"query": "lagos"})

    assert calls[0]["per_page"] == 4


def test_image_search_requires_a_query(api_client):
    response = api_client.get("/api/stories/images/")

    assert response.status_code == 400


def test_image_search_upstream_failure_is_a_502(api_client, monkeypatch):
    def fail(**kwargs):
        raise IntegrationError(upstream_status=403)

    monkeypatch.setattr(unsplash, "search_photos", fail)

    response = api_client.get("/api/stories/images/", {"query": "lagos"})

    assert response.status_code == 502


@pytest.mark.django_db
def test_social_preview_renders_escaped_meta_tags(client):
    UserStory.objects.create(
        author_id=uuid.uuid4(),
        title='Fela <"Shrine">',
        prompt="Afrobeat & Lagos",
        slug="fela",
    )

    response = client.get("/api/stories/social-preview/", {"slug": "fela"})
    html = response.content.decode()

    assert response.status_code == 200
    assert response["Content-Type"] == "text/html; charset=utf-8"
    assert response["Cache-Control"] == "public, s-maxage=600, stale-while-revalidate=3600"
    assert '<meta property="og:title" content="Fela &lt;&quot;Shrine&quot;&gt; — Towncrier"' in html
    assert '<meta property="og:description" content="Afrobeat &amp; Lagos"' in html
    assert '<meta property="og:type" content="article"' in html
    assert '<link rel="canonical" href="https://site.test/story/fela"' in html


@pytest.mark.django_db
def test_sitemap_renders_xml(client):
    response = client.get("/api/sitemap/")
    xml = response.content.decode()

    assert response.status_code == 200
    assert response["Content-Type"] == "application/xml; charset=utf-8"
    assert response["Cache-Control"] == "public, s-maxage=3600, stale-while-revalidate=86400"
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "<loc>https://site.test/story/festac-77</loc>" in xml


def story_payload(**overrides):
    return {
        "author_id": str(uuid.uuid4()),
        "title": "Zuma Rock",
        "prompt": "A giant face in the stone",
        "author_name": "Ada",
        "author_avatar": None,
        "cover_image": "/images/zuma.jpg",
        "is_published": False,
        "is_archived": False,
        "content": {"story": {"title": "Zuma Rock", "status": "draft"}, "script": None},
        **overrides,
    }


@pytest.mark.django_db
def test_save_user_story_creates_then_updates_by_slug(api_client):
    created = api_client.put("/api/user-stories/zuma-rock/", story_payload(), format="json")
    updated = api_client.put("/api/user-stories/zuma-rock/", story_payload(title="Zuma"), format="json")

    assert created.status_code == 200
    assert updated.json()["title"] == "Zuma"
    assert UserStory.objects.get().slug == "zuma-rock"


@pytest.mark.django_db
def test_save_user_story_without_author_fails_like_before(api_client):
    response = api_client.put("/api/user-stories/editorial/", story_payload(author_id=None), format="json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "story_author_required"
    assert not UserStory.objects.exists()


@pytest.mark.django_db
def test_list_user_stories_newest_update_first_and_by_author(api_client):
    author_id = uuid.uuid4()
    UserStory.objects.create(author_id=author_id, title="Mine", prompt="p", slug="mine")
    UserStory.objects.create(author_id=uuid.uuid4(), title="Theirs", prompt="p", slug="theirs")

    everything = api_client.get("/api/user-stories/").json()
    mine = api_client.get("/api/user-stories/", {"author_id": str(author_id)}).json()

    assert [row["slug"] for row in everything] == ["theirs", "mine"]
    assert [row["slug"] for row in mine] == ["mine"]


@pytest.mark.django_db
def test_get_user_story_by_slug(api_client):
    UserStory.objects.create(author_id=uuid.uuid4(), title="Zuma", prompt="p", slug="zuma")

    assert api_client.get("/api/user-stories/zuma/").json()["title"] == "Zuma"
    assert api_client.get("/api/user-stories/missing/").status_code == 404


@pytest.mark.django_db
def test_set_user_story_status_updates_flag_and_content(api_client):
    UserStory.objects.create(
        author_id=uuid.uuid4(), title="Zuma", prompt="p", slug="zuma", content={"story": {"status": "draft"}}
    )

    response = api_client.patch("/api/user-stories/zuma/", {"status": "published"}, format="json")

    assert response.status_code == 200
    assert response.json()["is_published"] is True
    assert response.json()["content"]["story"]["status"] == "published"


@pytest.mark.django_db
def test_unpublishing_marks_the_story_in_research(api_client):
    UserStory.objects.create(
        author_id=uuid.uuid4(), title="Z", prompt="p", slug="z", is_published=True, content={"story": {}}
    )

    response = api_client.patch("/api/user-stories/z/", {"status": "draft"}, format="json")

    assert response.json()["is_published"] is False
    assert response.json()["content"]["story"]["status"] == "in-research"


@pytest.mark.django_db
def test_delete_user_story(api_client):
    UserStory.objects.create(author_id=uuid.uuid4(), title="Z", prompt="p", slug="z")

    assert api_client.delete("/api/user-stories/z/").status_code == 204
    assert not UserStory.objects.exists()
