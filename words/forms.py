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
        fields = [
            "term",
            "translation",
            "part_of_speech",
            "article",
            "plural",
            "past",
            "perfect",
            "gender",
            "aspect_pair",
        ]
        widgets = {
            name: forms.TextInput(attrs={"class": "field", "autocomplete": "off"})
            for name in ["term", "translation", "plural", "past", "perfect", "aspect_pair"]
        } | {
            name: forms.Select(attrs={"class": "field"})
            for name in ["part_of_speech", "article", "gender"]
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if not self.instance.pk:
            self.instance.language = user.learning_language
        # Only show the grammar fields of this word's language.
        for language, by_pos in Word.GRAMMAR.items():
            if language != self.instance.language:
                for name in sum(by_pos.values(), []):
                    del self.fields[name]
        if self.instance.pk:
            self.fields["tag_names"].initial = ", ".join(t.name for t in self.instance.tags.all())

    def clean_term(self):
        term = " ".join(self.cleaned_data["term"].split())
        taken = Word.objects.filter(
            user=self.user, language=self.instance.language, term__iexact=term
        ).exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(_("You already have this word."))
        return term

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
    fields=["text", "translation"],
    extra=1,
    widgets={
        "text": forms.TextInput(attrs={"class": "field", "autocomplete": "off"}),
        "translation": forms.TextInput(attrs={"class": "field", "autocomplete": "off"}),
    },
)
