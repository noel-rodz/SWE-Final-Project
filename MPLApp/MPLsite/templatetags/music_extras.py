"""Small template helpers. Load with {% load music_extras %}."""

from functools import lru_cache

from django import template
from django.conf import settings
from django.contrib.staticfiles import finders
from django.utils.html import format_html
from django.utils.text import slugify

from MPLsite.models import Playlist

register = template.Library()


@register.filter
def genre_image(genre):
    """{{ 'rock'|genre_image }} -> static path of the genre photo, or ''."""
    return Playlist.GENRE_IMAGES.get(genre, "")


@register.filter
def cover_image(cover_key):
    """{{ 'study'|cover_image }} -> static path of a preset cover photo, or ''."""
    return Playlist.COVER_IMAGES.get(cover_key, "")


def _search_artist_photo(slug):
    for ext in ("webp", "png", "jpg", "jpeg"):
        path = f"img/artists/{slug}.{ext}"
        if finders.find(path):
            return path
    return ""


_cached_artist_photo = lru_cache(maxsize=256)(_search_artist_photo)


def _find_artist_photo(slug):
    # While developing (DEBUG), look every time so a newly added photo shows up right away.
    # In production, remember the answer instead of checking the disk on every page.
    return _search_artist_photo(slug) if settings.DEBUG else _cached_artist_photo(slug)


@register.filter
def artist_photo(name):
    """{{ 'Hozier'|artist_photo }} -> 'img/artists/hozier.webp' if that file exists, else ''.

    To add a photo for an artist, drop a file named after the artist
    (lowercase, dashes for spaces) into static/img/artists/.
    """
    slug = slugify(name or "")
    return _find_artist_photo(slug) if slug else ""

GENRE_GLYPHS = {
    "rock": "🎸",
    "pop": "🎤",
    "electronic": "🎧",
    "latino": "💃",
    "rap": "🎙️",
    "classical": "🎻",
    "jazz": "🎷",
    "country": "🤠",
    "other": "🎵",
}


@register.filter
def genre_glyph(genre):
    """{{ playlist.genre|genre_glyph }} -> an emoji for the genre."""
    return GENRE_GLYPHS.get(genre, GENRE_GLYPHS["other"])


@register.filter
def stars(value):
    """{{ avg|stars }} -> five stars, filled up to the rounded value."""
    try:
        filled = int(round(float(value)))
    except (TypeError, ValueError):
        filled = 0
    filled = max(0, min(5, filled))
    return format_html(
        '<span class="stars" aria-label="{} out of 5 stars">{}<span class="off">{}</span></span>',
        filled, "★" * filled, "★" * (5 - filled),
    )


@register.filter
def initial(text):
    """{{ name|initial }} -> first letter, uppercased (for avatar circles)."""
    text = str(text or "").strip()
    return text[:1].upper() or "?"
