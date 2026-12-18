from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from tarot.services.activity import count_event
from tarot.services.limits import LimitReachedError, network_key, reserve

from .forms import RegistrationForm
from .models import UserProfile
from .services.telegram_auth import TelegramAuthenticationError, redeem_login_code


@transaction.atomic
def create_account(form):
    user = form.save()
    UserProfile.objects.get_or_create(user=user)
    count_event("signups")
    return user


@sensitive_post_parameters()
@never_cache
@require_http_methods(["GET", "POST"])
def account(request, *, register=False):
    if request.user.is_authenticated:
        return redirect("tarot:history")
    if request.GET.get("locale", request.session.get("locale")) == "uk":
        translation.activate("uk")
    data = request.POST if request.method == "POST" else None
    form = RegistrationForm(data) if register else AuthenticationForm(request, data=data)
    telegram = bool(settings.TELEGRAM_CHANNEL_ENABLED and settings.TELEGRAM_WEBHOOK_SECRET)
    google = settings.SOCIALACCOUNT_PROVIDERS["google"]["APP"]
    microsoft = settings.SOCIALACCOUNT_PROVIDERS["microsoft"]["APP"]
    context = {
        "form": form,
        "register": register,
        "telegram_enabled": telegram,
        "google_enabled": bool(google["client_id"] and google["secret"]),
        "google_error": "google" in request.GET,
        "microsoft_enabled": bool(microsoft["client_id"] and microsoft["secret"]),
        "microsoft_error": "microsoft" in request.GET,
    }
    if data is not None:
        try:
            with transaction.atomic():
                reserve(f"auth:{network_key(request)}", 30)
                if register:
                    reserve(f"signup:{network_key(request)}", 5)
        except LimitReachedError:
            context["form"] = None
            context["error"] = _("Too many attempts. Try again tomorrow.")
            return render(request, "users/account.html", context, status=429)
        if telegram and request.POST.get("method") == "telegram":
            try:
                user = redeem_login_code(request.POST.get("code", "").strip())
            except TelegramAuthenticationError:
                context["form"] = RegistrationForm() if register else AuthenticationForm(request)
                context["telegram_error"] = _("Invalid or expired code. Request a new one with /login.")
                return render(request, "users/account.html", context, status=400)
            backend = "django.contrib.auth.backends.ModelBackend"
        elif form.is_valid():
            user = create_account(form) if register else form.get_user()
            backend = "django.contrib.auth.backends.ModelBackend" if register else user.backend
        else:
            return render(request, "users/account.html", context)
        login(request, user, backend=backend)
        request.session["locale"] = "uk" if translation.get_language() == "uk" else "en"
        return redirect("tarot:history")
    return render(request, "users/account.html", context)


@require_POST
def sign_out(request):
    logout(request)
    return redirect("tarot:journey")
