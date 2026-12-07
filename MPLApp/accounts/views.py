from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.contrib.auth.models import User
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404, redirect, render

from MPLsite.models import Playlist, Song
from MPLsite.uploads import delete_replaced_files

from .forms import FavoriteArtistForm, ProfileEditForm, SignUpForm, UserEditForm
from .models import FavoriteArtist, Profile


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

    # Liked artists are picked by the user (liking one song doesn't mean liking the artist).
    favorite_artists = profile_user.favorite_artists.all()
    editing_artists = is_me and request.GET.get("edit") == "artists"

    context = {
        "profile_user": profile_user,
        "profile": user_profile,
        "is_me": is_me,
        "playlists": playlists,
        "liked": liked,
        "favorite_artists": favorite_artists,
        "editing_artists": editing_artists,
    }
    if editing_artists:
        context["artist_form"] = FavoriteArtistForm(user=request.user)
        context["artist_suggestions"] = _artist_suggestions(request.user)
    return render(request, "accounts/profile.html", context)


def _artist_suggestions(user):
    """Artists from the user's own playlists that they haven't added yet, most songs first."""
    taken = {name.lower() for name in user.favorite_artists.values_list("name", flat=True)}
    rows = (
        Song.objects.filter(playlist__owner=user)
        .values("artist")
        .annotate(count=Count("id"))
        .order_by("-count", "artist")
    )
    suggestions = []
    for row in rows:
        name = " ".join(row["artist"].split())
        if name and name.lower() not in taken:
            taken.add(name.lower())
            suggestions.append(name)
        if len(suggestions) == 15:
            break
    return suggestions


def _edit_artists_url():
    return reverse("profile") + "?edit=artists#liked-artists"


@login_required
@require_POST
def artist_add(request):
    form = FavoriteArtistForm(request.POST, user=request.user)
    if form.is_valid():
        artist = form.save()
        messages.success(request, f"Added {artist.name} to your liked artists.")
    else:
        for error in form.errors.get("name", []):
            messages.error(request, error)
    return redirect(_edit_artists_url())


@login_required
@require_POST
def artist_remove(request, pk):
    artist = get_object_or_404(FavoriteArtist, pk=pk, user=request.user)
    artist.delete()
    messages.success(request, f"Removed {artist.name} from your liked artists.")
    return redirect(_edit_artists_url())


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
