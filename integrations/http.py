import httpx

from integrations.exceptions import IntegrationError


def get_transport() -> httpx.BaseTransport | None:
    return None


def request(method: str, url: str, *, timeout: float, **kwargs) -> httpx.Response:
    try:
        with httpx.Client(transport=get_transport(), timeout=timeout) as client:
            return client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise IntegrationError(f"Request to {httpx.URL(url).host} failed.") from exc


def json_or_empty(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}
