import stripe
from django.conf import settings
from django.core import signing
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import translation
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from tarot.services.limits import LimitReachedError, reserve

from .services.payments import can_buy, fulfill, start_checkout


@never_cache
@require_POST
def checkout(request):
    if request.session.get("telegram_mini_app") or not can_buy(request.user):
        raise Http404
    locale = "uk" if request.POST.get("locale") == "uk" else "en"
    try:
        reserve(f"checkout:{request.user.pk}", 20)
        with translation.override(locale):
            url = start_checkout(request.user, request.POST.get("quote", ""), locale)
    except (stripe.StripeError, signing.BadSignature, LimitReachedError):
        return redirect(f"{reverse('tarot:history')}?locale={locale}&checkout=error")
    return redirect(url)


@csrf_exempt
@require_POST
def webhook(request):
    if not settings.STRIPE_WEBHOOK_SECRET.startswith("whsec_"):
        raise Http404
    try:
        event = stripe.Webhook.construct_event(
            request.body, request.headers.get("Stripe-Signature", ""), settings.STRIPE_WEBHOOK_SECRET
        )
        fulfill(event.to_dict())
    except (stripe.SignatureVerificationError, signing.BadSignature, ValueError, KeyError, TypeError):
        return HttpResponse(status=400)
    return HttpResponse(status=204)
