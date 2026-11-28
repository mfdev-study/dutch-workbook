from django.contrib import admin

from .models import Answer, DeHetNoun


@admin.register(DeHetNoun)
class DeHetNounAdmin(admin.ModelAdmin):
    list_display = ["term", "article", "rule"]
    list_filter = ["article", "rule"]
    search_fields = ["term"]


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    list_display = ["user", "kind", "correct", "answered_at"]
    list_filter = ["kind", "correct"]
