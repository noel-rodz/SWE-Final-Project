from django.contrib import admin

from .models import Comment, Playlist, Rating, Song


class SongInline(admin.TabularInline):
    model = Song
    extra = 0


@admin.register(Playlist)
class PlaylistAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "genre", "is_public", "created_at")
    list_filter = ("genre", "is_public")
    search_fields = ("title", "owner__username")
    inlines = [SongInline]


@admin.register(Song)
class SongAdmin(admin.ModelAdmin):
    # Artists aren't their own table, so search here to find every song by an artist.
    list_display = ("title", "artist", "playlist", "position")
    search_fields = ("title", "artist", "playlist__title")
    list_select_related = ("playlist",)


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ("playlist", "user", "stars", "created_at")
    list_filter = ("stars",)
    list_select_related = ("playlist", "user")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    """Playlist and song comments, so they can be moderated (e.g. deleting a rude one)."""
    list_display = ("user", "short_text", "playlist", "song", "timestamp_label", "created_at")
    search_fields = ("text", "user__username", "playlist__title")
    list_select_related = ("user", "playlist", "song")

    @admin.display(description="Comment")
    def short_text(self, comment):
        return comment.text if len(comment.text) <= 60 else comment.text[:57] + "..."
