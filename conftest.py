import time
from types import SimpleNamespace

import environ
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.cache import cache
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import Admin
from apps.core import authentication
from integrations import http

NEON_AUTH_URL = "https://ep-test.neonauth.example.aws.neon.tech/neondb/auth"
NEON_AUTH_ISSUER = "https://ep-test.neonauth.example.aws.neon.tech"
SIGNING_KEY = Ed25519PrivateKey.generate()
GOOGLE_SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
TASKS_SERVICE_ACCOUNT = "tasks@towncrier.iam.gserviceaccount.com"
READER_ID = "00000000-0000-0000-0000-000000000001"
ADMIN_ID = "00000000-0000-0000-0000-0000000000ad"
ADMIN_EMAIL = "editor@thetowncrier.fyi"


@pytest.fixture(scope="session")
def django_db_modify_db_settings():
    from django.conf import settings
    from django.db import connections

    db = connections["default"].settings_dict
    if settings.TEST_DATABASE_URL:
        db.update({"OPTIONS": {}, **environ.Env.db_url_config(settings.TEST_DATABASE_URL)})
    else:
        # PgBouncer keeps sessions open on the test database, so tests use Neon's direct host.
        db["HOST"] = db["HOST"].replace("-pooler.", ".")


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture(autouse=True)
def integration_settings(settings):
    settings.SITE_URL = "https://site.test"
    settings.API_URL = "http://localhost:8000"
    settings.GEMINI_API_KEY = "test-gemini-key"
    settings.GROQ_API_KEY = "test-groq-key"
    settings.UNSPLASH_ACCESS_KEY = "test-unsplash-key"
    settings.OPENVERSE_CLIENT_ID = ""
    settings.OPENVERSE_CLIENT_SECRET = ""
    settings.EUROPEANA_API_KEY = "test-europeana-key"
    settings.STORAGE_ENDPOINT_URL = "https://storage.test"
    settings.STORAGE_BUCKET = "media"
    settings.STORAGE_ACCESS_KEY_ID = "test-storage-key"
    settings.STORAGE_SECRET_ACCESS_KEY = "test-storage-secret"
    settings.EMAIL_BACKEND = "anymail.backends.test.EmailBackend"
    settings.ANYMAIL = {"BREVO_API_KEY": "test-brevo-key", "WEBHOOK_SECRET": "hook:secret"}
    settings.BREVO_SENDER_NAME = "The Towncrier"
    settings.BREVO_SENDER_EMAIL = "info@thetowncrier.fyi"
    settings.ENVIRONMENT = "development"
    settings.PAYSTACK_TEST_SECRET_KEY = ""
    settings.PAYSTACK_LIVE_SECRET_KEY = ""
    settings.CLOUD_TASKS_PROJECT = ""
    settings.CLOUD_TASKS_LOCATION = "europe-west3"
    settings.CLOUD_TASKS_QUEUE = ""
    settings.CLOUD_TASKS_SERVICE_ACCOUNT = ""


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
            "sub": READER_ID,
            "email": "reader@example.com",
            "name": "Reader",
            "emailVerified": True,
            "iat": now,
            "exp": now + 900,
            "iss": NEON_AUTH_ISSUER,
            "aud": NEON_AUTH_ISSUER,
            **claims,
        }
        return jwt.encode(payload, key, algorithm="EdDSA")

    return _make_token


@pytest.fixture(autouse=True)
def google_certs(monkeypatch):
    jwks_client = SimpleNamespace(
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=GOOGLE_SIGNING_KEY.public_key())
    )
    monkeypatch.setattr(authentication, "get_google_jwks_client", lambda: jwks_client)


@pytest.fixture
def cloud_tasks(settings):
    settings.CLOUD_TASKS_PROJECT = "towncrier"
    settings.CLOUD_TASKS_QUEUE = "background"
    settings.CLOUD_TASKS_SERVICE_ACCOUNT = TASKS_SERVICE_ACCOUNT
    settings.API_URL = "https://api.test"


@pytest.fixture
def make_task_token(settings):
    def _make_task_token(key=GOOGLE_SIGNING_KEY, **claims):
        now = int(time.time())
        payload = {
            "iss": "https://accounts.google.com",
            "aud": settings.API_URL,
            "email": TASKS_SERVICE_ACCOUNT,
            "email_verified": True,
            "iat": now,
            "exp": now + 900,
            **claims,
        }
        return jwt.encode(payload, key, algorithm="RS256")

    return _make_task_token


@pytest.fixture
def task_client(cloud_tasks, make_task_token):
    api_client = APIClient()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_task_token()}")
    return api_client


@pytest.fixture
def authenticated_client(db, make_token):
    api_client = APIClient()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token()}")
    return api_client


def _signed_in_as_admin(make_token, role):
    api_client = APIClient()
    Admin.objects.create(email=ADMIN_EMAIL, name="Editor", role=role)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(sub=ADMIN_ID, email=ADMIN_EMAIL, name='Editor')}")
    return api_client


@pytest.fixture
def admin_client(db, make_token):
    return _signed_in_as_admin(make_token, Admin.Role.ADMIN)


@pytest.fixture
def super_admin_client(db, make_token):
    return _signed_in_as_admin(make_token, Admin.Role.SUPER_ADMIN)


@pytest.fixture(autouse=True)
def clear_throttle_history():
    cache.clear()


@pytest.fixture(autouse=True)
def neon_auth_users(request):
    """Neon Auth's user table is not a Django model, so tests get a stand-in. Call the result to add an account."""
    if "db" not in request.fixturenames and not request.node.get_closest_marker("django_db"):
        return None
    request.getfixturevalue("db")
    with connection.cursor() as cursor:
        cursor.execute(
            'CREATE SCHEMA IF NOT EXISTS neon_auth; CREATE TABLE neon_auth."user" (email text, "emailVerified" boolean)'
        )

    def add_account(email, verified=True):
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO neon_auth."user" VALUES (%s, %s)', [email, verified])

    return add_account


@pytest.fixture
def sent_emails(mailoutbox):
    """Call the result to get every email sent so far, as plain dicts."""

    def emails():
        return [
            {
                "from": message.from_email,
                "to": message.to,
                "reply_to": message.reply_to,
                "subject": message.subject,
                "text": message.body,
                "html": next((body for body, mimetype in message.alternatives if mimetype == "text/html"), ""),
                "attachments": [(name, content) for name, content, _ in message.attachments],
                "headers": message.extra_headers,
            }
            for message in mailoutbox
        ]

    return emails
