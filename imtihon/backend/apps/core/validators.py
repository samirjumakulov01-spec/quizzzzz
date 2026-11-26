from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from PIL import Image

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "GIF", "WEBP"}


def validate_image_upload(file):
    """Validate size and real content (not just the extension) of uploaded images."""
    max_bytes = settings.IMTIHON["IMAGE_MAX_BYTES"]
    if file.size > max_bytes:
        raise ValidationError(_("Image is too large (max %(mb)s MB).") % {"mb": max_bytes // (1024 * 1024)})
    pos = file.tell() if hasattr(file, "tell") else 0
    try:
        img = Image.open(file)
        img.verify()
        if img.format not in ALLOWED_IMAGE_FORMATS:
            raise ValidationError(_("Unsupported image format."))
    except ValidationError:
        raise
    except Exception:
        raise ValidationError(_("Uploaded file is not a valid image."))
    finally:
        try:
            file.seek(pos)
        except Exception:
            pass
