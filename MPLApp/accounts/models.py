from django.contrib.auth.models import User
from django.db import models
from django.db.models.functions import Lower

from MPLsite.models import parse_spotify, parse_youtube
from MPLsite.uploads import avatar_upload_to, banner_upload_to, validate_image_size


class Profile(models.Model):
    """Extra profile information shown on a user's profile page."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(max_length=50, blank=True)
    bio = models.TextField(max_length=300, blank=True)
    avatar = models.ImageField(
        "Profile picture", upload_to=avatar_upload_to, blank=True,
        validators=[validate_image_size],
    )
    banner = models.ImageField(
        "Banner image", upload_to=banner_upload_to, blank=True,
        validators=[validate_image_size],
    )
    now_playing_title = models.CharField("Currently listening (song)", max_length=100, blank=True)
    now_playing_artist = models.CharField("Currently listening (artist)", max_length=100, blank=True)
    now_playing_url = models.URLField(
        "Currently listening (link)", blank=True,
        help_text="Optional. A YouTube, Spotify or other link so visitors can listen too.",
    )
    # Off by default: emails stay private unless the user chooses to show theirs.
    show_email = models.BooleanField(
        "Show my email on my profile", default=False,
        help_text="Anyone who visits your profile will be able to see it.",
    )

    def __str__(self):
        return f"Profile of {self.user.username}"

    @property
    def name(self):
        return self.display_name or self.user.username

    # The "currently listening" link, read the same way as playlist songs so it can play here.
    @property
    def now_playing_video_id(self):
        return parse_youtube(self.now_playing_url)[0]

    @property
    def now_playing_yt_playlist_id(self):
        return parse_youtube(self.now_playing_url)[1]

    @property
    def now_playing_spotify_uri(self):
        return parse_spotify(self.now_playing_url)


class FavoriteArtist(models.Model):
    """An artist the user picked to show under "Liked Artists" on their profile."""

    MAX_PER_USER = 20

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="favorite_artists")
    name = models.CharField(max_length=100)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["added_at", "id"]
        constraints = [
            # "Hozier" and "hozier" count as the same artist.
            models.UniqueConstraint(Lower("name"), "user", name="one_favorite_per_artist"),
        ]

    def __str__(self):
        return f"{self.name} (liked by {self.user.username})"
