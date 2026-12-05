import uuid

import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def give_existing_playlists_a_share_id(apps, schema_editor):
    """Existing rows need distinct UUIDs before the field can become unique."""
    Playlist = apps.get_model("MPLsite", "Playlist")
    for playlist in Playlist.objects.all():
        playlist.share_id = uuid.uuid4()
        playlist.save(update_fields=["share_id"])


class Migration(migrations.Migration):

    dependencies = [
        ("MPLsite", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterModelOptions(name="playlist", options={"ordering": ["-created_at"]}),
        migrations.AlterModelOptions(name="song", options={"ordering": ["id"]}),
        migrations.AddField(
            model_name="playlist",
            name="genre",
            field=models.CharField(
                choices=[
                    ("rock", "Rock"), ("pop", "Pop"), ("electronic", "Electronic"),
                    ("latino", "Latino"), ("rap", "Rap"), ("classical", "Classical"),
                    ("jazz", "Jazz"), ("country", "Country"), ("other", "Other"),
                ],
                default="other",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="playlist",
            name="is_public",
            field=models.BooleanField(
                default=True,
                help_text="Public playlists show up on the Home page. Private ones can only be opened with the share link.",
            ),
        ),
        migrations.AlterField(
            model_name="song",
            name="url",
            field=models.URLField(blank=True, verbose_name="Music link"),
        ),
        # share_id in three steps: add nullable, fill in, then make unique.
        migrations.AddField(
            model_name="playlist",
            name="share_id",
            field=models.UUIDField(null=True, editable=False),
        ),
        migrations.RunPython(give_existing_playlists_a_share_id, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="playlist",
            name="share_id",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
        ),
        migrations.CreateModel(
            name="Rating",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("stars", models.PositiveSmallIntegerField(validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(5),
                ])),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("playlist", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="ratings", to="MPLsite.playlist")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="ratings", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [models.UniqueConstraint(fields=("playlist", "user"), name="one_rating_per_user")],
            },
        ),
    ]
