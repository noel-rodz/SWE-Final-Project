from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("genre/<slug:genre>/", views.genre_playlists, name="genre_playlists"),
    path("artist/<path:name>/", views.artist_detail, name="artist_detail"),
    path("playlists/mine/", views.my_playlists, name="my_playlists"),
    path("playlists/new/", views.playlist_create, name="playlist_create"),
    path("playlists/<int:pk>/", views.playlist_detail, name="playlist_detail"),
    path("playlists/<int:pk>/edit/", views.playlist_edit, name="playlist_edit"),
    path("playlists/<int:pk>/delete/", views.playlist_delete, name="playlist_delete"),
    path("playlists/<int:pk>/rate/", views.rate_playlist, name="rate_playlist"),
    path("playlists/<int:pk>/songs/add/", views.song_add, name="song_add"),
    path("songs/<int:song_id>/edit/", views.song_edit, name="song_edit"),
    path("songs/<int:song_id>/delete/", views.song_delete, name="song_delete"),
    path("songs/<int:song_id>/move/<str:direction>/", views.song_move, name="song_move"),
    path("songs/<int:song_id>/add-to-playlist/", views.song_add_to_playlist, name="song_add_to_playlist"),
    path("playlists/<int:pk>/songs/reorder/", views.songs_reorder, name="songs_reorder"),
    path("share/<uuid:share_id>/", views.playlist_share, name="playlist_share"),
    path("playlists/<int:pk>/comments/add/", views.comment_add, name="comment_add"),
    path("comments/<int:pk>/delete/", views.comment_delete, name="comment_delete"),
]
