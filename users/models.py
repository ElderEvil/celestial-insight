from django.contrib.auth import get_user_model
from django.db import models
from django.utils.translation import gettext_lazy as _

from mentors.models import Mentor

user = get_user_model()

DEFAULT_TOKENS = 1_000


class UserProfile(models.Model):
    user = models.OneToOneField(user, on_delete=models.CASCADE, related_name="profile")
    available_tokens = models.PositiveIntegerField(default=DEFAULT_TOKENS)
    preferences = models.JSONField(default=dict, blank=True)
    preferred_mentor = models.ForeignKey(
        Mentor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_by_profiles",
        verbose_name="Preferred Mentor",
    )

    def __str__(self):
        return f"{self.user.username}'s profile"


class CreditEntry(models.Model):
    """One signed balance change per unique provider event or redemption."""

    user = models.ForeignKey(user, on_delete=models.PROTECT, related_name="credit_entries")
    reference = models.CharField(max_length=128, unique=True)
    amount = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=~models.Q(amount=0), name="credit_change_nonzero")]


class TelegramLoginCode(models.Model):
    telegram_id = models.PositiveBigIntegerField(_("Telegram ID"), primary_key=True)
    digest = models.CharField(_("Code digest"), max_length=64, unique=True)
    expires_at = models.DateTimeField(_("Expires at"), db_index=True)
