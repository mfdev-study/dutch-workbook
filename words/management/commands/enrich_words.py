"""One-off: let AI fill grammar, a topic tag and an example where Dutch words lack them.

Only empty fields are filled; nothing the user typed is overwritten. Each unique term is
asked once per native language and the answer is applied to every user's copy.
"""

import json
import time
from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count, Q

from accounts.models import Language
from words.ai import LANGUAGE_NAMES, parse_line, stream
from words.models import Example, Tag, Word

FAVORITE = "favorite"


def needs_work(word):
    pos = word.part_of_speech
    return (
        pos in ("", "other")
        or (pos == "noun" and not (word.article and word.plural))
        or (pos == "verb" and not (word.past and word.perfect))
        or not word.n_examples
        or not word.n_topics
    )


def build_prompt(terms, native, tags):
    native = LANGUAGE_NAMES[native]
    return "\n".join(
        [
            f"You make vocabulary cards for a {native} speaker learning Dutch.",
            "For every Dutch word in <words> tags (one per line) give one card.",
            "<words>\n" + "\n".join(terms) + "\n</words>",
            "Answer with JSON Lines only: one JSON object per line, no code fences, no other text.",
            '"term": the word exactly as given. '
            f'"translation": short translation in {native}. '
            '"part_of_speech": one of "noun", "verb", "adj", "adv", "other". '
            '"article": "de" or "het" for nouns, else "". '
            '"plural": plural for nouns, else "". '
            '"past": past tense singular for verbs (e.g. "werkte"), else "". '
            '"perfect": perfect for verbs (e.g. "heeft gewerkt"), else "". '
            '"tag": one short English topic in lower case; prefer one of: '
            + ", ".join(tags)
            + f'. "examples": a list with 1 object {{"text": short Dutch sentence, '
            f'"translation": the sentence in {native}}}.',
        ]
    )


def apply(words, fields, tag_name):
    for word in words:
        with transaction.atomic():
            if word.part_of_speech in ("", "other") and fields["part_of_speech"]:
                word.part_of_speech = fields["part_of_speech"]
            for name in Word.GRAMMAR[Language.NL].get(word.part_of_speech, []):
                if not getattr(word, name) and fields[name]:
                    setattr(word, name, fields[name])
            word.save()
            if not word.n_examples and fields["examples"]:
                Example.objects.create(word=word, **fields["examples"][0])
            if not word.n_topics and tag_name:
                tag = word.user.tags.filter(name__iexact=tag_name).first()
                word.tags.add(tag or Tag.objects.create(user=word.user, name=tag_name))


class Command(BaseCommand):
    help = "Fill missing grammar, topic tags and examples of Dutch words with AI."

    def add_arguments(self, parser):
        parser.add_argument("--batch", type=int, default=10)
        parser.add_argument("--max-batches", type=int, default=0, help="0 = all")

    def handle(self, batch, max_batches, **options):
        words = (
            Word.objects.filter(language=Language.NL)
            .select_related("user")
            .annotate(
                n_examples=Count("examples", distinct=True),
                n_topics=Count("tags", filter=~Q(tags__name=FAVORITE), distinct=True),
            )
        )
        groups = defaultdict(lambda: defaultdict(list))  # native → term → words
        for word in words:
            if needs_work(word):
                groups[word.user.native_language][word.term.lower()].append(word)
        tags = sorted(
            {n.lower() for n in Tag.objects.exclude(name=FAVORITE).values_list("name", flat=True)}
        )
        done = 0
        for native, by_term in groups.items():
            terms = sorted(by_term)
            self.stdout.write(f"{native}: {len(terms)} terms to enrich")
            for start in range(0, len(terms), batch):
                if max_batches and done >= max_batches:
                    return
                chunk = terms[start : start + batch]
                filled = self.ask(build_prompt(chunk, native, tags), by_term)
                done += 1
                self.stdout.write(f"  batch {done}: {filled}/{len(chunk)} filled")

    def ask(self, prompt, by_term):
        while True:
            filled = 0
            try:
                for event in stream(prompt):
                    if event.get("event") == "limit":
                        self.stdout.write(f"  rate limit, waiting {event['retry_after']}s")
                        time.sleep(max(event["retry_after"], 60))
                        break
                    if event.get("event") == "error":
                        self.stderr.write(f"  AI error: {event.get('message', '')[:200]}")
                        return filled
                    if event.get("event") != "line":
                        continue
                    fields = parse_line(event.get("text", ""), Language.NL)
                    if not fields or fields["term"].lower() not in by_term:
                        continue
                    tag = " ".join(str(json.loads(event["text"]).get("tag", "")).split())
                    apply(by_term.pop(fields["term"].lower()), fields, tag.lower()[:40])
                    filled += 1
                else:
                    return filled
            except (OSError, ValueError) as error:
                self.stderr.write(f"  worker failed: {error}")
                return filled
