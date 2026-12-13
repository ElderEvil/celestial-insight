from django.contrib.auth.models import User
from django.db.models import F

from users.models import UserProfile


async def deduct_tokens(user: User, amount: int) -> bool:
    if amount <= 0:
        return False
    return bool(
        await UserProfile.objects.filter(user=user, available_tokens__gte=amount).aupdate(
            available_tokens=F("available_tokens") - amount
        )
    )
