import asyncio
from datetime import timedelta

from asgiref.sync import sync_to_async
from django.db import transaction
from django.utils import timezone

from tarot.agents.celestial_agent import CelestialInsightResponse, celestial_agent
from tarot.agents.common import ReadingDependencies
from tarot.guide_voices import VOICES
from tarot.intents import ToneOptions, ValidIntentOptions
from tarot.models import Reading, ReadingCard
from tarot.safety import safety_prompt_context, validate_reflective_response
from tarot.spread_purpose import SPREAD_PURPOSE
from tarot.tones import TONE_MODIFIERS, TONE_PROMPTS
from users.services.credits import post_credit

from .activity import count_event
from .limits import reserve_ai


def _card_line(item: ReadingCard, locale: str) -> str:
    return (
        f"reading_card_id={item.id}; position={item.position}; role={item.role}; "
        f"card={item.card.name}; orientation={item.orientation}; "
        f"keywords={item.card.localized_keywords(locale)}; "
        f"meaning={item.card.localized_meaning(item.orientation, locale)}"
    )


def build_interpretation_prompt(reading: Reading, cards: list[ReadingCard]) -> str:
    mentor_style = (
        reading.mentor.style_instruction or reading.mentor.specialization if reading.mentor else "calm and thoughtful"
    )
    voice = VOICES.get(reading.mentor.slug) if reading.mentor and reading.mentor.is_active else None
    if voice:
        mentor_style = f"{mentor_style} {voice.direction}"
    modifier = TONE_MODIFIERS[ValidIntentOptions(reading.intent), ToneOptions(reading.tone)]
    card_lines = [_card_line(item, reading.locale) for item in cards]
    return "\n".join(
        [
            f"Question: {reading.question}",
            f"Locale: {reading.locale}",
            f"Mentor style: {mentor_style}",
            f"Purpose: {SPREAD_PURPOSE.get(reading.reading_type, '')}",
            f"Theme: {reading.theme}. Intent: {reading.intent}. Tone: {TONE_PROMPTS[modifier]}",
            f"Safety: {safety_prompt_context(reading.question, reading.guidance_flags)}",
            "Use reflective, non-deterministic language. The saved draw is authoritative:",
            *card_lines,
        ]
    )


def validate_interpretation(response: CelestialInsightResponse, cards: list[ReadingCard]) -> None:
    expected = {(item.id, item.position) for item in cards}
    received = {(item.reading_card_id, item.position) for item in response.positions}
    if received != expected or len(response.positions) != len(cards):
        message = "Interpretation must contain every persisted reading-card ID and position exactly once."
        raise ValueError(message)


MAX_ATTEMPTS = 3


@transaction.atomic
def _load_for_interpretation(
    reading_id: int, *, retry: bool, token_cost: int, use_credit: bool
) -> tuple[Reading, list[ReadingCard], bool]:
    reading = Reading.objects.select_for_update().select_related("mentor").get(id=reading_id)
    now = timezone.now()
    if reading.started_at and reading.started_at < now - timedelta(minutes=3):
        reading.started_at = None
        reading.interpretation_status = Reading.InterpretationStatus.FAILED
        reading.save(update_fields=["started_at", "interpretation_status"])
    expected = Reading.InterpretationStatus.FAILED if retry else Reading.InterpretationStatus.PENDING
    if reading.started_at or reading.interpretation_status != expected or reading.attempts >= MAX_ATTEMPTS:
        return reading, [], False
    cards = list(reading.cards.select_related("card").order_by("position"))
    if not cards:
        message = "A persisted draw is required before interpretation."
        raise ValueError(message)

    charge = reserve_ai(reading.user_id, reading.audience_key, token_cost, use_credit=use_credit)
    reading.attempts += 1
    reading.started_at = now
    reading.interpretation_status = Reading.InterpretationStatus.PENDING
    reading.interpretation_error = ""
    reading.save(update_fields=["started_at", "attempts", "interpretation_status", "interpretation_error"])
    return reading, cards, charge


def _save_completed_interpretation(
    reading_id: int,
    response: CelestialInsightResponse,
    *,
    charge: bool,
    attempt: int,
) -> Reading:
    with transaction.atomic():
        reading = Reading.objects.select_for_update().get(id=reading_id)
        if reading.attempts != attempt or not reading.started_at:
            return reading
        if charge:
            post_credit(reading.user_id, f"interpretation:{reading.pk}", -1)
        cards = list(reading.cards.order_by("position"))
        validate_interpretation(response, cards)
        response_by_id = {item.reading_card_id: item for item in response.positions}
        for card in cards:
            card.interpretation = response_by_id[card.id].interpretation
        ReadingCard.objects.bulk_update(cards, ["interpretation"])

        count_event("completed")
        reading.celestial_insight = response.text
        reading.interpretation_status = Reading.InterpretationStatus.COMPLETED
        reading.interpretation_error = ""
        reading.started_at = None
        reading.save(update_fields=["started_at", "celestial_insight", "interpretation_status", "interpretation_error"])
        return reading


@transaction.atomic
def _save_failed_interpretation(reading_id: int, error: Exception, attempt: int) -> Reading:
    reading = Reading.objects.select_for_update().get(id=reading_id)
    if reading.attempts != attempt or not reading.started_at:
        return reading
    reading.interpretation_status = Reading.InterpretationStatus.FAILED
    count_event("failures")
    reading.started_at = None
    reading.interpretation_error = (
        str(error)[:1000] if isinstance(error, RuntimeError | ValueError) else type(error).__name__
    )
    reading.save(update_fields=["started_at", "interpretation_status", "interpretation_error"])
    return reading


async def generate_interpretation(
    reading_id: int, interpreter=celestial_agent, *, retry: bool = False, token_cost: int = 0, use_credit: bool = False
) -> Reading:
    reading, cards, charge = await sync_to_async(_load_for_interpretation, thread_sensitive=True)(
        reading_id, retry=retry, token_cost=token_cost, use_credit=use_credit
    )
    if not cards:
        return reading
    prompt = build_interpretation_prompt(reading, cards)
    deps = ReadingDependencies(
        question=reading.question,
        locale=reading.locale,
        mentor_style=(reading.mentor.style_instruction or reading.mentor.specialization) if reading.mentor else "",
    )

    try:
        async with asyncio.timeout(90):
            result = await interpreter.run(prompt, deps=deps)
        response = result.data
        validate_interpretation(response, cards)
        validate_reflective_response(reading.question, response, reading.guidance_flags)
    except Exception as error:  # Provider and schema failures share the persisted failed state.
        return await sync_to_async(_save_failed_interpretation, thread_sensitive=True)(
            reading_id, error, reading.attempts
        )

    return await sync_to_async(_save_completed_interpretation, thread_sensitive=True)(
        reading_id, response, charge=charge, attempt=reading.attempts
    )


async def retry_interpretation(reading_id: int, interpreter=celestial_agent, *, use_credit: bool = False) -> Reading:
    return await generate_interpretation(reading_id, interpreter=interpreter, retry=True, use_credit=use_credit)
