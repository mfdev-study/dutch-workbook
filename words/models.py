from datetime import UTC

import fsrs
from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts.models import LEARNABLE, Language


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

    class Gender(models.TextChoices):
        MASCULINE = "m", _("masculine")
        FEMININE = "f", _("feminine")
        NEUTER = "n", _("neuter")

    # Grammar fields that only make sense for one language.
    GRAMMAR = {
        Language.NL: {"noun": ["article", "plural"], "verb": ["past", "perfect"]},
        Language.UK: {"noun": ["gender"], "verb": ["aspect_pair"]},
    }

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="words"
    )
    # The language being learned; the translation is in the user's native language.
    language = models.CharField(max_length=2, choices=LEARNABLE, default=Language.NL)
    term = models.CharField(_("word"), max_length=100)
    translation = models.CharField(_("translation"), max_length=200)
    part_of_speech = models.CharField(
        _("part of speech"), max_length=5, choices=PartOfSpeech.choices, blank=True
    )
    # Dutch
    article = models.CharField(_("article"), max_length=3, choices=Article.choices, blank=True)
    plural = models.CharField(_("plural"), max_length=100, blank=True)
    past = models.CharField(_("past tense"), max_length=100, blank=True)
    perfect = models.CharField(_("perfect"), max_length=100, blank=True)
    # Ukrainian
    gender = models.CharField(_("gender"), max_length=1, choices=Gender.choices, blank=True)
    aspect_pair = models.CharField(
        _("aspect pair"), max_length=100, blank=True, help_text=_("e.g. робити → зробити")
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="words")
    # Which AI model filled this word in; empty for words typed by hand.
    ai_model = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(Lower("term"), "user", "language", name="word_unique_per_user"),
        ]

    def __str__(self):
        return f"{self.article} {self.term}".strip()

    def save(self, *args, **kwargs):
        adding = self._state.adding
        super().save(*args, **kwargs)
        if adding:
            Card.objects.bulk_create(Card(word=self, direction=d) for d in Card.Direction)


class Example(models.Model):
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name="examples")
    text = models.CharField(_("sentence"), max_length=300)
    translation = models.CharField(_("translation"), max_length=300, blank=True)

    def __str__(self):
        return self.text


SCHEDULER = fsrs.Scheduler()


class Card(models.Model):
    """One side of a word to recall, scheduled by FSRS."""

    class Direction(models.TextChoices):
        FORWARD = "fwd", _("word → translation")
        BACKWARD = "bwd", _("translation → word")

    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name="cards")
    direction = models.CharField(max_length=3, choices=Direction.choices)
    # FSRS state, mirrored from fsrs.Card.
    state = models.PositiveSmallIntegerField(default=fsrs.State.Learning)
    step = models.PositiveSmallIntegerField(null=True, default=0)
    stability = models.FloatField(null=True)
    difficulty = models.FloatField(null=True)
    due = models.DateTimeField(auto_now_add=True, db_index=True)
    last_review = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint("word", "direction", name="card_unique_direction"),
        ]

    def __str__(self):
        return f"{self.word} ({self.direction})"

    def to_fsrs(self):
        return fsrs.Card(
            card_id=self.pk,
            state=fsrs.State(self.state),
            step=self.step,
            stability=self.stability,
            difficulty=self.difficulty,
            due=self.due.astimezone(UTC),
            last_review=self.last_review and self.last_review.astimezone(UTC),
        )

    def preview(self, now):
        """Due date for each rating, without saving anything."""
        card = self.to_fsrs()
        return {r: SCHEDULER.review_card(card, r, now)[0].due for r in fsrs.Rating}

    def review(self, rating, now):
        new, _log = SCHEDULER.review_card(self.to_fsrs(), fsrs.Rating(rating), now)
        self.state, self.step = new.state, new.step
        self.stability, self.difficulty = new.stability, new.difficulty
        self.due, self.last_review = new.due, new.last_review
        self.save()
        return ReviewLog.objects.create(
            user=self.word.user, card=self, rating=rating, reviewed_at=now
        )


class ReviewLog(models.Model):
    """Every answer the user gave; streaks and stats are computed from it."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews"
    )
    # Kept when the word is deleted, so past activity still counts.
    card = models.ForeignKey(Card, on_delete=models.SET_NULL, null=True, related_name="logs")
    rating = models.PositiveSmallIntegerField(choices=[(r.value, r.name) for r in fsrs.Rating])
    reviewed_at = models.DateTimeField(db_index=True)


class Job(models.Model):
    """A request to let AI add words. Run one at a time by `manage.py run_jobs`."""

    class Kind(models.TextChoices):
        TOPIC = "topic", _("topic")
        TEXT = "text", _("text")
        WORD = "word", _("word")

    class Status(models.TextChoices):
        QUEUED = "queued", _("queued")
        RUNNING = "running", _("running")
        DONE = "done", _("done")
        FAILED = "failed", _("failed")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="jobs"
    )
    language = models.CharField(max_length=2, choices=LEARNABLE)
    kind = models.CharField(max_length=5, choices=Kind.choices)
    input = models.TextField()
    count = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(
        max_length=7, choices=Status.choices, default=Status.QUEUED, db_index=True
    )
    # Set when the free AI limit was hit: the job waits until then and runs again.
    retry_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=200, blank=True)
    words_added = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.kind}: {self.input[:40]}"

    @property
    def finished(self):
        return self.status in {self.Status.DONE, self.Status.FAILED}

    @property
    def seconds_running(self):
        return int((timezone.now() - self.started_at).total_seconds()) if self.started_at else 0
