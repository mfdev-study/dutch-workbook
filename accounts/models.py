from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class Language(models.TextChoices):
    NL = "nl", _("Dutch")
    UK = "uk", _("Ukrainian")
    RU = "ru", _("Russian")
    EN = "en", _("English")


# Languages the app can teach; any Language can be the native one.
LEARNABLE = [(lang.value, lang.label) for lang in (Language.NL, Language.UK)]


class User(AbstractUser):
    learning_language = models.CharField(
        _("I am learning"), max_length=2, choices=LEARNABLE, default=Language.NL
    )
    native_language = models.CharField(
        _("native language"), max_length=2, choices=Language.choices, default=Language.UK
    )
    timezone = models.CharField(_("time zone"), max_length=64, default="Europe/Amsterdam")
