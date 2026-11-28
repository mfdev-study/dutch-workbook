import zoneinfo

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

TIMEZONE_CHOICES = [(tz, tz) for tz in sorted(zoneinfo.available_timezones())]


class User(AbstractUser):
    class NativeLanguage(models.TextChoices):
        UK = "uk", _("Ukrainian")
        RU = "ru", _("Russian")
        EN = "en", _("English")

    native_language = models.CharField(
        _("native language"),
        max_length=2,
        choices=NativeLanguage.choices,
        default=NativeLanguage.UK,
    )
    timezone = models.CharField(
        _("time zone"), max_length=64, choices=TIMEZONE_CHOICES, default="Europe/Amsterdam"
    )
