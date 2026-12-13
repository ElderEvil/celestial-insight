"""One-time, account-bound Stripe Checkout sessions for interpretation credits."""

from secrets import token_hex

import stripe
from django.conf import settings
from django.core import signing
from django.utils.translation import gettext_lazy as _

from .credits import post_credit

SALT = "celestial.checkout.v1"
ORIGIN = "https://arcana.evillab.tech"
MIN_CENTS = 50
MAX_CENTS = 99999999


def can_buy(user) -> bool:
    mode = settings.STRIPE_MODE
    return bool(
        settings.STRIPE_CHECKOUT_ENABLED
        and user.is_authenticated
        and (mode == "live" or (mode == "test" and user.is_staff))
        and settings.STRIPE_SECRET_KEY.startswith((f"sk_{mode}_", f"rk_{mode}_"))
        and settings.STRIPE_WEBHOOK_SECRET.startswith("whsec_")
        and 0 < settings.STRIPE_PACK_CREDITS <= MAX_CENTS
        and MIN_CENTS <= settings.STRIPE_PACK_USD_CENTS <= MAX_CENTS
    )


def offer(user) -> dict | None:
    if not can_buy(user):
        return None
    cents = settings.STRIPE_PACK_USD_CENTS
    quantity = settings.STRIPE_PACK_CREDITS
    quote = signing.dumps([user.pk, settings.STRIPE_MODE, quantity, cents, token_hex(16)], salt=SALT)
    return {
        "quote": quote,
        "credits": quantity,
        "price": f"{cents // 100}.{cents % 100:02}",
        "test": settings.STRIPE_MODE == "test",
    }


def start_checkout(user, quote: str, locale: str) -> str:
    uid, mode, quantity, cents, nonce = signing.loads(quote, salt=SALT, max_age=1800)
    if not can_buy(user) or (uid, mode, quantity, cents) != (
        user.pk,
        settings.STRIPE_MODE,
        settings.STRIPE_PACK_CREDITS,
        settings.STRIPE_PACK_USD_CENTS,
    ):
        raise signing.BadSignature
    client = stripe.StripeClient(settings.STRIPE_SECRET_KEY, http_client=stripe.RequestsClient(timeout=10))
    history = f"{ORIGIN}/readings/?locale={locale}"
    session = client.v1.checkout.sessions.create(
        {
            "mode": "payment",
            "payment_method_types": ["card"],
            "adaptive_pricing": {"enabled": False},
            "line_items": [
                {
                    "price_data": {
                        "currency": "usd",
                        "unit_amount": cents,
                        "product_data": {
                            "name": str(
                                _("Celestial Insight · Interpretation credits (%(count)s)") % {"count": quantity}
                            )
                        },
                    },
                    "quantity": 1,
                }
            ],
            "metadata": {"celestial_quote": quote},
            "success_url": history + "&checkout=return",
            "cancel_url": history + "&checkout=cancel",
        },
        options={"idempotency_key": f"celestial-{nonce}"},
    )
    return session.url


def fulfill(event: dict) -> None:
    if event["type"] not in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
        return
    session = event["data"]["object"]
    quote = (session.get("metadata") or {}).get("celestial_quote")
    if not quote or session["payment_status"] != "paid":
        return
    # Validate the original offer even if the price changed or sales were paused.
    uid, mode, quantity, cents, nonce = signing.loads(quote, salt=SALT)
    if (
        mode != settings.STRIPE_MODE
        or event["livemode"] is not (mode == "live")
        or session["livemode"] != event["livemode"]
        or session["object"] != "checkout.session"
        or session["mode"] != "payment"
        or session["status"] != "complete"
        or session["currency"] != "usd"
        or session["amount_total"] != cents
    ):
        message = "Unexpected Checkout payment"
        raise ValueError(message)
    post_credit(uid, f"stripe:{session['id']}", quantity)
