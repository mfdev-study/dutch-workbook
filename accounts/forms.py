import zoneinfo

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import User


class ProfileForm(forms.ModelForm):
    # Choices live in the form, not the model: the tz list depends on the
    # installed tzdata and would make migrations differ between machines.
    timezone = forms.ChoiceField(
        label=_("time zone"),
        choices=lambda: [(tz, tz) for tz in sorted(zoneinfo.available_timezones())],
        widget=forms.Select(attrs={"class": "field"}),
    )

    class Meta:
        model = User
        fields = ["learning_language", "native_language", "timezone"]
        widgets = {
            "learning_language": forms.Select(attrs={"class": "field"}),
            "native_language": forms.Select(attrs={"class": "field"}),
        }

    def clean(self):
        data = super().clean()
        if data.get("learning_language") and data.get("learning_language") == data.get(
            "native_language"
        ):
            self.add_error(
                "native_language", _("Pick a language other than the one you are learning.")
            )
        return data
