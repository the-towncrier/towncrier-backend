FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
ENV PATH="/app/.venv/bin:$PATH"

# collectstatic loads the settings, which require these; the real ones come from the runtime env.
RUN DJANGO_SECRET_KEY=build-only DATABASE_URL=postgres://build NEON_AUTH_URL=build NEON_AUTH_JWKS_URL=build \
    python manage.py collectstatic --noinput

RUN useradd --create-home app && chown -R app /app
USER app

CMD ["sh", "-c", "python manage.py migrate --noinput && { python manage.py seed_super_admin --if-configured || echo 'Super admin not seeded'; } && exec gunicorn config.wsgi:application -c gunicorn.conf.py"]
