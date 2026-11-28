from __future__ import annotations

import io


def thumbnail_bytes(data: bytes, content_type: str) -> bytes | None:
    if not content_type.startswith("image/"):
        return None
    from PIL import Image, UnidentifiedImageError

    try:
        image = Image.open(io.BytesIO(data))
        image = image.convert("RGB")
    except (UnidentifiedImageError, OSError):
        return None
    image.thumbnail((300, 300))
    output = io.BytesIO()
    image.save(output, format="WEBP", quality=80)
    return output.getvalue()
