import pytest
from django.urls import reverse

from accounts.models import User
from words.models import Tag, Word


def formset(prefix="examples", total=1, initial=0, rows=()):
    data = {
        f"{prefix}-TOTAL_FORMS": str(total),
        f"{prefix}-INITIAL_FORMS": str(initial),
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
    }
    for i, row in enumerate(rows):
        data |= {f"{prefix}-{i}-{k}": v for k, v in row.items()}
    return data


@pytest.fixture
def ann(client):
    user = User.objects.create_user("ann")
    client.force_login(user)
    return user


def add(client, **fields):
    rows = fields.pop("rows", ())
    data = {"term": "huis", "translation": "дім", "tag_names": ""} | fields
    return client.post(reverse("word_add"), data | formset(rows=rows))


@pytest.mark.django_db
def test_add_word_with_tags_and_example(client, ann):
    response = add(
        client,
        part_of_speech="noun",
        article="het",
        tag_names="home, Home, A1",
        rows=[{"text": "Mijn huis is groot.", "translation": "Мій дім великий."}],
    )
    assert response.status_code == 302
    word = Word.objects.get(user=ann)
    assert sorted(t.name for t in word.tags.all()) == ["A1", "home"]
    assert word.examples.get().text == "Mijn huis is groot."


@pytest.mark.django_db
def test_duplicate_word_is_rejected_case_insensitive(client, ann):
    add(client)
    response = add(client, term="  Huis ")
    assert response.status_code == 200
    assert "term" in response.context["form"].errors
    assert Word.objects.count() == 1


@pytest.mark.django_db
def test_two_users_can_own_the_same_word(client, ann):
    Word.objects.create(user=User.objects.create_user("bob"), term="huis", translation="house")
    assert add(client).status_code == 302
    assert Word.objects.count() == 2


@pytest.mark.django_db
def test_cannot_see_or_edit_other_users_word(client, ann):
    other = Word.objects.create(user=User.objects.create_user("bob"), term="kat", translation="cat")
    assert client.get(reverse("word_edit", args=[other.pk])).status_code == 404
    assert client.post(reverse("word_delete", args=[other.pk])).status_code == 404
    assert "kat" not in client.get(reverse("word_list")).content.decode()


@pytest.mark.django_db
def test_existing_tag_is_reused(client, ann):
    Tag.objects.create(user=ann, name="Home")
    add(client, tag_names="home")
    assert Tag.objects.filter(user=ann).count() == 1


@pytest.mark.django_db
def test_search_by_term_or_translation_and_tag(client, ann):
    huis = Word.objects.create(user=ann, term="huis", translation="дім")
    Word.objects.create(user=ann, term="kat", translation="кіт")
    huis.tags.add(Tag.objects.create(user=ann, name="home"))

    def found(**params):
        html = client.get(reverse("word_list"), params).content.decode()
        return {w for w in ("huis", "kat") if w in html}

    assert found(q="дім") == {"huis"}
    assert found(q="KA") == {"kat"}
    assert found(tag="home") == {"huis"}


@pytest.mark.django_db
def test_htmx_search_returns_only_results(client, ann):
    response = client.get(
        reverse("word_list"), {"q": "x"}, HTTP_HX_REQUEST="true", HTTP_HX_TARGET="word-results"
    )
    assert "<html" not in response.content.decode()


@pytest.mark.django_db
def test_delete_word(client, ann):
    word = Word.objects.create(user=ann, term="huis", translation="дім")
    assert client.post(reverse("word_delete", args=[word.pk])).status_code == 302
    assert not Word.objects.exists()


@pytest.mark.django_db
def test_pages_render(client, ann):
    word = Word.objects.create(user=ann, term="huis", translation="дім", part_of_speech="noun")
    for url in [reverse("word_list"), reverse("word_add"), reverse("word_edit", args=[word.pk])]:
        assert client.get(url).status_code == 200


@pytest.mark.django_db
def test_ukrainian_learner_gets_ukrainian_words_and_grammar(client, ann):
    Word.objects.create(user=ann, term="huis", translation="дім")
    ann.learning_language, ann.native_language = "uk", "nl"
    ann.save()

    form = client.get(reverse("word_add")).context["form"]
    assert "gender" in form.fields
    assert "article" not in form.fields

    add(client, term="кіт", translation="kat", part_of_speech="noun", gender="m", article="de")
    word = Word.objects.get(term="кіт")
    assert (word.language, word.gender, word.article) == ("uk", "m", "")

    html = client.get(reverse("word_list")).content.decode()
    assert "кіт" in html
    assert "huis" not in html
