from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Album


class AlbumForm(forms.ModelForm):
    class Meta:
        model = Album
        fields = ["title", "description", "is_public"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Ej.: Viaje a la costa"}),
            "description": forms.Textarea(
                attrs={"rows": 3, "placeholder": "¿Qué hay en este álbum?"}
            ),
        }


class MultipleFileInput(forms.FileInput):
    """FileInput normal, pero con el atributo multiple habilitado."""

    allow_multiple_selected = True


class PhotoUploadForm(forms.Form):
    images = forms.FileField(
        label="Imágenes",
        widget=MultipleFileInput(
            attrs={"multiple": True, "accept": "image/*", "class": "block w-full text-sm"}
        ),
        help_text="Puedes seleccionar varias imágenes a la vez (máx. 20 MB cada una).",
    )
    caption = forms.CharField(
        label="Pie de foto (opcional)",
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Ej.: Atardecer en la playa"}),
    )


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")
