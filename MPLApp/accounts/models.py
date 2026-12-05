from django.contrib.auth.models import User
from django.db import models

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

    def __str__(self):
        return f"Profile of {self.user.username}"

    @property
    def name(self):
        return self.display_name or self.user.username
