from django.contrib import admin

from .models import Example, Tag, Word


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
