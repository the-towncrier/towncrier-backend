from dataclasses import dataclass, field
from functools import cache
from urllib.parse import urlsplit

import jwt
from django.conf import settings
from rest_framework import authentication, exceptions

CLOCK_SKEW_LEEWAY_SECONDS = 30
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ["https://accounts.google.com", "accounts.google.com"]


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


@dataclass(frozen=True)
class CloudTasksCaller:
    email: str

    is_authenticated = True


@cache
def get_google_jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(GOOGLE_JWKS_URL, cache_keys=True)


def decode_google_token(token: str) -> dict:
    signing_key = get_google_jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        issuer=GOOGLE_ISSUERS,
        audience=settings.API_URL,
        leeway=CLOCK_SKEW_LEEWAY_SECONDS,
        options={"require": ["exp", "iat", "iss", "aud", "email"]},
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


class CloudTasksAuthentication(authentication.BaseAuthentication):
    """Accepts only the Google-signed token Cloud Tasks attaches, issued for the configured service account."""

    keyword = "Bearer"

    def authenticate(self, request):
        token = _bearer_token(request)
        if token is None:
            return None
        try:
            claims = decode_google_token(token)
        except jwt.PyJWTError as exc:
            raise exceptions.AuthenticationFailed("Invalid or expired token.") from exc
        service_account = settings.CLOUD_TASKS_SERVICE_ACCOUNT
        if not service_account or claims["email"] != service_account or claims.get("email_verified") is not True:
            raise exceptions.AuthenticationFailed("Invalid or expired token.")
        return CloudTasksCaller(email=claims["email"]), token

    def authenticate_header(self, request):
        return self.keyword
