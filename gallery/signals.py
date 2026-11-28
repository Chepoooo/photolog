from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Photo
from .thumbnails import thumbnail_key


@receiver(post_delete, sender=Photo, dispatch_uid="gallery.delete_photo_files")
def delete_photo_files(sender, instance: Photo, **kwargs):
    """Al borrar una foto (o un álbum completo) limpia S3/disco.

    Se usa una señal para que también funcione desde el admin y desde los
    borrados en cascada, no solo desde la vista.
    """
    image = instance.image
    if not image or not image.name:
        return

    thumb = thumbnail_key(image.name)
    storage = image.storage

    image.delete(save=False)
    if storage.exists(thumb):
        storage.delete(thumb)
