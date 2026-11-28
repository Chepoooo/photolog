from django.urls import path

from . import views

app_name = "gallery"

urlpatterns = [
    path("health/", views.health, name="health"),
    path("health/db/", views.health_db, name="health_db"),
    path("", views.album_list, name="album_list"),
    path("album/nuevo/", views.album_create, name="album_create"),
    path("album/<slug:slug>/", views.album_detail, name="album_detail"),
    path("album/<slug:slug>/editar/", views.album_update, name="album_update"),
    path("album/<slug:slug>/subir/", views.photo_upload, name="photo_upload"),
    path("foto/<int:pk>/borrar/", views.photo_delete, name="photo_delete"),
    path("explorar/", views.explore, name="explore"),
    path("cuenta/registro/", views.signup, name="signup"),
]
