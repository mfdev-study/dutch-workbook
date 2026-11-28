from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from words.models import Card, ReviewLog, Word


@pytest.fixture
def ann(client):
    user = User.objects.create_user("ann")
    client.force_login(user)
    return user


@pytest.fixture
def word(ann):
    return Word.objects.create(user=ann, term="huis", translation="дім")


@pytest.mark.django_db
def test_new_word_gets_two_due_cards(word):
    assert sorted(word.cards.values_list("direction", flat=True)) == ["bwd", "fwd"]
    assert all(c.due <= timezone.now() for c in word.cards.all())


@pytest.mark.django_db
def test_review_shows_forward_card_first(client, word):
    response = client.get(reverse("review"))
    assert response.context["card"].direction == "fwd"
    assert response.context["due_count"] == 2


@pytest.mark.django_db
def test_rating_good_schedules_card_and_logs_it(client, ann, word):
    card = word.cards.get(direction="fwd")
    response = client.post(reverse("review"), {"card": card.pk, "rating": "3"})
    assert response.status_code == 302
    card.refresh_from_db()
    assert card.due > timezone.now()
    assert card.stability is not None
    log = ReviewLog.objects.get()
    assert (log.user, log.card, log.rating) == (ann, card, 3)


@pytest.mark.django_db
def test_easy_card_comes_back_later_than_again(word):
    card = word.cards.get(direction="fwd")
    preview = card.preview(timezone.now())
    assert list(preview.values()) == sorted(preview.values())
    assert preview[max(preview)] - timezone.now() >= timedelta(days=1)


@pytest.mark.django_db
def test_htmx_review_returns_next_card(client, word):
    card = word.cards.get(direction="fwd")
    response = client.post(
        reverse("review"), {"card": card.pk, "rating": "4"}, headers={"HX-Request": "true"}
    )
    assert response.templates[0].name == "words/_review.html"
    assert response.context["card"].direction == "bwd"


@pytest.mark.django_db
def test_cannot_review_someone_elses_card(client, ann):
    other = Word.objects.create(user=User.objects.create_user("bob"), term="kat", translation="x")
    card = other.cards.first()
    response = client.post(reverse("review"), {"card": card.pk, "rating": "3"})
    assert response.status_code == 404
    assert not ReviewLog.objects.exists()


@pytest.mark.django_db
def test_bad_rating_is_rejected(client, word):
    card = word.cards.first()
    assert client.post(reverse("review"), {"card": card.pk, "rating": "9"}).status_code == 400


@pytest.mark.django_db
def test_only_cards_of_the_learning_language_are_due(client, ann, word):
    Word.objects.create(user=ann, language="uk", term="кіт", translation="kat")
    assert client.get(reverse("review")).context["due_count"] == 2


@pytest.mark.django_db
def test_nothing_due_shows_next_card_time(client, word):
    word.cards.update(due=timezone.now() + timedelta(hours=3))
    response = client.get(reverse("review"))
    assert response.context["card"] is None
    assert response.context["next_due"] > timezone.now()


@pytest.mark.django_db
def test_log_survives_word_deletion(client, word):
    card = word.cards.first()
    client.post(reverse("review"), {"card": card.pk, "rating": "3"})
    word.delete()
    assert ReviewLog.objects.get().card is None
    assert not Card.objects.exists()


@pytest.mark.django_db
def test_home_shows_due_count(client, word):
    assert client.get(reverse("home")).context["due_count"] == 2
