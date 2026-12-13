from typing import Literal

from django.db.models import F
from django.utils import timezone

from tarot.models import JourneyDay


def count_event(name: Literal["visits", "draws", "completed", "failures", "signups"]) -> None:
    row, _created = JourneyDay.objects.get_or_create(day=timezone.localdate())
    JourneyDay.objects.filter(pk=row.pk).update(**{name: F(name) + 1})
