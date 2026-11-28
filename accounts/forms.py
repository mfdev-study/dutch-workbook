import zoneinfo

from django import forms

from .models import User


class ProfileForm(forms.ModelForm):
    # Choices live in the form, not the model: the tz list depends on the
    # installed tzdata and would make migrations differ between machines.
    timezone = forms.ChoiceField(
        choices=lambda: [(tz, tz) for tz in sorted(zoneinfo.available_timezones())],
        widget=forms.Select(attrs={"class": "field"}),
    )

    class Meta:
        model = User
        fields = ["native_language", "timezone"]
        widgets = {
            "native_language": forms.Select(attrs={"class": "field"}),
        }
