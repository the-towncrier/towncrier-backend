import uuid

import pytest

from apps.accounts.models import UserProfile
from apps.messaging.models import OutboxEmail
from apps.payments.models import StoryRequest
from apps.stories import services
from apps.stories.models import StoryGeneration, UserStory
from apps.subscribers.models import NewsletterSubscriber
from conftest import ADMIN_ID, READER_ID


@pytest.fixture
def reader(db):
    return UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=4)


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


def test_public_story_list_shows_published_and_coming_soon_rows_only(db, api_client):
    make_story("published", is_published=True)
    make_story("draft")
    make_story("editorial-draft", content={"story": {"isEditorial": True}})
    make_story("coming-soon", is_coming_soon=True, content={"story": {"isEditorial": True}})

    slugs = {row["slug"] for row in api_client.get("/api/user-stories/").json()}

    assert slugs == {"published", "coming-soon"}


def test_an_editorial_draft_is_not_found_for_visitors_and_readers(api_client, authenticated_client):
    make_story("editorial-draft", content={"story": {"isEditorial": True}})

    assert api_client.get("/api/user-stories/editorial-draft/").status_code == 404
    assert authenticated_client.get("/api/user-stories/editorial-draft/").status_code == 404


COMING_SOON_CONTENT = {
    "story": {
        "isEditorial": True,
        "title": "Queen Amina",
        "hook": "A queen who built walls",
        "summary": "Warrior queen of Zazzau.",
        "period": "1500s",
        "image": "/amina.jpg",
        "chapters": ["Rise", "Walls"],
        "aiStoryData": {"body": "the whole secret text"},
        "templatePlan": {"sequence": []},
        "requestId": "r1",
        "requesterEmail": "reader@example.com",
        "requesterName": "reader",
    },
    "script": {"private": True},
}


def test_visitors_get_only_the_teaser_of_a_coming_soon_story(db, api_client):
    make_story("amina", is_coming_soon=True, content=COMING_SOON_CONTENT)

    listed = api_client.get("/api/user-stories/").json()[0]
    detail = api_client.get("/api/user-stories/amina/").json()

    for row in (listed, detail):
        assert row["content"] == {
            "story": {
                "isEditorial": True,
                "title": "Queen Amina",
                "hook": "A queen who built walls",
                "summary": "Warrior queen of Zazzau.",
                "period": "1500s",
                "image": "/amina.jpg",
                "chapters": ["Rise", "Walls"],
            }
        }
        assert row["prompt"] == ""


def test_admins_and_published_editorial_rows_keep_their_full_content(db, admin_client, api_client):
    make_story("amina", is_coming_soon=True, content=COMING_SOON_CONTENT)
    make_story("live", is_published=True, content=COMING_SOON_CONTENT)

    assert admin_client.get("/api/user-stories/amina/").json()["content"] == COMING_SOON_CONTENT
    assert api_client.get("/api/user-stories/live/").json()["content"] == COMING_SOON_CONTENT


def test_an_author_keeps_the_full_content_of_their_own_unpublished_story(authenticated_client):
    make_story("mine", author_id=READER_ID, content=COMING_SOON_CONTENT)

    assert authenticated_client.get("/api/user-stories/mine/").json()["content"] == COMING_SOON_CONTENT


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


def test_unpublishing_sends_the_story_back_to_draft(admin_client):
    make_story("z", is_published=True, content={"story": {}})

    response = admin_client.patch("/api/user-stories/z/", {"status": "draft"}, format="json")

    assert response.json()["is_published"] is False
    assert response.json()["is_coming_soon"] is False
    assert response.json()["content"]["story"]["status"] == "draft"


def test_an_admin_announces_a_draft_as_coming_soon(admin_client):
    make_story("z", content={"story": {"isEditorial": True}})

    response = admin_client.patch("/api/user-stories/z/", {"status": "coming-soon"}, format="json")

    assert response.json()["is_coming_soon"] is True
    assert response.json()["is_published"] is False
    assert response.json()["content"]["story"]["status"] == "in-research"


def test_publishing_and_drafting_clear_coming_soon(admin_client):
    make_story("a", is_coming_soon=True, content={"story": {}})
    make_story("b", is_coming_soon=True, content={"story": {}})

    published = admin_client.patch("/api/user-stories/a/", {"status": "published"}, format="json").json()
    drafted = admin_client.patch("/api/user-stories/b/", {"status": "draft"}, format="json").json()

    assert (published["is_published"], published["is_coming_soon"]) == (True, False)
    assert (drafted["is_published"], drafted["is_coming_soon"]) == (False, False)


def test_only_admins_can_announce_a_story(authenticated_client):
    make_story("z", author_id=READER_ID, content={"story": {}})

    response = authenticated_client.patch("/api/user-stories/z/", {"status": "coming-soon"}, format="json")

    assert response.status_code == 403
    assert UserStory.objects.get().is_coming_soon is False


def test_an_admin_saves_an_editorial_story_as_coming_soon(admin_client):
    response = admin_client.put("/api/user-stories/zuma-rock/", editorial_payload(is_coming_soon=True), format="json")

    assert response.json()["is_coming_soon"] is True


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


COMMUNITY_CONTENT = {
    "story": {"title": "Zuma", "hook": "A rock", "chapters": ["Rise"], "aiStoryData": {"body": "the paid text"}},
    "script": {"lines": ["the paid narration"]},
}
TEASER_CONTENT = {"story": {"title": "Zuma", "hook": "A rock"}}


def story_rows(client):
    return client.get("/api/user-stories/").json()[0], client.get("/api/user-stories/zuma-rock/").json()


@pytest.mark.usefixtures("reader")
def test_a_locked_community_story_is_only_a_teaser(api_client, authenticated_client):
    community_story(content=COMMUNITY_CONTENT)

    for client in (api_client, authenticated_client):
        for row in story_rows(client):
            assert (row["content"], row["prompt"]) == (TEASER_CONTENT, "")


@pytest.mark.usefixtures("reader")
def test_unlocking_opens_the_story_but_lists_stay_teasers(authenticated_client):
    community_story(content=COMMUNITY_CONTENT)

    authenticated_client.post(UNLOCK_URL)
    listed, detail = story_rows(authenticated_client)

    assert (detail["content"], detail["prompt"]) == (COMMUNITY_CONTENT, "Zuma")
    assert listed["content"] == TEASER_CONTENT


@pytest.mark.usefixtures("reader")
def test_authors_read_their_community_story_without_unlocking(authenticated_client):
    community_story(author_id=READER_ID, content=COMMUNITY_CONTENT)

    for row in story_rows(authenticated_client):
        assert row["content"] == COMMUNITY_CONTENT


def test_admins_read_a_community_story_without_unlocking(admin_client):
    community_story(content=COMMUNITY_CONTENT)

    for row in story_rows(admin_client):
        assert row["content"] == COMMUNITY_CONTENT


def test_a_locked_story_without_story_data_sends_no_content(db, api_client):
    community_story(content={"script": {"lines": ["the paid narration"]}})

    assert api_client.get("/api/user-stories/zuma-rock/").json()["content"] == {}


GENERATIONS_URL = "/api/stories/generations/"
RUN_TASK_URL = "/api/tasks/run-story-generation/"


def generation_for(author_id, **fields):
    return StoryGeneration.objects.create(author_id=author_id, author_email="a@b.co", topic="Festac", **fields)


@pytest.mark.usefixtures("reader")
def test_starting_a_story_takes_a_token_and_answers_at_once(authenticated_client):
    response = authenticated_client.post(
        GENERATIONS_URL, {"topic": "Festac", "era": "1970s", "tone": "solemn", "region": "Global"}, format="json"
    )

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert body["topic"] == "Festac"
    assert body["story_slug"] is None
    assert UserProfile.objects.get(id=READER_ID).token_balance == 3


def test_starting_a_story_without_tokens_is_refused(authenticated_client):
    UserProfile.objects.create(id=READER_ID, email="reader@example.com", token_balance=0)

    response = authenticated_client.post(GENERATIONS_URL, {"topic": "Festac"}, format="json")

    assert response.status_code == 402
    assert not StoryGeneration.objects.exists()


@pytest.mark.usefixtures("reader")
def test_one_story_at_a_time(authenticated_client):
    authenticated_client.post(GENERATIONS_URL, {"topic": "Festac"}, format="json")

    response = authenticated_client.post(GENERATIONS_URL, {"topic": "Zuma Rock"}, format="json")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "story_generation_in_progress"


@pytest.mark.usefixtures("reader")
@pytest.mark.parametrize("payload", [{"topic": ""}, {"topic": "Festac", "tone": "silly"}, {"topic": "x" * 201}])
def test_bad_story_requests_are_refused(authenticated_client, payload):
    assert authenticated_client.post(GENERATIONS_URL, payload, format="json").status_code == 400


@pytest.mark.usefixtures("reader")
def test_readers_cannot_start_editorial_stories(authenticated_client):
    response = authenticated_client.post(GENERATIONS_URL, {"topic": "Festac", "editorial": True}, format="json")

    assert response.status_code == 403


def test_admins_draft_a_story_for_a_request(admin_client):
    request = StoryRequest.objects.create(topic="Festac", email="asker@example.com")

    response = admin_client.post(
        GENERATIONS_URL, {"topic": "Festac", "story_request_id": str(request.id)}, format="json"
    )

    assert response.status_code == 202
    assert StoryGeneration.objects.get().story_request == request


def test_a_reader_sees_only_their_own_story_jobs(authenticated_client):
    mine = generation_for(READER_ID, status=StoryGeneration.Status.FAILED, failure_reason="Nope.")
    generation_for(ADMIN_ID)

    response = authenticated_client.get(GENERATIONS_URL)

    assert [job["id"] for job in response.json()] == [str(mine.id)]
    assert response.json()[0]["failure_reason"] == "Nope."


def test_a_finished_story_job_points_at_its_story(authenticated_client):
    story = UserStory.objects.create(author_id=READER_ID, title="Festac", prompt="Festac", slug="festac-77-ab12cd")
    generation = generation_for(READER_ID, status=StoryGeneration.Status.SUCCEEDED, story=story, step=5)

    body = authenticated_client.get(f"{GENERATIONS_URL}{generation.id}/").json()

    assert body["story_slug"] == "festac-77-ab12cd"
    assert body["step"] == 5


def test_someone_elses_story_job_is_hidden(authenticated_client, admin_client):
    generation = generation_for(ADMIN_ID)

    assert authenticated_client.get(f"{GENERATIONS_URL}{generation.id}/").status_code == 404


def test_admins_can_look_at_any_story_job(admin_client):
    generation = generation_for(READER_ID)

    assert admin_client.get(f"{GENERATIONS_URL}{generation.id}/").status_code == 200


@pytest.mark.parametrize(("method", "path"), [("get", GENERATIONS_URL), ("post", GENERATIONS_URL)])
def test_story_jobs_need_sign_in(api_client, method, path):
    assert getattr(api_client, method)(path, {}).status_code == 401


@pytest.mark.usefixtures("reader")
def test_starting_stories_is_limited_to_ten_an_hour(authenticated_client):
    statuses = [
        authenticated_client.post(GENERATIONS_URL, {"topic": "Festac"}, format="json").status_code for _ in range(11)
    ]

    assert statuses[-1] == 429


def test_cloud_tasks_runs_a_story_job(task_client, monkeypatch):
    runs = []
    monkeypatch.setattr(services, "run_story_generation", lambda **kwargs: runs.append(kwargs))
    generation_id = uuid.uuid4()

    response = task_client.post(RUN_TASK_URL, {"generation_id": str(generation_id)}, format="json")

    assert response.status_code == 204
    assert runs == [{"generation_id": generation_id}]


def test_only_cloud_tasks_can_run_a_story_job(authenticated_client, cloud_tasks):
    response = authenticated_client.post(RUN_TASK_URL, {"generation_id": str(uuid.uuid4())}, format="json")

    assert response.status_code in (401, 403)


@pytest.mark.usefixtures("reader")
def test_a_reader_keeps_an_unlocked_story_after_it_is_withdrawn(authenticated_client, api_client):
    story = community_story(content=COMMUNITY_CONTENT)
    authenticated_client.post(UNLOCK_URL)
    UserStory.objects.filter(pk=story.pk).update(is_published=False, is_archived=True)

    response = authenticated_client.get(f"/api/user-stories/{story.slug}/")

    assert response.status_code == 200
    assert response.json()["content"] == COMMUNITY_CONTENT


def test_an_archived_story_is_hidden_from_readers(api_client, db):
    make_story("gone", is_published=True, is_archived=True)

    assert api_client.get("/api/user-stories/gone/").status_code == 404
    assert api_client.get("/api/user-stories/").json() == []


SWEEP_URL = "/api/tasks/sweep-story-generations/"


def test_the_scheduler_ends_stuck_story_jobs_and_runs_missed_ones(task_client, monkeypatch):
    calls = []
    monkeypatch.setattr(services, "fail_stale_story_generations", lambda: calls.append("fail_stale"))
    monkeypatch.setattr(services, "run_queued_story_generations", lambda: calls.append("run_queued"))

    response = task_client.post(SWEEP_URL)

    assert response.status_code == 204
    assert calls == ["fail_stale", "run_queued"]


def test_only_the_scheduler_can_sweep_story_jobs(authenticated_client, cloud_tasks):
    response = authenticated_client.post(SWEEP_URL)

    assert response.status_code in (401, 403)
