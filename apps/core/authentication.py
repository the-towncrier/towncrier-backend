from dataclasses import dataclass, field
from functools import cache
from urllib.parse import urlsplit

import jwt
from django.conf import settings
from rest_framework import authentication, exceptions

CLOCK_SKEW_LEEWAY_SECONDS = 30


@dataclass(frozen=True)
class NeonUser:
    id: str
    email: str | None
    name: str | None
    claims: dict = field(repr=False)

    is_authenticated = True

    @property
    def pk(self) -> str:
        return self.id


@cache
def get_jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(settings.NEON_AUTH_JWKS_URL, cache_keys=True)


def get_issuer() -> str:
    parts = urlsplit(settings.NEON_AUTH_URL)
    return f"{parts.scheme}://{parts.netloc}"


def decode_token(token: str) -> dict:
    signing_key = get_jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["EdDSA"],
        issuer=get_issuer(),
        audience=get_issuer(),
        leeway=CLOCK_SKEW_LEEWAY_SECONDS,
        options={"require": ["exp", "iat", "sub", "iss", "aud"]},
    )


def _bearer_token(request) -> str | None:
    scheme, _, token = authentication.get_authorization_header(request).decode().partition(" ")
    return token.strip() if scheme == "Bearer" and token.strip() else None


class NeonJWTAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        token = _bearer_token(request)
        if token is None:
            return None
        try:
            claims = decode_token(token)
        except jwt.PyJWTError as exc:
            raise exceptions.AuthenticationFailed("Invalid or expired token.") from exc
        user = NeonUser(id=claims["sub"], email=claims.get("email"), name=claims.get("name"), claims=claims)
        return user, token

    def authenticate_header(self, request):
        return self.keyword
