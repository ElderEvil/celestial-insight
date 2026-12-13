from http import HTTPStatus

import pytest

from tarot.views import ANONYMOUS_OWNER_SESSION_KEY

LEGACY = "celestial-insight.evillab.tech"
CANONICAL = "arcana.evillab.tech"
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def domain_settings(settings):
    settings.ALLOWED_HOSTS = [LEGACY, CANONICAL]


@pytest.mark.parametrize("path", ["/?locale=uk", "/readings/12/?q=a%20b&x=1", "/telegram/?view=history"])
def test_old_links_keep_path_and_query(client, path):
    result = client.get(path, HTTP_HOST=LEGACY)
    assert result.status_code == HTTPStatus.MOVED_PERMANENTLY
    assert result.url == f"https://{CANONICAL}{path}"
    assert "no-store" in result["Cache-Control"]
    assert "Cookie" in result["Vary"]


def test_guest_keeps_access_on_original_host(client):
    session = client.session
    session[ANONYMOUS_OWNER_SESSION_KEY] = "existing"
    session.save()
    assert client.get("/readings/", HTTP_HOST=LEGACY).status_code == HTTPStatus.OK


def test_new_host_and_legacy_integrations_do_not_redirect(client, settings):
    settings.TAROT_JOURNEY_ENABLED = True
    assert client.get("/", HTTP_HOST=CANONICAL).status_code == HTTPStatus.OK
    assert client.get("/health/", HTTP_HOST=LEGACY).status_code == HTTPStatus.NO_CONTENT
    assert client.post("/telegram/webhook/", HTTP_HOST=LEGACY).status_code in (
        HTTPStatus.NOT_FOUND,
        HTTPStatus.FORBIDDEN,
    )


def test_arcana_icons_and_link_preview(client, settings):
    settings.TAROT_JOURNEY_ENABLED = True
    icon = client.get("/favicon.ico", HTTP_HOST=CANONICAL)
    assert icon.status_code == HTTPStatus.MOVED_PERMANENTLY
    assert icon.url == "/static/tarot/favicon.ico"

    home = client.get("/?locale=uk", HTTP_HOST=CANONICAL).content
    assert b"/static/tarot/favicon.svg" in home
    assert b"/static/tarot/apple-touch-icon.png" in home
    assert b"/static/tarot/site.webmanifest" in home
    assert b"https://arcana.evillab.tech/static/tarot/preview.png" in home
    assert b"og:image" not in client.get("/readings/", HTTP_HOST=CANONICAL).content
