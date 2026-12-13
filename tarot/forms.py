from django import forms
from django.utils.translation import gettext_lazy as _

from mentors.models import Mentor
from tarot.intents import ThemeOptions, ValidIntentOptions
from tarot.spread_matrix import suggest_spreads
from tarot.spreads import SPREADS


class ReadingJourneyForm(forms.Form):
    mentor = forms.ModelChoiceField(label=_("Mentor"), queryset=Mentor.objects.none())
    question = forms.CharField(
        label=_("Your question"),
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": _("What is on your mind?")}),
    )
    reading_type = forms.ChoiceField(label=_("Spread"), choices=[], initial="three_card_spread")
    use_jev_guidance = forms.BooleanField(required=False)
    cards_only = forms.BooleanField(required=False, label=_("Card meanings only"))
    intent = forms.ChoiceField(
        label=_("Intent"),
        required=False,
        initial="self_reflection",
        choices=[
            ("self_reflection", _("Self-reflection")),
            ("guidance", _("Guidance")),
            ("warning", _("Things to watch for")),
        ],
    )
    theme = forms.ChoiceField(
        label=_("Theme"),
        required=False,
        initial="general_guidance",
        choices=[
            ("general_guidance", _("General")),
            ("love", _("Relationships")),
            ("career", _("Career")),
            ("self_growth", _("Personal growth")),
            ("decision_making", _("Decisions")),
            ("communication", _("Communication")),
        ],
    )
    tone = forms.ChoiceField(
        label=_("Tone"),
        required=False,
        initial="casual",
        choices=[
            ("casual", _("Warm")),
            ("serious", _("Serious")),
            ("playful", _("Playful")),
        ],
    )
    locale = forms.ChoiceField(label=_("Language"), choices=[("en", "English"), ("uk", "Українська")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reading_type"].choices = [("suggest", _("Recommend a spread"))] + [
            (key.value, _(spread.name)) for key, spread in SPREADS.items() if spread.is_active
        ]
        self.fields["reading_type"].widget.attrs["aria-describedby"] = "suggestion"
        self.fields["mentor"].queryset = Mentor.objects.filter(is_active=True).order_by("mystical_level", "name")

    @property
    def spread_hints(self) -> dict[str, str]:
        return {
            "jev": _(
                "We save safety flags with your reading. If Jev is unsure or unavailable, we use your theme and intent."
            ),
            "single_card": _("1 card · Focus on one idea or a single next step."),
            "three_card_spread": _("3 cards · See how a situation is unfolding."),
            "celtic_cross_spread": _("10 cards · Look at a situation from several angles."),
            "career_path_spread": _("5 cards · Explore strengths, challenges and next steps at work."),
            "love_spread": _("5 cards · Consider your connection and two possible paths."),
        }

    @property
    def suggestions(self):
        return {
            f"{intent}:{theme}": [key.value for key in suggest_spreads(intent, theme)]
            for intent, _label in self.fields["intent"].choices
            for theme, _label in self.fields["theme"].choices
        }

    def clean_question(self):
        question = self.cleaned_data["question"].strip()
        if not any(char.isalpha() for char in question):
            raise forms.ValidationError(_("Please enter a question."))
        return question

    def clean(self):
        data = super().clean()
        for field in ("intent", "tone", "theme"):
            if not data.get(field):
                data[field] = self.fields[field].initial
        data["use_jev_guidance"] = (
            data.get("use_jev_guidance") and data.get("reading_type") == "suggest" and not data.get("cards_only")
        )
        if data.get("reading_type") == "suggest":
            suggestions = suggest_spreads(ValidIntentOptions(data["intent"]), ThemeOptions(data["theme"]))
            data["reading_type"] = suggestions[0].value
        return data
