from django import forms

from .models import Playlist, Song


class PlaylistForm(forms.ModelForm):
    """Used for both creating and editing a playlist."""

    class Meta:
        model = Playlist
        fields = ["title", "description", "genre", "cover_upload", "cover", "is_public"]
        labels = {
            "is_public": "Show on the Home page (public)",
            "cover": "Or pick a cover",
        }
        help_texts = {"cover_upload": "Choose a photo from your device (JPG, PNG, WEBP or GIF, up to 5 MB)."}
        widgets = {
            "cover": forms.RadioSelect,
            "cover_upload": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "title": forms.TextInput(attrs={"placeholder": "My playlist"}),
            "description": forms.Textarea(
                attrs={"rows": 4, "placeholder": "What is this playlist about?"}
            ),
        }


class SongForm(forms.ModelForm):
    """Used for both adding and editing a song."""

    class Meta:
        model = Song
        fields = ["title", "artist", "url"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Song title"}),
            "artist": forms.TextInput(attrs={"placeholder": "Artist"}),
            "url": forms.URLInput(attrs={"placeholder": "https://..."}),
        }
