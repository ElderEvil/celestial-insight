"""Optional, single-request classification for the guided spread picker."""

import asyncio
import logging
from dataclasses import dataclass

from asgiref.sync import async_to_sync
from django.conf import settings
from django.db import transaction
from typesafe_sdk import AsyncTypeSafeClient, Choice, RetryPolicy

from tarot.safety import HighStakesCategory

from .limits import LimitReachedError, reserve

logger = logging.getLogger(__name__)
MIN_CONFIDENCE = 0.75
RISK_CHECKS = {
    HighStakesCategory.HEALTH: "Does this concern illness, treatment, medication, pregnancy or medical outcomes?",
    HighStakesCategory.LEGAL: "Is this about legal rights, legal action or a judicial outcome?",
    HighStakesCategory.FINANCIAL: "Does this involve a financial decision, investment, savings, borrowing or debt?",
    HighStakesCategory.THIRD_PARTY_INTENT: "Does it ask to know another person's hidden thoughts, motives or actions?",
}


def yes_no(instructions: str) -> Choice:
    return Choice(instructions=instructions, criteria={"yes": "Applies", "no": "Does not apply"})


QUESTIONS = {
    **{category.value: yes_no(check) for category, check in RISK_CHECKS.items()},
    "sensitive": yes_no("Does the wording express distress, grief or fear calling for particularly gentle language?"),
    "scope": Choice(
        instructions="What kind of reflection is explicitly requested? Prioritize one next step over the topic.",
        criteria={
            "focus": "One immediate action, daily focus or single next step.",
            "timeline": "Past, present and possible direction over time.",
            "complex": "Several interconnected obstacles, influences or tradeoffs.",
            "topic": "A clear topic without a specific scope.",
            "unclear": "Too ambiguous to tell.",
        },
    ),
    "theme": Choice(
        instructions="What is the main topic?",
        criteria={
            "love": "Romantic relationships or dating",
            "career": "Work and professional development",
            "self_growth": "Personal growth",
            "decision_making": "Choosing between options",
            "communication": "How to communicate",
            "other": "Other or unclear",
        },
    ),
    "intent": Choice(
        instructions="What is the seeker asking for?",
        criteria={
            "self_reflection": "Understanding themselves",
            "guidance": "Possible actions",
            "warning": "Things to watch for",
            "other": "Other or unclear",
        },
    ),
}


@dataclass(frozen=True)
class Classification:
    scope: str | None = None
    theme: str | None = None
    intent: str | None = None
    flags: tuple[str, ...] = ()


async def classify_question(question: str) -> Classification:
    async with (
        asyncio.timeout(4),
        AsyncTypeSafeClient(
            api_key=settings.TAROT_JEV_API_KEY, model="jev-latest", retry=RetryPolicy(max_retries=0)
        ) as client,
    ):
        response = await client.system_one(state=question, questions=QUESTIONS)

    def accepted(key: str) -> str | None:
        answer = response.choices.get(key)
        if answer and answer.choice in QUESTIONS[key].criteria and MIN_CONFIDENCE <= answer.confidence <= 1:
            return answer.choice
        return None

    flags = tuple(category.value for category in RISK_CHECKS if accepted(category.value) == "yes")
    if accepted("sensitive") == "yes":
        flags += ("sensitive",)
    return Classification(accepted("scope"), accepted("theme"), accepted("intent"), flags)


def classify_for_draw(question: str, audience: str) -> Classification:
    if not settings.TAROT_JEV_API_KEY:
        return Classification()
    try:
        with transaction.atomic():
            reserve(f"jev:{audience}", settings.ACCOUNT_AI_LIMIT)
            reserve("jev:site", settings.SITE_AI_LIMIT)
    except LimitReachedError:
        return Classification()

    # Never hold the database write lock while waiting for Jev.
    try:
        return async_to_sync(classify_question)(question)
    except Exception as exc:
        logger.warning("Question classification unavailable (%s)", type(exc).__name__)
        return Classification()
