from django.contrib import admin
from django.urls import include, path

from accounts import views as account_views
from core import views

urlpatterns = [
    path("", views.home, name="home"),
    path("words/", include("words.urls")),
    path("profile/", account_views.profile, name="profile"),
    path("accounts/", include("allauth.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
    path("admin/", admin.site.urls),
]
