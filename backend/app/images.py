"""Safe handling of uploaded photos.

Photos from phones carry location, device and time data in their EXIF block. Complaints can be
about sensitive things, so every upload is decoded, rotated upright, shrunk and re-encoded as a
fresh JPEG. That drops all metadata, any appended payload and any animation, and means we never
store or serve a file exactly as it was sent.

The claimed content type and file name are ignored: what counts is what the bytes decode to.
"""

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}  # MPO is how some phones label JPEG
Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs


class ImageRejected(ValueError):
    pass


@dataclass
class ProcessedImage:
    data: bytes
    content_type: str
    width: int
    height: int
    sha256: str


def sanitize(raw: bytes) -> ProcessedImage:
    if not raw:
        raise ImageRejected("The file is empty")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ImageRejected(f"The photo is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    try:
        probe = Image.open(io.BytesIO(raw))
        probe.verify()  # structure check; the image must be reopened afterwards
        img = Image.open(io.BytesIO(raw))
        if img.format not in ALLOWED_FORMATS:
            raise ImageRejected("Only JPEG, PNG or WebP photos are accepted")
        img.load()
    except ImageRejected:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ImageRejected("That file is not a valid photo") from None

    img = ImageOps.exif_transpose(img) or img  # apply the camera's rotation before it is dropped
    if img.mode != "RGB":
        background = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[3])
        img = background
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85, optimize=True)  # no exif argument: metadata is dropped
    data = out.getvalue()
    return ProcessedImage(
        data=data,
        content_type="image/jpeg",
        width=img.width,
        height=img.height,
        sha256=hashlib.sha256(data).hexdigest(),
    )
