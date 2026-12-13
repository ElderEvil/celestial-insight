"""Signed ledger entries from trusted fulfillment and interpretation code."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Sum

from users.models import CreditEntry


def balance(user_id: int) -> int:
    return CreditEntry.objects.filter(user_id=user_id).aggregate(total=Sum("amount", default=0))["total"]


@transaction.atomic
def post_credit(user_id: int, reference: str, amount: int) -> CreditEntry:
    """Accept only trusted server events. Repeat deliveries must agree exactly."""
    if not reference.strip() or not amount:
        message = "Missing credit reference or amount."
        raise ValueError(message)
    get_user_model().objects.select_for_update().get(pk=user_id)
    previous = CreditEntry.objects.filter(reference=reference).first()
    if previous:
        if previous.user_id != user_id or previous.amount != amount:
            message = "Conflicting credit reference."
            raise ValueError(message)
        return previous
    if amount < 0 and balance(user_id) + amount < 0:
        message = "Insufficient credits."
        raise ValueError(message)
    return CreditEntry.objects.create(user_id=user_id, reference=reference, amount=amount)
