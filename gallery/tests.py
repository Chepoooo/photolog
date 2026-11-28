import io
import os
import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Album, Photo


def image_file(name="foto.jpg", size=(1200, 800)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (90, 120, 200)).save(buffer, format="JPEG")
    buffer.seek(0)
    return SimpleUploadedFile(name, buffer.read(), content_type="image/jpeg")


class GalleryTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, True)
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()
        self.addCleanup(self.override.disable)

        self.user = User.objects.create_user("ana", password="ClaveSegura123")
        self.other = User.objects.create_user("luis", password="ClaveSegura123")

    def test_slug_se_genera_y_no_se_repite(self):
        a1 = Album.objects.create(owner=self.user, title="Verano 2026")
        a2 = Album.objects.create(owner=self.user, title="Verano 2026")
        self.assertEqual(a1.slug, "verano-2026")
        self.assertEqual(a2.slug, "verano-2026-2")

    def test_album_privado_no_es_visible_para_otro_usuario(self):
        album = Album.objects.create(owner=self.user, title="Privado")
        self.client.force_login(self.other)
        response = self.client.get(album.get_absolute_url())
        self.assertEqual(response.status_code, 403)

    def test_album_publico_es_visible_sin_login(self):
        album = Album.objects.create(owner=self.user, title="Público", is_public=True)
        response = self.client.get(album.get_absolute_url())
        self.assertEqual(response.status_code, 200)

    def test_subir_foto_genera_miniatura_local(self):
        album = Album.objects.create(owner=self.user, title="Con fotos")
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("gallery:photo_upload", args=[album.slug]),
            {"images": image_file(), "caption": "Atardecer"},
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Photo.objects.count(), 1)
        photo = Photo.objects.get()
        self.assertEqual(photo.caption, "Atardecer")
        thumb_path = os.path.join(self.media_root, "thumbs", photo.image.name)
        self.assertTrue(os.path.exists(thumb_path), "La miniatura no se creó")

        with Image.open(thumb_path) as thumb:
            self.assertLessEqual(max(thumb.size), 480)

    def test_no_se_puede_subir_a_album_ajeno(self):
        album = Album.objects.create(owner=self.other, title="Ajeno")
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("gallery:photo_upload", args=[album.slug]), {"images": image_file()}
        )
        self.assertEqual(response.status_code, 404)

    def test_borrar_foto_elimina_archivos(self):
        album = Album.objects.create(owner=self.user, title="Borrar")
        self.client.force_login(self.user)
        self.client.post(
            reverse("gallery:photo_upload", args=[album.slug]), {"images": image_file()}
        )
        photo = Photo.objects.get()
        image_path = os.path.join(self.media_root, photo.image.name)
        thumb_path = os.path.join(self.media_root, "thumbs", photo.image.name)

        self.client.post(reverse("gallery:photo_delete", args=[photo.pk]))

        self.assertEqual(Photo.objects.count(), 0)
        self.assertFalse(os.path.exists(image_path))
        self.assertFalse(os.path.exists(thumb_path))

    def test_registro_crea_usuario_y_loguea(self):
        response = self.client.post(
            reverse("gallery:signup"),
            {
                "username": "nueva",
                "email": "nueva@example.com",
                "password1": "UnaClaveMuyLarga123",
                "password2": "UnaClaveMuyLarga123",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.filter(username="nueva").exists())
        self.assertEqual(response.context["user"].username, "nueva")
