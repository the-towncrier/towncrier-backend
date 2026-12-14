from django.conf import settings
from django.core.cache import cache

from integrations import http
from integrations.exceptions import IntegrationError

API_URL = "https://api.openverse.org/v1"
# Searches often take 10-16 s; the story job runs them in parallel with the other image sources.
TIMEOUT_SECONDS = 20
TOKEN_CACHE_KEY = "openverse-access-token"
TOKEN_EXPIRY_MARGIN_SECONDS = 300
# Stories are sold for tokens, so only licences that allow commercial use.
LICENSE_TYPE = "commercial"


def search_images(*, query: str, page_size: int) -> list[dict]:
    """Anonymous without credentials; registered applications get higher rate limits."""
    headers = {"Authorization": f"Bearer {_access_token()}"} if settings.OPENVERSE_CLIENT_ID else {}
    response = http.request(
        "GET",
        f"{API_URL}/images/",
        params={"q": query, "page_size": page_size, "license_type": LICENSE_TYPE},
        headers=headers,
        timeout=TIMEOUT_SECONDS,
    )
    if response.is_error:
        raise IntegrationError(f"Openverse returned {response.status_code}.", upstream_status=response.status_code)
    return http.json_or_empty(response).get("results") or []


def _access_token() -> str:
    if token := cache.get(TOKEN_CACHE_KEY):
        return token
    response = http.request(
        "POST",
        f"{API_URL}/auth_tokens/token/",
        data={
            "grant_type": "client_credentials",
            "client_id": settings.OPENVERSE_CLIENT_ID,
            "client_secret": settings.OPENVERSE_CLIENT_SECRET,
        },
        timeout=TIMEOUT_SECONDS,
    )
    body = http.json_or_empty(response)
    token = body.get("access_token")
    if response.is_error or not token:
        raise IntegrationError("Could not get an Openverse access token.", upstream_status=response.status_code)
    cache.set(TOKEN_CACHE_KEY, token, timeout=max(0, int(body.get("expires_in", 0)) - TOKEN_EXPIRY_MARGIN_SECONDS))
    return token
