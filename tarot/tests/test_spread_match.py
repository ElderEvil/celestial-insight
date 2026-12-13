from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from model_bakery import baker

from tarot.models import Reading
from tarot.services.spread_match import classify_spread, match_spread


@pytest.mark.parametrize(
    ("choice", "confidence", "expected"),
    [
        ("love_spread", 0.9, "love_spread"),
        ("career_path_spread", 0.3, None),
        ("horseshoe_spread", 1.0, None),
    ],
)
def test_only_confident_active_matches_are_accepted(settings, choice, confidence, expected):
    from asgiref.sync import async_to_sync

    settings.TAROT_JEV_API_KEY = "placeholder"
    with patch("tarot.services.spread_match.AsyncTypeSafeClient") as provider:
        client = provider.return_value.__aenter__.return_value
        client.system_one.return_value = SimpleNamespace(
            choices={"spread": SimpleNamespace(choice=choice, confidence=confidence)}
        )
        assert async_to_sync(classify_spread)("Question") == expected
        assert client.system_one.await_args.kwargs["state"] == "Question"


@pytest.mark.django_db
def test_timeout_and_exhausted_budget_keep_local_choice(settings):
    settings.TAROT_JEV_API_KEY = "placeholder"
    settings.SITE_AI_LIMIT = 1
    with patch("tarot.services.spread_match.classify_spread", side_effect=TimeoutError) as classifier:
        for _ in range(2):
            assert match_spread("Question", "single_card", "network") == "single_card"
        classifier.assert_awaited_once()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("spread", "opt_in", "local_only", "enabled", "should_call"),
    [
        ("suggest", True, False, True, True),
        ("suggest", False, False, True, False),
        ("suggest", True, True, True, False),
        ("suggest", True, False, False, False),
        ("single_card", True, False, True, False),
    ],
)
def test_question_is_sent_only_for_opted_in_suggestions(  # noqa: PLR0913
    client, settings, monkeypatch, spread, opt_in, local_only, enabled, should_call
):
    settings.TAROT_JEV_API_KEY = "placeholder" if enabled else ""
    classifier = AsyncMock(return_value="love_spread")
    monkeypatch.setattr("tarot.services.spread_match.classify_spread", classifier)
    mentor = baker.make("mentors.Mentor", is_active=True)
    baker.make("tarot.Card", _quantity=10)
    assert (b'name="use_jev"' in client.get("/").content) == enabled
    question = "How can we reconnect?"
    client.post(
        "/",
        {
            "question": question,
            "mentor": mentor.pk,
            "locale": "en",
            "reading_type": spread,
            "use_jev": opt_in,
            "cards_only": local_only,
        },
    )
    reading = Reading.objects.get()
    if should_call:
        classifier.assert_awaited_once_with(question)
        assert reading.reading_type == "love_spread"
    else:
        classifier.assert_not_awaited()
        assert reading.reading_type == "single_card"
