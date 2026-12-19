# ruff: noqa: RUF001
"""Deck lettering and original line emblems for the reading view."""

from django import template
from django.conf import settings
from django.utils.html import format_html, format_html_join
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from tarot.guide_voices import VOICES

register = template.Library()

# Each major arcana has its own emblem in a 64 by 64 view box.
MAJORS = {
    "the-fool": ("Блазень", "M8 51h22V40H8m14 0L42 13l-4 17-12 4m2-2-7-7M45 48l6-5 6 5-6 6Z"),
    "the-magician": ("Маг", "M32 30C4 0 4 60 32 30S60 60 32 30M32 5v12M12 51h40M21 51v9m22-9v9"),
    "the-high-priestess": ("Верховна Жриця", "M9 10v44m46-44v44M21 23a13 13 0 1 0 22 0 12 12 0 0 1-22 0ZM32 8v12"),
    "the-empress": ("Імператриця", "M32 4C8 4 8 37 32 37S56 4 32 4M32 37v23m-9-10h18M21 14l4 11h14l4-11-11 7Z"),
    "the-emperor": ("Імператор", "M5 17l14 9L32 8l13 18 14-9-8 29H13ZM14 51h36M32 23v16m-6-9h12"),
    "the-hierophant": ("Ієрофант", "M32 5v50M24 14h16M19 24h26M14 34h36M11 58l21-10 21 10"),
    "the-lovers": ("Закохані", "M32 53C-19 22 19 1 32 22 45 1 83 22 32 53ZM26 28l6 9 6-9"),
    "the-chariot": (
        "Колісниця",
        "M5 19h54L46 40H18ZM32 19V6m-9 1h18M22 48a6 6 0 1 1-12 0 6 6 0 1 1 12 0m32 0a6 6 0 1 1-12 0 6 6 0 1 1 12 0",
    ),
    "strength": ("Сила", "M32 4l21 8 4 23-25 24L7 35l4-23ZM15 24l11 4m23-4-11 4M25 38h14l-7 8Z"),
    "the-hermit": ("Відлюдник", "M24 13Q32-2 40 13M14 22l18-11 18 11ZM20 22v29h24V22M32 28l5 9-5 9-5-9ZM16 55h32"),
    "wheel-of-fortune": (
        "Колесо Фортуни",
        "M55 32a23 23 0 1 1-46 0 23 23 0 1 1 46 0M6 32h52M32 6v52M13 13l38 38M13 51l38-38",
    ),
    "justice": (
        "Справедливість",
        "M32 6v50m-12 0h24M9 17h46M13 17 4 36h18ZM51 17l-9 19h18ZM4 36q9 14 18 0m20 0q9 14 18 0",
    ),
    "the-hanged-man": ("Повішений", "M8 7h48M32 7v30L18 21h14m-14 8 14 9 14-9M40 48a8 8 0 1 1-16 0 8 8 0 1 1 16 0"),
    "death": ("Смерть", "M12 10h40M12 54h40M16 10q0 13 16 22T48 54M48 10q0 13-16 22T16 54M22 48l10-8 10 8Z"),
    "temperance": (
        "Помірність",
        "M6 12h21q0 20-21 0ZM16 22v14m-6 0h12M37 33h21q0 20-21 0ZM48 43v13m-6 0h12M25 19l16 10m-18-4 13 9",
    ),
    "the-devil": ("Диявол", "M7 6q0 22 16 19L32 12l9 13Q57 28 57 6 65 31 49 34L32 56 15 34Q-1 31 7 6ZM23 32l9 10 9-10"),
    "the-tower": ("Вежа", "M15 56h34L44 25H20ZM30 56V42h5v14M42 3 23 15h10l-6 15 19-18H35Z"),
    "the-star": ("Зірка", "M32 3l5 21 16-13-13 16 21 5-21 5 13 16-16-13-5 21-5-21-16 13 13-16-21-5 21-5-13-16 16 13Z"),
    "the-moon": ("Місяць", "M43 9a24 24 0 1 0 12 30A21 21 0 0 1 43 9ZM45 14v15m-7-7h14"),
    "the-sun": (
        "Сонце",
        "M48 32a16 16 0 1 1-32 0 16 16 0 1 1 32 0M32 2v10m0 40v10"
        "M2 32h10m40 0h10M11 11l7 7m28 28 7 7M11 53l7-7m28-28 7-7",
    ),
    "judgement": ("Суд", "M7 26h17L51 9v38L24 32H7ZM45 13v30M20 40l-4 10m14-8v14m10-10 5 8"),
    "the-world": (
        "Світ",
        "M56 32a24 24 0 1 1-48 0 24 24 0 1 1 48 0M8 32h48"
        "M32 8q-26 24 0 48 26-24 0-48ZM13 18q19 10 38 0M13 46q19-10 38 0",
    ),
}
SUITS = {
    "wands": ("Жезлів", "M14 54 49 9l4 4-35 45ZM27 36Q9 30 16 14q13 7 11 22ZM39 31q9-5 18 2-12 10-24 3"),
    "cups": ("Кубків", "M12 12h40q0 26-20 26T12 12ZM14 18H5q0 14 15 14m30-14h9q0 14-15 14M32 38v14L18 56h28L32 52"),
    "swords": ("Мечів", "M32 4l6 11-2 27h-8l-2-27ZM16 39l5 4h22l5-4M32 43v13m-5 0h10M32 13v24"),
    "pentacles": ("Пентаклів", "M58 32a26 26 0 1 1-52 0 26 26 0 1 1 52 0M32 11l12 37-31-23h38L20 48Z"),
}
RANKS = (
    "Туз",
    "Двійка",
    "Трійка",
    "Четвірка",
    "П’ятірка",
    "Шістка",
    "Сімка",
    "Вісімка",
    "Дев’ятка",
    "Десятка",
    "Паж",
    "Лицар",
    "Королева",
    "Король",
)

# A pip is (centre x, centre y, scale, rotation) in the 64 by 64 emblem cell.
# Every pip reuses its suit's original line glyph, scaled down and arranged so
# the count on the card can be read at a glance.
Pip = tuple[float, float, float, float]


def _grid(rows: tuple[tuple[float, tuple[float, ...]], ...], scale: float) -> tuple[Pip, ...]:
    return tuple((x, y, scale, 0.0) for y, xs in rows for x in xs)


_PAIR = ((15.0, 32.0, 0.46, 0.0), (49.0, 32.0, 0.46, 0.0))
_CROSSED = ((23.0, 32.0, 0.46, 32.0), (41.0, 32.0, 0.46, -32.0))
_THREE = _grid(((14.0, (32.0,)), (49.0, (12.0, 52.0))), 0.40)
_FOUR = _grid(((14.0, (14.0, 50.0)), (50.0, (14.0, 50.0))), 0.38)
_FIVE = (
    (11.0, 11.0, 0.33, 0.0),
    (53.0, 11.0, 0.33, 0.0),
    (32.0, 32.0, 0.33, 0.0),
    (11.0, 53.0, 0.33, 0.0),
    (53.0, 53.0, 0.33, 0.0),
)
_SIX = _grid(((16.0, (10.0, 32.0, 54.0)), (48.0, (10.0, 32.0, 54.0))), 0.30)
# Six around one: a ring of six with the seventh pip at the centre.
_SEVEN = _grid(((12.08, (20.5, 43.5)), (32.0, (9.0, 32.0, 55.0)), (51.92, (20.5, 43.5))), 0.28)
_EIGHT = _grid(((9.0, (9.0, 32.0, 55.0)), (32.0, (20.5, 43.5)), (55.0, (9.0, 32.0, 55.0))), 0.27)
_NINE = _grid(
    ((8.5, (8.5, 32.0, 55.5)), (32.0, (8.5, 32.0, 55.5)), (55.5, (8.5, 32.0, 55.5))),
    0.26,
)
_TEN_ROWS = _grid(
    ((8.0, (6.0, 23.33, 40.67, 58.0)), (32.0, (9.0, 32.0, 55.0)), (56.0, (9.0, 32.0, 55.0))),
    0.23,
)
_TEN_ARC = _grid(
    ((8.0, (9.0, 32.0, 55.0)), (32.0, (6.0, 23.33, 40.67, 58.0)), (56.0, (9.0, 32.0, 55.0))),
    0.23,
)
# Tree of Life: three on each pillar and four on the central axis.
_TEN_TREE = tuple(
    (x, y, 0.21, 0.0)
    for x, ys in ((10.0, (15.0, 33.0, 49.0)), (54.0, (15.0, 33.0, 49.0)), (32.0, (7.0, 25.0, 40.5, 57.0)))
    for y in ys
)
PIP_LAYOUTS: dict[str, dict[int, tuple[Pip, ...]]] = {
    "swords": {2: _CROSSED, 3: _THREE, 4: _FOUR, 5: _FIVE, 6: _SIX, 7: _SEVEN, 8: _EIGHT, 9: _NINE, 10: _TEN_ROWS},
    "wands": {2: _PAIR, 3: _THREE, 4: _FOUR, 5: _FIVE, 6: _SIX, 7: _SEVEN, 8: _EIGHT, 9: _NINE, 10: _TEN_ROWS},
    "cups": {2: _PAIR, 3: _THREE, 4: _FOUR, 5: _FIVE, 6: _SIX, 7: _SEVEN, 8: _EIGHT, 9: _NINE, 10: _TEN_ARC},
    "pentacles": {2: _PAIR, 3: _THREE, 4: _FOUR, 5: _FIVE, 6: _SIX, 7: _SEVEN, 8: _EIGHT, 9: _NINE, 10: _TEN_TREE},
}
_WIDE_PIP_SCALE = 0.3
_PIP_STROKE_WIDE = 1.4
_PIP_STROKE_FINE = 1.2


@register.filter
def emblem(card):
    return MAJORS.get(card.slug, SUITS.get(card.slug.split("-")[-1], MAJORS["the-star"]))[1]


def _pip_transform(cx: float, cy: float, scale: float, rotation: float) -> str:
    return f"translate({cx:g} {cy:g}) scale({scale:g}) rotate({rotation:g}) translate(-32 -32)"


@register.filter
def card_emblem(card):
    """Return the emblem markup for a card, repeating suit pips for Ace through Ten."""
    suit = SUITS.get(card.slug.split("-")[-1])
    if card.slug in MAJORS or suit is None:
        return format_html(
            '<path d="{}" transform="translate(12 35)" stroke-width="1.7" stroke-linejoin="round" />',
            emblem(card),
        )
    layout = PIP_LAYOUTS.get(card.slug.split("-")[-1], {}).get(card.number)
    if not layout:
        if card.number == 1:
            return format_html(
                '<path class="pip" d="{}" transform="translate(12 35)" stroke-width="1.7" stroke-linejoin="round" />',
                suit[1],
            )
        return format_html(
            '<path d="{}" transform="translate(12 35)" stroke-width="1.7" stroke-linejoin="round" />',
            suit[1],
        )
    paths = format_html_join(
        "\n",
        '<path class="pip" d="{}" transform="{}" stroke-width="{}" stroke-linejoin="round" />',
        (
            (
                suit[1],
                _pip_transform(cx, cy, scale, rotation),
                f"{(_PIP_STROKE_WIDE if scale >= _WIDE_PIP_SCALE else _PIP_STROKE_FINE) / scale:.2f}",
            )
            for cx, cy, scale, rotation in layout
        ),
    )
    return format_html('<g transform="translate(12 35)">\n{}\n</g>', paths)


@register.filter
def card_title(card):
    if get_language() != "uk":
        return card.name
    if card.slug in MAJORS:
        return MAJORS[card.slug][0]
    suit = SUITS.get(card.slug.split("-")[-1])
    if suit and card.number and 1 <= card.number <= len(RANKS):
        return f"{RANKS[card.number - 1]} {suit[0]}"
    return card.name


@register.filter
def meaning(item):
    return item.card.localized_meaning(item.orientation, get_language())


@register.filter
def thumbnail(path: str) -> str:
    if path in (
        "mentors/neutral.jpg",
        "mentors/milo.jpg",
        "mentors/lollykiddie.jpg",
        "mentors/elaria.jpg",
        "mentors/thalos.jpg",
        "mentors/morrow.jpg",
        "mentors/vespera.jpg",
    ):
        return path.replace(".jpg", ".webp")
    return ""


@register.filter
def short_name(name: str) -> str:
    return name.partition(" — ")[0]


REFLECTIONS = {
    "Focus": _("What stands out when you look at your question through this card?"),
    "Past": _("What past experience might still be shaping your choices?"),
    "Present": _("Where do you recognize this pattern in your life right now?"),
    "Future": _("What small step could change where things are heading?"),
    "Challenge": _("What feels hardest to face about this situation?"),
    "Foundation": _("Which belief are you taking for granted?"),
    "Possibility": _("What would you like to make room for?"),
    "Near Future": _("What could you try in the next few days?"),
    "Self": _("What part of this situation can you influence?"),
    "Environment": _("Who or what around you could offer support?"),
    "Hopes and Fears": _("What hope might be hiding behind a worry?"),
    "Outcome": _("What would a good outcome look like to you?"),
    "Current Path": _("What part of your work still feels meaningful?"),
    "Strength": _("When have you used this strength before?"),
    "Next Step": _("What is one action you could take this week?"),
    "Growth": _("Which skill would you like to develop next?"),
    "You": _("What do you need from this connection?"),
    "Connection": _("What have you observed directly between you?"),
    "Path One": _("What might you gain by choosing the first path?"),
    "Path Two": _("What would feel different about the second path?"),
    "Guidance": _("Which boundary or value matters most to you here?"),
}


@register.filter
def reflection(role: str):
    return REFLECTIONS.get(role, "")


@register.simple_tag
def ai_provider() -> str:
    return _("OpenAI via OpenRouter") if settings.TAROT_OPENROUTER_API_KEY else "OpenAI"


@register.filter
def guide_voice(mentor):
    slug = mentor.slug if mentor and mentor.is_active else None
    return VOICES.get(slug, VOICES["neutral-reader"])
