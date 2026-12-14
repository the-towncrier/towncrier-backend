import httpx
import pytest

from integrations import wikipedia
from integrations.exceptions import IntegrationError


def test_page_summary_returns_the_summary(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"title": "FESTAC 77", "extract": "A festival."}))

    assert wikipedia.page_summary(title="FESTAC 77") == {"title": "FESTAC 77", "extract": "A festival."}
    request = requests[0]
    assert request.url.host == "en.wikipedia.org"
    assert request.url.raw_path == b"/api/rest_v1/page/summary/FESTAC%2077?redirect=true"
    assert request.headers["User-Agent"] == wikipedia.USER_AGENT


def test_page_summary_of_a_missing_page_is_none(mock_http):
    mock_http(lambda request: httpx.Response(404))

    assert wikipedia.page_summary(title="Nothing here") is None


def test_page_summary_error_raises(mock_http):
    mock_http(lambda request: httpx.Response(503))

    with pytest.raises(IntegrationError) as exc_info:
        wikipedia.page_summary(title="FESTAC 77")

    assert exc_info.value.upstream_status == 503


def test_search_pages_returns_titles(mock_http):
    requests = mock_http(
        lambda request: httpx.Response(200, json={"query": {"search": [{"title": "FESTAC 77"}, {"title": "Lagos"}]}})
    )

    assert wikipedia.search_pages(query="Festac festival", limit=2) == ["FESTAC 77", "Lagos"]
    params = dict(requests[0].url.params)
    assert params["list"] == "search"
    assert params["srsearch"] == "Festac festival"
    assert params["srlimit"] == "2"


def test_search_commons_images_returns_files_in_search_order(mock_http):
    pages = {
        "2": {"index": 2, "title": "File:B.jpg", "imageinfo": [{"url": "https://upload.wikimedia.org/b.jpg"}]},
        "1": {"index": 1, "title": "File:A.jpg", "imageinfo": [{"url": "https://upload.wikimedia.org/a.jpg"}]},
    }
    requests = mock_http(lambda request: httpx.Response(200, json={"query": {"pages": pages}}))

    files = wikipedia.search_commons_images(query="Benin Bronzes", limit=5)

    assert [file["title"] for file in files] == ["File:A.jpg", "File:B.jpg"]
    request = requests[0]
    assert request.url.host == "commons.wikimedia.org"
    params = dict(request.url.params)
    assert params["gsrsearch"] == "Benin Bronzes"
    assert params["gsrnamespace"] == "6"
    assert params["iiprop"] == "url|size|mime|extmetadata"


def test_search_commons_images_without_results_is_empty(mock_http):
    mock_http(lambda request: httpx.Response(200, json={"batchcomplete": ""}))

    assert wikipedia.search_commons_images(query="zzzz", limit=5) == []
