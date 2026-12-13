from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.translation import gettext_lazy as _


class RegistrationForm(UserCreationForm):
    def clean_username(self):
        username = super().clean_username()
        if username.casefold().startswith("telegram_"):
            raise forms.ValidationError(_("Choose another username."))
        return username
