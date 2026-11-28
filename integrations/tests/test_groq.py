import json

import httpx
import pytest

from integrations import groq
from integrations.exceptions import IntegrationError


def chat(**overrides):
    kwargs = {"model": "m", "system_prompt": "sys", "user_prompt": "user", "temperature": 0.5, "timeout": 5}
    return groq.chat_completion_text(**{**kwargs, **overrides})


def test_chat_completion_text_returns_message_content(mock_http):
    requests = mock_http(lambda request: httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]}))

    assert chat() == "{}"
    request = requests[0]
    assert request.headers["Authorization"] == "Bearer test-groq-key"
    assert json.loads(request.content) == {
        "model": "m",
        "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}],
        "temperature": 0.5,
        "response_format": {"type": "json_object"},
    }


def test_error_status_raises(mock_http):
    mock_http(lambda request: httpx.Response(400))

    with pytest.raises(IntegrationError) as exc_info:
        chat()

    assert exc_info.value.upstream_status == 400


def test_is_configured_follows_the_key(settings):
    assert groq.is_configured()

    settings.GROQ_API_KEY = ""

    assert not groq.is_configured()
