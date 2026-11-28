"""Generación de miniaturas.

En local (SQLite + disco) se generan al momento de subir la foto.
En AWS las genera la función Lambda `lambda/thumbnail/handler.py` cuando
S3 recibe el objeto nuevo. Este módulo y la Lambda usan la misma lógica
de tamaño y de clave (`thumbs/<clave original>`).
"""

import io

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps


def thumbnail_key(name: str) -> str:
    prefix = settings.THUMBNAIL_PREFIX
    if name.startswith(prefix):
        return name
    return f"{prefix}{name}"


def build_thumbnail(fileobj, max_size: int | None = None) -> bytes:
    """Devuelve los bytes JPEG de una miniatura que cabe en max_size x max_size."""
    max_size = max_size or settings.THUMBNAIL_MAX_SIZE
    with Image.open(fileobj) as img:
        img = ImageOps.exif_transpose(img)  # respeta la orientación del móvil
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
        img.thumbnail((max_size, max_size))
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=82, optimize=True)
        return buffer.getvalue()


def ensure_thumbnail(photo) -> bool:
    """Crea la miniatura en el almacenamiento actual (solo fuera de AWS)."""
    if settings.USE_S3 or not photo.image:
        return False

    key = thumbnail_key(photo.image.name)
    if default_storage.exists(key):
        return True

    photo.image.open("rb")
    try:
        data = build_thumbnail(photo.image)
    finally:
        photo.image.close()

    default_storage.save(key, ContentFile(data))
    return True
