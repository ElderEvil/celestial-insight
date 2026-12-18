import copy
from http import HTTPStatus
from secrets import token_urlsafe

import pytest
from allauth.socialaccount.providers import registry
from django.test import Client
from django.urls import reverse
from model_bakery import baker

from tarot.models import JourneyDay, Reading
from tarot.views import ANONYMOUS_OWNER_SESSION_KEY

from .models import UserProfile
from .services.credits import balance, post_credit


@pytest.mark.django_db
def test_register_claim_sign_out_sign_in(client):
    session = client.session
    session[ANONYMOUS_OWNER_SESSION_KEY] = "guest"
    session.save()
    reading = baker.make(Reading, user=None, anonymous_owner_key="guest", question="Private question")
    password = token_urlsafe(24)
    credentials = {"username": "reader", "password1": password, "password2": password}
    response = client.post(reverse("register"), credentials, follow=True)
    assert b"Add this browser" in response.content
    assert reading.question.encode() not in response.content
    assert JourneyDay.objects.get().signups == 1
    profile = UserProfile.objects.get()
    response = client.post(reverse("tarot:claim-readings"), follow=True)
    reading.refresh_from_db()
    assert reading.user_id == profile.user_id
    assert reading.question.encode() in response.content
    assert client.get(reverse("sign-out")).status_code == HTTPStatus.METHOD_NOT_ALLOWED
    client.post(reverse("sign-out"))
    assert reading.question.encode() not in client.get(reverse("tarot:history")).content
    response = client.post(reverse("sign-in"), {"username": "reader", "password": password}, follow=True)
    assert reading.question.encode() in response.content


@pytest.mark.django_db
def test_account_forms_require_csrf():
    client = Client(enforce_csrf_checks=True)
    for route in ("sign-in", "register", "sign-out"):
        assert client.post(reverse(route)).status_code == HTTPStatus.FORBIDDEN


@pytest.mark.django_db
def test_social_providers_render_when_configured(client, settings):
    providers = copy.deepcopy(settings.SOCIALACCOUNT_PROVIDERS)
    providers["google"]["APP"].update(client_id="", secret="")
    providers["microsoft"]["APP"].update(client_id="", secret="")
    settings.SOCIALACCOUNT_PROVIDERS = providers
    html = client.get(reverse("sign-in")).content.decode()
    assert 'value="google"' not in html
    assert 'value="microsoft"' not in html

    providers["google"]["APP"].update(client_id="google-id")
    providers["microsoft"]["APP"].update(client_id="microsoft-id")
    providers["google"]["APP"]["secret"] = "google-secret"  # noqa: S105
    providers["microsoft"]["APP"]["secret"] = "microsoft-secret"  # noqa: S105
    html = client.get(reverse("sign-in")).content.decode()
    assert 'value="google"' in html
    assert 'value="microsoft"' in html
    assert 'name="callback_url"' in html
    assert "microsoft=1" in html

    assert "microsoft" in [provider.id for provider in registry.get_class_list()]


@pytest.mark.django_db
def test_ledger_is_private_idempotent_and_does_not_overdraw(client, django_user_model):
    user = django_user_model.objects.create_user(username="reader")
    grant = post_credit(user.pk, "example-grant", 1)
    assert grant == post_credit(user.pk, "example-grant", 1)
    with pytest.raises(ValueError, match="Conflicting"):
        post_credit(user.pk, "example-grant", 2)
    assert balance(user.pk) == 1
    post_credit(user.pk, "example-redemption", -1)
    with pytest.raises(ValueError, match="Insufficient"):
        post_credit(user.pk, "another-redemption", -1)
    assert balance(user.pk) == 0
    assert client.post("/checkout/").status_code == HTTPStatus.NOT_FOUND
