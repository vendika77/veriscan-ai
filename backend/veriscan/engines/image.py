"""Read image evidence, not authenticity verdicts."""
import hashlib
import io
from PIL import Image, UnidentifiedImageError, ExifTags

MAX_PIXELS = 20_000_000
FORMATS = {"JPEG", "PNG", "WEBP"}
SAFE_EXIF = {"Make", "Model", "Software", "Orientation"}
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class InvalidImage(ValueError):
    pass


def inspect_image(data: bytes, expected_format: str | None = None) -> tuple[dict, Image.Image]:
    try:
        with Image.open(io.BytesIO(data), formats=list(FORMATS)) as img:
            if expected_format is not None and img.format != expected_format:
                raise InvalidImage("Declared media type does not match decoded image format")
            if img.width * img.height > MAX_PIXELS:
                raise InvalidImage("Image exceeds pixel limit")
            if getattr(img, "n_frames", 1) != 1:
                raise InvalidImage("Animated images are not supported")
            img.verify()
        with Image.open(io.BytesIO(data), formats=list(FORMATS)) as img:
            img.load()
            exif = {}
            for tag, value in img.getexif().items():
                name = ExifTags.TAGS.get(tag)
                if name in SAFE_EXIF and isinstance(value, (str, int)):
                    exif[name] = str(value)[:200]
            evidence = {
                "format": img.format,
                "width": img.width,
                "height": img.height,
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "exif": exif,
                "exif_note": "Metadata can be edited or removed; it does not establish origin.",
            }
            return evidence, img.convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError,
            Image.DecompressionBombWarning, ValueError, TypeError) as exc:
        if isinstance(exc, InvalidImage):
            raise
        raise InvalidImage("Invalid or unsupported image") from exc
