from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Rule(models.TextChoices):
    PLURAL = "plural", _("Plural nouns always take de.")
    PERSON = "person", _("People and professions usually take de.")
    DIMINUTIVE = "diminutive", _("Diminutives ending in -je always take het.")
    ING = "ing", _("Nouns ending in -ing usually take de.")
    HEID = "heid", _("Nouns ending in -heid always take de.")


RULE_ARTICLE = {
    Rule.PLURAL: "de",
    Rule.PERSON: "de",
    Rule.DIMINUTIVE: "het",
    Rule.ING: "de",
    Rule.HEID: "de",
}


def rule_for(term, article, rule=""):
    """The rule that explains this article, or "" when none applies (e.g. het ding)."""
    if not rule:
        for suffix, candidate in (("je", Rule.DIMINUTIVE), ("heid", Rule.HEID), ("ing", Rule.ING)):
            if term.lower().endswith(suffix):
                rule = candidate
                break
    return rule if RULE_ARTICLE.get(rule) == article else ""


class DeHetNoun(models.Model):
    """Shared de/het practice set, shown to every Dutch learner next to their own nouns."""

    term = models.CharField(max_length=100, unique=True)
    article = models.CharField(max_length=3, choices=[("de", "de"), ("het", "het")])
    rule = models.CharField(max_length=20, choices=Rule.choices, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.article} {self.term}"


class Answer(models.Model):
    """One quiz or de/het answer. Counts as activity for the streak."""

    class Kind(models.TextChoices):
        QUIZ = "quiz", _("quiz")
        DEHET = "dehet", "de/het"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="answers"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    correct = models.BooleanField()
    answered_at = models.DateTimeField(auto_now_add=True, db_index=True)
