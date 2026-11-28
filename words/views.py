from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import ExampleFormSet, JobForm, WordForm
from .models import Card, Job, Word


@login_required
def word_list(request):
    words = request.user.words.filter(language=request.user.learning_language).prefetch_related(
        "tags"
    )
    query = request.GET.get("q", "").strip()
    tag = request.GET.get("tag", "").strip()
    if query:
        words = words.filter(Q(term__icontains=query) | Q(translation__icontains=query))
    if tag:
        words = words.filter(tags__name__iexact=tag)
    context = {"words": words[:200], "query": query, "tag": tag, "tags": request.user.tags.all()}
    if request.htmx and request.htmx.target == "word-results":
        return render(request, "words/_results.html", context)
    return render(request, "words/list.html", context)


def _edit(request, word):
    form = WordForm(request.POST or None, instance=word, user=request.user)
    examples = ExampleFormSet(request.POST or None, instance=word)
    if request.method == "POST" and form.is_valid() and examples.is_valid():
        with transaction.atomic():
            saved = form.save()
            examples.instance = saved
            examples.save()
        messages.success(request, _("Saved."))
        return redirect("word_list")
    return render(request, "words/form.html", {"form": form, "examples": examples, "word": word})


@login_required
def word_add(request):
    return _edit(request, Word())


@login_required
def word_edit(request, pk):
    return _edit(request, get_object_or_404(Word, pk=pk, user=request.user))


@login_required
@require_POST
def word_delete(request, pk):
    get_object_or_404(Word, pk=pk, user=request.user).delete()
    messages.success(request, _("Deleted."))
    return redirect("word_list")


def due_cards(user, now):
    return Card.objects.filter(word__user=user, word__language=user.learning_language, due__lte=now)


@login_required
def review(request):
    now = timezone.now()
    if request.method == "POST":
        card = get_object_or_404(Card, pk=request.POST.get("card"), word__user=request.user)
        rating = request.POST.get("rating")
        if rating not in {"1", "2", "3", "4"}:
            return HttpResponseBadRequest()
        card.review(int(rating), now)
        if not request.htmx:
            return redirect("review")

    due = due_cards(request.user, now)
    # Word→translation first, so both sides of a new word are not shown back to back.
    card = (
        due.select_related("word")
        .prefetch_related("word__examples")
        .order_by("-direction", "due")
        .first()
    )
    context = {"card": card, "due_count": due.count(), "now": now}
    if card:
        context["ratings"] = [
            (rating.value, label, when)
            for (rating, when), label in zip(
                card.preview(now).items(),
                [_("Again"), _("Hard"), _("Good"), _("Easy")],
                strict=True,
            )
        ]
    else:
        upcoming = Card.objects.filter(
            word__user=request.user, word__language=request.user.learning_language
        )
        context["next_due"] = upcoming.order_by("due").values_list("due", flat=True).first()
    template = "words/_review.html" if request.htmx else "words/review.html"
    return render(request, template, context)


@login_required
def generate(request):
    user = request.user
    since = timezone.now() - timedelta(days=1)
    left = settings.AI_DAILY_LIMIT - user.jobs.filter(created_at__gte=since).count()
    form = JobForm(request.POST or None, user=user, initial={"kind": Job.Kind.TOPIC})
    if request.method == "POST" and left > 0 and form.is_valid():
        form.save()
        return redirect("generate")
    context = {
        "form": form,
        "left": max(left, 0),
        "jobs": user.jobs.filter(language=user.learning_language)[:10],
        "kinds": Job.Kind,
    }
    return render(request, "words/generate.html", context)


@login_required
def job_status(request, pk):
    job = get_object_or_404(Job, pk=pk, user=request.user)
    return render(request, "words/_job.html", {"job": job})
