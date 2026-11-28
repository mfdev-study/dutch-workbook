import sqlite3

import pytest
from allauth.socialaccount.models import SocialAccount
from django.core.management import CommandError, call_command

from accounts.models import User
from practice.models import DeHetNoun
from words.models import Card, ReviewLog

SCHEMA = """
CREATE TABLE accounts_customuser (id, password, last_login, is_superuser, username, first_name,
    last_name, email, is_staff, is_active, date_joined);
CREATE TABLE account_emailaddress (id, email, verified, "primary", user_id);
CREATE TABLE socialaccount_socialaccount (id, provider, uid, last_login, date_joined, user_id,
    extra_data);
CREATE TABLE words_word (id, dutch, translation, source, part_of_speech, created_at, context,
    example, example_translation);
CREATE TABLE words_example (id, text, translation, created_at, created_by_id, word_id);
CREATE TABLE words_flashcard (id, box, last_reviewed, ease_factor, created_at, user_id, word_id,
    next_review);
CREATE TABLE words_wordlist (id, name, list_type, created_at, user_id);
CREATE TABLE words_wordlist_words (id, wordlist_id, word_id);
CREATE TABLE progress_dailyactivity (id, date, words_reviewed, quizzes_completed, new_words,
    correct_answers, total_answers, user_id);
CREATE TABLE dutch_dutcharticlequestion (id, word, translation, correct_article, explanation,
    category, level, is_active, created_at);
"""


@pytest.fixture
def v1(tmp_path):
    path = tmp_path / "v1.sqlite3"
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    users = [(1, "ann", "ann@example.com"), (2, "ai", ""), (3, "bob", "")]
    for pk, name, email in users:
        db.execute(
            "INSERT INTO accounts_customuser VALUES (?, 'x', NULL, 0, ?, '', '', ?, 0, 1,"
            " '2026-04-01 10:00:00')",
            [pk, name, email],
        )
    db.execute("INSERT INTO account_emailaddress VALUES (1, 'ann@example.com', 1, 1, 1)")
    db.execute(
        "INSERT INTO socialaccount_socialaccount VALUES (1, 'google', 'g-1', NULL, NULL, 1, '{}')"
    )
    db.executemany(
        "INSERT INTO words_word VALUES (?, ?, ?, ?, ?, '2026-04-01', ?, ?, ?)",
        [
            (1, "het huis", "дім", "UK", "noun", "home", "Het huis is groot.", "Дім великий."),
            (2, "lopen", "to walk", "UK", "verb", "home", "", ""),
            (3, "Huis", "дім", "UK", "noun", "rare", "", ""),  # same word after article split
            (4, "fiets", "bike", "EN", "noun", "home", "", ""),
        ],
    )
    db.execute("INSERT INTO words_example VALUES (1, 'Het huis is groot.', '', '', 1, 1)")
    db.execute("INSERT INTO words_example VALUES (2, 'Mijn huis.', 'Мій дім.', '', 1, 1)")
    db.execute(
        "INSERT INTO words_flashcard VALUES (1, 3, '2026-05-01 10:00:00', 2.5, '2026-04-01',"
        " 1, 1, '2026-05-08 10:00:00')"
    )
    db.execute("INSERT INTO words_wordlist VALUES (1, 'Favorites', 'FAV', '', 1)")
    db.execute("INSERT INTO words_wordlist_words VALUES (1, 1, 2)")
    db.execute("INSERT INTO progress_dailyactivity VALUES (1, '2026-05-01', 2, 0, 0, 0, 0, 1)")
    db.execute("INSERT INTO progress_dailyactivity VALUES (2, '2026-05-02', 0, 0, 0, 0, 0, 1)")
    db.execute(
        "INSERT INTO dutch_dutcharticlequestion VALUES (1, 'water', '', 'het', '', 'memorize',"
        " 'A1', 1, '')"
    )
    db.commit()
    return path


@pytest.mark.django_db
def test_import_v1(v1):
    call_command("import_v1", str(v1), "--native", "bob=en")

    assert set(User.objects.values_list("username", flat=True)) == {"ann", "bob"}
    ann = User.objects.get(username="ann")
    assert not ann.has_usable_password()
    assert SocialAccount.objects.get(uid="g-1").user == ann

    huis, lopen = ann.words.order_by("term")
    assert (huis.term, huis.article, huis.part_of_speech) == ("huis", "het", "noun")
    assert sorted(huis.examples.values_list("text", flat=True)) == [
        "Het huis is groot.",
        "Mijn huis.",
    ]
    assert set(lopen.tags.values_list("name", flat=True)) == {"favorite", "translate-me"}
    assert not huis.tags.exists()  # "home" is used by only two words

    cards = Card.objects.filter(word=huis)
    assert {(c.state, c.stability, c.due.day) for c in cards} == {(2, 7, 8)}
    assert lopen.cards.filter(state=1).count() == 2
    assert ReviewLog.objects.get(user=ann).reviewed_at.day == 1

    bob = User.objects.get(username="bob")
    assert list(bob.words.values_list("term", "translation")) == [("fiets", "bike")]
    assert bob.native_language == "en"
    assert DeHetNoun.objects.filter(term="water", article="het", rule="").exists()


@pytest.mark.django_db
def test_import_v1_refuses_second_run(v1):
    call_command("import_v1", str(v1))
    with pytest.raises(CommandError):
        call_command("import_v1", str(v1))
    assert User.objects.count() == 2


@pytest.mark.django_db
def test_import_v1_merge_and_skip(v1):
    db = sqlite3.connect(v1)
    db.execute(
        "INSERT INTO accounts_customuser VALUES (4, 'x', NULL, 0, 'spam', '', '', '', 0, 1,"
        " '2026-04-01 10:00:00')"
    )
    db.execute(
        "INSERT INTO words_flashcard VALUES (2, 2, '2026-05-03 10:00:00', 2.5, '2026-04-01',"
        " 3, 2, '2026-05-06 10:00:00')"
    )
    db.execute("INSERT INTO progress_dailyactivity VALUES (3, '2026-05-01', 1, 0, 0, 0, 0, 3)")
    db.execute("INSERT INTO progress_dailyactivity VALUES (4, '2026-05-03', 1, 0, 0, 0, 0, 3)")
    db.commit()

    call_command("import_v1", str(v1), "--merge", "bob=ann", "--skip", "spam")

    assert list(User.objects.values_list("username", flat=True)) == ["ann"]
    ann = User.objects.get(username="ann")
    assert ann.words.get(term="lopen").cards.filter(state=2).count() == 2
    days = sorted(r.reviewed_at.day for r in ReviewLog.objects.filter(user=ann))
    assert days == [1, 3]


@pytest.mark.django_db
def test_import_v1_unknown_user(v1):
    with pytest.raises(CommandError):
        call_command("import_v1", str(v1), "--merge", "nobody=ann")
