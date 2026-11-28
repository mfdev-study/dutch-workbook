from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from words.views import due_cards


@login_required
def home(request):
    due_count = due_cards(request.user, timezone.now()).count()
    return render(request, "core/home.html", {"due_count": due_count})
