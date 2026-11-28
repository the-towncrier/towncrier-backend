import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apps.core import authentication

AUTH_URL = "https://ep-test.neonauth.example.aws.neon.tech/neondb/auth"
ISSUER = "https://ep-test.neonauth.example.aws.neon.tech"
KEY = Ed25519PrivateKey.generate()


@pytest.fixture(autouse=True)
def neon_auth(settings, monkeypatch):
    settings.NEON_AUTH_URL = AUTH_URL
    fake_client = SimpleNamespace(get_signing_key_from_jwt=lambda _t: SimpleNamespace(key=KEY.public_key()))
    monkeypatch.setattr(authentication, "_jwks_client", lambda: fake_client)


def make_token(key=KEY, **overrides):
    now = int(time.time())
    claims = {"sub": "user-1", "email": "a@b.co", "iat": now, "exp": now + 900, "iss": ISSUER, "aud": ISSUER}
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="EdDSA")


def get_me(client, token=None):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.get("/api/me/", **headers)


def test_valid_token_returns_user(client):
    response = get_me(client, make_token())
    assert response.status_code == 200
    assert response.json()["id"] == "user-1"


def test_small_clock_skew_is_tolerated(client):
    assert get_me(client, make_token(iat=int(time.time()) + 10)).status_code == 200


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(make_token(exp=int(time.time()) - 120), id="expired"),
        pytest.param(make_token(iss="https://evil.example"), id="wrong-issuer"),
        pytest.param(make_token(aud="https://evil.example"), id="wrong-audience"),
        pytest.param(make_token(key=Ed25519PrivateKey.generate()), id="forged-signature"),
        pytest.param("not-a-jwt", id="garbage"),
    ],
)
def test_bad_tokens_are_rejected(client, token):
    assert get_me(client, token).status_code == 401


def test_missing_token_is_rejected(client):
    assert get_me(client).status_code == 401
