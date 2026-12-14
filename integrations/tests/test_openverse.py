import httpx
import pytest
from django.core.cache import cache

from integrations import openverse
from integrations.exceptions import IntegrationError

RESULT = {"id": "a", "url": "https://upload.wikimedia.org/a.jpg", "license": "by-sa"}


@pytest.fixture(autouse=True)
def clear_token_cache():
    cache.delete(openverse.TOKEN_CACHE_KEY)


def test_search_images_without_credentials_is_anonymous(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"results": [RESULT]}))

    assert openverse.search_images(query="Aba Women's War", page_size=3) == [RESULT]
    request = requests[0]
    assert "Authorization" not in request.headers
    assert request.url.path == "/v1/images/"
    assert dict(request.url.params) == {"q": "Aba Women's War", "page_size": "3", "license_type": "commercial"}


def test_search_images_with_credentials_sends_a_cached_token(mock_http, settings):
    settings.OPENVERSE_CLIENT_ID = "client"
    settings.OPENVERSE_CLIENT_SECRET = "secret"

    def respond(request):
        if request.url.path == "/v1/auth_tokens/token/":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 36000})
        return httpx.Response(200, json={"results": [RESULT]})

    requests = mock_http(respond)

    openverse.search_images(query="FESTAC", page_size=2)
    openverse.search_images(query="FESTAC", page_size=2)

    token_requests = [r for r in requests if r.url.path == "/v1/auth_tokens/token/"]
    assert len(token_requests) == 1
    assert token_requests[0].content == b"grant_type=client_credentials&client_id=client&client_secret=secret"
    assert all(r.headers["Authorization"] == "Bearer tok" for r in requests if r.url.path == "/v1/images/")


def test_failed_token_request_raises(mock_http, settings):
    settings.OPENVERSE_CLIENT_ID = "client"
    settings.OPENVERSE_CLIENT_SECRET = "wrong"
    mock_http(lambda request: httpx.Response(401))

    with pytest.raises(IntegrationError) as exc_info:
        openverse.search_images(query="FESTAC", page_size=2)

    assert exc_info.value.upstream_status == 401


def test_error_status_raises(mock_http):
    mock_http(lambda request: httpx.Response(429))

    with pytest.raises(IntegrationError) as exc_info:
        openverse.search_images(query="FESTAC", page_size=2)

    assert exc_info.value.upstream_status == 429
