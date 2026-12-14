from django.conf import settings

from integrations import http
from integrations.exceptions import IntegrationError, IntegrationNotConfiguredError

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def generate_text(*, model: str, prompt: str, temperature: float, max_output_tokens: int, timeout: float) -> str:
    if not settings.GEMINI_API_KEY:
        raise IntegrationNotConfiguredError("GEMINI_API_KEY is not configured on the server")

    response = http.request(
        "POST",
        f"{BASE_URL}/{model}:generateContent",
        headers={"x-goog-api-key": settings.GEMINI_API_KEY},
        json={
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_output_tokens,
                "responseMimeType": "application/json",
            },
        },
        timeout=timeout,
    )
    if response.is_error:
        raise IntegrationError(f"Gemini {model} returned {response.status_code}.", upstream_status=response.status_code)

    candidate = (http.json_or_empty(response).get("candidates") or [{}])[0]
    if candidate.get("finishReason") == "MAX_TOKENS":
        raise IntegrationError(f"Gemini {model} answer was cut off at the output token limit.")
    parts = candidate.get("content", {}).get("parts") or [{}]
    text = parts[0].get("text")
    if not text:
        raise IntegrationError(f"Gemini {model} returned no text.")
    return text
