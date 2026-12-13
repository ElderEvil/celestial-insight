from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext_lazy as _

from tarot.models import DailyUsage, Reading
from users.models import UserProfile
from users.services.credits import balance


class LimitReachedError(Exception):
    pass


class AccountLimitError(LimitReachedError):
    """Only this limit can be lifted by spending a credit."""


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
def reserve_ai(user_id: int | None, audience_key: str, token_cost: int = 0, *, use_credit: bool = False) -> bool:
    """Return whether a successful interpretation should consume a credit."""
    reserve("site", settings.SITE_AI_LIMIT)
    if user_id:
        try:
            reserve(f"account:{user_id}", settings.ACCOUNT_AI_LIMIT)
        except LimitReachedError as error:
            if token_cost or not use_credit or balance(user_id) < 1:
                raise AccountLimitError from error
            # Serialize paid requests on the same account until completion or stale recovery.
            if Reading.objects.filter(user_id=user_id, started_at__gte=timezone.now() - timedelta(minutes=3)).exists():
                raise LimitReachedError from error
            return True
    else:
        reserve(f"guest:{audience_key}", settings.ANONYMOUS_AI_LIMIT)
    if token_cost and not UserProfile.objects.filter(user_id=user_id, available_tokens__gte=token_cost).update(
        available_tokens=F("available_tokens") - token_cost
    ):
        raise LimitReachedError
    return False


LIMIT_MESSAGE = _("Daily allowance reached. Your draw is saved. Try again tomorrow.")
