import json
from unittest import mock

import pytest
from django.core.management import call_command

from accounts.models import User
from words.models import Example, Tag, Word


def line(**data):
    return {"event": "line", "text": json.dumps(data)}


@pytest.mark.django_db
def test_enrich_fills_only_empty_fields_for_every_copy():
    ann = User.objects.create(username="ann")
    bob = User.objects.create(username="bob")
    for user in (ann, bob):
        Word.objects.create(user=user, term="huis", translation="дім", part_of_speech="noun")
    Word.objects.filter(user=bob, term="huis").update(article="de")  # user's own value stays
    done = Word.objects.create(user=ann, term="klaar", translation="готовий", part_of_speech="adj")
    Example.objects.create(word=done, text="Ik ben klaar.")
    done.tags.add(Tag.objects.create(user=ann, name="daily life"))

    answer = line(
        term="huis",
        translation="дім",
        part_of_speech="noun",
        article="het",
        plural="huizen",
        tag="home",
        examples=[{"text": "Het huis is groot.", "translation": "Дім великий."}],
    )
    with mock.patch(
        "words.management.commands.enrich_words.stream", return_value=iter([answer])
    ) as ai:
        call_command("enrich_words")

    prompt = ai.call_args.args[0]
    assert "huis" in prompt and "klaar" not in prompt.split("</words>")[0]
    a, b = Word.objects.get(user=ann, term="huis"), Word.objects.get(user=bob, term="huis")
    assert (a.article, a.plural, b.article, b.plural) == ("het", "huizen", "de", "huizen")
    assert a.examples.get().text == "Het huis is groot."
    assert list(b.tags.values_list("name", flat=True)) == ["home"]
