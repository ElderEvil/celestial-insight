"""Optional question-based spread matching before a draw is persisted."""

import asyncio
import logging

from asgiref.sync import async_to_sync
from django.conf import settings
from django.db import transaction
from typesafe_sdk import AsyncTypeSafeClient, Choice

from tarot.enums import ReadingTypeEnum
from tarot.spreads import SPREADS

from .limits import LimitReachedError, reserve

logger = logging.getLogger(__name__)
MIN_CONFIDENCE = 0.75
CRITERIA = {
    ReadingTypeEnum.SINGLE_CARD: "One immediate focus, a daily reflection or a single next step.",
    ReadingTypeEnum.THREE_CARD_SPREAD: "How a situation has evolved, its current state and possible direction.",
    ReadingTypeEnum.CELTIC_CROSS_SPREAD: "A complex situation with competing factors, obstacles and influences.",
    ReadingTypeEnum.CAREER_PATH_SPREAD: "Work, job changes, professional development or career decisions.",
    ReadingTypeEnum.LOVE_SPREAD: "Romantic relationships, dating, partnership or choosing between romantic paths.",
}


async def classify_spread(question: str) -> str | None:
    choices = {key.value: description for key, description in CRITERIA.items() if SPREADS[key].is_active}
    async with (
        asyncio.timeout(4),
        AsyncTypeSafeClient(api_key=settings.TAROT_JEV_API_KEY, model="jev-latest") as client,
    ):
        response = await client.system_one(
            state=question,
            questions={"spread": Choice(instructions="Which tarot spread best fits this question?", criteria=choices)},
        )
    match = response.choices["spread"]
    if match.choice in choices and match.confidence >= MIN_CONFIDENCE:
        return match.choice
    return None


def match_spread(question: str, fallback: str, audience: str) -> str:
    if not settings.TAROT_JEV_API_KEY:
        return fallback
    try:
        with transaction.atomic():
            reserve(f"jev:{audience}", settings.ACCOUNT_AI_LIMIT)
            reserve("jev:site", settings.SITE_AI_LIMIT)
    except LimitReachedError:
        return fallback

    # Never hold a database write lock across the provider call.
    try:
        return async_to_sync(classify_spread)(question) or fallback
    except Exception as exc:
        logger.warning("Spread matching unavailable (%s)", type(exc).__name__)
        return fallback
