from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError

URL = "https://api.groq.com/openai/v1/chat/completions"


def is_configured() -> bool:
    return bool(settings.GROQ_API_KEY)


def chat_completion_text(
    *, model: str, system_prompt: str, user_prompt: str, temperature: float, timeout: float
) -> str:
    response = http.request(
        "POST",
        URL,
        headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
        json={
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        },
        timeout=timeout,
    )
    if response.is_error:
        raise IntegrationError(f"Groq {model} returned {response.status_code}.", upstream_status=response.status_code)

    choices = http.json_or_empty(response).get("choices") or [{}]
    text = choices[0].get("message", {}).get("content")
    if not text:
        raise IntegrationError(f"Groq {model} returned no text.")
    return text
