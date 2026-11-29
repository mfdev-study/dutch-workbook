from django.contrib import admin
from django.urls import include, path

from accounts import views as account_views
from core import views
from words import views as word_views

urlpatterns = [
    path("", views.home, name="home"),
    path("words/", include("words.urls")),
    path("review/", word_views.review, name="review"),
    path("practice/", include("practice.urls")),
    path("profile/", account_views.profile, name="profile"),
    path("auth/", include("allauth.urls")),  # v1 path, registered in Google Console
    path("i18n/", include("django.conf.urls.i18n")),
    path("admin/", admin.site.urls),
]
