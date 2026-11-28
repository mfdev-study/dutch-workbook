"""One-off import of the v1 database (old shared word bank) into v2.

Every v1 user gets a private copy of the v1 words whose translations are in their
native language, with examples, favorites (tag "favorite"), common contexts as tags
and tag "translate-me" on words whose translation is not in their language.
Leitner boxes become FSRS review cards; active days become review log entries so
the streak carries over. v1 de/het questions join the shared de/het set.
"""

import re
import sqlite3
from collections import Counter, defaultdict
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

import fsrs
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import Language, User
from practice.models import DeHetNoun
from words.models import Card, Example, ReviewLog, Tag, Word

SOURCES = {"UK": Language.UK, "EN": Language.EN, "RU": Language.RU}
POS = {"noun": "noun", "verb": "verb", "adjective": "adj", "adverb": "adv"}
BOX_DAYS = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}
MIN_CONTEXT_WORDS = 3
TRANSLATE_ME = "translate-me"
CYRILLIC = re.compile("[а-яіїєґё]", re.IGNORECASE)
SKIP_USERS = {"ai"}  # v1 system user that owned AI-generated words


def parse_dt(value):
    if not value:
        return None
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


def split_article(term):
    for article in ("de", "het"):
        if term.lower().startswith(article + " "):
            return article, term[len(article) + 1 :].strip()
    return "", term


class Command(BaseCommand):
    help = "Import users, words and progress from the v1 SQLite database."

    def add_arguments(self, parser):
        parser.add_argument("path", help="v1 db.sqlite3 (opened read-only)")
        parser.add_argument(
            "--native",
            action="append",
            default=[],
            metavar="USERNAME=LANG",
            help="native language per user (uk/en/ru); default uk",
        )
        parser.add_argument("--skip", action="append", default=[], metavar="USERNAME")
        parser.add_argument(
            "--merge",
            action="append",
            default=[],
            metavar="FROM=INTO",
            help="move cards, favorites and active days of FROM into user INTO",
        )

    def handle(self, path, native, skip, merge, **options):
        natives = dict(item.split("=", 1) for item in native)
        if bad := set(natives.values()) - set(SOURCES.values()):
            raise CommandError(f"Unknown language: {', '.join(bad)}")
        merges = dict(item.split("=", 1) for item in merge)
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        ids = dict(db.execute("SELECT username, id FROM accounts_customuser"))
        if missing := (set(merges) | set(merges.values()) | set(skip)) - set(ids):
            raise CommandError(f"Unknown v1 user: {', '.join(sorted(missing))}")
        skipped = SKIP_USERS | set(skip) | set(merges)
        with transaction.atomic():
            for row in db.execute("SELECT * FROM accounts_customuser ORDER BY id"):
                if row["username"] not in skipped:
                    extra = [ids[src] for src, dst in merges.items() if dst == row["username"]]
                    native_lang = natives.get(row["username"], Language.UK)
                    self.import_user(db, row, native_lang, [row["id"], *extra])
            self.import_dehet(db)

    def import_user(self, db, row, native, old_ids):
        if User.objects.filter(username=row["username"]).exists():
            raise CommandError(f"User {row['username']} already exists in v2; nothing imported.")
        user = User(
            username=row["username"],
            email=row["email"],
            first_name=row["first_name"],
            last_name=row["last_name"],
            is_staff=row["is_staff"],
            is_superuser=row["is_superuser"],
            is_active=row["is_active"],
            date_joined=parse_dt(row["date_joined"]),
            learning_language=Language.NL,
            native_language=native,
        )
        user.set_unusable_password()  # v2 is Google-only
        user.save()
        old = row["id"]
        marks = ",".join("?" * len(old_ids))
        for r in db.execute("SELECT * FROM account_emailaddress WHERE user_id = ?", [old]):
            EmailAddress.objects.create(
                user=user, email=r["email"], verified=r["verified"], primary=r["primary"]
            )
        for r in db.execute("SELECT * FROM socialaccount_socialaccount WHERE user_id = ?", [old]):
            SocialAccount.objects.create(
                user=user, provider=r["provider"], uid=r["uid"], extra_data=r["extra_data"]
            )

        source = next(code for code, lang in SOURCES.items() if lang == native)
        favorites = {
            r[0]
            for r in db.execute(
                "SELECT ww.word_id FROM words_wordlist_words ww"
                " JOIN words_wordlist l ON l.id = ww.wordlist_id"
                f" WHERE l.user_id IN ({marks}) AND l.list_type = 'FAV'",
                old_ids,
            )
        }
        cards = {
            r["word_id"]: r
            for r in db.execute(
                f"SELECT * FROM words_flashcard WHERE user_id IN ({marks}) ORDER BY last_reviewed",
                old_ids,
            )
        }
        examples = defaultdict(list)
        for r in db.execute("SELECT word_id, text, translation FROM words_example ORDER BY id"):
            examples[r["word_id"]].append((r["text"], r["translation"]))

        rows = db.execute("SELECT * FROM words_word WHERE source = ? ORDER BY id", [source])
        rows = rows.fetchall()
        # v1 had ~150 one-off contexts; only the common ones are worth a tag.
        contexts = Counter(r["context"].strip().lower()[:40] for r in rows)
        tags, words, seen = {}, {}, set()
        for r in rows:
            article, term = split_article(r["dutch"].strip())
            if term.lower() in seen:
                continue
            seen.add(term.lower())
            word = Word.objects.create(
                user=user,
                language=Language.NL,
                term=term[:100],
                translation=r["translation"][:200],
                part_of_speech=POS.get(r["part_of_speech"], "other"),
                article=article,
            )
            words[r["id"]] = word
            context = r["context"].strip().lower()[:40]
            names = [context] if context and contexts[context] >= MIN_CONTEXT_WORDS else []
            if r["id"] in favorites:
                names.append("favorite")
            if native != Language.EN and not CYRILLIC.search(r["translation"]):
                names.append(TRANSLATE_ME)  # v1 has English translations in the UK bank
            for name in names:
                if name not in tags:
                    tags[name] = Tag.objects.create(user=user, name=name)
                word.tags.add(tags[name])
            texts = set()
            for text, translation in [(r["example"], r["example_translation"]), *examples[r["id"]]]:
                if text.strip() and text.strip() not in texts:
                    texts.add(text.strip())
                    Example.objects.create(
                        word=word, text=text.strip()[:300], translation=translation.strip()[:300]
                    )

        now = timezone.now()
        for word_id, card in cards.items():
            if word_id not in words:
                continue
            last = parse_dt(card["last_reviewed"]) or parse_dt(card["created_at"])
            Card.objects.filter(word=words[word_id]).update(
                state=fsrs.State.Review,
                step=None,
                stability=BOX_DAYS.get(card["box"], 1),
                difficulty=5.0,
                due=parse_dt(card["next_review"]) or now,
                last_review=last,
            )

        tz = ZoneInfo(user.timezone)
        days = db.execute(
            f"SELECT DISTINCT date FROM progress_dailyactivity WHERE user_id IN ({marks})"
            " AND words_reviewed + quizzes_completed + total_answers + new_words > 0",
            old_ids,
        )
        ReviewLog.objects.bulk_create(
            ReviewLog(
                user=user,
                rating=fsrs.Rating.Good,
                reviewed_at=datetime.combine(datetime.fromisoformat(d[0]), time(12), tz),
            )
            for d in days
        )
        skipped = len(set(cards) - set(words))
        self.stdout.write(
            f"{user.username}: {len(words)} words, {len(cards) - skipped} cards in progress"
            f" ({skipped} skipped: other language), {len(favorites)} favorites"
        )

    def import_dehet(self, db):
        rows = db.execute(
            "SELECT word, correct_article, category FROM dutch_dutcharticlequestion WHERE is_active"
        )
        before = DeHetNoun.objects.count()
        DeHetNoun.objects.bulk_create(
            [
                DeHetNoun(
                    term=r["word"].strip()[:100],
                    article=r["correct_article"],
                    rule="" if r["category"] == "memorize" else r["category"],
                )
                for r in rows
            ],
            ignore_conflicts=True,
        )
        self.stdout.write(f"de/het: {DeHetNoun.objects.count() - before} new nouns")
