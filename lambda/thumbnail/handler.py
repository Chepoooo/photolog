"""Función Lambda: genera la miniatura de cada foto subida a S3.

Flujo real en AWS:
  1. Django sube la foto a  s3://BUCKET/photos/<uuid>.jpg
  2. S3 dispara un evento s3:ObjectCreated:* hacia esta función
  3. La función escribe  s3://BUCKET/thumbs/photos/<uuid>.jpg
  4. Django pide una URL firmada de esa clave y la muestra en la galería.

Variables de entorno (opcionales, tienen valores por defecto):
  THUMB_PREFIX     prefijo de salida (por defecto "thumbs/")
  THUMB_MAX_SIZE   lado máximo en píxeles (por defecto 480)
  THUMB_QUALITY    calidad JPEG 1-95 (por defecto 82)
"""

import io
import logging
import os
import urllib.parse

import boto3
from PIL import Image, ImageOps

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")

THUMB_PREFIX = os.getenv("THUMB_PREFIX", "thumbs/")
MAX_SIZE = int(os.getenv("THUMB_MAX_SIZE", "480"))
QUALITY = int(os.getenv("THUMB_QUALITY", "82"))
SUPPORTED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff")


def build_thumbnail(raw: bytes) -> bytes:
    with Image.open(io.BytesIO(raw)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        img.thumbnail((MAX_SIZE, MAX_SIZE))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=QUALITY, optimize=True)
        return out.getvalue()


def handler(event, context):
    processed = 0
    skipped = 0

    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        raw_key = record["s3"]["object"]["key"]
        key = urllib.parse.unquote_plus(raw_key)

        # Evita bucles si el bucket notifica también la carpeta thumbs/.
        if key.startswith(THUMB_PREFIX):
            skipped += 1
            continue
        if not key.lower().endswith(SUPPORTED_EXTENSIONS):
            logger.info("Ignorado (no es imagen soportada): %s", key)
            skipped += 1
            continue

        thumb_key = f"{THUMB_PREFIX}{key}"
        logger.info("Generando miniatura s3://%s/%s -> %s", bucket, key, thumb_key)

        try:
            original = s3.get_object(Bucket=bucket, Key=key)
            thumbnail = build_thumbnail(original["Body"].read())
            s3.put_object(
                Bucket=bucket,
                Key=thumb_key,
                Body=thumbnail,
                ContentType="image/jpeg",
                CacheControl="public, max-age=31536000, immutable",
            )
            processed += 1
        except Exception:
            logger.exception("Error procesando %s/%s", bucket, key)
            raise  # deja que Lambda marque el evento como fallido (reintentos)

    result = {"processed": processed, "skipped": skipped}
    logger.info("Resultado: %s", result)
    return result
