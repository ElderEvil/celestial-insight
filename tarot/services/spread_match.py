"""Select an active spread without changing the seeker's stored preferences."""

from tarot.enums import ReadingTypeEnum
from tarot.intents import ThemeOptions, ValidIntentOptions
from tarot.spread_matrix import suggest_spreads
from tarot.spreads import SPREADS

from .question_classifier import Classification

SCOPE_SPREADS = {
    "focus": ReadingTypeEnum.SINGLE_CARD,
    "timeline": ReadingTypeEnum.THREE_CARD_SPREAD,
    "complex": ReadingTypeEnum.CELTIC_CROSS_SPREAD,
}
TOPIC_SPREADS = {"career": ReadingTypeEnum.CAREER_PATH_SPREAD, "love": ReadingTypeEnum.LOVE_SPREAD}


def match_spread(result: Classification, fallback: str) -> str:
    candidate = SCOPE_SPREADS.get(result.scope)
    if result.scope == "topic":
        candidate = TOPIC_SPREADS.get(result.theme)
        if not candidate and result.theme in ThemeOptions and result.intent in ValidIntentOptions:
            candidate = suggest_spreads(ValidIntentOptions(result.intent), ThemeOptions(result.theme))[0]
    return candidate.value if candidate and SPREADS[candidate].is_active else fallback
