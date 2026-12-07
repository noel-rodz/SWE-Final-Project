import uuid
import re

from functools import cached_property
from urllib.parse import parse_qs, urlparse
from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Max
from django.templatetags.static import static
from django.urls import reverse

from .uploads import cover_upload_to, validate_image_size

VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
# PL = user playlists, OL = album playlists, UU = channel uploads, FL = favorites
PLAYLIST_ID_RE = re.compile(r"(?:PL|OL|UU|FL)[A-Za-z0-9_-]{10,40}")
YOUTUBE_HOSTS = {"youtube.com", "music.youtube.com", "youtube-nocookie.com"}

SPOTIFY_RE = re.compile(r"^/(?:intl-[a-z-]+/)?(?:embed/)?(track|album|playlist|episode)/([A-Za-z0-9]{22})")


def parse_youtube(url):
    """(video_id, playlist_id) from a YouTube link. Either may be None."""
    if not url:
        return None, None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    query = parse_qs(parsed.query)

    if host == "youtu.be":
        video = parsed.path.lstrip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            video = query.get("v", [None])[0]
        else:
            m = re.match(r"^/(?:embed|shorts|live|v)/([^/?]+)", parsed.path)
            video = m.group(1) if m else None
    else:
        return None, None

    playlist = query.get("list", [None])[0]
    if not (video and VIDEO_ID_RE.fullmatch(video)):
        video = None
    if not (playlist and PLAYLIST_ID_RE.fullmatch(playlist)):
        playlist = None
    return video, playlist


def parse_spotify(url):
    """'spotify:track:<id>' (or album/playlist/episode) from an open.spotify.com link, else None."""
    if not url:
        return None
    parsed = urlparse(url)
    if (parsed.hostname or "").lower() != "open.spotify.com":
        return None
    m = SPOTIFY_RE.match(parsed.path)
    return f"spotify:{m.group(1)}:{m.group(2)}" if m else None

# models


class Playlist(models.Model):
    """A user-created collection of songs that other users can view and rate."""

    GENRE_CHOICES = [
        ("rock", "Rock"),
        ("pop", "Pop"),
        ("electronic", "Electronic"),
        ("latino", "Latino"),
        ("rap", "Rap"),
        ("classical", "Classical"),
        ("jazz", "Jazz"),
        ("country", "Country"),
        ("other", "Other"),
    ]

    # Genres that have a photo in static/img/genres/ (used for genre cards and default covers).
    GENRE_IMAGES = {
        "rock": "img/genres/rock.png",
        "pop": "img/genres/pop.png",
        "electronic": "img/genres/electronic.webp",
        "latino": "img/genres/latino.webp",
        "rap": "img/genres/rap.png",
        "classical": "img/genres/classical.webp",
        "jazz": "img/genres/jazz.webp",
        "country": "img/genres/country.png",
    }

    # Wide photos for the top of each genre page (/genre/<genre>/).
    GENRE_BANNERS = {
        "rock": "img/genre-banners/rock.png",
        "pop": "img/genre-banners/pop.webp",
        "electronic": "img/genre-banners/electronic.webp",
        "latino": "img/genre-banners/latino.webp",
        "rap": "img/genre-banners/rap.webp",
        "classical": "img/genre-banners/classical.webp",
        "jazz": "img/genre-banners/jazz.webp",
        "country": "img/genre-banners/country.webp",
        "other": "img/genre-banners/other.webp",
    }

    # Cover photos a user can pick for a playlist (blank = use the genre photo).
    COVER_CHOICES = [
        ("", "Genre photo"),
        ("study", "Study session"),
        ("film", "Movie set"),
        ("cds", "CD collection"),
        ("broadway", "Broadway"),
    ]
    COVER_IMAGES = {
        "study": "img/covers/lock-in-music.webp",
        "film": "img/covers/movie-soundtrack.png",
        "cds": "img/covers/musica-para-limpiar.webp",
        "broadway": "img/covers/musicals.png",
    }

    title = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="playlists")
    genre = models.CharField(max_length=20, choices=GENRE_CHOICES, default="other")
    cover = models.CharField(max_length=20, choices=COVER_CHOICES, blank=True, default="")
    # A photo uploaded by the owner. When set it is used instead of `cover`.
    cover_upload = models.ImageField(
        "Upload your own cover", upload_to=cover_upload_to, blank=True,
        validators=[validate_image_size],
    )
    is_public = models.BooleanField(
        default=True,
        help_text="Public playlists show up on the Home page. Private ones can only be opened with the share link.",
    )
    # Unique, hard-to-guess id used for the shareable link (/share/<share_id>/).
    share_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("playlist_detail", args=[self.pk])

    def get_share_url(self):
        return reverse("playlist_share", args=[self.share_id])

    @property
    def cover_image(self):
        """Static path of the preset cover photo, or None (then a genre gradient is shown)."""
        return self.COVER_IMAGES.get(self.cover) or self.GENRE_IMAGES.get(self.genre)

    @property
    def cover_url(self):
        """URL of the cover to display: uploaded photo > preset cover > genre photo > None."""
        if self.cover_upload:
            return self.cover_upload.url
        path = self.cover_image
        return static(path) if path else None

    def average_rating(self):
        """Average stars (1-5) rounded to one decimal, or None if unrated."""
        avg = self.ratings.aggregate(avg=Avg("stars"))["avg"]
        return round(avg, 1) if avg is not None else None

    @property
    def playlist_comments(self):
        """Comments on the playlist itself (not on a specific song)."""
        return self.comments.filter(song__isnull=True).select_related("user")

    @property
    def song_comments(self):
        """Comments on any song in this playlist, oldest first."""
        return self.comments.filter(song__isnull=False).select_related("user", "song")

    def can_view(self, user):
        return self.is_public or self.owner == user


def split_artists(text):
    """'Los Ángeles Azules, Natalia Lafourcade' -> ['Los Ángeles Azules', 'Natalia Lafourcade'].

    A song can list several artists separated by commas; each one gets its own link and
    artist page. Extra spaces are tidied and empty pieces dropped."""
    return [" ".join(part.split()) for part in (text or "").split(",") if part.strip()]


class Song(models.Model):
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="songs")
    title = models.CharField(max_length=100)
    artist = models.CharField(max_length=100)
    url = models.URLField(blank=True, verbose_name="Music link")
    # Order of the song inside its playlist (0 = first). The owner can rearrange it.
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]



    @property
    def artist_names(self):
        """Each artist of the song, from the comma-separated `artist` field."""
        return split_artists(self.artist)

    @cached_property
    def _youtube(self):
        """(video_id, playlist_id) parsed from `url`. Either may be None."""
        return parse_youtube(self.url)

    @property
    def video_id(self):
        return self._youtube[0]

    @property
    def yt_playlist_id(self):
        return self._youtube[1]

    @property
    def spotify_uri(self):
        """e.g. 'spotify:track:<id>' parsed from an open.spotify.com link, else None."""
        return parse_spotify(self.url)

    def save(self, *args, **kwargs):
        # New songs go to the end of the playlist.
        if self._state.adding and not self.position:
            last = Song.objects.filter(playlist=self.playlist).aggregate(m=Max("position"))["m"]
            self.position = 0 if last is None else last + 1
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} - {self.artist}"


class Rating(models.Model):
    """One user's 1-5 star rating of a playlist (one rating per user per playlist)."""

    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="ratings")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="ratings")
    stars = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["playlist", "user"], name="one_rating_per_user"),
        ]

    def __str__(self):
        return f"{self.user} rated {self.playlist}: {self.stars}"

class Comment(models.Model):
    """A comment on a playlist (song is empty) or on one of its songs."""

    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="comments")
    song = models.ForeignKey(Song, on_delete=models.CASCADE, null=True, blank=True, related_name="comments")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="comments")
    text = models.TextField(max_length=500)
    # Seconds into the song when the comment was written (song comments only, optional).
    timestamp = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    @property
    def timestamp_label(self):
        if self.timestamp is None:
            return ""
        m, s = divmod(self.timestamp, 60)
        return f"{m}:{s:02d}"

    def __str__(self):
        return f"{self.user}: {self.text[:30]}"
