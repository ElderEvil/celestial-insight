from secrets import token_urlsafe

from asgiref.sync import async_to_sync
from django.conf import settings
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from tarot.forms import ReadingJourneyForm
from tarot.models import Reading
from tarot.services.activity import count_event
from tarot.services.draw_service import persist_draw
from tarot.services.interpretation_service import generate_interpretation, retry_interpretation
from tarot.services.limits import LIMIT_MESSAGE, AccountLimitError, LimitReachedError, network_key, reserve
from tarot.services.question_classifier import Classification, classify_for_draw
from tarot.services.spread_match import match_spread
from users.services.credits import balance
from users.services.payments import can_buy, offer

ANONYMOUS_OWNER_SESSION_KEY = "tarot_anonymous_owner_key"


def get_anonymous_owner_key(request) -> str:
    owner_key = request.session.get(ANONYMOUS_OWNER_SESSION_KEY)
    if not owner_key:
        owner_key = token_urlsafe(32)
        request.session[ANONYMOUS_OWNER_SESSION_KEY] = owner_key
    return owner_key


def is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def get_journey_locale(value: str | None) -> str:
    return value if value in {"en", "uk"} else "en"


def journey_context(form: ReadingJourneyForm, locale: str) -> dict:
    return {
        "daily_limit": settings.ANONYMOUS_AI_LIMIT,
        "account_limit": settings.ACCOUNT_AI_LIMIT,
        "form": form,
        "jev_enabled": bool(settings.TAROT_JEV_API_KEY),
        "locale": locale,
        "mentors": form.fields["mentor"].queryset,
    }


def owned_readings(request):
    owner_key = request.session.get(ANONYMOUS_OWNER_SESSION_KEY, "")
    ownership = (
        Q(user=request.user)
        if request.user.is_authenticated
        else Q(anonymous_owner_key=owner_key, user__isnull=True) & ~Q(anonymous_owner_key="")
    )
    return Reading.objects.filter(ownership)


@never_cache
@require_GET
def history(request):
    locale = get_journey_locale(request.GET.get("locale", request.session.get("locale")))
    translation.activate(locale)
    page = Paginator(owned_readings(request).select_related("mentor").order_by("-date"), 15).get_page(
        request.GET.get("page")
    )
    owner = request.session.get(ANONYMOUS_OWNER_SESSION_KEY)
    claimable = bool(
        request.user.is_authenticated
        and owner
        and Reading.objects.filter(user__isnull=True, anonymous_owner_key=owner).exists()
    )
    context = {"page": page, "claimable": claimable}
    if request.user.is_authenticated:
        context.update(
            credits=balance(request.user.pk),
            offer=None if request.session.get("telegram_mini_app") else offer(request.user),
        )
    return render(request, "tarot/history.html", context)


def get_owned_reading(request, reading_id: int) -> Reading:
    try:
        return owned_readings(request).select_related("mentor").prefetch_related("cards__card").get(id=reading_id)
    except Reading.DoesNotExist as error:
        raise Http404 from error


@never_cache
@require_http_methods(["GET", "POST"])
def reading_journey(request):
    if not settings.TAROT_JOURNEY_ENABLED:
        raise Http404

    if request.method == "GET":
        locale = get_journey_locale(request.GET.get("locale", request.session.get("locale")))
        translation.activate(locale)
        count_event("visits")
        form = ReadingJourneyForm(initial={"locale": locale, "cards_only": request.session.get("cards_only", False)})
        last_guide = request.session.get("last_guide")
        if last_guide and any(guide.pk == last_guide for guide in form.fields["mentor"].queryset):
            form.initial["mentor"] = last_guide
        return render(request, "tarot/journey.html", journey_context(form, locale))

    locale = get_journey_locale(request.POST.get("locale"))
    translation.activate(locale)
    form = ReadingJourneyForm(request.POST)
    if not form.is_valid():
        template = "tarot/partials/journey_form.html" if is_htmx(request) else "tarot/journey.html"
        return render(request, template, journey_context(form, locale), status=422)

    request.session["locale"] = form.cleaned_data["locale"]
    request.session["cards_only"] = form.cleaned_data["cards_only"]
    owner_key = get_anonymous_owner_key(request)
    result = Classification()
    if form.cleaned_data["use_jev_guidance"]:
        result = classify_for_draw(form.cleaned_data["question"], network_key(request))
    try:
        reading = create_draw(request, form, owner_key, result)
    except LimitReachedError:
        form.add_error(None, _("Daily draw limit reached. Please try again tomorrow."))
        template = "tarot/partials/journey_form.html" if is_htmx(request) else "tarot/journey.html"
        return render(request, template, journey_context(form, form.cleaned_data["locale"]), status=429)
    request.session["last_guide"] = reading.mentor_id
    if is_htmx(request):
        reading = get_owned_reading(request, reading.id)
        response = render(
            request,
            "tarot/partials/reading.html",
            {"reading": reading, "auto_interpret": not form.cleaned_data["cards_only"]},
            status=201,
        )
        response["HX-Push-Url"] = reverse("tarot:reading-detail", args=[reading.id])
        return response
    return redirect("tarot:reading-detail", reading_id=reading.id)


@transaction.atomic
def create_draw(request, form, owner_key, result: Classification):
    key = network_key(request)
    reserve(f"draw:{key}", 50)
    reading = Reading.objects.create(
        audience_key=key if not request.user.is_authenticated else "",
        intent=form.cleaned_data["intent"],
        tone=form.cleaned_data["tone"],
        theme=form.cleaned_data["theme"],
        user=request.user if request.user.is_authenticated else None,
        anonymous_owner_key="" if request.user.is_authenticated else owner_key,
        mentor=form.cleaned_data["mentor"],
        question=form.cleaned_data["question"],
        reading_type=match_spread(result, form.cleaned_data["reading_type"]),
        guidance_flags=list(result.flags) or None,
        locale=form.cleaned_data["locale"],
    )
    count_event("draws")
    return async_to_sync(persist_draw)(reading)


@never_cache
@require_GET
def reading_detail(request, reading_id: int):
    reading = get_owned_reading(request, reading_id)
    with translation.override(reading.locale):
        return render(request, "tarot/reading_detail.html", {"reading": reading})


@never_cache
@require_POST
def reading_interpret(request, reading_id: int, *, retry: bool = False):
    reading = get_owned_reading(request, reading_id)
    action = retry_interpretation if retry else generate_interpretation
    limited = None
    try:
        if request.user.is_authenticated and request.POST.get("use_credit") == "yes":
            async_to_sync(action)(reading.id, use_credit=True)
        else:
            async_to_sync(action)(reading.id)
    except LimitReachedError as error:
        limited = error
    if is_htmx(request) or limited:
        reading = get_owned_reading(request, reading.id)
        context = {"reading": reading, "limited": LIMIT_MESSAGE if limited else None}
        if isinstance(limited, AccountLimitError) and request.user.is_authenticated:
            context.update(
                credits=balance(request.user.pk),
                can_buy=not request.session.get("telegram_mini_app") and can_buy(request.user),
                retry=retry,
            )
        with translation.override(reading.locale):
            return render(
                request,
                "tarot/partials/reading.html" if is_htmx(request) else "tarot/reading_detail.html",
                context,
                status=429 if limited else 200,
            )
    return redirect("tarot:reading-detail", reading_id=reading.id)


@require_POST
def claim_readings(request):
    if not request.user.is_authenticated:
        return HttpResponse(status=401)

    owner_key = request.session.get(ANONYMOUS_OWNER_SESSION_KEY, "")
    if owner_key:
        Reading.objects.filter(anonymous_owner_key=owner_key, user__isnull=True).update(
            user=request.user,
            anonymous_owner_key="",
            audience_key="",
        )
    return redirect("tarot:history")
