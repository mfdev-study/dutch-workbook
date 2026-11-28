from django.contrib import admin

from .models import Example, Job, Tag, Word


class ExampleInline(admin.TabularInline):
    model = Example
    extra = 0


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    list_display = ["term", "language", "translation", "user", "created_at"]
    search_fields = ["term", "translation"]
    list_filter = ["language", "user"]
    inlines = [ExampleInline]


admin.site.register(Tag)


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ["kind", "input", "user", "status", "words_added", "created_at"]
    list_filter = ["status", "kind"]
