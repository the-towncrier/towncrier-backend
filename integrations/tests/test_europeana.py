import httpx
import pytest

from integrations import europeana
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError


def test_search_images_returns_items(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"success": True, "items": [{"id": "/a/b"}]}))

    assert europeana.search_images(query="Benin bronze", rows=3) == [{"id": "/a/b"}]
    request = requests[0]
    assert request.headers["X-Api-Key"] == "test-europeana-key"
    assert "wskey" not in request.url.params
    assert dict(request.url.params) == {
        "query": "Benin bronze",
        "qf": "TYPE:IMAGE",
        "media": "true",
        "reusability": "open",
        "rows": "3",
    }


def test_no_items_is_an_empty_list(mock_http):
    mock_http(lambda request: httpx.Response(200, json={"success": True, "totalResults": 0}))

    assert europeana.search_images(query="Amina", rows=3) == []


def test_error_status_raises(mock_http):
    mock_http(lambda request: httpx.Response(401))

    with pytest.raises(IntegrationError) as exc_info:
        europeana.search_images(query="Benin bronze", rows=3)

    assert exc_info.value.upstream_status == 401


def test_missing_key_raises_not_configured(settings):
    settings.EUROPEANA_API_KEY = ""

    with pytest.raises(IntegrationNotConfiguredError):
        europeana.search_images(query="Benin bronze", rows=3)
