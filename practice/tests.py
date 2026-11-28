import pytest
from django.urls import reverse

from accounts.models import User
from practice.models import Answer, DeHetNoun, rule_for
from words.models import Word


@pytest.fixture
def ann(client):
    user = User.objects.create_user("ann")
    client.force_login(user)
    return user


def words(user, n, **extra):
    return [
        Word.objects.create(user=user, term=f"w{i}", translation=f"t{i}", **extra) for i in range(n)
    ]


@pytest.mark.django_db
def test_quiz_offers_four_own_words(client, ann):
    mine = words(ann, 5)
    words(User.objects.create_user("bob"), 5)
    context = client.get(reverse("quiz")).context
    assert len(context["options"]) == 4
    assert context["word"] in context["options"]
    assert set(context["options"]) <= set(mine)


@pytest.mark.django_db
def test_quiz_needs_four_words(client, ann):
    words(ann, 3)
    assert "word" not in client.get(reverse("quiz")).context


@pytest.mark.django_db
def test_quiz_answer_is_logged_and_does_not_touch_cards(client, ann):
    w = words(ann, 4)
    due = list(w[0].cards.values_list("due", flat=True))
    data = {"word": w[0].pk, "direction": "fwd", "option": [x.pk for x in w]}
    client.post(reverse("quiz"), {**data, "choice": w[0].pk})
    response = client.post(reverse("quiz"), {**data, "choice": w[1].pk})
    assert response.context["chosen"] == w[1]
    assert list(Answer.objects.values_list("correct", flat=True).order_by("pk")) == [True, False]
    assert list(w[0].cards.values_list("due", flat=True)) == due


@pytest.mark.django_db
def test_quiz_rejects_other_users_words(client, ann):
    w = words(User.objects.create_user("bob"), 4)
    data = {"word": w[0].pk, "direction": "fwd", "option": [x.pk for x in w], "choice": w[0].pk}
    assert client.post(reverse("quiz"), data).status_code == 400
    assert not Answer.objects.exists()


@pytest.mark.django_db
def test_dehet_answer_on_own_noun(client, ann):
    noun = Word.objects.create(
        user=ann, term="meisje", translation="дівчина", part_of_speech="noun", article="het"
    )
    response = client.post(reverse("dehet"), {"source": "word", "pk": noun.pk, "choice": "de"})
    assert response.context["correct"] is False
    assert "-je" in response.context["rule_text"]
    assert Answer.objects.get().kind == "dehet"


@pytest.mark.django_db
def test_dehet_base_set_is_seeded_and_served(client, ann):
    assert DeHetNoun.objects.filter(term="huis", article="het").exists()
    item = client.get(reverse("dehet")).context["item"]
    assert item["source"] == "base"


@pytest.mark.django_db
def test_dehet_hidden_for_ukrainian_learners(client, ann):
    ann.learning_language = "uk"
    ann.save()
    assert client.get(reverse("dehet")).status_code == 404


@pytest.mark.django_db
def test_dehet_rejects_bad_choice(client, ann):
    noun = DeHetNoun.objects.first()
    assert client.post(reverse("dehet"), {"pk": noun.pk, "choice": "het?"}).status_code == 400


def test_rule_only_when_it_matches_the_article():
    assert rule_for("woning", "de") == "ing"
    assert rule_for("ding", "het") == ""
    assert rule_for("kinderen", "de", "plural") == "plural"
