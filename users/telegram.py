import json
import secrets

from django.conf import settings
from django.contrib.auth import login
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from tarot.models import Card
from tarot.templatetags.deck import card_title

from .services.telegram_auth import (
    TelegramAuthenticationError,
    issue_login_code,
    telegram_account,
    verify_telegram_init_data,
)


class MiniAppMiddleware:
    """Allow Telegram Web framing only on the launcher and verified reading sessions."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        route = request.resolver_match
        if not settings.TELEGRAM_CHANNEL_ENABLED or not route:
            return response
        if route.url_name == "telegram-launch" or (
            route.namespace == "tarot" and request.session.get("telegram_mini_app")
        ):
            response.headers.pop("X-Frame-Options", None)
            response["Content-Security-Policy"] = "frame-ancestors https://web.telegram.org https://*.web.telegram.org"
            for name in (settings.SESSION_COOKIE_NAME, settings.CSRF_COOKIE_NAME):
                if name in response.cookies and response.cookies[name]["secure"]:
                    response.cookies[name]["samesite"] = "None"
        return response


@sensitive_post_parameters("init_data")
@never_cache
@require_http_methods(["GET", "POST"])
def launch(request):
    if not settings.TELEGRAM_CHANNEL_ENABLED:
        raise Http404
    if request.method == "GET":
        return render(request, "users/telegram.html")
    try:
        identity = verify_telegram_init_data(
            request.POST.get("init_data", ""), settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_INIT_DATA_MAX_AGE_SECONDS
        )
        user = telegram_account(identity)
    except TelegramAuthenticationError:
        return HttpResponse(status=401)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["telegram_mini_app"] = True
    request.session["locale"] = "uk" if identity.get("language_code") == "uk" else "en"
    target = "tarot:history" if request.GET.get("view") == "history" else "tarot:journey"
    return JsonResponse({"url": reverse(target)})


def daily_card(chat_id: int, locale: str) -> str:
    deck = Card.objects.order_by("pk")
    count = deck.count()
    if not count:
        return str(_("The deck is unavailable. Please try again later."))
    seed = salted_hmac("telegram.daily", f"{chat_id}:{timezone.localdate()}").hexdigest()
    card = deck[int(seed, 16) % count]
    return f"{_('Your card today')} · {card_title(card)}\n\n{card.localized_meaning('upright', locale)}"[:4000]


def login_reply(message: dict, chat_id: int) -> HttpResponse:
    sender = message.get("from", {})
    if chat_id <= 0 or sender.get("id") != chat_id or sender.get("is_bot"):
        return HttpResponse(status=200)
    code = issue_login_code(chat_id)
    instruction = _("Enter this code on the Celestial Insight website within 5 minutes. Never share it.")
    return JsonResponse(
        {
            "method": "sendMessage",
            "chat_id": chat_id,
            "parse_mode": "HTML",
            "protect_content": True,
            "reply_markup": {
                "inline_keyboard": [[{"text": str(_("Copy code")), "copy_text": {"text": code}}]],
            },
            "text": f"<code>{code}</code>\n\n{instruction}",
        }
    )


@csrf_exempt
@require_POST
def webhook(request):
    secret = settings.TELEGRAM_WEBHOOK_SECRET
    supplied = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not settings.TELEGRAM_CHANNEL_ENABLED or not secret:
        raise Http404
    if not supplied.isascii() or not secrets.compare_digest(secret, supplied):
        return HttpResponse(status=403)
    try:
        message = json.loads(request.body).get("message", {})
        chat = message.get("chat", {})
        if chat.get("type") != "private" or not message.get("text", "").startswith("/"):
            return HttpResponse(status=200)
        command = message["text"].split()[0].partition("@")[0]
        if command == "/start" and message["text"].split()[1:] == ["login"]:
            command = "/login"
        if command not in {"/login", "/start", "/read", "/history", "/daily", "/help"}:
            return HttpResponse(status=200)
        locale = "uk" if message.get("from", {}).get("language_code") == "uk" else "en"
        chat_id = int(chat["id"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return HttpResponse(status=400)
    with translation.override(locale):
        if command == "/login":
            return login_reply(message, chat_id)
        url = request.build_absolute_uri(reverse("telegram-launch"))
        text = _("Welcome to Celestial Insight. Open a reading, or use /daily for your card of the day.")
        label = _("Begin your reading")
        if command == "/daily":
            text = daily_card(chat_id, locale)
        elif command == "/history":
            text = _("Open your private reading history in the Mini App.")
            label = _("My readings")
            url += "?view=history"
        return JsonResponse(
            {
                "method": "sendMessage",
                "chat_id": chat_id,
                "text": str(text),
                "reply_markup": {"inline_keyboard": [[{"text": str(label), "web_app": {"url": url}}]]},
            }
        )
