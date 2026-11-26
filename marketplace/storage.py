from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateEvidenceStorage(FileSystemStorage):
    def __init__(self, *args, **kwargs):
        super().__init__(
            location=settings.BASE_DIR / "private_uploads",
            base_url="/__private_evidence_not_served__/",
            *args,
            **kwargs,
        )

    def url(self, name):
        raise ValueError("Private report evidence cannot be served as a public URL.")
