"""Helpers shared by every image upload (profile pictures, banners, playlist covers)."""

import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError


def validate_image_size(image):
    """Reject images larger than settings.MAX_UPLOAD_MB."""
    limit_mb = getattr(settings, "MAX_UPLOAD_MB", 5)
    if image and image.size > limit_mb * 1024 * 1024:
        raise ValidationError(f"Image is too large. The maximum size is {limit_mb} MB.")


def _unique_name(folder, filename):
    """Store uploads under a random name so users can't overwrite each other's files."""
    ext = os.path.splitext(filename)[1].lower() or ".jpg"
    return f"{folder}/{uuid.uuid4().hex}{ext}"


def avatar_upload_to(instance, filename):
    return _unique_name("avatars", filename)


def banner_upload_to(instance, filename):
    return _unique_name("banners", filename)


def cover_upload_to(instance, filename):
    return _unique_name("covers", filename)


def delete_file(field_file):
    """Delete an uploaded file from disk (ignores empty fields)."""
    if field_file and field_file.name:
        field_file.storage.delete(field_file.name)


def delete_replaced_files(old_instance, new_instance, field_names):
    """After saving, remove files that were replaced or cleared so media/ doesn't fill up."""
    for name in field_names:
        old_file = getattr(old_instance, name)
        new_file = getattr(new_instance, name)
        if old_file and old_file.name and old_file.name != getattr(new_file, "name", None):
            delete_file(old_file)
