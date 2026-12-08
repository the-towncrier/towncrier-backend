import base64
import json
from datetime import UTC, datetime

import httpx
import pytest

from integrations import cloud_tasks
from integrations.exceptions import IntegrationError

QUEUE_TASKS_URL = (
    "https://cloudtasks.googleapis.com/v2/projects/towncrier/locations/europe-west3/queues/background/tasks"
)


@pytest.fixture(autouse=True)
def configured(cloud_tasks):
    pass


def route(created=None):
    def handler(request):
        if request.url.host == "metadata.google.internal":
            return httpx.Response(200, json={"access_token": "token-1"})
        return created or httpx.Response(200, json={"name": "created"})

    return handler


def test_is_configured_needs_project_queue_and_service_account(settings):
    assert cloud_tasks.is_configured()

    settings.CLOUD_TASKS_QUEUE = ""

    assert not cloud_tasks.is_configured()


def test_enqueue_posts_a_scheduled_http_task_signed_with_the_service_account(mock_http):
    requests = mock_http(route())

    cloud_tasks.enqueue_http_task(
        path="/api/tasks/expire-subscription-grace/",
        payload={"subscription_id": "abc"},
        name="expire-abc",
        schedule_time=datetime(2026, 12, 10, 9, 30, 5, tzinfo=UTC),
    )

    metadata, create = requests
    assert metadata.headers["Metadata-Flavor"] == "Google"
    assert str(create.url) == QUEUE_TASKS_URL
    assert create.headers["Authorization"] == "Bearer token-1"
    task = json.loads(create.content)["task"]
    assert task["name"] == "projects/towncrier/locations/europe-west3/queues/background/tasks/expire-abc"
    assert task["scheduleTime"] == "2026-12-10T09:30:05Z"
    http_request = task["httpRequest"]
    assert http_request["url"] == "https://api.test/api/tasks/expire-subscription-grace/"
    assert http_request["httpMethod"] == "POST"
    assert http_request["headers"] == {"Content-Type": "application/json"}
    assert json.loads(base64.b64decode(http_request["body"])) == {"subscription_id": "abc"}
    assert http_request["oidcToken"] == {
        "serviceAccountEmail": "tasks@towncrier.iam.gserviceaccount.com",
        "audience": "https://api.test",
    }


def test_enqueue_without_a_schedule_time_runs_as_soon_as_possible(mock_http):
    requests = mock_http(route())

    cloud_tasks.enqueue_http_task(path="/api/tasks/x/", payload={}, name="x")

    assert "scheduleTime" not in json.loads(requests[1].content)["task"]


def test_a_task_that_already_exists_counts_as_enqueued(mock_http):
    mock_http(route(httpx.Response(409, json={"error": {"status": "ALREADY_EXISTS"}})))

    cloud_tasks.enqueue_http_task(path="/api/tasks/x/", payload={}, name="x")


def test_a_failed_enqueue_raises(mock_http):
    mock_http(route(httpx.Response(500, json={"error": {"message": "boom"}})))

    with pytest.raises(IntegrationError):
        cloud_tasks.enqueue_http_task(path="/api/tasks/x/", payload={}, name="x")


def test_a_failed_token_fetch_raises(mock_http):
    mock_http(lambda request: httpx.Response(404))

    with pytest.raises(IntegrationError):
        cloud_tasks.enqueue_http_task(path="/api/tasks/x/", payload={}, name="x")
