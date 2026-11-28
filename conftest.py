import time
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from rest_framework.test import APIClient

from apps.core import authentication
from integrations import http

NEON_AUTH_URL = "https://ep-test.neonauth.example.aws.neon.tech/neondb/auth"
NEON_AUTH_ISSUER = "https://ep-test.neonauth.example.aws.neon.tech"
SIGNING_KEY = Ed25519PrivateKey.generate()


@pytest.fixture(scope="session")
def django_db_modify_db_settings():
    # PgBouncer keeps sessions open on the test database, so tests use Neon's direct host.
    from django.db import connections

    db = connections["default"].settings_dict
    db["HOST"] = db["HOST"].replace("-pooler.", ".")


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture(autouse=True)
def integration_settings(settings):
    settings.SITE_URL = "https://site.test"
    settings.GEMINI_API_KEY = "test-gemini-key"
    settings.GROQ_API_KEY = "test-groq-key"
    settings.UNSPLASH_ACCESS_KEY = "test-unsplash-key"
    settings.RESEND_API_KEY = "test-resend-key"
    settings.PAYSTACK_SECRET_KEY = ""


@pytest.fixture(autouse=True)
def block_outbound_http(monkeypatch):
    def refuse(request):
        raise RuntimeError(f"Unexpected outbound HTTP request: {request.method} {request.url.host}")

    monkeypatch.setattr(http, "get_transport", lambda: httpx.MockTransport(refuse))


@pytest.fixture
def mock_http(monkeypatch):
    """Route outbound HTTP to `handler(request) -> httpx.Response`; returns the list of requests made."""

    def install(handler):
        requests = []

        def record(request):
            requests.append(request)
            return handler(request)

        monkeypatch.setattr(http, "get_transport", lambda: httpx.MockTransport(record))
        return requests

    return install


@pytest.fixture(autouse=True)
def neon_auth(settings, monkeypatch):
    settings.NEON_AUTH_URL = NEON_AUTH_URL
    jwks_client = SimpleNamespace(get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=SIGNING_KEY.public_key()))
    monkeypatch.setattr(authentication, "get_jwks_client", lambda: jwks_client)


@pytest.fixture
def make_token():
    def _make_token(key=SIGNING_KEY, **claims):
        now = int(time.time())
        payload = {
            "sub": "00000000-0000-0000-0000-000000000001",
            "email": "reader@example.com",
            "name": "Reader",
            "iat": now,
            "exp": now + 900,
            "iss": NEON_AUTH_ISSUER,
            "aud": NEON_AUTH_ISSUER,
            **claims,
        }
        return jwt.encode(payload, key, algorithm="EdDSA")

    return _make_token


@pytest.fixture
def authenticated_client(api_client, make_token):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    return api_client
