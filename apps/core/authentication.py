"""Authenticates requests carrying a Neon Auth (Better Auth) JWT: `Authorization: Bearer <token>`."""

from dataclasses import dataclass
from functools import cache
from urllib.parse import urlsplit

import jwt
from django.conf import settings
from rest_framework import authentication, exceptions


@dataclass(frozen=True)
class NeonUser:
    """The signed-in user, straight from the token's claims. Not a Django auth.User."""

    id: str
    email: str | None
    claims: dict

    is_authenticated = True


@cache
def _jwks_client() -> jwt.PyJWKClient:
    # Caches keys in memory and refetches when a token names an unknown key id (key rotation).
    return jwt.PyJWKClient(settings.NEON_AUTH_JWKS_URL, cache_keys=True)


def _issuer() -> str:
    # Neon Auth sets iss and aud to the auth host's origin, e.g. https://ep-xxx.neonauth.<region>.aws.neon.tech
    parts = urlsplit(settings.NEON_AUTH_URL)
    return f"{parts.scheme}://{parts.netloc}"


def decode_token(token: str) -> dict:
    signing_key = _jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["EdDSA"],
        issuer=_issuer(),
        audience=_issuer(),
        # Tolerates small clock differences between Neon and this server (seen locally: iat a few seconds ahead).
        leeway=30,
        options={"require": ["exp", "iat", "sub", "iss", "aud"]},
    )


class NeonJWTAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).decode()
        if not header:
            return None
        scheme, _, token = header.partition(" ")
        if scheme != self.keyword or not token:
            return None
        try:
            claims = decode_token(token.strip())
        except jwt.PyJWTError as e:
            raise exceptions.AuthenticationFailed(f"Invalid token: {e}") from e
        return NeonUser(id=claims["sub"], email=claims.get("email"), claims=claims), token

    def authenticate_header(self, request):
        return self.keyword
