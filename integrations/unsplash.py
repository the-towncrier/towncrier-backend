from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

URL = "https://api.unsplash.com/search/photos"
TIMEOUT_SECONDS = 5


def search_photos(*, query: str, per_page: int) -> list[dict]:
    if not settings.UNSPLASH_ACCESS_KEY:
        raise IntegrationNotConfiguredError("UNSPLASH_ACCESS_KEY is not configured on the server")

    response = http.request(
        "GET",
        URL,
        params={"query": query, "per_page": per_page, "orientation": "landscape"},
        headers={"Authorization": f"Client-ID {settings.UNSPLASH_ACCESS_KEY}"},
        timeout=TIMEOUT_SECONDS,
    )
    if response.is_error:
        raise IntegrationError(f"Unsplash returned {response.status_code}.", upstream_status=response.status_code)
    return http.json_or_empty(response).get("results") or []
