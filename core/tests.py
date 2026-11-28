from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.stats import active_days, streak
from practice.models import Answer
from words.models import ReviewLog

TODAY = date(2026, 11, 29)


def days(*offsets):
    return {TODAY - timedelta(days=n) for n in offsets}


@pytest.mark.parametrize(
    ("active", "expected"),
    [
        (days(0, 1, 2), 3),
        (days(1, 2), 2),  # today not done yet keeps the streak
        (days(0, 2, 3), 1),
        (days(2, 3), 0),
        (set(), 0),
    ],
)
def test_streak(active, expected):
    assert streak(active, TODAY) == expected


@pytest.mark.django_db
def test_active_days_use_user_time_zone():
    user = User.objects.create_user("ann", timezone="Asia/Tokyo")
    # 23:30 UTC on the 28th is already the 29th in Tokyo.
    ReviewLog.objects.create(
        user=user, rating=3, reviewed_at=datetime(2026, 11, 28, 23, 30, tzinfo=UTC)
    )
    answer = Answer.objects.create(user=user, kind="quiz", correct=True)
    Answer.objects.filter(pk=answer.pk).update(answered_at=datetime(2026, 11, 27, 12, tzinfo=UTC))
    assert active_days(user, ZoneInfo(user.timezone)) == {date(2026, 11, 29), date(2026, 11, 27)}


@pytest.mark.django_db
def test_home_shows_streak_and_today(client):
    user = User.objects.create_user("ann")
    client.force_login(user)
    ReviewLog.objects.create(user=user, rating=3, reviewed_at=timezone.now())
    Answer.objects.create(user=user, kind="dehet", correct=False)
    context = client.get(reverse("home")).context
    assert (context["streak"], context["done_today"], context["word_count"]) == (1, 2, 0)
