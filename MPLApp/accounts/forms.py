from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import FavoriteArtist, Profile


class SignUpForm(UserCreationForm):
    """Registration form: username, email and password (README: Register page)."""

    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placeholders = {
            "username": "Enter username",
            "email": "you@example.com",
            "password1": "Enter password",
            "password2": "Confirm password",
        }
        for name, text in placeholders.items():
            self.fields[name].widget.attrs["placeholder"] = text
            self.fields[name].help_text = ""
        self.fields["password1"].label = "Password"
        self.fields["password2"].label = "Confirm Password"
        self.fields["password2"].help_text = (
            "Use at least 8 characters and avoid common or entirely numeric passwords."
        )


class UserEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["username", "email"]


class ProfileEditForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = [
            "avatar", "banner", "show_email", "display_name", "bio",
            "now_playing_title", "now_playing_artist", "now_playing_url",
        ]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 3}),
            "avatar": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "banner": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "now_playing_url": forms.URLInput(attrs={"placeholder": "https://www.youtube.com/watch?v=..."}),
        }


class FavoriteArtistForm(forms.ModelForm):
    """Adds one artist to the signed-in user's Liked Artists."""

    class Meta:
        model = FavoriteArtist
        fields = ["name"]
        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "Artist name", "list": "artist-suggestions", "autocomplete": "off",
            }),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())  # trims and collapses extra spaces
        if not name:
            raise forms.ValidationError("Type an artist's name.")
        mine = FavoriteArtist.objects.filter(user=self.user)
        if mine.filter(name__iexact=name).exists():
            raise forms.ValidationError(f"{name} is already in your liked artists.")
        if mine.count() >= FavoriteArtist.MAX_PER_USER:
            raise forms.ValidationError(
                f"You can have up to {FavoriteArtist.MAX_PER_USER} liked artists. Remove one first."
            )
        return name

    def save(self, commit=True):
        artist = super().save(commit=False)
        artist.user = self.user
        if commit:
            artist.save()
        return artist
