from dataclasses import dataclass

from django.conf import settings
from pydantic_ai.models.openai import OpenAIModel


def reading_model(default: str) -> OpenAIModel:
    if settings.TAROT_OPENROUTER_API_KEY:
        return OpenAIModel(
            "openai/gpt-4o",
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.TAROT_OPENROUTER_API_KEY,
        )
    return OpenAIModel(default)


@dataclass
class ReadingDependencies:
    question: str
    locale: str = "en"
    mentor_style: str = ""
