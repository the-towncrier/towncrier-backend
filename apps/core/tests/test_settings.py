import os
import subprocess
import sys

from django.conf import settings

FILE_SETTINGS = {
    "DJANGO_SECRET_KEY": "from-file",
    "DATABASE_URL": "postgres://u:p@localhost:5432/db",
    "NEON_AUTH_URL": "https://auth.example.test",
    "NEON_AUTH_JWKS_URL": "https://auth.example.test/jwks.json",
    "SITE_URL": "https://from-file.example.test",
}


def test_settings_load_from_the_file_named_by_env_file(tmp_path):
    env_file = tmp_path / "backend-env"
    env_file.write_text("".join(f"{name}={value}\n" for name, value in FILE_SETTINGS.items()))
    environment = {name: value for name, value in os.environ.items() if name not in FILE_SETTINGS}
    environment.update(ENV_FILE=str(env_file), SENTRY_DSN="")

    result = subprocess.run(
        [sys.executable, "-c", "from config import settings; print(settings.SITE_URL)"],
        cwd=settings.BASE_DIR,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.stdout.strip() == FILE_SETTINGS["SITE_URL"], result.stderr
