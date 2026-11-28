from django import forms
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from .models import Example, Tag, Word


class WordForm(forms.ModelForm):
    tag_names = forms.CharField(
        label=_("Tags"),
        required=False,
        help_text=_("Comma separated"),
        widget=forms.TextInput(attrs={"class": "field", "autocomplete": "off"}),
    )

    class Meta:
        model = Word
        fields = ["dutch", "translation", "part_of_speech", "article", "plural", "past", "perfect"]
        widgets = {
            name: forms.TextInput(attrs={"class": "field", "autocomplete": "off"})
            for name in ["dutch", "translation", "plural", "past", "perfect"]
        } | {
            "part_of_speech": forms.Select(attrs={"class": "field"}),
            "article": forms.Select(attrs={"class": "field"}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if self.instance.pk:
            self.fields["tag_names"].initial = ", ".join(t.name for t in self.instance.tags.all())

    def clean_dutch(self):
        dutch = " ".join(self.cleaned_data["dutch"].split())
        taken = Word.objects.filter(user=self.user, dutch__iexact=dutch).exclude(
            pk=self.instance.pk
        )
        if taken.exists():
            raise forms.ValidationError(_("You already have this word."))
        return dutch

    def clean_tag_names(self):
        names = {}
        for name in self.cleaned_data["tag_names"].split(","):
            name = name.strip()[:40]
            if name:
                names.setdefault(name.lower(), name)
        return list(names.values())

    @transaction.atomic
    def save(self):
        word = super().save(commit=False)
        word.user = self.user
        word.save()
        tags = []
        for name in self.cleaned_data["tag_names"]:
            tag = Tag.objects.filter(user=self.user, name__iexact=name).first()
            tags.append(tag or Tag.objects.create(user=self.user, name=name))
        word.tags.set(tags)
        return word


ExampleFormSet = forms.inlineformset_factory(
    Word,
    Example,
    fields=["dutch", "translation"],
    extra=1,
    widgets={
        "dutch": forms.TextInput(attrs={"class": "field", "autocomplete": "off"}),
        "translation": forms.TextInput(attrs={"class": "field", "autocomplete": "off"}),
    },
)
