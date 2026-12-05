from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Profile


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
        fields = ["avatar", "banner", "display_name", "bio", "now_playing_title", "now_playing_artist"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 3}),
            "avatar": forms.ClearableFileInput(attrs={"accept": "image/*"}),
            "banner": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }
