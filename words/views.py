from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import ExampleFormSet, WordForm
from .models import Word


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
