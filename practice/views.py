import random

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, render

from accounts.models import Language

from .models import Answer, DeHetNoun, Rule, rule_for


def _render(request, name, context):
    return render(request, f"practice/{'_' if request.htmx else ''}{name}.html", context)


@login_required
def quiz(request):
    """Pick the right translation out of four. Does not touch the FSRS schedule."""
    words = request.user.words.filter(language=request.user.learning_language)
    context = {}
    if request.method == "POST":
        ids = request.POST.getlist("option")
        options = sorted(words.filter(pk__in=ids), key=lambda w: ids.index(str(w.pk)))
        by_pk = {str(w.pk): w for w in options}
        word = by_pk.get(request.POST.get("word"))
        chosen = by_pk.get(request.POST.get("choice"))
        direction = request.POST.get("direction")
        if not word or not chosen or direction not in {"fwd", "bwd"}:
            return HttpResponseBadRequest()
        Answer.objects.create(user=request.user, kind=Answer.Kind.QUIZ, correct=chosen == word)
        context = {"word": word, "options": options, "direction": direction, "chosen": chosen}
    else:
        word = words.order_by("?").first()
        others = []
        if word:
            others = list(
                words.exclude(pk=word.pk)
                .exclude(translation__iexact=word.translation)
                .order_by("?")[:3]
            )
        if len(others) == 3:
            options = [word, *others]
            random.shuffle(options)
            context = {"word": word, "options": options, "direction": random.choice(["fwd", "bwd"])}
    return _render(request, "quiz", context)


def _dehet_item(obj):
    if isinstance(obj, DeHetNoun):
        return {"source": "base", "obj": obj, "rule": rule_for(obj.term, obj.article, obj.rule)}
    return {"source": "word", "obj": obj, "rule": rule_for(obj.term, obj.article)}


@login_required
def dehet(request):
    """Guess de or het: the user's own nouns plus the shared base set."""
    if request.user.learning_language != Language.NL:
        raise Http404
    nouns = request.user.words.filter(language=Language.NL, part_of_speech="noun").exclude(
        article=""
    )
    base = DeHetNoun.objects.all()
    context = {}
    if request.method == "POST":
        choice = request.POST.get("choice")
        source = nouns if request.POST.get("source") == "word" else base
        if choice not in {"de", "het"}:
            return HttpResponseBadRequest()
        obj = get_object_or_404(source, pk=request.POST.get("pk"))
        correct = obj.article == choice
        Answer.objects.create(user=request.user, kind=Answer.Kind.DEHET, correct=correct)
        context = {"item": _dehet_item(obj), "chosen": choice, "correct": correct}
        context["rule_text"] = (
            Rule(context["item"]["rule"]).label if context["item"]["rule"] else ""
        )
    else:
        own, shared = nouns.count(), base.count()
        if own + shared:
            i = random.randrange(own + shared)
            context = {"item": _dehet_item(nouns[i] if i < own else base[i - own])}
    return _render(request, "dehet", context)
