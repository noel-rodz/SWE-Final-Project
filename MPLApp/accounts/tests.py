from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from MPLsite.models import Playlist, Rating
from MPLsite.test_utils import TempMediaMixin, make_image

from .models import FavoriteArtist, Profile


class SignUpTests(TestCase):
    def test_signup_creates_user_profile_and_logs_in(self):
        response = self.client.post(reverse("signup"), {
            "username": "iris",
            "email": "iris@example.com",
            "password1": "Sup3r-secret-pw",
            "password2": "Sup3r-secret-pw",
        })
        self.assertRedirects(response, reverse("home"))
        user = User.objects.get(username="iris")
        self.assertEqual(user.email, "iris@example.com")
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_signup_requires_email_and_matching_passwords(self):
        response = self.client.post(reverse("signup"), {
            "username": "iris", "email": "",
            "password1": "Sup3r-secret-pw", "password2": "different-pw",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="iris").exists())


class LoginLogoutTests(TestCase):
    def setUp(self):
        User.objects.create_user("noel", password="pass-12345!")

    def test_login_and_logout(self):
        response = self.client.post(reverse("login"), {"username": "noel", "password": "pass-12345!"})
        self.assertRedirects(response, reverse("home"))
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("iris", email="iris@example.com", password="pass-12345!")
        self.other = User.objects.create_user("noel", password="pass-12345!")

    def test_profile_requires_login_and_returns_after(self):
        response = self.client.get(reverse("profile"))
        self.assertRedirects(response, f"{reverse('login')}?next={reverse('profile')}")

    def test_short_profile_url(self):
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.get("/profile/", follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("profile"))
        self.assertContains(response, "@iris")

    def test_artist_photo_shown_when_file_exists(self):
        FavoriteArtist.objects.create(user=self.user, name="Hozier")
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.get(reverse("profile"))
        self.assertContains(response, "img/artists/hozier.webp")

    def test_edit_profile(self):
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.post(reverse("profile_edit"), {
            "username": "iris",
            "email": "new@example.com",
            "display_name": "Iris",
            "bio": "Music lover",
            "now_playing_title": "Can't Catch Me Now",
            "now_playing_artist": "Olivia Rodrigo",
        })
        self.assertRedirects(response, reverse("profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "new@example.com")
        self.assertEqual(self.user.profile.now_playing_title, "Can't Catch Me Now")

    def test_email_hidden_unless_user_chooses_to_show_it(self):
        own = reverse("profile")
        public = reverse("user_profile", args=["iris"])
        self.client.login(username="iris", password="pass-12345!")
        self.assertNotContains(self.client.get(own), "iris@example.com")
        self.client.logout()
        self.assertNotContains(self.client.get(public), "iris@example.com")

        self.client.login(username="iris", password="pass-12345!")
        self.client.post(reverse("profile_edit"), {
            "username": "iris", "email": "iris@example.com", "show_email": "on",
        })
        self.assertTrue(Profile.objects.get(user=self.user).show_email)
        self.assertContains(self.client.get(own), "iris@example.com")
        self.client.logout()
        self.assertContains(self.client.get(public), "iris@example.com")

    def test_edit_page_has_show_email_option(self):
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.get(reverse("profile_edit"))
        self.assertContains(response, "Show my email on my profile")
        self.assertContains(response, 'name="show_email"')

    def test_public_profile_shows_liked_and_hides_private(self):
        liked = Playlist.objects.create(owner=self.other, title="Musicals")
        Rating.objects.create(playlist=liked, user=self.user, stars=5)
        Playlist.objects.create(owner=self.user, title="Hidden One", is_public=False)

        response = self.client.get(reverse("user_profile", args=["iris"]))
        self.assertContains(response, "Musicals")
        self.assertNotContains(response, "Hidden One")


class FavoriteArtistTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("iris", password="pass-12345!")
        self.other = User.objects.create_user("noel", password="pass-12345!")
        self.edit_url = reverse("profile") + "?edit=artists#liked-artists"

    def test_songs_alone_do_not_make_liked_artists(self):
        playlist = Playlist.objects.create(owner=self.user, title="Mix")
        playlist.songs.create(title="Two of Us", artist="The Beatles")
        response = self.client.get(reverse("user_profile", args=["iris"]))
        self.assertNotContains(response, "the-beatles.png")
        self.assertContains(response, "No liked artists yet.")

    def test_add_artist(self):
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.post(reverse("artist_add"), {"name": "  Juan   Gabriel "})
        self.assertRedirects(response, self.edit_url, fetch_redirect_response=False)
        self.assertEqual(list(self.user.favorite_artists.values_list("name", flat=True)), ["Juan Gabriel"])
        page = self.client.get(reverse("user_profile", args=["iris"]))
        self.assertContains(page, "Juan Gabriel")

    def test_duplicate_artist_ignores_case(self):
        FavoriteArtist.objects.create(user=self.user, name="Hozier")
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.post(reverse("artist_add"), {"name": "HOZIER"}, follow=True)
        self.assertContains(response, "already in your liked artists")
        self.assertEqual(self.user.favorite_artists.count(), 1)

    def test_two_users_can_like_the_same_artist(self):
        FavoriteArtist.objects.create(user=self.other, name="Hozier")
        self.client.login(username="iris", password="pass-12345!")
        self.client.post(reverse("artist_add"), {"name": "Hozier"})
        self.assertEqual(FavoriteArtist.objects.filter(name="Hozier").count(), 2)

    def test_blank_name_and_limit_rejected(self):
        self.client.login(username="iris", password="pass-12345!")
        self.client.post(reverse("artist_add"), {"name": "   "})
        self.assertEqual(self.user.favorite_artists.count(), 0)
        for i in range(FavoriteArtist.MAX_PER_USER):
            FavoriteArtist.objects.create(user=self.user, name=f"Artist {i}")
        response = self.client.post(reverse("artist_add"), {"name": "One Too Many"}, follow=True)
        self.assertContains(response, "Remove one first")
        self.assertEqual(self.user.favorite_artists.count(), FavoriteArtist.MAX_PER_USER)

    def test_remove_artist(self):
        artist = FavoriteArtist.objects.create(user=self.user, name="Hozier")
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.post(reverse("artist_remove", args=[artist.pk]))
        self.assertRedirects(response, self.edit_url, fetch_redirect_response=False)
        self.assertFalse(FavoriteArtist.objects.filter(pk=artist.pk).exists())

    def test_cannot_remove_someone_elses_artist(self):
        artist = FavoriteArtist.objects.create(user=self.other, name="Hozier")
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.post(reverse("artist_remove", args=[artist.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(FavoriteArtist.objects.filter(pk=artist.pk).exists())

    def test_changes_need_login_and_post(self):
        artist = FavoriteArtist.objects.create(user=self.user, name="Hozier")
        response = self.client.post(reverse("artist_add"), {"name": "Adele"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
        self.client.login(username="iris", password="pass-12345!")
        self.assertEqual(self.client.get(reverse("artist_add")).status_code, 405)
        self.assertEqual(self.client.get(reverse("artist_remove", args=[artist.pk])).status_code, 405)

    def test_edit_mode_only_for_owner(self):
        playlist = Playlist.objects.create(owner=self.user, title="Mix")
        playlist.songs.create(title="Cherry Wine", artist="Hozier")
        self.client.login(username="iris", password="pass-12345!")
        mine = self.client.get(self.edit_url)
        self.assertContains(mine, 'action="' + reverse("artist_add") + '"')
        self.assertContains(mine, '<option value="Hozier">')  # suggestion from own songs
        self.client.login(username="noel", password="pass-12345!")
        theirs = self.client.get(reverse("user_profile", args=["iris"]) + "?edit=artists")
        self.assertNotContains(theirs, reverse("artist_add"))


class NowPlayingLinkTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("iris", password="pass-12345!")
        self.data = {
            "username": "iris", "email": "",
            "now_playing_title": "Two of Us", "now_playing_artist": "The Beatles",
        }

    def test_visitors_can_click_now_playing_song(self):
        self.client.login(username="iris", password="pass-12345!")
        link = "https://www.youtube.com/watch?v=abc123"
        self.client.post(reverse("profile_edit"), {**self.data, "now_playing_url": link})
        self.client.logout()
        response = self.client.get(reverse("user_profile", args=["iris"]))
        self.assertContains(response, f'href="{link}"')
        self.assertContains(response, 'rel="noopener noreferrer"')
        self.assertContains(response, "▶ Listen")

    def test_youtube_and_spotify_links_are_marked_playable(self):
        profile = Profile.objects.create(user=self.user, now_playing_title="Two of Us")
        cases = {
            "https://youtu.be/dQw4w9WgXcQ": 'data-video-id="dQw4w9WgXcQ"',
            "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC":
                'data-spotify-uri="spotify:track:4uLU6hMCjMI75M1A2tKUQC"',
        }
        for url, attribute in cases.items():
            profile.now_playing_url = url
            profile.save()
            response = self.client.get(reverse("user_profile", args=["iris"]))
            self.assertContains(response, attribute)
            self.assertContains(response, "now-playing listen play-link")   # plays in the site-wide player

    def test_other_sites_just_open_in_a_new_tab(self):
        Profile.objects.create(
            user=self.user, now_playing_title="Two of Us",
            now_playing_url="https://soundcloud.com/someone/two-of-us",
        )
        response = self.client.get(reverse("user_profile", args=["iris"]))
        self.assertContains(response, 'href="https://soundcloud.com/someone/two-of-us"')
        self.assertNotContains(response, "data-video-id")
        self.assertNotContains(response, "now-playing listen play-link")
        self.assertNotContains(response, "data-spotify-uri")

    def test_without_link_song_is_not_clickable(self):
        Profile.objects.create(user=self.user, now_playing_title="Two of Us")
        response = self.client.get(reverse("user_profile", args=["iris"]))
        self.assertContains(response, "Two of Us")
        self.assertNotContains(response, "▶ Listen")

    def test_javascript_link_rejected(self):
        self.client.login(username="iris", password="pass-12345!")
        response = self.client.post(
            reverse("profile_edit"), {**self.data, "now_playing_url": "javascript:alert(1)"}
        )
        self.assertEqual(response.status_code, 200)  # form shown again with an error
        self.assertFalse(Profile.objects.filter(user=self.user).exclude(now_playing_url="").exists())


class ProfileImageTests(TempMediaMixin, TestCase):
    def setUp(self):
        self.user = User.objects.create_user("iris", email="iris@example.com", password="pass-12345!")
        self.client.login(username="iris", password="pass-12345!")

    def post_edit(self, **files):
        data = {"username": "iris", "email": "iris@example.com", "display_name": "Iris"}
        data.update(files)
        return self.client.post(reverse("profile_edit"), data)

    def test_upload_avatar_and_banner(self):
        response = self.post_edit(avatar=make_image("me.png"), banner=make_image("wide.png", (60, 20)))
        self.assertRedirects(response, reverse("profile"))
        profile = Profile.objects.get(user=self.user)
        self.assertTrue(profile.avatar.name.startswith("avatars/"))
        self.assertTrue(profile.banner.name.startswith("banners/"))

        page = self.client.get(reverse("profile"))
        self.assertContains(page, profile.avatar.url)
        self.assertContains(page, profile.banner.url)
        self.assertContains(page, "has-image")  # dark overlay class

    def test_remove_banner_deletes_file(self):
        self.post_edit(banner=make_image())
        profile = Profile.objects.get(user=self.user)
        storage, name = profile.banner.storage, profile.banner.name
        self.post_edit(**{"banner-clear": "on"})
        profile.refresh_from_db()
        self.assertFalse(profile.banner)
        self.assertFalse(storage.exists(name))

    def test_bad_file_keeps_old_photo(self):
        self.post_edit(avatar=make_image())
        old_name = Profile.objects.get(user=self.user).avatar.name
        bad = SimpleUploadedFile("x.png", b"nope", content_type="image/png")
        response = self.post_edit(avatar=bad)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Profile.objects.get(user=self.user).avatar.name, old_name)
