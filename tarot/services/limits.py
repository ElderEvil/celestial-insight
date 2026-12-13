from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext_lazy as _

from tarot.models import DailyUsage
from users.models import UserProfile


class LimitReachedError(Exception):
    pass


def network_key(request) -> str:
    address = request.META.get("REMOTE_ADDR", "unknown")
    return salted_hmac("celestial.network", address, algorithm="sha256").hexdigest()


@transaction.atomic
def reserve(bucket: str, maximum: int) -> None:
    day = timezone.localdate()
    usage, created = DailyUsage.objects.get_or_create(day=day, bucket=bucket)
    if created:
        DailyUsage.objects.filter(day__lt=day - timedelta(days=2)).delete()
    if not DailyUsage.objects.filter(pk=usage.pk, count__lt=maximum).update(count=F("count") + 1):
        raise LimitReachedError


@transaction.atomic
def reserve_ai(user_id: int | None, audience_key: str, token_cost: int = 0) -> None:
    reserve("site", settings.SITE_AI_LIMIT)
    if user_id:
        reserve(f"account:{user_id}", settings.ACCOUNT_AI_LIMIT)
    else:
        reserve(f"guest:{audience_key}", settings.ANONYMOUS_AI_LIMIT)
    if token_cost and not UserProfile.objects.filter(user_id=user_id, available_tokens__gte=token_cost).update(
        available_tokens=F("available_tokens") - token_cost
    ):
        raise LimitReachedError


LIMIT_MESSAGE = _("Daily allowance reached. Your draw is saved. Try again tomorrow.")
