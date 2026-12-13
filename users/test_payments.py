import hashlib
import hmac
import json
import time
from http import HTTPStatus
from secrets import token_hex
from unittest.mock import patch
from urllib.parse import parse_qs

import pytest
import stripe
from django.test import Client

from .services.credits import balance
from .services.payments import offer

PACK = 5
CENTS = 399
pytestmark = pytest.mark.django_db


@pytest.fixture
def buyer(settings, client, django_user_model):
    settings.STRIPE_MODE = "test"
    settings.STRIPE_SECRET_KEY = "sk_test_" + token_hex()
    settings.STRIPE_WEBHOOK_SECRET = "whsec_" + token_hex()
    settings.STRIPE_PACK_CREDITS = PACK
    settings.STRIPE_PACK_USD_CENTS = CENTS
    settings.STRIPE_CHECKOUT_ENABLED = True
    user = django_user_model.objects.create_user(username="buyer", is_staff=True)
    client.force_login(user)
    return user


def test_checkout_is_private(client, buyer, settings):
    assert Client().post("/checkout/").status_code == HTTPStatus.NOT_FOUND
    browser = Client(enforce_csrf_checks=True)
    browser.force_login(buyer)
    assert browser.post("/checkout/").status_code == HTTPStatus.FORBIDDEN
    assert client.get("/checkout/").status_code == HTTPStatus.METHOD_NOT_ALLOWED
    settings.STRIPE_MODE = "live"
    assert not offer(buyer)
    settings.STRIPE_MODE = "test"
    buyer.is_staff = False
    assert not offer(buyer)
    session = client.session
    session["telegram_mini_app"] = True
    session.save()
    assert client.post("/checkout/").status_code == HTTPStatus.NOT_FOUND
    assert b"/checkout/" not in client.get("/readings/").content


def test_checkout_uses_signed_offer_and_stable_key(client, buyer, settings):
    url = "https://checkout.stripe.com/c/pay/cs_test_sample"
    page = client.get("/readings/?locale=uk")
    quote = page.context["offer"]["quote"]
    assert "Купити кредити" in page.content.decode()
    result = json.dumps({"id": "cs_test_sample", "object": "checkout.session", "url": url})
    with patch.object(stripe.RequestsClient, "request", return_value=(result, HTTPStatus.OK, {})) as send:
        for _ in range(2):
            assert client.post("/checkout/", {"quote": quote, "amount": "1", "locale": "uk"}).url == url
        first, second = send.call_args_list
        assert first.args[2]["Idempotency-Key"] == second.args[2]["Idempotency-Key"]
        data = parse_qs(first.args[3])
        assert data["line_items[0][price_data][unit_amount]"] == [str(CENTS)]
        assert data["metadata[celestial_quote]"] == [quote]
        assert data["success_url"] == ["https://arcana.evillab.tech/readings/?locale=uk&checkout=return"]
        send.reset_mock()
        assert "error" in client.post("/checkout/", {"quote": quote + "x"}).url
        settings.STRIPE_PACK_CREDITS += 1
        assert "error" in client.post("/checkout/", {"quote": quote}).url
        send.assert_not_called()
    client.get("/readings/?checkout=return")
    assert balance(buyer.pk) == 0


def deliver(settings, quote, *, event_type="checkout.session.completed", **overrides):
    session = {
        "id": "cs_test_paid",
        "object": "checkout.session",
        "mode": "payment",
        "livemode": False,
        "payment_status": "paid",
        "status": "complete",
        "currency": "usd",
        "amount_total": CENTS,
        "metadata": {"celestial_quote": quote},
        **overrides,
    }
    event = {"id": "evt_example", "object": "event", "type": event_type, "livemode": False, "data": {"object": session}}
    body = json.dumps(event)
    timestamp = int(time.time())
    digest = hmac.new(settings.STRIPE_WEBHOOK_SECRET.encode(), f"{timestamp}.{body}".encode(), hashlib.sha256)
    return (
        Client(enforce_csrf_checks=True)
        .post(
            "/stripe/webhook/",
            body,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=f"t={timestamp},v1={digest.hexdigest()}",
        )
        .status_code
    )


def test_fulfillment_checks_signature_payment_and_replays(client, buyer, settings):
    quote = offer(buyer)["quote"]
    assert client.post("/stripe/webhook/", {}, content_type="application/json").status_code == HTTPStatus.BAD_REQUEST
    assert deliver(settings, quote, amount_total=1) == HTTPStatus.BAD_REQUEST
    assert deliver(settings, quote, currency="eur") == HTTPStatus.BAD_REQUEST
    assert deliver(settings, quote, livemode=True) == HTTPStatus.BAD_REQUEST
    assert deliver(settings, quote + "x") == HTTPStatus.BAD_REQUEST
    assert deliver(settings, quote, payment_status="unpaid") == HTTPStatus.NO_CONTENT
    assert balance(buyer.pk) == 0
    settings.STRIPE_CHECKOUT_ENABLED = False
    settings.STRIPE_PACK_CREDITS += 1
    assert deliver(settings, quote) == HTTPStatus.NO_CONTENT
    assert deliver(settings, quote, event_type="checkout.session.async_payment_succeeded") == HTTPStatus.NO_CONTENT
    assert balance(buyer.pk) == PACK
