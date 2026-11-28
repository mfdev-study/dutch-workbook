from django import forms

from .models import User


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["native_language", "timezone"]
        widgets = {
            "native_language": forms.Select(attrs={"class": "field"}),
            "timezone": forms.Select(attrs={"class": "field"}),
        }
