import logging
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage

logger = logging.getLogger(__name__)


def receipt_storage():
    return FileSystemStorage(location=settings.BASE_DIR / "private_receipts")


def receipt_path(instance, filename):
    return f"{uuid4().hex}.jpg"


def delete_receipt_image(storage, name):
    try:
        storage.delete(name)
    except OSError:
        logger.exception("Could not remove an unused receipt image.")
