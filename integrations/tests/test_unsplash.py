import httpx
import pytest

from integrations import unsplash
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError


def test_search_photos_returns_results(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"results": [{"id": "a"}]}))

    assert unsplash.search_photos(query="lagos", per_page=2) == [{"id": "a"}]
    request = requests[0]
    assert request.headers["Authorization"] == "Client-ID test-unsplash-key"
    assert dict(request.url.params) == {"query": "lagos", "per_page": "2", "orientation": "landscape"}


def test_error_status_raises(mock_http):
    mock_http(lambda request: httpx.Response(403))

    with pytest.raises(IntegrationError) as exc_info:
        unsplash.search_photos(query="lagos", per_page=2)

    assert exc_info.value.upstream_status == 403


def test_missing_key_raises_not_configured(settings):
    settings.UNSPLASH_ACCESS_KEY = ""

    with pytest.raises(IntegrationNotConfiguredError):
        unsplash.search_photos(query="lagos", per_page=2)
