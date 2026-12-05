from django.contrib import admin

from .models import Playlist, Rating, Song


class SongInline(admin.TabularInline):
    model = Song
    extra = 0


@admin.register(Playlist)
class PlaylistAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "genre", "is_public", "created_at")
    list_filter = ("genre", "is_public")
    search_fields = ("title", "owner__username")
    inlines = [SongInline]


admin.site.register(Song)
admin.site.register(Rating)
