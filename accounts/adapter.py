from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.utils.translation import get_language

from .models import Language


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    def populate_user(self, request, sociallogin, data):
        # First guess at the language pair from the interface language:
        # a Dutch speaker most likely wants to learn Ukrainian, everyone else Dutch.
        user = super().populate_user(request, sociallogin, data)
        user.native_language = get_language() or Language.UK
        if user.native_language == Language.NL:
            user.learning_language = Language.UK
        return user
