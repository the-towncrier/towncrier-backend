from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

URL = "https://api.europeana.eu/record/v2/search.json"
TIMEOUT_SECONDS = 15


def search_images(*, query: str, rows: int) -> list[dict]:
    """Only openly licensed images with a media file; "open" is CC0, public domain, CC BY and CC BY-SA."""
    if not settings.EUROPEANA_API_KEY:
        raise IntegrationNotConfiguredError("EUROPEANA_API_KEY is not configured on the server")

    response = http.request(
        "GET",
        URL,
        params={"query": query, "qf": "TYPE:IMAGE", "media": "true", "reusability": "open", "rows": rows},
        # A header, not the wskey parameter, so the key never lands in a logged URL.
        headers={"X-Api-Key": settings.EUROPEANA_API_KEY},
        timeout=TIMEOUT_SECONDS,
    )
    if response.is_error:
        raise IntegrationError(f"Europeana returned {response.status_code}.", upstream_status=response.status_code)
    return http.json_or_empty(response).get("items") or []
