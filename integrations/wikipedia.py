from urllib.parse import quote

from integrations import http
from integrations.exceptions import IntegrationError

WIKIPEDIA_URL = "https://en.wikipedia.org"
COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
TIMEOUT_SECONDS = 8
# Wikimedia asks every client to identify itself.
USER_AGENT = "Towncrier/1.0 (https://thetowncrier.fyi)"
IMAGE_WIDTH = 1600
NOT_FOUND = 404


def page_summary(*, title: str) -> dict | None:
    response = _get(f"{WIKIPEDIA_URL}/api/rest_v1/page/summary/{quote(title, safe='')}", params={"redirect": "true"})
    if response.status_code == NOT_FOUND:
        return None
    _raise_for_error(response, "Wikipedia")
    return http.json_or_empty(response)


def search_pages(*, query: str, limit: int) -> list[str]:
    response = _get(
        f"{WIKIPEDIA_URL}/w/api.php",
        params={"action": "query", "list": "search", "srsearch": query, "srlimit": limit, "format": "json"},
    )
    _raise_for_error(response, "Wikipedia")
    results = http.json_or_empty(response).get("query", {}).get("search") or []
    return [result["title"] for result in results if result.get("title")]


def search_commons_images(*, query: str, limit: int) -> list[dict]:
    response = _get(
        COMMONS_API_URL,
        params={
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 6,
            "gsrlimit": limit,
            "prop": "imageinfo",
            "iiprop": "url|size|mime|extmetadata",
            "iiurlwidth": IMAGE_WIDTH,
            "format": "json",
        },
    )
    _raise_for_error(response, "Wikimedia Commons")
    pages = http.json_or_empty(response).get("query", {}).get("pages") or {}
    return sorted(pages.values(), key=lambda page: page.get("index", 0))


def _get(url: str, *, params: dict):
    return http.request("GET", url, params=params, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS)


def _raise_for_error(response, provider: str) -> None:
    if response.is_error:
        raise IntegrationError(f"{provider} returned {response.status_code}.", upstream_status=response.status_code)
