"""Image upload helper shared by the citizen form and the staff area."""
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError


def save_image(file_storage, upload_dir):
    """Validate it is a real image, fix rotation, shrink, and store under a random name."""
    if not file_storage or not file_storage.filename:
        return None
    try:
        img = ImageOps.exif_transpose(Image.open(file_storage.stream)).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return None
    img.thumbnail((1600, 1600))
    name = uuid.uuid4().hex + ".jpg"
    img.save(upload_dir / name, "JPEG", quality=85)
    return name
