import logging

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Count
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from PIL import Image, UnidentifiedImageError

from .forms import AlbumForm, PhotoUploadForm, SignUpForm
from .models import Album, Photo
from .thumbnails import ensure_thumbnail

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB


def health(request):
    """Endpoint que usa Elastic Beanstalk para saber si la app está viva."""
    return JsonResponse({"status": "ok"})


def health_db(request):
    """Comprueba la conexión a la base de datos (útil al configurar RDS)."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception as exc:  # noqa: BLE001
        logger.exception("Health check de base de datos falló")
        return JsonResponse({"status": "error", "database": str(exc)}, status=503)
    return JsonResponse({"status": "ok", "database": "up"})


def _can_view(album: Album, user) -> bool:
    return album.is_public or (user.is_authenticated and album.owner_id == user.id)


@login_required
def album_list(request):
    albums = (
        Album.objects.filter(owner=request.user)
        .annotate(num_photos=Count("photos"))
        .select_related("owner")
    )
    return render(request, "gallery/album_list.html", {"albums": albums})


def explore(request):
    albums = (
        Album.objects.filter(is_public=True)
        .annotate(num_photos=Count("photos"))
        .select_related("owner")
    )
    return render(request, "gallery/explore.html", {"albums": albums})


@login_required
def album_create(request):
    if request.method == "POST":
        form = AlbumForm(request.POST)
        if form.is_valid():
            album = form.save(commit=False)
            album.owner = request.user
            album.save()
            messages.success(request, "Álbum creado. Ahora sube tus fotos.")
            return redirect(album)
    else:
        form = AlbumForm()
    return render(request, "gallery/album_form.html", {"form": form, "title": "Nuevo álbum"})


@login_required
def album_update(request, slug):
    album = get_object_or_404(Album, slug=slug, owner=request.user)
    if request.method == "POST":
        form = AlbumForm(request.POST, instance=album)
        if form.is_valid():
            form.save()
            messages.success(request, "Álbum actualizado.")
            return redirect(album)
    else:
        form = AlbumForm(instance=album)
    return render(
        request,
        "gallery/album_form.html",
        {"form": form, "title": "Editar álbum", "album": album},
    )


def album_detail(request, slug):
    album = get_object_or_404(Album.objects.select_related("owner"), slug=slug)
    if not _can_view(album, request.user):
        if not request.user.is_authenticated:
            login_url = reverse("login")
            return redirect(f"{login_url}?next={request.path}")
        return HttpResponseForbidden("Este álbum es privado.")

    is_owner = request.user.is_authenticated and album.owner_id == request.user.id
    photos = album.photos.all()
    context = {
        "album": album,
        "photos": photos,
        "is_owner": is_owner,
        "upload_form": PhotoUploadForm() if is_owner else None,
    }
    return render(request, "gallery/album_detail.html", context)


@login_required
@require_POST
def photo_upload(request, slug):
    album = get_object_or_404(Album, slug=slug, owner=request.user)
    form = PhotoUploadForm(request.POST, request.FILES)
    files = request.FILES.getlist("images")

    if not files:
        messages.error(request, "Selecciona al menos una imagen.")
        return redirect(album)

    caption = request.POST.get("caption", "").strip()[:200]
    saved = 0
    errors: list[str] = []

    for uploaded in files:
        if uploaded.size > MAX_UPLOAD_BYTES:
            errors.append(f"{uploaded.name}: supera los 20 MB.")
            continue
        if uploaded.content_type and not uploaded.content_type.startswith("image/"):
            errors.append(f"{uploaded.name}: no es una imagen.")
            continue
        try:
            Image.open(uploaded).verify()
            uploaded.seek(0)
        except (UnidentifiedImageError, OSError):
            errors.append(f"{uploaded.name}: archivo dañado o formato no soportado.")
            continue

        photo = Photo(album=album, image=uploaded, caption=caption)
        photo.save()
        try:
            ensure_thumbnail(photo)  # en AWS esto lo hará Lambda
        except Exception:  # noqa: BLE001 - una miniatura no debe romper la subida
            logger.exception("No se pudo generar la miniatura de %s", photo.pk)
        saved += 1

    if saved:
        messages.success(request, f"{saved} foto(s) subida(s) correctamente.")
    for error in errors:
        messages.error(request, error)
    return redirect(album)


@login_required
@require_POST
def photo_delete(request, pk):
    photo = get_object_or_404(Photo.objects.select_related("album"), pk=pk)
    if photo.album.owner_id != request.user.id:
        return HttpResponseForbidden("No puedes borrar esta foto.")
    album = photo.album
    photo.delete()
    messages.success(request, "Foto eliminada.")
    return redirect(album)


def signup(request):
    if request.user.is_authenticated:
        return redirect("gallery:album_list")

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"¡Bienvenido, {user.username}!")
            return redirect("gallery:album_list")
    else:
        form = SignUpForm()

    next_url = request.GET.get("next", "")
    if next_url and not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = ""
    return render(request, "gallery/signup.html", {"form": form, "next": next_url})
