import json

import httpx
import pytest

from integrations import gemini
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError


def gemini_response(text):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def generate(**overrides):
    kwargs = {"model": "gemini-x", "prompt": "Say hi", "temperature": 0.2, "max_output_tokens": 100, "timeout": 5}
    return gemini.generate_text(**{**kwargs, **overrides})


def test_generate_text_returns_first_candidate_text(mock_http):
    requests = mock_http(lambda request: gemini_response('{"hi": true}'))

    assert generate() == '{"hi": true}'
    request = requests[0]
    assert request.url.path == "/v1beta/models/gemini-x:generateContent"
    assert request.headers["x-goog-api-key"] == "test-gemini-key"
    assert "key" not in request.url.params
    body = json.loads(request.content)
    assert body["contents"][0]["parts"][0]["text"] == "Say hi"
    assert body["generationConfig"] == {
        "temperature": 0.2,
        "maxOutputTokens": 100,
        "responseMimeType": "application/json",
    }


def test_error_status_raises_with_upstream_status(mock_http):
    mock_http(lambda request: httpx.Response(503))

    with pytest.raises(IntegrationError) as exc_info:
        generate()

    assert exc_info.value.upstream_status == 503


def test_missing_text_raises(mock_http):
    mock_http(lambda request: httpx.Response(200, json={"candidates": []}))

    with pytest.raises(IntegrationError):
        generate()


def test_an_answer_cut_off_at_the_token_limit_raises(mock_http):
    mock_http(
        lambda request: httpx.Response(
            200,
            json={"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"title": "Fes'}]}}]},
        )
    )

    with pytest.raises(IntegrationError, match="cut off"):
        generate()


def test_missing_key_raises_not_configured(settings):
    settings.GEMINI_API_KEY = ""

    with pytest.raises(IntegrationNotConfiguredError):
        generate()
