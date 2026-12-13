from http import HTTPStatus
from unittest.mock import AsyncMock

import pytest
from asgiref.sync import async_to_sync
from django.core.management import call_command
from django.utils import timezone, translation
from model_bakery import baker

from tarot.models import Card, DailyUsage, Reading
from tarot.services.interpretation_service import generate_interpretation, retry_interpretation
from tarot.templatetags.deck import card_title, emblem


@pytest.fixture
def draw(db, client):
    mentor = baker.make("mentors.Mentor", is_active=True)
    baker.make(Card, _quantity=12)
    response = client.post(
        "/",
        {
            "question": "What can I learn?",
            "mentor": mentor.pk,
            "locale": "uk",
            "intent": "guidance",
            "theme": "career",
            "tone": "serious",
            "reading_type": "suggest",
        },
        HTTP_HX_REQUEST="true",
    )
    reading = Reading.objects.get()
    assert response["HX-Push-Url"] == f"/readings/{reading.pk}/"
    assert reading.reading_type == "three_card_spread"
    assert reading.tone == "serious"
    return reading


@pytest.mark.django_db
def test_anonymous_history_and_limits(draw, client, settings):
    assert draw.question in client.get("/readings/").content.decode()
    assert draw.question not in client.__class__().get("/readings/").content.decode()
    settings.ANONYMOUS_AI_LIMIT = 0
    response = client.post(f"/readings/{draw.pk}/interpret/", HTTP_HX_REQUEST="true")
    assert response.status_code == HTTPStatus.TOO_MANY_REQUESTS
    assert not DailyUsage.objects.filter(bucket="site").exists()
    assert b'hx-trigger="load"' not in response.content


@pytest.mark.django_db
def test_only_failed_draws_can_retry(draw):
    fake = AsyncMock()
    fake.run.side_effect = RuntimeError("offline")
    async_to_sync(retry_interpretation)(draw.pk, interpreter=fake)
    fake.run.assert_not_called()
    async_to_sync(generate_interpretation)(draw.pk, interpreter=fake)
    async_to_sync(generate_interpretation)(draw.pk, interpreter=fake)
    fake.run.assert_awaited_once()
    for _ in range(3):
        async_to_sync(retry_interpretation)(draw.pk, interpreter=fake)
    draw.refresh_from_db()
    assert draw.attempts == fake.run.await_count == 3  # noqa: PLR2004
    assert draw.interpretation_status == "failed"


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["pending", "completed"])
def test_in_progress_or_completed_cannot_charge_again(draw, status):
    draw.interpretation_status = status
    draw.started_at = timezone.now() if status == "pending" else None
    draw.save()
    fake = AsyncMock()
    async_to_sync(generate_interpretation)(draw.pk, interpreter=fake)
    async_to_sync(retry_interpretation)(draw.pk, interpreter=fake)
    fake.run.assert_not_called()
    assert not DailyUsage.objects.filter(bucket="site").exists()


@pytest.mark.django_db
def test_readiness_and_full_deck(client):
    assert client.get("/health/").status_code == HTTPStatus.NO_CONTENT
    assert client.get("/ready/").status_code == HTTPStatus.SERVICE_UNAVAILABLE
    call_command("seed_demo", verbosity=0)
    assert client.get("/ready/").status_code == HTTPStatus.NO_CONTENT
    assert not client.cookies
    with translation.override("uk"):
        cards = list(Card.objects.all())
        assert all(card_title(card) != card.name and emblem(card) for card in cards)
        assert len({card_title(card) for card in cards}) == len(cards)


@pytest.mark.django_db
def test_api_session_writes_require_csrf(client, django_user_model):
    browser = client.__class__(enforce_csrf_checks=True)
    browser.force_login(django_user_model.objects.create_user(username="account"))
    assert browser.post("/api/tarot/readings?mentor_id=1&question=test").status_code == HTTPStatus.FORBIDDEN
    assert browser.post("/api/mentors/test").status_code == HTTPStatus.FORBIDDEN
