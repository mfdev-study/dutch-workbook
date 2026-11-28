from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models.functions import TruncDate
from django.utils import timezone

from practice.models import Answer
from words.models import ReviewLog


def active_days(user, tz):
    """Local dates with at least one review or quiz/de-het answer."""
    reviews = ReviewLog.objects.filter(user=user).annotate(day=TruncDate("reviewed_at", tzinfo=tz))
    answers = Answer.objects.filter(user=user).annotate(day=TruncDate("answered_at", tzinfo=tz))
    return set(reviews.values_list("day", flat=True)) | set(answers.values_list("day", flat=True))


def streak(days, today):
    """Days in a row up to today. Today not done yet does not break it."""
    day = today if today in days else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count


def summary(user):
    tz = ZoneInfo(user.timezone)
    now = timezone.now()
    today = now.astimezone(tz).date()
    start = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    done_today = (
        ReviewLog.objects.filter(user=user, reviewed_at__gte=start).count()
        + Answer.objects.filter(user=user, answered_at__gte=start).count()
    )
    return {
        "streak": streak(active_days(user, tz), today),
        "done_today": done_today,
        "word_count": user.words.filter(language=user.learning_language).count(),
    }
