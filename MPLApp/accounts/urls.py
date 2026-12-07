from django.urls import path

from . import views

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.profile_edit, name="profile_edit"),
    path("profile/artists/add/", views.artist_add, name="artist_add"),
    path("profile/artists/<int:pk>/remove/", views.artist_remove, name="artist_remove"),
]
