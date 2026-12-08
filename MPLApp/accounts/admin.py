from django.contrib import admin

from .models import FavoriteArtist, Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "now_playing_title", "show_email")
    search_fields = ("user__username", "display_name")


@admin.register(FavoriteArtist)
class FavoriteArtistAdmin(admin.ModelAdmin):
    """The artists each user picked for "Liked Artists" on their profile."""
    list_display = ("name", "user", "added_at")
    search_fields = ("name", "user__username")
    list_select_related = ("user",)
