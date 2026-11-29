import pytest
from django.urls import reverse

from accounts.models import User


@pytest.mark.django_db
def test_anonymous_user_is_sent_to_login(client):
    response = client.get(reverse("home"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("account_login"))


@pytest.mark.django_db
def test_login_page_has_no_password_form(client):
    response = client.get(reverse("account_login"))
    assert response.status_code == 200
    assert b'name="password"' not in response.content


@pytest.mark.django_db
def test_google_login_rejects_get(client):
    # GET must not start OAuth (login CSRF); only the POST form may.
    response = client.get("/auth/google/login/")
    assert response.status_code != 302


@pytest.mark.django_db
def test_profile_saves_language_and_timezone(client):
    user = User.objects.create_user("ann")
    client.force_login(user)
    response = client.post(
        reverse("profile"),
        {"learning_language": "uk", "native_language": "nl", "timezone": "Europe/Kyiv"},
    )
    assert response.status_code == 302
    user.refresh_from_db()
    assert (user.learning_language, user.native_language, user.timezone) == (
        "uk",
        "nl",
        "Europe/Kyiv",
    )


@pytest.mark.django_db
def test_profile_rejects_learning_own_native_language(client):
    user = User.objects.create_user("ann")
    client.force_login(user)
    response = client.post(
        reverse("profile"),
        {"learning_language": "nl", "native_language": "nl", "timezone": "Europe/Amsterdam"},
    )
    assert "native_language" in response.context["form"].errors


@pytest.mark.django_db
def test_login_page_is_ukrainian_by_default(client):
    response = client.get(reverse("account_login"))
    assert "Увійти через Google" in response.content.decode()


@pytest.mark.django_db
def test_profile_rejects_unknown_timezone(client):
    user = User.objects.create_user("bob")
    client.force_login(user)
    response = client.post(
        reverse("profile"),
        {"learning_language": "nl", "native_language": "uk", "timezone": "Mars/Base"},
    )
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.timezone == "Europe/Amsterdam"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("ui", "learning", "native"), [("nl", "uk", "nl"), ("uk", "nl", "uk"), ("en", "nl", "en")]
)
def test_new_user_language_pair_follows_interface_language(rf, ui, learning, native):
    from allauth.socialaccount.models import SocialAccount, SocialLogin
    from django.utils import translation

    from accounts.adapter import SocialAccountAdapter

    login = SocialLogin(user=User(), account=SocialAccount(provider="google"))
    with translation.override(ui):
        user = SocialAccountAdapter().populate_user(rf.get("/"), login, {"email": "a@b.nl"})
    assert (user.learning_language, user.native_language) == (learning, native)


def test_google_callback_matches_console():
    # Google Console has this redirect URI registered; changing it breaks login.
    from django.urls import reverse

    assert reverse("google_callback") == "/auth/google/login/callback/"
