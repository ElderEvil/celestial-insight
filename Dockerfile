FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim@sha256:e5b65587bce7de595f299855d7385fe7fca39b8a74baa261ba1b7147afa78e58
WORKDIR /app
ENV UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY manage.py ./
COPY celestial_insight ./celestial_insight
COPY locale ./locale
COPY mentors ./mentors
COPY tarot ./tarot
COPY users ./users
RUN DJANGO_DEBUG=true OPENAI_API_KEY=build-placeholder python manage.py collectstatic --noinput --verbosity 0
ENV DJANGO_DEBUG=false DJANGO_SETTINGS_MODULE=celestial_insight.settings
USER 10001:10001
ENTRYPOINT []
CMD ["uvicorn", "celestial_insight.asgi:application", "--host", "0.0.0.0", "--port", "9090", "--no-access-log"]
