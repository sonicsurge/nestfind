"""Private filesystem storage for verification documents (ADR-005)."""

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateMediaStorage(FileSystemStorage):
    """Store files under PRIVATE_MEDIA_ROOT without public URLs."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("location", str(settings.PRIVATE_MEDIA_ROOT))
        # Empty base_url — never construct a public media URL for these files.
        kwargs.setdefault("base_url", None)
        super().__init__(*args, **kwargs)

    def url(self, name):
        # Intentionally not publicly reachable.
        return ""


private_media_storage = PrivateMediaStorage()
