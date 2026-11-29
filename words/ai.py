"""Let AI add words: build the prompt, talk to the AI worker, check and save each word."""

import json
import logging
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import Language

from .models import Example, Job, Tag, Word

logger = logging.getLogger(__name__)

# Plain English names for the prompt (Language labels are translated for the UI).
LANGUAGE_NAMES = {
    Language.NL: "Dutch",
    Language.UK: "Ukrainian",
    Language.RU: "Russian",
    Language.EN: "English",
}

GRAMMAR_HELP = {
    Language.NL: (
        '"article": "de" or "het" for nouns, else "". '
        '"plural": plural for nouns, else "". '
        '"past": past tense singular for verbs (e.g. "werkte"), else "". '
        '"perfect": perfect for verbs (e.g. "heeft gewerkt"), else "".'
    ),
    Language.UK: (
        '"gender": "m", "f" or "n" for nouns, else "". '
        '"aspect_pair": imperfective → perfective for verbs (e.g. "робити → зробити"), else "".'
    ),
}

ALLOWED = {
    "article": {"de", "het"},
    "gender": {"m", "f", "n"},
    "part_of_speech": set(Word.PartOfSpeech.values),
}

TASKS = {
    Job.Kind.TOPIC: "Give {count} useful, common words about the topic in <topic> tags.\n<topic>{input}</topic>",
    Job.Kind.TEXT: (
        "Pick up to {count} words worth learning from the text in <text> tags. "
        "Use the dictionary form of each word.\n<text>{input}</text>"
    ),
    Job.Kind.WORD: "Make a card for the word in <word> tags.\n<word>{input}</word>",
}


def build_prompt(job, known_terms):
    target = LANGUAGE_NAMES[job.language]
    native = LANGUAGE_NAMES[job.user.native_language]
    lines = [
        f"You make vocabulary cards for a {native} speaker learning {target}.",
        TASKS[job.kind].format(count=job.count, input=job.input),
    ]
    if known_terms and job.kind != Job.Kind.WORD:
        lines.append("The learner already knows these, skip them: " + ", ".join(known_terms))
    lines += [
        "Answer with JSON Lines only: one JSON object per line, no code fences, no other text.",
        f'Each object has: "term": the word in {target}, without article. '
        f'"translation": short translation in {native}. '
        '"part_of_speech": one of "noun", "verb", "adj", "adv", "other". '
        + GRAMMAR_HELP[job.language]
        + ' "tag": one short English topic in lower case, e.g. "food" or "politics".'
        + f' "examples": a list of 1 or 2 objects {{"text": short sentence in {target}, '
        f'"translation": the sentence in {native}}}.',
    ]
    return "\n".join(lines)


def _text(value, max_length):
    return value.strip()[:max_length] if isinstance(value, str) else ""


def parse_line(line, language):
    """One line of AI output → clean word fields, or None if it is not a usable word."""
    try:
        data = json.loads(line)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    word = {
        "term": " ".join(_text(data.get("term"), 100).split()),
        "translation": _text(data.get("translation"), 200),
    }
    if not word["term"] or not word["translation"]:
        return None
    pos = _text(data.get("part_of_speech"), 5)
    word["part_of_speech"] = pos if pos in ALLOWED["part_of_speech"] else ""
    for fields in Word.GRAMMAR[language].values():
        for field in fields:
            value = _text(data.get(field), 100)
            if field in ALLOWED and value not in ALLOWED[field]:
                value = ""
            word[field] = value
    examples = data.get("examples")
    word["examples"] = [
        {"text": _text(ex.get("text"), 300), "translation": _text(ex.get("translation"), 300)}
        for ex in (examples if isinstance(examples, list) else [])[:3]
        if isinstance(ex, dict) and _text(ex.get("text"), 300)
    ]
    word["tag"] = " ".join(_text(data.get("tag"), 40).lower().split())
    return word


def stream(prompt):
    """Ask the AI worker; yield its events as dicts."""
    request = urllib.request.Request(
        settings.AI_WORKER_URL + "/run",
        data=json.dumps({"prompt": prompt}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=330) as response:
        for raw in response:
            yield json.loads(raw)


def save_word(job, fields, model, tag):
    examples = fields.pop("examples")
    tag_name = fields.pop("tag")
    try:
        with transaction.atomic():
            word = Word.objects.create(
                user=job.user, language=job.language, ai_model=model, **fields
            )
            Example.objects.bulk_create(Example(word=word, **ex) for ex in examples)
            tag = tag or (tag_name and get_tag(job.user, tag_name))
            if tag:
                word.tags.add(tag)
    except IntegrityError:  # the user already has this word
        return False
    return True


def get_tag(user, name):
    return user.tags.filter(name__iexact=name).first() or Tag.objects.create(user=user, name=name)


def topic_tag(job):
    if job.kind != Job.Kind.TOPIC:
        return None
    return get_tag(job.user, " ".join(job.input.split())[:40])


def process(job):
    """Run one job to the end. Words are saved one by one, so the page shows progress."""
    known = list(
        job.user.words.filter(language=job.language)
        .order_by("-created_at")
        .values_list("term", flat=True)[:200]
    )
    known_lower = {term.lower() for term in known}
    tag = topic_tag(job)
    model = ""
    job.status, job.started_at, job.error = Job.Status.RUNNING, timezone.now(), ""
    job.save()
    try:
        for event in stream(build_prompt(job, known)):
            kind = event.get("event")
            if kind == "start":
                model = event.get("model", "")[:100]
            elif kind == "line":
                fields = parse_line(event.get("text", ""), job.language)
                if fields and fields["term"].lower() not in known_lower:
                    if save_word(job, fields, model, tag):
                        known_lower.add(fields["term"].lower())
                        job.words_added += 1
                        job.save(update_fields=["words_added"])
                    if job.words_added >= job.count:
                        break
            elif kind == "limit":
                job.status = Job.Status.QUEUED
                job.retry_at = timezone.now() + timedelta(seconds=max(event["retry_after"], 60))
                job.error = "limit"
                job.save()
                return
            elif kind == "error":
                raise RuntimeError(event.get("message", ""))
    except (OSError, ValueError, RuntimeError):
        logger.exception("AI job %s failed", job.pk)
        job.status, job.error = Job.Status.FAILED, "error"
    else:
        job.status = Job.Status.DONE if job.words_added else Job.Status.FAILED
        job.error = "" if job.words_added else "empty"
    job.retry_at, job.finished_at = None, timezone.now()
    job.save()


def next_job():
    now = timezone.now()
    jobs = Job.objects.filter(status=Job.Status.QUEUED)
    return (
        jobs.filter(retry_at__isnull=True).order_by("created_at").first()
        or jobs.filter(retry_at__lte=now).order_by("retry_at").first()
    )
