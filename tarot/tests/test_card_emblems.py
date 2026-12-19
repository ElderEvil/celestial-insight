"""Counted suit pips for the minor arcana card faces."""

from http import HTTPStatus

import pytest
from bs4 import BeautifulSoup
from django.test import Client
from model_bakery import baker

from tarot.models import Card, Reading, ReadingCard
from tarot.templatetags.deck import MAJORS, SUITS, card_emblem
from tarot.views import ANONYMOUS_OWNER_SESSION_KEY

PIP_RANKS = ("ace", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
COURT_RANKS = ("page", "knight", "queen", "king")


def fragment(markup: str) -> BeautifulSoup:
    return BeautifulSoup(f'<svg xmlns="http://www.w3.org/2000/svg">{markup}</svg>', "html.parser")


@pytest.mark.parametrize("suit", sorted(SUITS))
@pytest.mark.parametrize(("number", "rank"), list(enumerate(PIP_RANKS, start=1)))
def test_minor_pip_cards_show_their_number_of_pips(suit, number, rank):
    paths = fragment(str(card_emblem(Card(slug=f"{rank}-of-{suit}", number=number)))).select("path.pip")

    assert len(paths) == number
    assert all(path.get("d") for path in paths)
    assert len({path.get("transform") for path in paths}) == number


@pytest.mark.parametrize("suit", sorted(SUITS))
@pytest.mark.parametrize(("number", "rank"), list(enumerate(COURT_RANKS, start=11)))
def test_court_cards_keep_their_single_suit_emblem(suit, number, rank):
    paths = fragment(str(card_emblem(Card(slug=f"{rank}-of-{suit}", number=number)))).select("path")

    assert len(paths) == 1
    assert not paths[0].get("class")
    assert paths[0].get("d") == SUITS[suit][1]


@pytest.mark.parametrize("slug", sorted(MAJORS))
def test_major_arcana_keep_their_single_emblem(slug):
    paths = fragment(str(card_emblem(Card(slug=slug, number=None)))).select("path")

    assert len(paths) == 1
    assert not paths[0].get("class")
    assert paths[0].get("d") == MAJORS[slug][1]


@pytest.mark.django_db
def test_reading_page_renders_counted_pips_and_preserves_a_court_card():
    client = Client()
    session = client.session
    session[ANONYMOUS_OWNER_SESSION_KEY] = "owner-key"
    session.save()
    mentor = baker.make("mentors.Mentor", is_active=True)
    suit = baker.make("tarot.Suit", name="Cups")
    reading = Reading.objects.create(
        question="What should I notice?",
        reading_type="three_card_spread",
        mentor=mentor,
        anonymous_owner_key="owner-key",
        locale="en",
    )
    cards = (
        ("ten-of-cups", "Ten of Cups", 10),
        ("three-of-swords", "Three of Swords", 3),
        ("king-of-pentacles", "King of Pentacles", 14),
    )
    for position, (slug, name, number) in enumerate(cards, start=1):
        card = Card.objects.create(
            name=name,
            slug=slug,
            number=number,
            suit=suit,
            description="",
            upright_meaning="",
            reversed_meaning="",
            keywords="",
        )
        ReadingCard.objects.create(reading=reading, card=card, position=position, orientation="upright", role="Focus")

    response = client.get(f"/readings/{reading.id}/")
    assert response.status_code == HTTPStatus.OK
    tiles = BeautifulSoup(response.content, "html.parser").select("li.card-tile")
    assert [len(tile.select("svg.face path.pip")) for tile in tiles] == [10, 3, 0]
    court_paths = tiles[2].select("svg.face path")
    assert len(court_paths) == 2  # noqa: PLR2004 — frame arc + one unnumbered court emblem
    assert court_paths[1].get("d") == SUITS["pentacles"][1]
