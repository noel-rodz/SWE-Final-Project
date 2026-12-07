from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Avg, Count, F, Q
import json
from urllib.parse import urlencode
from django.utils.http import url_has_allowed_host_and_scheme

from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import PlaylistForm, SongForm
from .models import Comment, Playlist, Rating, Song
from .uploads import delete_file, delete_replaced_files

# views

MAX_COMMENT = 500


def _safe_next(request, fallback):
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(
        nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return nxt
    return fallback

def _is_ajax(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"

@login_required
@require_POST
def comment_add(request, pk):
    playlist = get_object_or_404(Playlist, pk=pk)
    # Private playlists can be commented on by people who have the share link.
    has_link = request.POST.get("share_id") == str(playlist.share_id)
    if not (playlist.can_view(request.user) or has_link):
        raise Http404

    song = None
    song_id = request.POST.get("song", "")
    if song_id:
        if not song_id.isdigit():
            raise Http404
        song = get_object_or_404(Song, pk=song_id, playlist=playlist)

    anchor = f"#comments-song-{song.pk}" if song else "#comments-playlist"
    back = _safe_next(request, playlist.get_absolute_url()) + anchor

    text = request.POST.get("text", "").strip()[:MAX_COMMENT]
    if not text:
        if _is_ajax(request):
            return JsonResponse({"error": "Write something before posting."}, status=400)
        messages.error(request, "Write something before posting.")
        return redirect(back)

    timestamp = None
    raw = request.POST.get("timestamp", "")
    if song and raw.isascii() and raw.isdigit():
        timestamp = min(int(raw), 24 * 3600)

    comment = Comment.objects.create(
        playlist=playlist, song=song, user=request.user, text=text, timestamp=timestamp
    )

    if _is_ajax(request):
        return JsonResponse({
            "id": comment.pk,
            "username": request.user.username,
            "text": comment.text,
            "timestamp": comment.timestamp,
            "timestamp_label": comment.timestamp_label,
            "song_id": song.pk if song else None,
            "song_title": song.title if song else "",
            "delete_url": reverse("comment_delete", args=[comment.pk]),
        })
    return redirect(back)


@login_required
@require_POST
def comment_delete(request, pk):
    comment = get_object_or_404(Comment.objects.select_related("playlist"), pk=pk)
    if request.user != comment.user and request.user != comment.playlist.owner:
        raise PermissionDenied
    anchor = f"#comments-song-{comment.song_id}" if comment.song_id else "#comments-playlist"
    back = _safe_next(request, comment.playlist.get_absolute_url()) + anchor
    comment.delete()
    if _is_ajax(request):
        return JsonResponse({"ok": True})
    return redirect(back)

def _genre_image_urls():
    """{genre: static URL} for the cover preview on the playlist form."""
    return {genre: static(path) for genre, path in Playlist.GENRE_IMAGES.items()}


def _with_stats(queryset):
    """Annotate playlists with their average rating and song count."""
    return queryset.select_related("owner").annotate(
        avg_rating=Avg("ratings__stars"),
        song_count=Count("songs", distinct=True),
    )


def home(request):
    """Home / Browse page: public playlists, searchable by title and filterable by genre."""
    query = request.GET.get("q", "").strip()
    genre = request.GET.get("genre", "").strip()

    playlists = Playlist.objects.filter(is_public=True)
    if query:
        playlists = playlists.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(songs__title__icontains=query)
            | Q(songs__artist__icontains=query)
        ).distinct()
    # Old ?genre= links now go to the genre's own page.
    if genre in dict(Playlist.GENRE_CHOICES):
        url = reverse("genre_playlists", args=[genre])
        return redirect(f"{url}?{urlencode({'q': query})}" if query else url)

    genres = [g for g in Playlist.GENRE_CHOICES if g[0] != "other"]
    artist_groups = _search_songs_by_artist(query) if query else []
    if artist_groups and request.user.is_authenticated:
        _attach_add_options(artist_groups, request.user)

    return render(request, "home.html", {
        "playlists": _with_stats(playlists).order_by("-created_at"),
        "query": query,
        "genres": genres,
        "searching": bool(query),
        "artist_groups": artist_groups,
    })


def _song_key(title, artist):
    """Two songs count as "the same song" when title and artist match (ignoring case/spaces)."""
    return (title.strip().lower(), artist.strip().lower())


def _attach_add_options(artist_groups, user):
    """Give every song result `add_options`: the user's playlists, each marked with
    `has_song` when that playlist already contains the song (shown with a ✓)."""
    my_playlists = list(Playlist.objects.filter(owner=user).order_by("title"))
    in_playlists = {}  # song key -> ids of my playlists that contain it
    for title, artist, playlist_id in Song.objects.filter(playlist__owner=user).values_list(
        "title", "artist", "playlist_id"
    ):
        in_playlists.setdefault(_song_key(title, artist), set()).add(playlist_id)

    for group in artist_groups:
        for song in group["songs"]:
            have = in_playlists.get(_song_key(song.title, song.artist), set())
            song.add_options = [
                {"playlist": p, "has_song": p.id in have} for p in my_playlists
            ]


SONG_RESULTS_LIMIT = 60


def _search_songs_by_artist(query):
    """Songs in public playlists whose title or artist matches, grouped by artist.

    Returns [{"artist": "Hozier", "songs": [Song, ...]}, ...]. Artists whose name
    matches the search come first, then the rest alphabetically.
    """
    songs = (
        Song.objects.filter(playlist__is_public=True)
        .filter(Q(title__icontains=query) | Q(artist__icontains=query))
        .select_related("playlist", "playlist__owner")
        .order_by("artist", "title")[:SONG_RESULTS_LIMIT]
    )
    # A song with several artists ("A, B") goes under each artist whose name matches the
    # search. If only the title matched, it stays together under all of its artists.
    q = query.lower()
    groups = {}
    for song in songs:
        names = song.artist_names or [song.artist.strip()]
        matching = [n for n in names if q in n.lower()]
        for names_here in ([[n] for n in matching] or [names]):
            key = ", ".join(names_here).lower()
            group = groups.setdefault(key, {"artist": ", ".join(names_here), "names": names_here, "songs": []})
            if song not in group["songs"]:
                group["songs"].append(song)

    return sorted(
        groups.values(),
        key=lambda g: (q not in g["artist"].lower(), g["artist"].lower()),
    )


def artist_detail(request, name):
    """Artist page: big photo and name, their songs, and the playlists they appear in.

    Artists aren't stored as their own objects, so the page gathers every song that lists
    this artist (ignoring case and extra spaces; a song can list several, separated by
    commas) in playlists you can see.
    """
    name = " ".join(name.split())
    visible = Q(playlist__is_public=True)
    if request.user.is_authenticated:
        visible |= Q(playlist__owner=request.user)
    if not name:
        raise Http404("No artist name")
    wanted = name.lower()
    candidates = Song.objects.filter(visible)
    if name.isascii():
        # Narrow it down in the database first. (SQLite only ignores case for plain
        # A-Z letters, so names like "Ángeles" are matched in Python below instead.)
        candidates = candidates.filter(artist__icontains=name)
    songs = [
        song for song in candidates
        .select_related("playlist", "playlist__owner")
        .order_by("title", "playlist__title")
        if wanted in (n.lower() for n in song.artist_names)
    ]
    # Show the name the way it's written in the songs (e.g. "Hozier", not "hozier").
    display_name = next(
        (n for n in (songs[0].artist_names if songs else []) if n.lower() == wanted), name
    )

    # One row per song, listing every playlist it shows up in.
    tracks = {}
    for song in songs:
        track = tracks.setdefault(_song_key(song.title, song.artist), {"song": song, "playlists": []})
        if song.playlist not in track["playlists"]:
            track["playlists"].append(song.playlist)
    tracks = sorted(tracks.values(), key=lambda t: (-len(t["playlists"]), t["song"].title.lower()))

    # The playlists, with how many of this artist's songs each one has.
    artist_counts = {}
    for song in songs:
        artist_counts[song.playlist_id] = artist_counts.get(song.playlist_id, 0) + 1
    playlists = list(
        _with_stats(Playlist.objects.filter(pk__in=artist_counts))
        .order_by(F("avg_rating").desc(nulls_last=True), "-created_at")
    )
    for p in playlists:
        p.artist_song_count = artist_counts[p.pk]

    if request.user.is_authenticated:
        _attach_add_options([{"songs": [t["song"] for t in tracks]}], request.user)

    return render(request, "playlists/artist.html", {
        "artist": display_name,
        "tracks": tracks,
        "playlists": playlists,
        "song_count": len(tracks),
    })


GENRE_SORTS = {
    "top": ("Top rated", [F("avg_rating").desc(nulls_last=True), "-created_at"]),
    "new": ("Newest", ["-created_at"]),
    "songs": ("Most songs", ["-song_count", "-created_at"]),
}


def genre_playlists(request, genre):
    """All public playlists in one genre, shown as boxes with cover, title and rating."""
    labels = dict(Playlist.GENRE_CHOICES)
    if genre not in labels:
        raise Http404("Unknown genre")

    query = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "top")
    if sort not in GENRE_SORTS:
        sort = "top"

    playlists = Playlist.objects.filter(is_public=True, genre=genre)
    if query:
        playlists = playlists.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(songs__title__icontains=query)
            | Q(songs__artist__icontains=query)
        ).distinct()
    playlists = _with_stats(playlists).order_by(*GENRE_SORTS[sort][1])

    return render(request, "playlists/genre.html", {
        "genre": genre,
        "genre_label": labels[genre],
        "genre_image": Playlist.GENRE_BANNERS.get(genre) or Playlist.GENRE_IMAGES.get(genre),
        "genres": Playlist.GENRE_CHOICES,
        "playlists": playlists,
        "query": query,
        "sort": sort,
        "sorts": [(key, label) for key, (label, _) in GENRE_SORTS.items()],
    })


def _render_detail(request, playlist):
    user_rating = None
    if request.user.is_authenticated:
        user_rating = Rating.objects.filter(playlist=playlist, user=request.user).first()
    is_owner = request.user == playlist.owner
    return render(request, "playlists/playlist_detail.html", {
        "playlist": playlist,
        "songs": playlist.songs.all(),
        "is_owner": is_owner,
        "average": playlist.average_rating(),
        "rating_count": playlist.ratings.count(),
        "user_rating": user_rating.stars if user_rating else 0,
        "can_rate": request.user.is_authenticated and not is_owner,
        "share_link": request.build_absolute_uri(playlist.get_share_url()),
        "star_range": range(1, 6),
    })


def playlist_detail(request, pk):
    playlist = get_object_or_404(Playlist.objects.select_related("owner"), pk=pk)
    if not playlist.can_view(request.user):
        raise Http404("Playlist not found")
    return _render_detail(request, playlist)


def playlist_share(request, share_id):
    """Shareable link: works for private playlists too, since the id is unguessable."""
    playlist = get_object_or_404(Playlist.objects.select_related("owner"), share_id=share_id)
    return _render_detail(request, playlist)


@login_required
def my_playlists(request):
    playlists = _with_stats(Playlist.objects.filter(owner=request.user)).order_by("-created_at")
    return render(request, "playlists/my_playlists.html", {"playlists": playlists})


@login_required
def playlist_create(request):
    if request.method == "POST":
        form = PlaylistForm(request.POST, request.FILES)
        if form.is_valid():
            playlist = form.save(commit=False)
            playlist.owner = request.user
            playlist.save()
            messages.success(request, "Playlist created. Now add some songs!")
            return redirect(playlist)
    else:
        form = PlaylistForm()
    return render(request, "playlists/playlist_form.html", {
        "form": form, "editing": False, "genre_images": _genre_image_urls(),
    })


@login_required
def playlist_edit(request, pk):
    playlist = get_object_or_404(Playlist, pk=pk, owner=request.user)
    if request.method == "POST":
        old = Playlist.objects.get(pk=pk)  # remembers the old cover file
        form = PlaylistForm(request.POST, request.FILES, instance=playlist)
        if form.is_valid():
            saved = form.save()
            delete_replaced_files(old, saved, ["cover_upload"])
            messages.success(request, "Playlist updated.")
            return redirect(playlist)
    else:
        form = PlaylistForm(instance=playlist)
    return render(request, "playlists/playlist_form.html", {
        "form": form, "editing": True, "playlist": playlist,
        "genre_images": _genre_image_urls(),
        # Read from the database so a rejected upload doesn't show as the current cover.
        "current_cover": Playlist.objects.get(pk=pk).cover_upload,
    })


@login_required
def playlist_delete(request, pk):
    playlist = get_object_or_404(Playlist, pk=pk, owner=request.user)
    if request.method == "POST":
        delete_file(playlist.cover_upload)
        playlist.delete()
        messages.success(request, f'Deleted "{playlist.title}".')
        return redirect("my_playlists")
    return render(request, "playlists/confirm_delete.html", {
        "object_name": playlist.title,
        "kind": "playlist",
        "cancel_url": playlist.get_absolute_url(),
    })


@login_required
def song_add(request, pk):
    playlist = get_object_or_404(Playlist, pk=pk, owner=request.user)
    if request.method == "POST":
        form = SongForm(request.POST)
        if form.is_valid():
            song = form.save(commit=False)
            song.playlist = playlist
            song.save()
            messages.success(request, f'Added "{song.title}".')
            return redirect(playlist)
    else:
        form = SongForm()
    return render(request, "playlists/song_form.html", {
        "form": form, "playlist": playlist, "editing": False,
    })


@login_required
def song_edit(request, song_id):
    song = get_object_or_404(Song, pk=song_id, playlist__owner=request.user)
    if request.method == "POST":
        form = SongForm(request.POST, instance=song)
        if form.is_valid():
            form.save()
            messages.success(request, "Song updated.")
            return redirect(song.playlist)
    else:
        form = SongForm(instance=song)
    return render(request, "playlists/song_form.html", {
        "form": form, "playlist": song.playlist, "editing": True,
    })


@login_required
def song_delete(request, song_id):
    song = get_object_or_404(Song, pk=song_id, playlist__owner=request.user)
    playlist = song.playlist
    if request.method == "POST":
        song.delete()
        messages.success(request, f'Removed "{song.title}".')
        return redirect(playlist)
    return render(request, "playlists/confirm_delete.html", {
        "object_name": str(song),
        "kind": "song",
        "cancel_url": playlist.get_absolute_url(),
    })


@login_required
@require_POST
def song_add_to_playlist(request, song_id):
    """Copy a song (title, artist, link) from search results into one of my playlists."""
    source = get_object_or_404(Song.objects.select_related("playlist"), pk=song_id)
    if not source.playlist.can_view(request.user):
        raise Http404("Song not found")
    target = get_object_or_404(Playlist, pk=request.POST.get("playlist") or 0, owner=request.user)

    wants_json = "application/json" in request.headers.get("Accept", "")
    # Same rule as the ✓ in the menu: title + artist, ignoring case and extra spaces.
    key = _song_key(source.title, source.artist)
    already = any(
        _song_key(title, artist) == key
        for title, artist in target.songs.values_list("title", "artist")
    )
    if already:
        text = f'"{source.title}" is already in {target.title}.'
    else:
        Song.objects.create(
            playlist=target, title=source.title, artist=source.artist, url=source.url
        )
        text = f'Added "{source.title}" to {target.title}.'

    if wants_json:
        return JsonResponse({"ok": True, "added": not already, "message": text})
    (messages.info if already else messages.success)(request, text)
    back = request.POST.get("next", "")
    return redirect(back if back.startswith("/") and not back.startswith("//") else "home")


@login_required
@require_POST
def song_move(request, song_id, direction):
    """Move a song one spot up or down (works without JavaScript)."""
    if direction not in ("up", "down"):
        raise Http404("Unknown direction")
    song = get_object_or_404(Song, pk=song_id, playlist__owner=request.user)
    songs = list(song.playlist.songs.all())
    i = songs.index(song)
    j = i - 1 if direction == "up" else i + 1
    if 0 <= j < len(songs):
        songs[i], songs[j] = songs[j], songs[i]
        _save_order(songs)
    return redirect(f"{song.playlist.get_absolute_url()}#songs")


@login_required
@require_POST
def songs_reorder(request, pk):
    """Save a new song order sent by drag-and-drop: {"order": [song ids...]}."""
    playlist = get_object_or_404(Playlist, pk=pk, owner=request.user)
    try:
        order = [int(x) for x in json.loads(request.body)["order"]]
    except (ValueError, KeyError, TypeError):
        return HttpResponseBadRequest("Invalid order.")

    songs = {song.id: song for song in playlist.songs.all()}
    if sorted(order) != sorted(songs):
        return HttpResponseBadRequest("The order must list every song in this playlist exactly once.")
    _save_order([songs[song_id] for song_id in order])
    return JsonResponse({"ok": True})


def _save_order(songs):
    with transaction.atomic():
        for index, song in enumerate(songs):
            if song.position != index:
                song.position = index
                song.save(update_fields=["position"])


@login_required
@require_POST
def rate_playlist(request, pk):
    playlist = get_object_or_404(Playlist, pk=pk)
    if not playlist.can_view(request.user) and request.POST.get("share_id") != str(playlist.share_id):
        raise Http404("Playlist not found")

    back = request.POST.get("next") or playlist.get_absolute_url()
    if not back.startswith("/"):
        back = playlist.get_absolute_url()

    if playlist.owner == request.user:
        messages.error(request, "You can't rate your own playlist.")
        return redirect(back)

    raw = request.POST.get("stars", "")
    if not raw.isdigit() or not 1 <= int(raw) <= 5:
        messages.error(request, "Pick a rating from 1 to 5 stars.")
        return redirect(back)

    Rating.objects.update_or_create(
        playlist=playlist, user=request.user, defaults={"stars": int(raw)}
    )
    messages.success(request, f"You rated this playlist {raw} star{'s' if raw != '1' else ''}.")
    return redirect(back)
