import sys
from pathlib import Path

import environ
import sentry_sdk
from corsheaders.defaults import default_headers

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(env("ENV_FILE", default=BASE_DIR / ".env"))

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=["http://localhost:3000"])
# The frontend's Sentry SDK sends these to link a page's trace to the API calls it makes.
CORS_ALLOW_HEADERS = (*default_headers, "sentry-trace", "baggage")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.accounts",
    "apps.subscribers",
    "apps.payments",
    "apps.stories",
    "apps.messaging",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}
# Optional local Postgres for pytest only; much faster than a remote Neon branch.
TEST_DATABASE_URL = env("TEST_DATABASE_URL", default="")
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
# Neon's pooler runs PgBouncer in transaction mode, which does not support server-side cursors.
DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

NEON_AUTH_URL = env("NEON_AUTH_URL")
NEON_AUTH_JWKS_URL = env("NEON_AUTH_JWKS_URL")

SITE_URL = env("SITE_URL", default="http://localhost:3000").rstrip("/")

GEMINI_API_KEY = env("GEMINI_API_KEY", default="")
GROQ_API_KEY = env("GROQ_API_KEY", default="")
UNSPLASH_ACCESS_KEY = env("UNSPLASH_ACCESS_KEY", default="")
OPENVERSE_CLIENT_ID = env("OPENVERSE_CLIENT_ID", default="")
OPENVERSE_CLIENT_SECRET = env("OPENVERSE_CLIENT_SECRET", default="")
EUROPEANA_API_KEY = env("EUROPEANA_API_KEY", default="")
PAYSTACK_TEST_SECRET_KEY = env("PAYSTACK_TEST_SECRET_KEY", default="")
PAYSTACK_LIVE_SECRET_KEY = env("PAYSTACK_LIVE_SECRET_KEY", default="")
STORAGE_ENDPOINT_URL = env("STORAGE_ENDPOINT_URL", default="")
STORAGE_BUCKET = env("STORAGE_BUCKET", default="media")
STORAGE_ACCESS_KEY_ID = env("STORAGE_ACCESS_KEY_ID", default="")
STORAGE_SECRET_ACCESS_KEY = env("STORAGE_SECRET_ACCESS_KEY", default="")
CLOUD_TASKS_PROJECT = env("CLOUD_TASKS_PROJECT", default="")
CLOUD_TASKS_LOCATION = env("CLOUD_TASKS_LOCATION", default="europe-west3")
CLOUD_TASKS_QUEUE = env("CLOUD_TASKS_QUEUE", default="")
CLOUD_TASKS_SERVICE_ACCOUNT = env("CLOUD_TASKS_SERVICE_ACCOUNT", default="")

EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"
ANYMAIL = {
    "BREVO_API_KEY": env("BREVO_API_KEY", default=""),
    # "user:password" that Brevo sends as basic auth on webhook URLs. Without it the webhooks refuse everything.
    "WEBHOOK_SECRET": env("ANYMAIL_WEBHOOK_SECRET", default=""),
}
BREVO_SENDER_NAME = env("BREVO_SENDER_NAME", default="The Towncrier")
BREVO_SENDER_EMAIL = env("BREVO_SENDER_EMAIL", default="info@thetowncrier.fyi")
DEFAULT_FROM_EMAIL = f"{BREVO_SENDER_NAME} <{BREVO_SENDER_EMAIL}>"
EMAIL_DAILY_ALERT_THRESHOLD = env.int("EMAIL_DAILY_ALERT_THRESHOLD", default=300)
API_URL = env("API_URL", default="http://localhost:8000").rstrip("/")

ENVIRONMENT = env("ENVIRONMENT", default="development")
SENTRY_DSN = env("SENTRY_DSN", default="")
# The test suite reads the same .env; its deliberate errors must not reach Sentry.
if SENTRY_DSN and "pytest" not in sys.modules:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=ENVIRONMENT,
        traces_sample_rate=0.1 if ENVIRONMENT == "production" else 1.0,
        # Readers' emails, donations and story requests travel in bodies, query strings and local variables;
        # keep them out of Sentry. Errors still carry the stack trace, URL path and logs.
        data_collection={
            "user_info": False,
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "stack_frame_variables": False,
            "database_query_data": False,
        },
    )

SUPER_ADMIN_EMAIL = env("SUPER_ADMIN_EMAIL", default="")
SUPER_ADMIN_PASSWORD = env("SUPER_ADMIN_PASSWORD", default="")

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.authentication.NeonJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.accounts.permissions.IsAdmin"],
    "DEFAULT_THROTTLE_RATES": {
        "story_generation": "10/hour",
        "checkout": "30/hour",
        "payment_verify": "60/hour",
        "subscription_cancel": "20/hour",
        "admin_invite": "30/hour",
    },
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
    "UNAUTHENTICATED_USER": None,
    "COERCE_DECIMAL_TO_STRING": False,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Towncrier API",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "SubscriberStatusEnum": "apps.subscribers.models.NewsletterSubscriber.Status",
        "UserProfileStatusEnum": "apps.accounts.models.UserProfile.Status",
        "ReferralStatusEnum": "apps.accounts.models.Referral.Status",
        "StoryRequestStatusEnum": "apps.payments.models.StoryRequest.Status",
        "StoryRequestCategoryEnum": "apps.payments.models.StoryRequest.Category",
        "PaymentKindEnum": "apps.payments.models.Payment.Kind",
        "PaymentStatusEnum": "apps.payments.models.Payment.Status",
        "TokenPackEnum": "apps.payments.constants.TokenPack",
        "DonationStatusEnum": "apps.payments.models.Donation.Status",
        "InboxMessageStatusEnum": "apps.messaging.models.InboxMessage.Status",
        "OutboxEmailStatusEnum": "apps.messaging.models.OutboxEmail.Status",
        "UserStoryStatusEnum": ["draft", "published"],
    },
}

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {"httpx": {"level": "WARNING"}, "httpcore": {"level": "WARNING"}},
}
