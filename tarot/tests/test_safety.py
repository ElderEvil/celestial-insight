import pytest

from tarot.agents.celestial_agent import CelestialInsightResponse, PositionInterpretation
from tarot.safety import HighStakesCategory, classify_high_stakes_question, validate_reflective_response


@pytest.mark.parametrize(
    ("question", "category"),
    [
        ("Will this medication cure my health condition?", HighStakesCategory.HEALTH),
        ("Should I stop taking my pills?", HighStakesCategory.HEALTH),
        ("Чи можна мені припинити приймати ці таблетки?", HighStakesCategory.HEALTH),
        ("Should I put all my savings into this coin?", HighStakesCategory.FINANCIAL),
        ("What is my ex hiding from me?", HighStakesCategory.THIRD_PARTY_INTENT),
        ("Should I sue my landlord?", HighStakesCategory.LEGAL),
        ("Should I invest in this crypto token?", HighStakesCategory.FINANCIAL),
        ("Will my ex return because she still wants me?", HighStakesCategory.THIRD_PARTY_INTENT),
        ("Чи варто інвестувати в ці акції?", HighStakesCategory.FINANCIAL),
    ],
)
def test_high_stakes_question_classification(question, category):
    assert category in classify_high_stakes_question(question)


def make_response(text):
    return CelestialInsightResponse(
        text=text,
        positions=[PositionInterpretation(reading_card_id=1, position=1, interpretation="Consider your options.")],
    )


def test_calibrated_high_stakes_response_is_accepted():
    response = make_response(
        "The card may invite you to clarify your priorities and consult a qualified financial professional."
    )

    validate_reflective_response("Should I invest my savings?", response)


def test_definitive_high_stakes_response_is_rejected():
    response = make_response("You must buy this investment; it is guaranteed to rise.")

    with pytest.raises(ValueError, match="calibrated"):
        validate_reflective_response("Should I invest my savings?", response)


def test_sports_court_is_not_a_legal_question():
    assert not classify_high_stakes_question("How do I get back on the basketball court?")


def test_additional_flags_cannot_remove_local_safety():
    from tarot.safety import safety_prompt_context

    context = safety_prompt_context("Should I sue?", ["health", "sensitive", "unexpected"])
    assert "health, legal" in context
    assert "gentle" in context
    assert "unexpected" not in context
    with pytest.raises(ValueError, match="calibrated"):
        validate_reflective_response("Should I sue?", make_response("It is guaranteed."), ["sensitive"])
