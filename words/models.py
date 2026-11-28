from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _


class Tag(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tags"
    )
    name = models.CharField(max_length=40)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(Lower("name"), "user", name="tag_unique_per_user"),
        ]

    def __str__(self):
        return self.name


class Word(models.Model):
    class PartOfSpeech(models.TextChoices):
        NOUN = "noun", _("noun")
        VERB = "verb", _("verb")
        ADJECTIVE = "adj", _("adjective")
        ADVERB = "adv", _("adverb")
        OTHER = "other", _("other")

    class Article(models.TextChoices):
        DE = "de", "de"
        HET = "het", "het"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="words"
    )
    dutch = models.CharField(_("Dutch"), max_length=100)
    translation = models.CharField(_("translation"), max_length=200)
    part_of_speech = models.CharField(
        _("part of speech"), max_length=5, choices=PartOfSpeech.choices, blank=True
    )
    article = models.CharField(_("article"), max_length=3, choices=Article.choices, blank=True)
    plural = models.CharField(_("plural"), max_length=100, blank=True)
    past = models.CharField(_("past tense"), max_length=100, blank=True)
    perfect = models.CharField(_("perfect"), max_length=100, blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="words")
    # Which AI model filled this word in; empty for words typed by hand.
    ai_model = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(Lower("dutch"), "user", name="word_unique_per_user"),
        ]

    def __str__(self):
        return f"{self.article} {self.dutch}".strip()


class Example(models.Model):
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name="examples")
    dutch = models.CharField(_("Dutch"), max_length=300)
    translation = models.CharField(_("translation"), max_length=300, blank=True)

    def __str__(self):
        return self.dutch
