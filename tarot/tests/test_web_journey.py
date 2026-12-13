from http import HTTPStatus

import pytest
from bs4 import BeautifulSoup
from django.core.management import call_command
from model_bakery import baker

from mentors.models import Mentor
from tarot.models import Reading
from tarot.views import ANONYMOUS_OWNER_SESSION_KEY


@pytest.fixture
def journey_catalogue(db):
    baker.make("tarot.Card", _quantity=12)
    return baker.make("mentors.Mentor", name="Aster", is_active=True)


def selected_mentor(response):
    page = BeautifulSoup(response.content, "html.parser")
    [checked] = page.select('input[name="mentor"][checked]')
    return int(checked["value"])


def journey_payload(mentor, **overrides):
    payload = {
        "mentor": mentor.id,
        "question": "What should I notice this week?",
        "reading_type": "three_card_spread",
        "locale": "en",
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_journey_loads_and_creates_reading_without_javascript(client, journey_catalogue):
    expected_card_count = 3
    page = client.get("/")
    response = client.post("/", journey_payload(journey_catalogue))
    reading = Reading.objects.get()

    assert page.status_code == HTTPStatus.OK
    assert b"<form" in page.content
    assert response.status_code == HTTPStatus.FOUND
    assert response.url == f"/readings/{reading.id}/"
    assert reading.anonymous_owner_key == client.session[ANONYMOUS_OWNER_SESSION_KEY]
    assert reading.cards.count() == expected_card_count


@pytest.mark.django_db
def test_invalid_submission_preserves_values_and_creates_no_reading(client, journey_catalogue):
    response = client.post("/", journey_payload(journey_catalogue, question=""))

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert b"three_card_spread" in response.content
    assert Reading.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    "invalid_values",
    [
        {"reading_type": "horseshoe_spread"},
        {"reading_type": "unknown-spread"},
    ],
)
def test_unsupported_spread_is_rejected_by_journey_form(client, journey_catalogue, invalid_values):
    response = client.post("/", journey_payload(journey_catalogue, **invalid_values))

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert Reading.objects.count() == 0


@pytest.mark.django_db
def test_inactive_mentor_is_rejected_by_journey_form(client, journey_catalogue):
    inactive_mentor = baker.make("mentors.Mentor", is_active=False)

    response = client.post("/", journey_payload(inactive_mentor))

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert Reading.objects.count() == 0


@pytest.mark.django_db
def test_reading_is_private_to_owning_session(client, journey_catalogue, django_user_model):
    client.post("/", journey_payload(journey_catalogue))
    reading = Reading.objects.get()
    other_client = client.__class__()

    assert client.get(f"/readings/{reading.id}/").status_code == HTTPStatus.OK
    assert other_client.get(f"/readings/{reading.id}/").status_code == HTTPStatus.NOT_FOUND


@pytest.mark.django_db
def test_htmx_creation_returns_only_journey_region(client, journey_catalogue):
    response = client.post("/", journey_payload(journey_catalogue), headers={"HX-Request": "true"})

    assert response.status_code == HTTPStatus.CREATED
    assert b'id="journey-region"' in response.content
    assert b"<html" not in response.content
    assert response.content.count(b'class="card-art"') == Reading.objects.get().cards.count()
    assert b"weighing the symbols" in response.content
    assert b'hx-trigger="load"' in response.content


@pytest.mark.django_db
def test_ukrainian_saved_reading_uses_localized_reflection_notice(client, journey_catalogue):
    response = client.post("/", journey_payload(journey_catalogue, locale="uk"))

    detail = client.get(response.url)

    assert detail.status_code == HTTPStatus.OK
    assert "Ваше читання" in detail.content.decode()
    assert "простір для роздумів" in detail.content.decode()


@pytest.mark.django_db
def test_saved_reading_renders_in_stored_locale_regardless_of_accept_language(client, journey_catalogue):
    client.post("/", journey_payload(journey_catalogue, locale="uk"))
    reading = Reading.objects.get()

    detail = client.get(f"/readings/{reading.id}/", HTTP_ACCEPT_LANGUAGE="en")

    content = detail.content.decode()
    assert detail.status_code == HTTPStatus.OK
    assert "Ваше читання" in content
    assert "простір для роздумів" in content
    assert "Tarot offers space for reflection" not in content


@pytest.mark.django_db
def test_ukrainian_journey_uses_localized_mentor_content(client, journey_catalogue):
    journey_catalogue.display_name_uk = "Астер"
    journey_catalogue.biography_en = "English biography"
    journey_catalogue.biography_uk = "Українська біографія"
    journey_catalogue.save()

    response = client.get("/?locale=uk")

    content = response.content.decode()
    assert "Почніть рефлексивне читання таро" in content
    assert "Begin a reflective tarot reading" not in content
    assert "Астер" in content
    assert "Українська біографія" in content
    assert "English biography" not in content


@pytest.mark.django_db
def test_pending_reading_auto_requests_interpretation_over_htmx(client, journey_catalogue, monkeypatch):
    client.post("/", journey_payload(journey_catalogue))
    reading = Reading.objects.get()

    async def fake_generate_interpretation(reading_id):
        saved_reading = await Reading.objects.aget(id=reading_id)
        saved_reading.celestial_insight = "Notice what is present."
        saved_reading.interpretation_status = Reading.InterpretationStatus.COMPLETED
        await saved_reading.asave(update_fields=["celestial_insight", "interpretation_status"])
        return saved_reading

    monkeypatch.setattr("tarot.views.generate_interpretation", fake_generate_interpretation)
    response = client.post(
        f"/readings/{reading.id}/interpret/",
        headers={"HX-Request": "true"},
    )

    reading.refresh_from_db()
    assert response.status_code == HTTPStatus.OK
    assert reading.interpretation_status == Reading.InterpretationStatus.COMPLETED
    assert b"Notice what is present." in response.content


@pytest.mark.django_db
def test_anonymous_reading_can_be_claimed_after_authentication(client, journey_catalogue, django_user_model):
    client.post("/", journey_payload(journey_catalogue))
    reading = Reading.objects.get()
    user = django_user_model.objects.create_user(username="seeker")
    client.force_login(user)

    response = client.post("/readings/claim/")
    reading.refresh_from_db()

    assert response.status_code == HTTPStatus.FOUND
    assert reading.user == user
    assert reading.anonymous_owner_key == ""


@pytest.mark.django_db
def test_journey_uses_product_managed_mentor_image(client):
    mentor = baker.make(
        "mentors.Mentor",
        is_active=True,
        managed_image_path="mentors/neutral.jpg",
        avatar_url="https://example.invalid/hotlinked.jpg",
    )

    response = client.get("/")

    assert response.status_code == HTTPStatus.OK
    assert b"/static/mentors/neutral.jpg" in response.content
    assert mentor.avatar_url.encode() not in response.content


@pytest.mark.django_db
def test_meanings_only_draw_never_auto_sends_question(client, journey_catalogue):
    response = client.post("/", journey_payload(journey_catalogue, cards_only="on"), headers={"HX-Request": "true"})
    assert response.status_code == HTTPStatus.CREATED
    reading = Reading.objects.get()
    for page in (response, client.get(response["HX-Push-Url"])):
        assert b'hx-trigger="load"' not in page.content
        assert b"Ask my guide" in page.content
        assert b"What past experience" in page.content
    assert reading.attempts == 0
    assert client.get("/").context["form"]["cards_only"].value() is True


@pytest.mark.django_db
def test_provider_limit_preserves_meanings_and_shows_retry_only_when_possible(client, journey_catalogue):
    response = client.post("/", journey_payload(journey_catalogue))
    reading = Reading.objects.get()
    reading.interpretation_status = Reading.InterpretationStatus.FAILED
    reading.attempts = 1
    reading.interpretation_error = "RateLimitError"
    reading.save()
    page = client.get(response.url)
    assert b"The AI service has reached a limit" in page.content
    assert b"Retry interpretation" in page.content
    assert b"RateLimitError" not in page.content
    assert b"What past experience" in page.content
    assert b'hx-trigger="load"' not in page.content

    reading.attempts = 3
    reading.save()
    exhausted = client.get(response.url)
    assert b"No retries remain" in exhausted.content
    assert b"Retry interpretation" not in exhausted.content
    assert b"try again later" not in exhausted.content


@pytest.mark.django_db
def test_validation_retains_ukrainian_choices_and_privacy_mode(client, journey_catalogue):
    response = client.post(
        "/",
        journey_payload(journey_catalogue, locale="uk", question=" ... ", cards_only="on", tone="serious"),
        headers={"HX-Request": "true"},
    )
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "Будь ласка, введіть запитання" in response.content.decode()
    assert BeautifulSoup(response.content, "html.parser").select_one('input[name="cards_only"][checked]')
    assert b'value="serious" selected' in response.content
    assert not Reading.objects.exists()


@pytest.mark.django_db
def test_long_question_and_large_draw_have_navigation(client, journey_catalogue):
    question = "What can help me decide? " * 12
    response = client.post(
        "/", journey_payload(journey_catalogue, question=question, reading_type="celtic_cross_spread")
    )
    page = client.get(response.url)
    assert b"Full question" in page.content
    assert question.strip() in page.content.decode()
    assert b'href="#card-10"' in page.content
    assert b'id="card-10"' in page.content


@pytest.mark.django_db
def test_expanded_catalogue_preserves_default_and_chosen_portrait(client):
    call_command("seed_demo", verbosity=0)
    default = Mentor.objects.get(slug="neutral-reader")
    chosen = Mentor.objects.get(slug="vespera-glint")
    page = client.get("/")
    assert selected_mentor(page) == default.pk
    assert b"All guides (6)" in page.content

    invalid = client.post("/", journey_payload(chosen, question=""))
    assert selected_mentor(invalid) == chosen.pk

    response = client.post("/", journey_payload(chosen, cards_only="on", locale="uk"))
    assert Reading.objects.get().mentor_id == chosen.pk
    for url in (response.url, "/readings/?locale=uk"):
        content = client.get(url).content.decode()
        assert ('class="guide-portrait"' in content) == (url == response.url)
        assert ('media="(max-resolution: 1dppx)"' in content) == (url == response.url)
        assert 'data-portrait="mentors/vespera.jpg"' in content
        assert "/static/mentors/vespera.webp" in content
        assert "Веспера Глінт" in content


@pytest.mark.django_db
def test_provider_notice_matches_route(client, settings):
    from tarot.agents.common import reading_model

    settings.TAROT_OPENROUTER_API_KEY = "test-placeholder"
    model = reading_model("gpt-4-turbo")
    assert model.client.base_url.host == "openrouter.ai"
    assert model.model_name == "openai/gpt-4o"
    assert b"OpenAI via OpenRouter" in client.get("/").content
    assert "OpenAI через OpenRouter" in client.get("/?locale=uk").content.decode()

    settings.TAROT_OPENROUTER_API_KEY = ""
    assert reading_model("gpt-4-turbo").model_name == "gpt-4-turbo"
    assert b"OpenRouter" not in client.get("/").content


@pytest.mark.django_db
def test_retired_guide_is_hidden_without_losing_saved_readings(client):
    call_command("seed_demo", verbosity=0)
    retired = Mentor.objects.get(slug="lolly-kiddie")
    assert not retired.is_active
    assert client.get(f"/api/mentors/{retired.slug}").status_code == HTTPStatus.NOT_FOUND
    assert client.post("/", journey_payload(retired)).status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    session = client.session
    session[ANONYMOUS_OWNER_SESSION_KEY] = "guest"
    session.save()
    reading = baker.make(
        Reading, mentor=retired, user=None, anonymous_owner_key="guest", question="What was I learning?", locale="en"
    )
    for url in ["/", "/?locale=uk", "/api/mentors/", "/readings/", f"/readings/{reading.pk}/"]:
        page = client.get(url)
        assert page.status_code == HTTPStatus.OK
        content = page.content.decode()
        assert "lolly" not in content.lower()
        assert "Лоллі" not in content
        if url.startswith("/readings/"):
            assert reading.question in content


@pytest.mark.django_db
def test_guide_invitation_keeps_provider_in_privacy_details(client, settings):
    settings.TAROT_OPENROUTER_API_KEY = "test-placeholder"
    call_command("seed_demo", verbosity=0)
    guide = Mentor.objects.get(slug="milo-starwhisk")
    for locale, greeting in [("en", "Take a breath."), ("uk", "Зробіть вдих.")]:
        response = client.post("/", journey_payload(guide, locale=locale, cards_only="on"))
        page = BeautifulSoup(client.get(response.url).content, "html.parser")
        panel = page.select_one(".reading-status")
        note = panel.select_one("details.ai-privacy").extract()
        assert not note.has_attr("open")
        assert "OpenRouter" in note.text
        assert "OpenAI" not in panel.text
        assert greeting in panel.text


@pytest.mark.django_db
def test_history_restore_remembers_only_an_active_guide(client):
    call_command("seed_demo", verbosity=0)
    guide = Mentor.objects.get(slug="milo-starwhisk")
    client.post("/", journey_payload(guide, cards_only="on"))
    page = client.get("/?locale=en", HTTP_HX_HISTORY_RESTORE_REQUEST="true")
    assert selected_mentor(page) == guide.pk
    assert b"What should I notice this week?" not in page.content

    guide.is_active = False
    guide.save(update_fields=["is_active"])
    default = Mentor.objects.get(slug="neutral-reader")
    page = client.get("/?locale=en", HTTP_HX_HISTORY_RESTORE_REQUEST="true")
    assert selected_mentor(page) == default.pk
    assert b"milo-starwhisk" not in page.content


@pytest.mark.django_db
def test_guide_voice_follows_the_draw_into_the_interpretation(client):
    from tarot.guide_voices import VOICES
    from tarot.services.interpretation_service import build_interpretation_prompt

    call_command("seed_demo", verbosity=0)
    assert set(Mentor.objects.filter(is_active=True).values_list("slug", flat=True)) == VOICES.keys()
    guide = Mentor.objects.get(slug="milo-starwhisk")
    response = client.post("/", journey_payload(guide, cards_only="on"))
    assert b'data-reader="milo-starwhisk"' in client.get(response.url).content
    reading = Reading.objects.get()
    prompt = build_interpretation_prompt(reading, list(reading.cards.select_related("card")))
    assert VOICES[guide.slug].direction in prompt
