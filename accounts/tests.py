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
    response = client.get("/accounts/google/login/")
    assert response.status_code != 302


@pytest.mark.django_db
def test_profile_saves_language_and_timezone(client):
    user = User.objects.create_user("ann")
    client.force_login(user)
    response = client.post(reverse("profile"), {"native_language": "ru", "timezone": "Europe/Kyiv"})
    assert response.status_code == 302
    user.refresh_from_db()
    assert (user.native_language, user.timezone) == ("ru", "Europe/Kyiv")


@pytest.mark.django_db
def test_login_page_is_ukrainian_by_default(client):
    response = client.get(reverse("account_login"))
    assert "Увійти через Google" in response.content.decode()


@pytest.mark.django_db
def test_profile_rejects_unknown_timezone(client):
    user = User.objects.create_user("bob")
    client.force_login(user)
    response = client.post(reverse("profile"), {"native_language": "uk", "timezone": "Mars/Base"})
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.timezone == "Europe/Amsterdam"
