#!/bin/bash
set -euo pipefail
engine=${CONTAINER_ENGINE:-docker}
container=$("$engine" run --detach --publish 127.0.0.1:18931:9090 \
  -e DJANGO_DEBUG=true -e DJANGO_DB_PATH=/tmp/smoke.sqlite3 -e OPENAI_API_KEY=ci-placeholder \
  -e TAROT_JEV_API_KEY=ci-placeholder "$1" sh -ec '
    python manage.py migrate --noinput
    python manage.py seed_demo
    exec uvicorn celestial_insight.asgi:application --host 0.0.0.0 --port 9090
  ')
trap '"$engine" logs "$container"; "$engine" rm -f "$container"' EXIT
curl --silent --show-error --fail --retry 20 --retry-all-errors --retry-delay 1 --max-time 5 http://127.0.0.1:18931/ready/
uv run --no-project --python 3.12 --with playwright==1.64.1 python ci/browser.py
