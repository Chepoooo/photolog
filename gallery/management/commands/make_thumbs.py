from django.conf import settings
from django.core.management.base import BaseCommand

from gallery.models import Photo
from gallery.thumbnails import ensure_thumbnail


class Command(BaseCommand):
    help = "Genera las miniaturas locales que falten (en AWS las crea la función Lambda)."

    def handle(self, *args, **options):
        if settings.USE_S3:
            self.stdout.write(
                self.style.WARNING(
                    "USE_S3=True: las miniaturas las genera Lambda. No hago nada."
                )
            )
            return

        created = 0
        total = 0
        for photo in Photo.objects.iterator():
            total += 1
            if ensure_thumbnail(photo):
                created += 1

        self.stdout.write(
            self.style.SUCCESS(f"Revisadas {total} fotos. Miniaturas generadas: {created}.")
        )
