from django.conf import settings
from django.db import models
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django_extensions.db.fields import AutoSlugField

from mentors.models import Mentor
from tarot.choices import ARCANA_CHOICES, ORIENTATION_CHOICES, READING_TYPE_CHOICES


class Suit(models.Model):
    name = models.CharField(_("Name"), max_length=50)
    description = models.TextField(_("Description"), blank=True)
    arcana = models.CharField(
        _("Arcana"),
        max_length=10,
        choices=ARCANA_CHOICES,
        default="minor",
    )

    def __str__(self):
        return self.name


class Card(models.Model):
    name = models.CharField(_("Name"), max_length=100)
    slug = AutoSlugField(populate_from="name")
    description = models.TextField(_("Description"))
    description_uk = models.TextField(_("Ukrainian Description"), blank=True)
    number = models.PositiveSmallIntegerField(_("Number"), null=True, blank=True)
    image = models.ImageField(_("Image"), upload_to="tarot_cards/", blank=True)
    upright_meaning = models.TextField(_("Upright Meaning"))
    upright_meaning_uk = models.TextField(_("Ukrainian Upright Meaning"), blank=True)
    reversed_meaning = models.TextField(_("Reversed Meaning"))
    reversed_meaning_uk = models.TextField(_("Ukrainian Reversed Meaning"), blank=True)

    keywords = models.CharField(
        _("Keywords"),
        max_length=255,
        help_text=_("Comma-separated keywords"),
    )
    keywords_uk = models.CharField(
        _("Ukrainian Keywords"),
        max_length=255,
        blank=True,
        help_text=_("Comma-separated keywords"),
    )
    suit = models.ForeignKey(
        Suit,
        on_delete=models.CASCADE,
        related_name="cards",
        verbose_name=_("Suit"),
        db_index=True,
    )

    class Meta:
        ordering = ["suit", "number"]
        verbose_name = _("Card")
        verbose_name_plural = _("Cards")

    def __str__(self):
        return f"{self.name} ({self.suit.name})"

    def preview_image(self):
        if self.image:
            return format_html(
                '<img src="{}" style="max-height: 100px;"/>',
                self.image.url,
            )
        return _("No image")

    preview_image.short_description = _("Card Image")

    def _localized(self, locale: str, english: str, ukrainian: str) -> str:
        if (locale or "").startswith("uk") and ukrainian:
            return ukrainian
        return english

    def localized_description(self, locale: str) -> str:
        return self._localized(locale, self.description, self.description_uk)

    def localized_upright_meaning(self, locale: str) -> str:
        return self._localized(locale, self.upright_meaning, self.upright_meaning_uk)

    def localized_reversed_meaning(self, locale: str) -> str:
        return self._localized(locale, self.reversed_meaning, self.reversed_meaning_uk)

    def localized_keywords(self, locale: str) -> str:
        return self._localized(locale, self.keywords, self.keywords_uk)

    def localized_meaning(self, orientation: str, locale: str) -> str:
        if orientation == "reversed":
            return self.localized_reversed_meaning(locale)
        return self.localized_upright_meaning(locale)


class Reading(models.Model):
    class InterpretationStatus(models.TextChoices):
        PENDING = "pending", _("Pending")
        COMPLETED = "completed", _("Completed")
        FAILED = "failed", _("Failed")

    reading_type = models.CharField(
        _("Reading Type"), max_length=32, choices=READING_TYPE_CHOICES, default="single_card"
    )
    date = models.DateTimeField(_("Date"), auto_now_add=True)
    question = models.TextField(_("Question"), blank=True)
    notes = models.TextField(_("Notes"), blank=True)
    celestial_insight = models.TextField(_("Celestial Insight"), blank=True, default="")
    anonymous_owner_key = models.CharField(_("Anonymous Owner Key"), max_length=64, blank=True, db_index=True)
    draw_seed = models.CharField(_("Draw Seed"), max_length=64, blank=True, editable=False)
    intent = models.CharField(_("Intent"), max_length=24, default="self_reflection")
    tone = models.CharField(_("Tone"), max_length=16, default="casual")
    theme = models.CharField(_("Theme"), max_length=32, default="general_guidance")
    guidance_flags = models.JSONField(null=True, editable=False)
    audience_key = models.CharField(max_length=64, blank=True, editable=False)
    started_at = models.DateTimeField(null=True, editable=False)
    attempts = models.PositiveSmallIntegerField(default=0, editable=False)
    spread_version = models.PositiveSmallIntegerField(_("Spread Content Version"), default=1)
    interpretation_status = models.CharField(
        _("Interpretation Status"),
        max_length=16,
        choices=InterpretationStatus.choices,
        default=InterpretationStatus.PENDING,
    )
    interpretation_error = models.TextField(_("Interpretation Error"), blank=True)
    locale = models.CharField(
        _("Locale"),
        max_length=5,
        choices=[("en", "English"), ("uk", "Українська")],
        default="en",
    )

    mentor = models.ForeignKey(
        Mentor,
        on_delete=models.CASCADE,
        related_name="mentor_readings",
        verbose_name=_("Mentor"),
        default=None,
        null=True,
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="readings",
        verbose_name=_("User"),
        default=None,
        null=True,
    )

    def __str__(self):
        return _("Reading for {user} on {date}").format(user=self.user, date=self.date)


class ReadingCard(models.Model):
    position = models.IntegerField(_("Position"))
    orientation = models.CharField(
        _("Orientation"),
        max_length=10,
        choices=ORIENTATION_CHOICES,
    )
    interpretation = models.TextField(_("Interpretation"), blank=True)

    role = models.CharField(
        _("Role"),
        max_length=50,
        blank=True,
        null=True,
        help_text=_("Role of the card in this specific reading (e.g., Outcome, Advice, Significator)."),
    )

    reading = models.ForeignKey(
        Reading,
        on_delete=models.CASCADE,
        related_name="cards",
        verbose_name=_("Reading"),
        db_index=True,
    )
    card = models.ForeignKey(
        Card,
        on_delete=models.CASCADE,
        verbose_name=_("Card"),
    )

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["reading", "position"], name="unique_reading_position"),
            models.UniqueConstraint(fields=["reading", "card"], name="unique_reading_card"),
        ]
        verbose_name = _("Reading Card")
        verbose_name_plural = _("Reading Cards")

    def __str__(self):
        role = f" ({self.role})" if self.role else ""
        return _("{card_name} ({orientation}) in position {position}{role}").format(
            card_name=self.card.name,
            orientation=self.orientation,
            position=self.position,
            role=role,
        )


class DailyUsage(models.Model):
    day = models.DateField()
    bucket = models.CharField(max_length=80)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["day", "bucket"], name="unique_daily_bucket")]


class JourneyDay(models.Model):
    day = models.DateField(primary_key=True)
    visits = models.PositiveIntegerField(default=0)
    draws = models.PositiveIntegerField(default=0)
    completed = models.PositiveIntegerField(default=0)
    failures = models.PositiveIntegerField(default=0)
    signups = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-day"]
        verbose_name = _("Daily activity")
        verbose_name_plural = _("Daily activity")
