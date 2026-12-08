import base64
import json
from datetime import UTC, datetime

from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError

API_URL = "https://cloudtasks.googleapis.com/v2"
METADATA_TOKEN_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
TIMEOUT_SECONDS = 15
ALREADY_EXISTS = 409


def is_configured() -> bool:
    return bool(settings.CLOUD_TASKS_PROJECT and settings.CLOUD_TASKS_QUEUE and settings.CLOUD_TASKS_SERVICE_ACCOUNT)


def _queue_path() -> str:
    location = f"projects/{settings.CLOUD_TASKS_PROJECT}/locations/{settings.CLOUD_TASKS_LOCATION}"
    return f"{location}/queues/{settings.CLOUD_TASKS_QUEUE}"


def _access_token() -> str:
    response = http.request("GET", METADATA_TOKEN_URL, headers={"Metadata-Flavor": "Google"}, timeout=TIMEOUT_SECONDS)
    token = http.json_or_empty(response).get("access_token")
    if response.is_error or not token:
        raise IntegrationError("Could not get a Google access token.", upstream_status=response.status_code)
    return token


def enqueue_http_task(*, path: str, payload: dict, name: str, schedule_time: datetime | None = None) -> None:
    """Queue a POST to this API. The name makes it idempotent: queueing the same name twice is one task."""
    queue_path = _queue_path()
    task = {
        "name": f"{queue_path}/tasks/{name}",
        "httpRequest": {
            "url": f"{settings.API_URL}{path}",
            "httpMethod": "POST",
            "headers": {"Content-Type": "application/json"},
            "body": base64.b64encode(json.dumps(payload).encode()).decode(),
            "oidcToken": {"serviceAccountEmail": settings.CLOUD_TASKS_SERVICE_ACCOUNT, "audience": settings.API_URL},
        },
    }
    if schedule_time is not None:
        task["scheduleTime"] = schedule_time.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    response = http.request(
        "POST",
        f"{API_URL}/{queue_path}/tasks",
        headers={"Authorization": f"Bearer {_access_token()}"},
        json={"task": task},
        timeout=TIMEOUT_SECONDS,
    )
    if response.status_code == ALREADY_EXISTS:
        return
    if response.is_error:
        message = http.json_or_empty(response).get("error", {}).get("message")
        raise IntegrationError(
            message or f"Cloud Tasks returned {response.status_code}.", upstream_status=response.status_code
        )
