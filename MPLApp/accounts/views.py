from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.contrib.auth.models import User
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from MPLsite.models import Playlist, Song
from MPLsite.uploads import delete_replaced_files

from .forms import ProfileEditForm, SignUpForm, UserEditForm
from .models import Profile


def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            Profile.objects.create(user=user)
            login(request, user)
            messages.success(request, f"Welcome to MPLApp, {user.username}!")
            return redirect("home")
    else:
        form = SignUpForm()
    return render(request, "registration/signup.html", {"form": form})


def profile(request, username=None):
    """Profile page. /accounts/profile/ shows your own; /u/<username>/ shows anyone's."""
    if username is None:
        if not request.user.is_authenticated:
            messages.info(request, "Log in to see your profile.")
            return redirect_to_login(request.get_full_path())
        profile_user = request.user
    else:
        profile_user = get_object_or_404(User, username=username)

    user_profile, _ = Profile.objects.get_or_create(user=profile_user)
    is_me = request.user == profile_user

    playlists = Playlist.objects.filter(owner=profile_user)
    if not is_me:
        playlists = playlists.filter(is_public=True)
    playlists = playlists.annotate(
        avg_rating=Avg("ratings__stars"), song_count=Count("songs", distinct=True)
    ).order_by("-created_at")

    # "Liked" playlists = ones this user rated 4 or 5 stars.
    liked = (
        Playlist.objects.filter(ratings__user=profile_user, ratings__stars__gte=4, is_public=True)
        .select_related("owner")
        .annotate(avg_rating=Avg("ratings__stars"))
        .distinct()
    )

    # "Liked" artists = the artists that show up most in this user's own and liked playlists.
    top_artists = (
        Song.objects.filter(Q(playlist__in=playlists) | Q(playlist__in=liked))
        .values("artist")
        .annotate(count=Count("id"))
        .order_by("-count", "artist")[:8]
    )

    return render(request, "accounts/profile.html", {
        "profile_user": profile_user,
        "profile": user_profile,
        "is_me": is_me,
        "playlists": playlists,
        "liked": liked,
        "top_artists": top_artists,
    })


@login_required
def profile_edit(request):
    user_profile, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        old_profile = Profile.objects.get(pk=user_profile.pk)  # remembers the old image files
        user_form = UserEditForm(request.POST, instance=request.user)
        profile_form = ProfileEditForm(request.POST, request.FILES, instance=user_profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            saved = profile_form.save()
            delete_replaced_files(old_profile, saved, ["avatar", "banner"])
            messages.success(request, "Profile saved.")
            return redirect("profile")
    else:
        user_form = UserEditForm(instance=request.user)
        profile_form = ProfileEditForm(instance=user_profile)
    return render(request, "accounts/profile_edit.html", {
        "user_form": user_form,
        "profile_form": profile_form,
        # Read from the database so a rejected upload doesn't show as the current photo.
        "current": Profile.objects.get(pk=user_profile.pk),
    })
