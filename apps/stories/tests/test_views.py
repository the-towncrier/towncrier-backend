import json
import uuid

import pytest

from apps.accounts.models import UserProfile
from apps.messaging.models import OutboxEmail
from apps.stories.models import UserStory
from apps.subscribers.models import NewsletterSubscriber
from conftest import ADMIN_ID, READER_ID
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


def test_topic_analysis_returns_the_analysis(authenticated_client, gemini_returns):
    gemini_returns('{"isValid": true, "canonicalTitle": "Festac 77"}')

    response = authenticated_client.post("/api/stories/topic-analysis/", {"topic": "Festac"}, format="json")

    assert response.status_code == 200
    assert response.json() == {"success": True, "analysis": {"isValid": True, "canonicalTitle": "Festac 77"}}


def test_topic_analysis_requires_a_topic(authenticated_client):
    response = authenticated_client.post("/api/stories/topic-analysis/", {}, format="json")

    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"topic": ["This field is required."]}


@pytest.fixture
def reader(db):
    return UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=4)


@pytest.mark.usefixtures("reader")
def test_story_synthesis_returns_the_story_and_charges_one_token(authenticated_client, gemini_returns):
    story = {"title": "Festac", "chapters": [{"title": "One", "body": "Text"}]}
    gemini_returns(json.dumps(story))

    response = authenticated_client.post(
        "/api/stories/synthesis/", {"topic": "Festac", "context_extract": "Notes"}, format="json"
    )

    assert response.status_code == 200
    assert response.json() == {"success": True, "story": story, "token_balance": 3}
    assert UserProfile.objects.get().token_balance == 3


@pytest.mark.usefixtures("every_model_fails", "reader")
def test_story_synthesis_failure_is_a_502_and_is_not_charged(authenticated_client, monkeypatch):
    monkeypatch.setattr("apps.stories.services.time.sleep", lambda _seconds: None)

    response = authenticated_client.post("/api/stories/synthesis/", {"topic": "Festac"}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "story_generation_failed"
    assert UserProfile.objects.get().token_balance == 4


def test_story_synthesis_without_tokens_is_refused_before_the_model_is_called(authenticated_client, monkeypatch):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=0)
    monkeypatch.setattr(gemini, "generate_text", lambda **kwargs: pytest.fail("the model was called"))

    response = authenticated_client.post("/api/stories/synthesis/", {"topic": "Festac"}, format="json")

    assert response.status_code == 402
    assert response.json()["error"]["code"] == "insufficient_tokens"


def test_story_synthesis_is_free_for_admins(admin_client, gemini_returns):
    gemini_returns(json.dumps({"title": "T", "chapters": [{"title": "One", "body": "Text"}]}))

    response = admin_client.post("/api/stories/synthesis/", {"topic": "T"}, format="json")

    assert response.status_code == 200
    assert response.json()["token_balance"] is None


def test_image_search_returns_results(authenticated_client, monkeypatch):
    calls = []
    monkeypatch.setattr(unsplash, "search_photos", lambda **kwargs: calls.append(kwargs) or [{"id": "a"}])

    response = authenticated_client.get("/api/stories/images/", {"query": "lagos", "max_results": 2})

    assert response.status_code == 200
    assert response.json() == {"results": [{"id": "a"}]}
    assert calls == [{"query": "lagos", "per_page": 2}]


def test_image_search_defaults_to_four_results(authenticated_client, monkeypatch):
    calls = []
    monkeypatch.setattr(unsplash, "search_photos", lambda **kwargs: calls.append(kwargs) or [])

    authenticated_client.get("/api/stories/images/", {"query": "lagos"})

    assert calls[0]["per_page"] == 4


def test_image_search_requires_a_query(authenticated_client):
    response = authenticated_client.get("/api/stories/images/")

    assert response.status_code == 400


def test_image_search_upstream_failure_is_a_502(authenticated_client, monkeypatch):
    def fail(**kwargs):
        raise IntegrationError(upstream_status=403)

    monkeypatch.setattr(unsplash, "search_photos", fail)

    response = authenticated_client.get("/api/stories/images/", {"query": "lagos"})

    assert response.status_code == 502


@pytest.mark.django_db
def test_social_preview_renders_escaped_meta_tags(client):
    UserStory.objects.create(
        author_id=uuid.uuid4(),
        title='Fela <"Shrine">',
        prompt="Afrobeat & Lagos",
        slug="fela",
        is_published=True,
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
def test_social_preview_never_shows_an_unpublished_story(client):
    UserStory.objects.create(author_id=uuid.uuid4(), title="Secret draft", prompt="p", slug="draft")

    html = client.get("/api/stories/social-preview/", {"slug": "draft"}).content.decode()

    assert "Secret draft" not in html


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/api/stories/topic-analysis/"), ("post", "/api/stories/synthesis/"), ("get", "/api/stories/images/")],
)
def test_ai_and_image_endpoints_need_sign_in(api_client, method, path):
    assert getattr(api_client, method)(path, {}).status_code == 401


def test_story_synthesis_is_limited_to_ten_an_hour(authenticated_client, gemini_returns):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=20)
    gemini_returns(json.dumps({"title": "T", "chapters": [{"title": "One", "body": "Text"}]}))

    statuses = [
        authenticated_client.post("/api/stories/synthesis/", {"topic": "T"}, format="json").status_code
        for _ in range(11)
    ]

    assert statuses == [200] * 10 + [429]


def test_topic_analysis_is_limited_per_user(authenticated_client, admin_client, gemini_returns):
    gemini_returns('{"isValid": true}')
    for _ in range(30):
        authenticated_client.post("/api/stories/topic-analysis/", {"topic": "T"}, format="json")

    assert authenticated_client.post("/api/stories/topic-analysis/", {"topic": "T"}, format="json").status_code == 429
    assert admin_client.post("/api/stories/topic-analysis/", {"topic": "T"}, format="json").status_code == 200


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
        "title": "Zuma Rock",
        "prompt": "A giant face in the stone",
        "author_name": "Ada",
        "author_avatar": None,
        "cover_image": "/images/zuma.jpg",
        "is_published": False,
        "is_archived": False,
        "content": {"story": {"title": "Zuma Rock", "status": "draft", "chapters": [{"title": "Origins"}]}},
        **overrides,
    }


def editorial_payload(**overrides):
    return story_payload(content={"story": {"title": "Zuma Rock", "isEditorial": True}}, **overrides)


def make_story(slug, author_id=None, **fields):
    return UserStory.objects.create(author_id=author_id or uuid.uuid4(), title=slug, prompt="p", slug=slug, **fields)


def test_saving_a_story_needs_sign_in(api_client):
    assert api_client.put("/api/user-stories/zuma-rock/", story_payload(), format="json").status_code == 401


def test_a_new_story_belongs_to_the_caller_whatever_the_body_says(authenticated_client, sent_emails):
    response = authenticated_client.put(
        "/api/user-stories/zuma-rock/", story_payload(author_id=str(uuid.uuid4())), format="json"
    )

    assert response.status_code == 200
    assert str(UserStory.objects.get().author_id) == READER_ID


def test_save_user_story_creates_then_updates_by_slug(authenticated_client, sent_emails):
    authenticated_client.put("/api/user-stories/zuma-rock/", story_payload(), format="json")
    updated = authenticated_client.put("/api/user-stories/zuma-rock/", story_payload(title="Zuma"), format="json")

    assert updated.json()["title"] == "Zuma"
    assert UserStory.objects.get().slug == "zuma-rock"


def test_a_new_studio_story_emails_its_author_once(authenticated_client, sent_emails):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=4)

    authenticated_client.put("/api/user-stories/zuma-rock/", story_payload(), format="json")
    authenticated_client.put("/api/user-stories/zuma-rock/", story_payload(), format="json")

    [email] = sent_emails()
    assert email["to"] == ["reader@example.com"]
    assert email["subject"] == "Your story is ready. Hot off the drum."
    assert "Origins" in email["html"]
    assert "https://site.test/story/zuma-rock" in email["html"]


def test_overwriting_someone_elses_story_is_forbidden(authenticated_client):
    make_story("zuma-rock")

    response = authenticated_client.put("/api/user-stories/zuma-rock/", story_payload(), format="json")

    assert response.status_code == 403


def test_readers_cannot_create_editorial_stories(authenticated_client):
    response = authenticated_client.put("/api/user-stories/zuma-rock/", editorial_payload(), format="json")

    assert response.status_code == 403
    assert not UserStory.objects.exists()


def test_admin_saves_editorial_stories_as_themselves_without_emailing(admin_client):
    response = admin_client.put("/api/user-stories/zuma-rock/", editorial_payload(), format="json")

    assert response.status_code == 200
    assert str(UserStory.objects.get().author_id) == ADMIN_ID


def test_admin_edits_keep_the_original_author(admin_client):
    story = make_story("zuma-rock")

    admin_client.put("/api/user-stories/zuma-rock/", story_payload(title="Edited"), format="json")

    assert UserStory.objects.get().author_id == story.author_id


def test_public_story_list_shows_published_and_editorial_rows_only(db, api_client):
    make_story("published", is_published=True)
    make_story("draft")
    make_story("editorial-draft", content={"story": {"isEditorial": True}})

    slugs = {row["slug"] for row in api_client.get("/api/user-stories/").json()}

    assert slugs == {"published", "editorial-draft"}


def test_authors_also_see_their_own_drafts(authenticated_client):
    make_story("mine", author_id=READER_ID)
    make_story("theirs")

    mine = authenticated_client.get("/api/user-stories/", {"author_id": READER_ID}).json()
    everything = authenticated_client.get("/api/user-stories/").json()

    assert [row["slug"] for row in mine] == ["mine"]
    assert [row["slug"] for row in everything] == ["mine"]


def test_admins_see_every_story_newest_update_first(admin_client):
    make_story("first")
    make_story("second")

    assert [row["slug"] for row in admin_client.get("/api/user-stories/").json()] == ["second", "first"]


def test_get_user_story_by_slug_hides_other_peoples_drafts(api_client, authenticated_client):
    make_story("zuma", is_published=True)
    make_story("draft")
    make_story("my-draft", author_id=READER_ID)

    assert api_client.get("/api/user-stories/zuma/").json()["title"] == "zuma"
    assert api_client.get("/api/user-stories/draft/").status_code == 404
    assert api_client.get("/api/user-stories/missing/").status_code == 404
    assert authenticated_client.get("/api/user-stories/my-draft/").status_code == 200


def test_set_user_story_status_updates_flag_and_content(authenticated_client):
    make_story("zuma", author_id=READER_ID, content={"story": {"status": "draft"}})

    response = authenticated_client.patch("/api/user-stories/zuma/", {"status": "published"}, format="json")

    assert response.status_code == 200
    assert response.json()["is_published"] is True
    assert response.json()["content"]["story"]["status"] == "published"


def test_unpublishing_marks_the_story_in_research(admin_client):
    make_story("z", is_published=True, content={"story": {}})

    response = admin_client.patch("/api/user-stories/z/", {"status": "draft"}, format="json")

    assert response.json()["is_published"] is False
    assert response.json()["content"]["story"]["status"] == "in-research"


NEWSLETTER = {"subject": "Drum roll", "html": "<p>Hi {{recipient_name}}</p>", "template_id": "major-story-launch"}


def test_publishing_with_a_newsletter_queues_it_for_active_subscribers_once(admin_client):
    NewsletterSubscriber.objects.create(email="on@x.co")
    NewsletterSubscriber.objects.create(email="off@x.co", status="unsubscribed")
    make_story("z", content={"story": {}})
    publish = {"status": "published", "newsletter": NEWSLETTER}

    first = admin_client.patch("/api/user-stories/z/", publish, format="json")
    admin_client.patch("/api/user-stories/z/", {"status": "draft"}, format="json")
    admin_client.patch("/api/user-stories/z/", publish, format="json")

    assert first.json()["newsletter_sent_at"]
    assert list(OutboxEmail.objects.values_list("recipient_email", "status", "template_id")) == [
        ("on@x.co", "queued", "major-story-launch")
    ]


def test_unpublishing_with_a_newsletter_sends_nothing(admin_client):
    NewsletterSubscriber.objects.create(email="on@x.co")
    make_story("z", is_published=True, content={"story": {}})

    response = admin_client.patch("/api/user-stories/z/", {"status": "draft", "newsletter": NEWSLETTER}, format="json")

    assert response.json()["newsletter_sent_at"] is None
    assert not OutboxEmail.objects.exists()


def test_only_admins_can_send_a_newsletter(authenticated_client):
    make_story("z", author_id=READER_ID, content={"story": {}})

    response = authenticated_client.patch(
        "/api/user-stories/z/", {"status": "published", "newsletter": NEWSLETTER}, format="json"
    )

    assert response.status_code == 403
    assert UserStory.objects.get().is_published is False


def test_delete_user_story(authenticated_client):
    make_story("z", author_id=READER_ID)

    assert authenticated_client.delete("/api/user-stories/z/").status_code == 204
    assert not UserStory.objects.exists()


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_changing_someone_elses_story_is_forbidden(authenticated_client, method):
    make_story("z", is_published=True)

    response = getattr(authenticated_client, method)("/api/user-stories/z/", {"status": "draft"}, format="json")

    assert response.status_code == 403


UNLOCK_URL = "/api/stories/zuma-rock/unlock/"


def community_story(slug="zuma-rock", **fields):
    return UserStory.objects.create(
        author_id=fields.pop("author_id", uuid.uuid4()),
        title="Zuma",
        prompt="Zuma",
        slug=slug,
        is_published=fields.pop("is_published", True),
        **fields,
    )


@pytest.mark.usefixtures("reader")
def test_unlocking_a_community_story_costs_one_token_once(authenticated_client):
    community_story()

    first = authenticated_client.post(UNLOCK_URL)
    second = authenticated_client.post(UNLOCK_URL)

    assert first.status_code == 200
    assert first.json() == {"unlocked": True, "token_balance": 3}
    assert second.json() == {"unlocked": True, "token_balance": 3}
    assert UserProfile.objects.get().token_balance == 3
    assert authenticated_client.get("/api/stories/unlocks/").json() == {"slugs": ["zuma-rock"]}


def test_unlocking_without_tokens_is_refused_and_not_recorded(authenticated_client):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=0)
    community_story()

    response = authenticated_client.post(UNLOCK_URL)

    assert response.status_code == 402
    assert authenticated_client.get("/api/stories/unlocks/").json() == {"slugs": []}


@pytest.mark.usefixtures("reader")
def test_a_reader_unlocks_their_own_story_for_free(authenticated_client):
    community_story(author_id=READER_ID)

    response = authenticated_client.post(UNLOCK_URL)

    assert response.json() == {"unlocked": True, "token_balance": 4}


@pytest.mark.usefixtures("reader")
def test_an_editorial_story_is_free(authenticated_client):
    community_story(content={"story": {"isEditorial": True}})

    assert authenticated_client.post(UNLOCK_URL).json()["token_balance"] == 4


def test_admins_unlock_without_paying(admin_client):
    community_story()

    response = admin_client.post(UNLOCK_URL)

    assert response.json() == {"unlocked": True, "token_balance": None}


@pytest.mark.usefixtures("reader")
def test_a_story_that_is_not_published_cannot_be_unlocked(authenticated_client):
    community_story(is_published=False)

    assert authenticated_client.post(UNLOCK_URL).status_code == 404
    assert authenticated_client.post("/api/stories/nope/unlock/").status_code == 404


def test_unlocking_needs_sign_in(api_client):
    assert api_client.post(UNLOCK_URL).status_code == 401
    assert api_client.get("/api/stories/unlocks/").status_code == 401
