import pytest
from bs4 import BeautifulSoup
from model_bakery import baker

from tarot.models import Reading

LINK = "https://buy.stripe.com/example123"
pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://buy.stripe.com/example",
        "https://buy.stripe.com.evil.invalid/example",
        "https://buy.stripe.com/test_example",
        f"{LINK}?prefilled_email=example",
    ],
)
def test_support_hidden_without_plain_live_link(settings, client, url):
    settings.DEBUG = False
    settings.STRIPE_TIP_URL = url
    assert b'class="support"' not in client.get("/readings/", secure=True).content


def test_tip_link_is_optional_and_private(settings, client, django_user_model):
    settings.STRIPE_TIP_URL = LINK
    history = BeautifulSoup(client.get("/readings/").content, "html.parser")
    assert history.select_one(".support a").get_text(strip=True) == "Leave a tip"
    user = django_user_model.objects.create_user(username="reader")
    client.force_login(user)
    reading = baker.make(Reading, user=user, locale="uk", question="Private question", mentor=None)
    path = f"/readings/{reading.pk}/"
    detail = BeautifulSoup(client.get(path).content, "html.parser")
    link = detail.select_one(".support a")
    assert link.get_text(strip=True) == "Залишити чайові"
    assert link["href"] == LINK
    assert link["target"] == "_blank"
    assert {"noopener", "noreferrer"} <= set(link["rel"])
    session = client.session
    session["telegram_mini_app"] = True
    session.save()
    assert LINK.encode() not in client.get(path).content
    assert LINK.encode() not in client.get("/readings/").content
