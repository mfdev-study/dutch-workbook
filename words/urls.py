from django.urls import path

from . import views

urlpatterns = [
    path("", views.word_list, name="word_list"),
    path("add/", views.word_add, name="word_add"),
    path("<int:pk>/", views.word_edit, name="word_edit"),
    path("<int:pk>/delete/", views.word_delete, name="word_delete"),
]
