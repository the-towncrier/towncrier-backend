import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ME_URL = "/api/me/"


def test_valid_token_authenticates(db, api_client, make_token):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")

    response = api_client.get(ME_URL)

    assert response.status_code == 200


def test_small_clock_skew_is_tolerated(db, api_client, make_token):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(iat=int(time.time()) + 10)}")

    response = api_client.get(ME_URL)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "claims",
    [
        pytest.param({"exp": int(time.time()) - 120}, id="expired"),
        pytest.param({"iss": "https://evil.example"}, id="wrong-issuer"),
        pytest.param({"aud": "https://evil.example"}, id="wrong-audience"),
        pytest.param({"key": Ed25519PrivateKey.generate()}, id="forged-signature"),
    ],
)
def test_invalid_token_is_rejected(api_client, make_token, claims):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(**claims)}")

    response = api_client.get(ME_URL)

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "authentication_failed",
        "message": "Invalid or expired token.",
        "details": None,
    }


def test_malformed_token_is_rejected(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-jwt")

    response = api_client.get(ME_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_missing_token_is_rejected(api_client):
    response = api_client.get(ME_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_other_auth_schemes_are_ignored(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Basic dXNlcjpwYXNz")

    response = api_client.get(ME_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
