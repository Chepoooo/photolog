import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

from .thumbnails import thumbnail_key


def photo_upload_to(instance, filename: str) -> str:
    """Nombre único en S3: evita colisiones y caracteres raros."""
    suffix = Path(filename).suffix.lower() or ".jpg"
    return f"photos/{uuid.uuid4().hex}{suffix}"


class Album(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="albums",
    )
    title = models.CharField("título", max_length=120)
    description = models.TextField("descripción", blank=True)
    is_public = models.BooleanField(
        "público",
        default=False,
        help_text="Si lo activas, cualquiera con el enlace puede ver el álbum (solo lectura).",
    )
    slug = models.SlugField(max_length=150, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "álbum"
        verbose_name_plural = "álbumes"

    def __str__(self) -> str:
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:110] or "album"
            slug = base
            counter = 1
            while Album.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                counter += 1
                slug = f"{base}-{counter}"
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("gallery:album_detail", args=[self.slug])

    @property
    def cover(self):
        return self.photos.first()

    @property
    def photo_count(self) -> int:
        # Si la vista usa annotate(), este valor ya viene calculado.
        if hasattr(self, "num_photos"):
            return self.num_photos
        return self.photos.count()


class Photo(models.Model):
    album = models.ForeignKey(Album, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField("imagen", upload_to=photo_upload_to)
    caption = models.CharField("pie de foto", max_length=200, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        verbose_name = "foto"
        verbose_name_plural = "fotos"

    def __str__(self) -> str:
        return self.caption or Path(self.image.name).name

    @property
    def thumbnail_url(self) -> str:
        """URL de la miniatura.

        En AWS la crea la función Lambda y vive en 'thumbs/<misma clave>'.
        En local la genera Django al subir la foto.
        """
        return default_storage.url(thumbnail_key(self.image.name))
