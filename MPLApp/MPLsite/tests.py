import json

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Playlist, Rating, Song
from .test_utils import TempMediaMixin, make_image


class PlaylistTestBase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password="pass-12345!")
        self.other = User.objects.create_user("other", password="pass-12345!")
        self.playlist = Playlist.objects.create(
            owner=self.owner, title="Lock In Music", genre="pop", description="focus"
        )
        Song.objects.create(playlist=self.playlist, title="Vampire", artist="Olivia Rodrigo")


class HomePageTests(PlaylistTestBase):
    def test_home_lists_public_playlists(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Lock In Music")

    def test_home_hides_private_playlists(self):
        Playlist.objects.create(owner=self.owner, title="Secret Mix", is_public=False)
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "Secret Mix")

    def test_search_by_title_and_artist(self):
        Playlist.objects.create(owner=self.owner, title="Jazz Nights", genre="jazz")
        response = self.client.get(reverse("home"), {"q": "lock"})
        self.assertContains(response, "Lock In Music")
        self.assertNotContains(response, "Jazz Nights")

        response = self.client.get(reverse("home"), {"q": "olivia"})
        self.assertContains(response, "Lock In Music")

    def test_old_genre_filter_redirects_to_genre_page(self):
        response = self.client.get(reverse("home"), {"genre": "jazz", "q": "night"})
        self.assertRedirects(response, reverse("genre_playlists", args=["jazz"]) + "?q=night")

    def test_genre_cards_link_to_genre_pages(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, f'href="{reverse("genre_playlists", args=["jazz"])}"')


class GenrePageTests(PlaylistTestBase):
    def test_shows_only_public_playlists_of_that_genre(self):
        Playlist.objects.create(owner=self.owner, title="Jazz Nights", genre="jazz")
        Playlist.objects.create(owner=self.owner, title="Secret Jazz", genre="jazz", is_public=False)
        response = self.client.get(reverse("genre_playlists", args=["jazz"]))
        self.assertContains(response, "Jazz Nights")
        self.assertNotContains(response, "Secret Jazz")
        self.assertNotContains(response, "Lock In Music")

    def test_every_genre_page_has_its_banner(self):
        for genre, _ in Playlist.GENRE_CHOICES:
            response = self.client.get(reverse("genre_playlists", args=[genre]))
            self.assertContains(response, f"img/genre-banners/{genre}.")

    def test_unknown_genre_is_404(self):
        response = self.client.get(reverse("genre_playlists", args=["polka"]))
        self.assertEqual(response.status_code, 404)

    def test_top_rated_first_and_rating_shown(self):
        low = Playlist.objects.create(owner=self.owner, title="Meh Jazz", genre="jazz")
        high = Playlist.objects.create(owner=self.owner, title="Great Jazz", genre="jazz")
        Rating.objects.create(playlist=low, user=self.other, stars=2)
        Rating.objects.create(playlist=high, user=self.other, stars=5)
        content = self.client.get(reverse("genre_playlists", args=["jazz"])).content.decode()
        self.assertLess(content.index("Great Jazz"), content.index("Meh Jazz"))
        self.assertIn("★ 5.0", content)

    def test_search_within_genre(self):
        Playlist.objects.create(owner=self.owner, title="Jazz Nights", genre="jazz")
        Playlist.objects.create(owner=self.owner, title="Smooth Sunday", genre="jazz")
        response = self.client.get(reverse("genre_playlists", args=["jazz"]), {"q": "night"})
        self.assertContains(response, "Jazz Nights")
        self.assertNotContains(response, "Smooth Sunday")


class PlaylistCrudTests(PlaylistTestBase):
    def test_create_requires_login(self):
        response = self.client.get(reverse("playlist_create"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_create_playlist(self):
        self.client.login(username="owner", password="pass-12345!")
        response = self.client.post(reverse("playlist_create"), {
            "title": "New Mix", "description": "", "genre": "rock", "is_public": "on",
        })
        new = Playlist.objects.get(title="New Mix")
        self.assertEqual(new.owner, self.owner)
        self.assertRedirects(response, new.get_absolute_url())

    def test_owner_can_edit(self):
        self.client.login(username="owner", password="pass-12345!")
        self.client.post(reverse("playlist_edit", args=[self.playlist.pk]), {
            "title": "Renamed", "description": "", "genre": "pop", "is_public": "on",
        })
        self.playlist.refresh_from_db()
        self.assertEqual(self.playlist.title, "Renamed")

    def test_other_user_cannot_edit_or_delete(self):
        self.client.login(username="other", password="pass-12345!")
        response = self.client.post(reverse("playlist_edit", args=[self.playlist.pk]), {
            "title": "Hacked", "genre": "pop",
        })
        self.assertEqual(response.status_code, 404)
        response = self.client.post(reverse("playlist_delete", args=[self.playlist.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Playlist.objects.filter(pk=self.playlist.pk).exists())

    def test_owner_can_delete(self):
        self.client.login(username="owner", password="pass-12345!")
        self.client.post(reverse("playlist_delete", args=[self.playlist.pk]))
        self.assertFalse(Playlist.objects.filter(pk=self.playlist.pk).exists())

    def test_my_playlists_shows_only_mine(self):
        Playlist.objects.create(owner=self.other, title="Not Mine")
        self.client.login(username="owner", password="pass-12345!")
        response = self.client.get(reverse("my_playlists"))
        self.assertContains(response, "Lock In Music")
        self.assertNotContains(response, "Not Mine")


class SongTests(PlaylistTestBase):
    def test_owner_adds_edits_and_removes_song(self):
        self.client.login(username="owner", password="pass-12345!")
        self.client.post(reverse("song_add", args=[self.playlist.pk]), {
            "title": "Hozier Song", "artist": "Hozier", "url": "https://example.com/song",
        })
        song = Song.objects.get(title="Hozier Song")

        self.client.post(reverse("song_edit", args=[song.pk]), {
            "title": "Take Me to Church", "artist": "Hozier", "url": "",
        })
        song.refresh_from_db()
        self.assertEqual(song.title, "Take Me to Church")

        self.client.post(reverse("song_delete", args=[song.pk]))
        self.assertFalse(Song.objects.filter(pk=song.pk).exists())

    def test_other_user_cannot_add_song(self):
        self.client.login(username="other", password="pass-12345!")
        response = self.client.post(reverse("song_add", args=[self.playlist.pk]), {
            "title": "X", "artist": "Y",
        })
        self.assertEqual(response.status_code, 404)

    def test_invalid_url_is_rejected(self):
        self.client.login(username="owner", password="pass-12345!")
        response = self.client.post(reverse("song_add", args=[self.playlist.pk]), {
            "title": "Bad", "artist": "Link", "url": "not a url",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Song.objects.filter(title="Bad").exists())


class RatingTests(PlaylistTestBase):
    def rate(self, stars):
        return self.client.post(reverse("rate_playlist", args=[self.playlist.pk]), {"stars": stars})

    def test_rating_and_average(self):
        third = User.objects.create_user("third", password="pass-12345!")
        self.client.login(username="other", password="pass-12345!")
        self.rate(5)
        self.client.login(username="third", password="pass-12345!")
        self.rate(2)
        self.assertEqual(self.playlist.average_rating(), 3.5)
        self.assertEqual(Rating.objects.filter(user=third).count(), 1)

    def test_rating_again_updates_instead_of_duplicating(self):
        self.client.login(username="other", password="pass-12345!")
        self.rate(1)
        self.rate(4)
        self.assertEqual(self.playlist.ratings.count(), 1)
        self.assertEqual(self.playlist.average_rating(), 4)

    def test_owner_cannot_rate_own_playlist(self):
        self.client.login(username="owner", password="pass-12345!")
        self.rate(5)
        self.assertEqual(self.playlist.ratings.count(), 0)

    def test_rating_out_of_range_is_rejected(self):
        self.client.login(username="other", password="pass-12345!")
        self.rate(9)
        self.rate("abc")
        self.assertEqual(self.playlist.ratings.count(), 0)

    def test_anonymous_cannot_rate(self):
        response = self.rate(5)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.playlist.ratings.count(), 0)


class CoverTests(PlaylistTestBase):
    def test_cover_defaults_to_genre_photo(self):
        self.assertEqual(self.playlist.cover_image, "img/genres/pop.png")

    def test_chosen_cover_overrides_genre(self):
        self.playlist.cover = "broadway"
        self.assertEqual(self.playlist.cover_image, "img/covers/musicals.png")

    def test_other_genre_without_cover_has_no_photo(self):
        self.playlist.genre = "other"
        self.assertIsNone(self.playlist.cover_image)

    def test_cover_can_be_chosen_in_form(self):
        self.client.login(username="owner", password="pass-12345!")
        self.client.post(reverse("playlist_edit", args=[self.playlist.pk]), {
            "title": "Lock In Music", "genre": "pop", "cover": "study", "is_public": "on",
        })
        self.playlist.refresh_from_db()
        self.assertEqual(self.playlist.cover, "study")


class SharingTests(PlaylistTestBase):
    def test_private_playlist_hidden_by_id_but_open_by_share_link(self):
        self.playlist.is_public = False
        self.playlist.save()
        self.client.login(username="other", password="pass-12345!")

        response = self.client.get(self.playlist.get_absolute_url())
        self.assertEqual(response.status_code, 404)

        response = self.client.get(self.playlist.get_share_url())
        self.assertContains(response, "Lock In Music")

    def test_each_playlist_gets_unique_share_id(self):
        second = Playlist.objects.create(owner=self.owner, title="Two")
        self.assertNotEqual(self.playlist.share_id, second.share_id)


class CoverUploadTests(TempMediaMixin, PlaylistTestBase):
    def edit(self, **extra):
        data = {"title": "Lock In Music", "genre": "pop", "cover": "", "is_public": "on"}
        data.update(extra)
        return self.client.post(reverse("playlist_edit", args=[self.playlist.pk]), data)

    def test_create_playlist_with_uploaded_cover(self):
        self.client.login(username="owner", password="pass-12345!")
        self.client.post(reverse("playlist_create"), {
            "title": "With Photo", "genre": "rock", "is_public": "on",
            "cover_upload": make_image(),
        })
        playlist = Playlist.objects.get(title="With Photo")
        self.assertTrue(playlist.cover_upload.name.startswith("covers/"))
        self.assertEqual(playlist.cover_url, playlist.cover_upload.url)

    def test_uploaded_cover_beats_preset(self):
        self.client.login(username="owner", password="pass-12345!")
        self.edit(cover="broadway", cover_upload=make_image())
        self.playlist.refresh_from_db()
        self.assertIn("/media/covers/", self.playlist.cover_url)

    def test_replacing_and_removing_cover_deletes_old_file(self):
        self.client.login(username="owner", password="pass-12345!")
        self.edit(cover_upload=make_image("first.png"))
        self.playlist.refresh_from_db()
        first = self.playlist.cover_upload
        storage, first_name = first.storage, first.name
        self.assertTrue(storage.exists(first_name))

        self.edit(cover_upload=make_image("second.png"))
        self.playlist.refresh_from_db()
        self.assertFalse(storage.exists(first_name))
        second_name = self.playlist.cover_upload.name

        self.edit(**{"cover_upload-clear": "on"})
        self.playlist.refresh_from_db()
        self.assertFalse(self.playlist.cover_upload)
        self.assertFalse(storage.exists(second_name))

    def test_non_image_file_is_rejected(self):
        self.client.login(username="owner", password="pass-12345!")
        fake = SimpleUploadedFile("notes.png", b"not really an image", content_type="image/png")
        response = self.edit(cover_upload=fake)
        self.assertEqual(response.status_code, 200)
        self.playlist.refresh_from_db()
        self.assertFalse(self.playlist.cover_upload)

    @override_settings(MAX_UPLOAD_MB=0)
    def test_too_large_image_is_rejected(self):
        self.client.login(username="owner", password="pass-12345!")
        response = self.edit(cover_upload=make_image())
        self.assertContains(response, "too large")


class SongOrderTests(PlaylistTestBase):
    def setUp(self):
        super().setUp()
        self.first = self.playlist.songs.get()
        self.second = Song.objects.create(playlist=self.playlist, title="B", artist="x")
        self.third = Song.objects.create(playlist=self.playlist, title="C", artist="x")

    def titles(self):
        return list(self.playlist.songs.values_list("title", flat=True))

    def test_new_songs_go_to_the_end(self):
        self.assertEqual(self.titles(), ["Vampire", "B", "C"])

    def test_move_up_and_down(self):
        self.client.login(username="owner", password="pass-12345!")
        self.client.post(reverse("song_move", args=[self.third.pk, "up"]))
        self.assertEqual(self.titles(), ["Vampire", "C", "B"])
        self.client.post(reverse("song_move", args=[self.first.pk, "down"]))
        self.assertEqual(self.titles(), ["C", "Vampire", "B"])
        # Moving the first song up does nothing.
        self.client.post(reverse("song_move", args=[self.third.pk, "up"]))
        self.assertEqual(self.titles(), ["C", "Vampire", "B"])

    def test_drag_and_drop_reorder(self):
        self.client.login(username="owner", password="pass-12345!")
        order = [self.third.pk, self.first.pk, self.second.pk]
        response = self.client.post(
            reverse("songs_reorder", args=[self.playlist.pk]),
            data=json.dumps({"order": order}), content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.titles(), ["C", "Vampire", "B"])

    def test_reorder_must_list_every_song(self):
        self.client.login(username="owner", password="pass-12345!")
        response = self.client.post(
            reverse("songs_reorder", args=[self.playlist.pk]),
            data=json.dumps({"order": [self.third.pk]}), content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.titles(), ["Vampire", "B", "C"])

    def test_only_owner_can_reorder(self):
        self.client.login(username="other", password="pass-12345!")
        response = self.client.post(reverse("song_move", args=[self.third.pk, "up"]))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(
            reverse("songs_reorder", args=[self.playlist.pk]),
            data=json.dumps({"order": [self.third.pk, self.second.pk, self.first.pk]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.titles(), ["Vampire", "B", "C"])

    def test_reorder_controls_only_shown_to_owner(self):
        self.client.login(username="other", password="pass-12345!")
        self.assertNotContains(self.client.get(self.playlist.get_absolute_url()), "data-reorder-url")
        self.client.login(username="owner", password="pass-12345!")
        self.assertContains(self.client.get(self.playlist.get_absolute_url()), "data-reorder-url")


class SongSearchTests(PlaylistTestBase):
    def setUp(self):
        super().setUp()
        Song.objects.create(playlist=self.playlist, title="Drivers License", artist="Olivia Rodrigo")
        Song.objects.create(playlist=self.playlist, title="Cherry Wine", artist="Hozier")
        hidden = Playlist.objects.create(owner=self.owner, title="Secret", is_public=False)
        Song.objects.create(playlist=hidden, title="Hidden Track", artist="Hozier")

    def search(self, q):
        return self.client.get(reverse("home"), {"q": q})

    def test_artist_search_groups_songs_under_artist(self):
        response = self.search("olivia")
        groups = response.context["artist_groups"]
        self.assertEqual([g["artist"] for g in groups], ["Olivia Rodrigo"])
        self.assertEqual(
            sorted(s.title for s in groups[0]["songs"]), ["Drivers License", "Vampire"]
        )
        self.assertContains(response, "Drivers License")

    def test_search_results_are_marked_playable(self):
        Song.objects.create(
            playlist=self.playlist, title="Two of Us", artist="The Beatles",
            url="https://open.spotify.com/track/0CaBBQsaAiRHhiLmzi7ZRp?si=abc",
        )
        Song.objects.create(
            playlist=self.playlist, title="Let It Be", artist="The Beatles",
            url="https://www.youtube.com/watch?v=QDYfEBY9NM4",
        )
        response = self.search("beatles")
        self.assertContains(response, 'data-spotify-uri="spotify:track:0CaBBQsaAiRHhiLmzi7ZRp"')
        self.assertContains(response, 'data-video-id="QDYfEBY9NM4"')
        # "play-link" hooks the button up to the site-wide player in base.html.
        self.assertContains(response, 'class="play play-link"', count=2)
        self.assertContains(response, 'data-song-artist="The Beatles"')

    def test_song_title_search_shows_its_artist(self):
        response = self.search("cherry")
        groups = response.context["artist_groups"]
        self.assertEqual([g["artist"] for g in groups], ["Hozier"])
        self.assertContains(response, "img/artists/hozier.webp")  # artist photo, if we have one

    def test_songs_in_private_playlists_are_not_shown(self):
        response = self.search("hidden")
        self.assertEqual(response.context["artist_groups"], [])
        self.assertContains(response, "No songs or artists match")

    def test_genre_boxes_hidden_while_searching(self):
        self.assertContains(self.client.get(reverse("home")), "genre-grid")
        response = self.search("olivia")
        self.assertNotContains(response, 'class="genre-grid"')
        self.assertContains(response, 'Results for "olivia"')


class AddToPlaylistTests(PlaylistTestBase):
    """Adding a song from the search results to one of my own playlists."""

    def setUp(self):
        super().setUp()
        # "other" owns two playlists; one already has Vampire.
        self.mine_with = Playlist.objects.create(owner=self.other, title="Already Has It")
        Song.objects.create(playlist=self.mine_with, title="vampire ", artist="OLIVIA RODRIGO")
        self.mine_without = Playlist.objects.create(owner=self.other, title="Road Trip")
        self.vampire = self.playlist.songs.get(title="Vampire")
        self.client.login(username="other", password="pass-12345!")

    def add(self, playlist, **headers):
        return self.client.post(
            reverse("song_add_to_playlist", args=[self.vampire.pk]),
            {"playlist": playlist.pk, "next": "/?q=vampire"}, **headers,
        )

    def test_search_marks_playlists_that_already_have_the_song(self):
        response = self.client.get(reverse("home"), {"q": "vampire"})
        song = response.context["artist_groups"][0]["songs"][0]
        options = {o["playlist"].title: o["has_song"] for o in song.add_options}
        self.assertEqual(options, {"Already Has It": True, "Road Trip": False})
        self.assertContains(response, "Already in this playlist")  # the ✓ row
        self.assertContains(response, "+ Add")

    def test_add_song_to_another_playlist(self):
        response = self.add(self.mine_without)
        self.assertRedirects(response, "/?q=vampire")
        copy = self.mine_without.songs.get()
        self.assertEqual((copy.title, copy.artist), ("Vampire", "Olivia Rodrigo"))
        # The original playlist is untouched.
        self.assertEqual(self.playlist.songs.count(), 1)

    def test_adding_twice_does_not_duplicate(self):
        self.add(self.mine_without)
        response = self.add(self.mine_without, HTTP_ACCEPT="application/json")
        self.assertEqual(response.json()["added"], False)
        self.assertEqual(self.mine_without.songs.count(), 1)
        self.add(self.mine_with)
        self.assertEqual(self.mine_with.songs.count(), 1)

    def test_json_response_for_the_menu_script(self):
        response = self.add(self.mine_without, HTTP_ACCEPT="application/json")
        self.assertEqual(response.json()["added"], True)

    def test_cannot_add_to_someone_elses_playlist(self):
        response = self.add(self.playlist)  # owned by "owner", not "other"
        self.assertEqual(response.status_code, 404)

    def test_cannot_copy_song_from_private_playlist(self):
        secret = Playlist.objects.create(owner=self.owner, title="Secret", is_public=False)
        hidden = Song.objects.create(playlist=secret, title="Hidden", artist="X")
        response = self.client.post(
            reverse("song_add_to_playlist", args=[hidden.pk]), {"playlist": self.mine_without.pk}
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.mine_without.songs.count(), 0)

    def test_logged_out_users_get_a_login_link(self):
        self.client.logout()
        response = self.client.get(reverse("home"), {"q": "vampire"})
        self.assertContains(response, "/accounts/login/?next=")
        self.assertNotContains(response, 'class="add-option-form"')
        response = self.add(self.mine_without)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.mine_without.songs.count(), 0)


class ArtistPageTests(PlaylistTestBase):
    def url(self, name):
        return reverse("artist_detail", args=[name])

    def test_shows_name_songs_and_playlists(self):
        other_list = Playlist.objects.create(owner=self.other, title="Sad Girl Hours", genre="pop")
        Song.objects.create(playlist=other_list, title="Vampire", artist="olivia rodrigo")
        Song.objects.create(playlist=other_list, title="Drivers License", artist="Olivia Rodrigo")
        response = self.client.get(self.url("Olivia Rodrigo"))
        self.assertContains(response, "<h1>Olivia Rodrigo</h1>", html=True)
        self.assertContains(response, "Drivers License")
        # "Vampire" is in two playlists but listed once, with both playlists named.
        self.assertEqual(response.context["song_count"], 2)
        self.assertContains(response, "Lock In Music")
        self.assertContains(response, "Sad Girl Hours")

    def test_private_playlists_only_for_owner(self):
        secret = Playlist.objects.create(owner=self.owner, title="Secret Mix", is_public=False)
        Song.objects.create(playlist=secret, title="Hidden Track", artist="Olivia Rodrigo")
        self.assertNotContains(self.client.get(self.url("Olivia Rodrigo")), "Hidden Track")
        self.client.login(username="owner", password="pass-12345!")
        self.assertContains(self.client.get(self.url("Olivia Rodrigo")), "Hidden Track")

    def test_artist_without_songs_shows_empty_state(self):
        response = self.client.get(self.url("Nobody Yet"))
        self.assertContains(response, "No playlists have songs by Nobody Yet yet.")

    def test_name_with_slash(self):
        Song.objects.create(playlist=self.playlist, title="Thunderstruck", artist="AC/DC")
        self.assertContains(self.client.get(self.url("AC/DC")), "Thunderstruck")

    def test_playlist_page_links_to_artist(self):
        response = self.client.get(self.playlist.get_absolute_url())
        self.assertContains(response, f'href="{self.url("Olivia Rodrigo")}"')


class MultipleArtistsTests(PlaylistTestBase):
    """A song can list several artists separated by commas."""

    def setUp(self):
        super().setUp()
        Song.objects.create(
            playlist=self.playlist, title="Nunca Es Suficiente",
            artist="Los Ángeles Azules,  Natalia Lafourcade",
        )

    def test_artist_names_are_split_on_commas(self):
        song = Song.objects.get(title="Nunca Es Suficiente")
        self.assertEqual(song.artist_names, ["Los Ángeles Azules", "Natalia Lafourcade"])
        self.assertEqual(Song(artist="Hozier").artist_names, ["Hozier"])
        self.assertEqual(Song(artist="A, , B,").artist_names, ["A", "B"])

    def test_playlist_page_links_each_artist(self):
        response = self.client.get(self.playlist.get_absolute_url())
        for name in ["Los Ángeles Azules", "Natalia Lafourcade"]:
            self.assertContains(response, f'href="{reverse("artist_detail", args=[name])}"')

    def test_each_artist_page_lists_the_song(self):
        for name in ["Natalia Lafourcade", "los ángeles azules"]:
            response = self.client.get(reverse("artist_detail", args=[name]))
            self.assertContains(response, "Nunca Es Suficiente")
        # A name that only appears inside another artist's name doesn't count.
        response = self.client.get(reverse("artist_detail", args=["Natalia"]))
        self.assertNotContains(response, "Nunca Es Suficiente")

    def test_artist_page_uses_the_written_name(self):
        response = self.client.get(reverse("artist_detail", args=["natalia lafourcade"]))
        self.assertEqual(response.context["artist"], "Natalia Lafourcade")

    def test_search_groups_song_under_matching_artist(self):
        groups = self.client.get(reverse("home"), {"q": "natalia"}).context["artist_groups"]
        self.assertEqual([g["artist"] for g in groups], ["Natalia Lafourcade"])
        # Matched by title: kept together under both artists.
        groups = self.client.get(reverse("home"), {"q": "nunca"}).context["artist_groups"]
        self.assertEqual(groups[0]["names"], ["Los Ángeles Azules", "Natalia Lafourcade"])


class AdminPageTests(PlaylistTestBase):
    """Every model shows up in Django's admin and its list page opens."""

    def test_admin_lists_open(self):
        admin_user = User.objects.create_superuser("boss", password="pass-12345!")
        self.client.force_login(admin_user)
        from accounts.models import FavoriteArtist, Profile
        from .models import Comment
        for model in [Playlist, Song, Rating, Comment, Profile, FavoriteArtist]:
            meta = model._meta
            response = self.client.get(reverse(f"admin:{meta.app_label}_{meta.model_name}_changelist"))
            self.assertEqual(response.status_code, 200, meta.model_name)
