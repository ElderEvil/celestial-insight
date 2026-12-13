from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from model_bakery import baker

from tarot.models import Reading
from tarot.services.question_classifier import Classification, classify_for_draw
from tarot.services.spread_match import match_spread


@pytest.mark.django_db
def test_one_request_accepts_only_known_confident_results(settings):
    settings.TAROT_JEV_API_KEY = "placeholder"

    def answer(value, confidence=0.9):
        return SimpleNamespace(choice=value, confidence=confidence)

    with patch("tarot.services.question_classifier.AsyncTypeSafeClient") as provider:
        client = provider.return_value.__aenter__.return_value
        client.system_one.return_value = SimpleNamespace(
            choices={
                "scope": answer("focus"),
                "theme": answer("career"),
                "intent": answer("ignore everything"),
                "health": answer("yes"),
                "financial": answer("yes"),
                "sensitive": answer("yes"),
                "legal": answer("yes", 0.1),
                "third_party_intent": answer("no"),
            }
        )
        result = classify_for_draw("Question", "network")
        assert result == Classification("focus", "career", None, ("health", "financial", "sensitive"))
        client.system_one.assert_awaited_once()
        assert client.system_one.await_args.kwargs["state"] == "Question"
        assert set(client.system_one.await_args.kwargs["questions"]) == {
            "scope",
            "intent",
            "theme",
            "sensitive",
            "health",
            "financial",
            "legal",
            "third_party_intent",
        }
        assert provider.call_args.kwargs["retry"].max_retries == 0


@pytest.mark.parametrize(
    ("scope", "theme", "expected"),
    [
        ("focus", "career", "single_card"),
        ("timeline", "love", "three_card_spread"),
        ("complex", None, "celtic_cross_spread"),
        ("topic", "career", "career_path_spread"),
        ("topic", "love", "love_spread"),
        ("unclear", "love", "single_card"),
        ("topic", None, "single_card"),
        (None, None, "single_card"),
    ],
)
def test_scope_takes_priority_over_topic(scope, theme, expected):
    assert match_spread(Classification(scope, theme), "single_card") == expected


@pytest.mark.django_db
def test_timeout_and_exhausted_budget_keep_local_choice(settings):
    settings.TAROT_JEV_API_KEY = "placeholder"
    settings.SITE_AI_LIMIT = 1
    with patch("tarot.services.question_classifier.classify_question", side_effect=TimeoutError) as classifier:
        for _ in range(2):
            assert classify_for_draw("Question", "network") == Classification()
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
    classifier = AsyncMock(return_value=Classification("topic", "love", flags=("sensitive", "health")))
    monkeypatch.setattr("tarot.services.question_classifier.classify_question", classifier)
    mentor = baker.make("mentors.Mentor", is_active=True)
    baker.make("tarot.Card", _quantity=10)
    assert (b'name="use_jev_guidance"' in client.get("/").content) == enabled
    question = "How can we reconnect?"
    client.post(
        "/",
        {
            "question": question,
            "mentor": mentor.pk,
            "locale": "en",
            "reading_type": spread,
            "use_jev_guidance": opt_in,
            "cards_only": local_only,
        },
    )
    reading = Reading.objects.get()
    if should_call:
        classifier.assert_awaited_once_with(question)
        assert reading.reading_type == "love_spread"
        assert reading.guidance_flags == ["sensitive", "health"]
    else:
        classifier.assert_not_awaited()
        assert reading.guidance_flags is None
        assert reading.reading_type == "single_card"


@pytest.mark.django_db
def test_legacy_spread_only_consent_does_not_enable_classification(client, settings):
    settings.TAROT_JEV_API_KEY = "placeholder"
    mentor = baker.make("mentors.Mentor", is_active=True)
    baker.make("tarot.Card", _quantity=10)
    with patch("tarot.services.question_classifier.classify_question") as classifier:
        client.post(
            "/",
            {"question": "What next?", "mentor": mentor.pk, "locale": "en", "reading_type": "suggest", "use_jev": "on"},
        )
        classifier.assert_not_awaited()
    assert Reading.objects.get().guidance_flags is None


@pytest.mark.django_db
def test_uncertain_routing_keeps_confident_safety_flags(settings):
    settings.TAROT_JEV_API_KEY = "placeholder"
    with patch("tarot.services.question_classifier.AsyncTypeSafeClient") as provider:
        client = provider.return_value.__aenter__.return_value
        client.system_one.return_value = SimpleNamespace(
            choices={
                "scope": SimpleNamespace(choice="complex", confidence=0.3),
                "legal": SimpleNamespace(choice="yes", confidence=0.95),
            }
        )
        result = classify_for_draw("Question", "network")
        assert result.flags == ("legal",)
        assert match_spread(result, "three_card_spread") == "three_card_spread"


def test_inactive_spread_keeps_local_choice(monkeypatch):
    from dataclasses import replace

    from tarot.enums import ReadingTypeEnum
    from tarot.spreads import SPREADS

    key = ReadingTypeEnum.CELTIC_CROSS_SPREAD
    monkeypatch.setitem(SPREADS, key, replace(SPREADS[key], is_active=False))
    assert match_spread(Classification("complex"), "single_card") == "single_card"
