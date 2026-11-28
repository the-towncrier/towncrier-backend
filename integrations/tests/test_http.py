import httpx
import pytest

from integrations import http
from integrations.exceptions import IntegrationError


def test_request_returns_the_response(mock_http):
    mock_http(lambda request: httpx.Response(200, json={"ok": True}))

    response = http.request("GET", "https://api.example.com/things", timeout=5)

    assert response.json() == {"ok": True}


def test_network_failure_becomes_integration_error(mock_http):
    def fail(request):
        raise httpx.ConnectTimeout("timed out", request=request)

    mock_http(fail)

    with pytest.raises(IntegrationError) as exc_info:
        http.request("GET", "https://api.example.com/things", timeout=5)

    assert exc_info.value.status_code == 502
    assert "api.example.com" in exc_info.value.message
