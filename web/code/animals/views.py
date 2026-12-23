from accounts.decorators import staff_required
from core.publicacion import texto_animal
from django.contrib import messages
from django.db.models import BooleanField, Case, Q, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from happypaws.utils import obtener_paginador

from .forms import AnimalForm, AnimalPhotoForm, MedicalRecordForm
from .models import (
    MESES_FEATURED_COMUNITARIO,
    Animal,
    Especie,
    EstadoAnimal,
    Origen,
    Sexo,
    Tamano,
    restar_meses,
)


def catalog(request):
    """Catálogo público de animales en adopción, con filtros vía HTMX."""
    lista_animales = Animal.objects.filter(estado=EstadoAnimal.EN_ADOPCION)

    especie = request.GET.get("especie", "")
    sexo = request.GET.get("sexo", "")
    tamano = request.GET.get("tamano", "")
    if especie:
        lista_animales = lista_animales.filter(especie=especie)
    if sexo:
        lista_animales = lista_animales.filter(sexo=sexo)
    if tamano:
        lista_animales = lista_animales.filter(tamano=tamano)

    # Destacados primero: marcados como vulnerables por el staff o comunitarios
    # esterilizados hace menos de 6 meses.
    limite = restar_meses(timezone.now().date(), MESES_FEATURED_COMUNITARIO)
    destacado_q = Q(destacado=True) | Q(
        origen=Origen.COMUNITARIO,
        esterilizado=True,
        fecha_esterilizacion__gte=limite,
    )
    lista_animales = lista_animales.annotate(
        _destacado=Case(
            When(destacado_q, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        )
    ).order_by("-_destacado", "-fecha_ingreso", "nombre")
    animales = obtener_paginador(request, lista_animales)
    context = {
        "animales": animales,
        "especies": Especie.choices,
        "sexos": Sexo.choices,
        "tamanos": Tamano.choices,
        "filtros": {"especie": especie, "sexo": sexo, "tamano": tamano},
    }
    if request.htmx:
        return render(request, "animals/_animal_grid.html", context)
    return render(request, "animals/catalog.html", context)


def detail(request, pk):
    animal = get_object_or_404(Animal, pk=pk)
    return render(request, "animals/detail.html", {"animal": animal})


# --- Panel administrativo (staff) ---


@staff_required
def manage_list(request):
    lista_animales = Animal.objects.all()
    estado = request.GET.get("estado", "")
    if estado:
        lista_animales = lista_animales.filter(estado=estado)
    animales = obtener_paginador(request, lista_animales)
    return render(
        request,
        "animals/manage_list.html",
        {"animales": animales, "estados": EstadoAnimal.choices, "estado_sel": estado},
    )


@staff_required
def manage_create(request):
    form = AnimalForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        animal = form.save()
        messages.success(request, f"Animal «{animal.nombre}» registrado.")
        return redirect("animals:manage_detail", pk=animal.pk)
    return render(request, "animals/manage_form.html", {"form": form, "titulo": "Nuevo animal"})


@staff_required
def manage_update(request, pk):
    animal = get_object_or_404(Animal, pk=pk)
    form = AnimalForm(request.POST or None, request.FILES or None, instance=animal)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Cambios guardados.")
        return redirect("animals:manage_detail", pk=animal.pk)
    return render(
        request,
        "animals/manage_form.html",
        {"form": form, "titulo": f"Editar {animal.nombre}"},
    )


def render_manage_detail(request, animal, *, photo_form=None, invalid_card_id=None):
    return render(
        request,
        "animals/manage_detail.html",
        {
            "animal": animal,
            "photo_form": photo_form or AnimalPhotoForm(),
            "medical_form": MedicalRecordForm(),
            "invalid_card_id": invalid_card_id,
        },
    )


@staff_required
def manage_detail(request, pk):
    animal = get_object_or_404(Animal, pk=pk)
    return render_manage_detail(request, animal)


@staff_required
def publicacion(request, pk):
    """Texto listo para copiar y publicar en redes (#39)."""
    animal = get_object_or_404(Animal.objects.prefetch_related("fotos"), pk=pk)
    if animal.en_adopcion:
        url = request.build_absolute_uri(reverse("adoptions:apply", args=[animal.pk]))
    else:
        url = request.build_absolute_uri(animal.get_absolute_url())
    fotos = [animal.foto_principal] if animal.foto_principal else []
    fotos += [foto.imagen for foto in animal.fotos.all()]
    return render(
        request,
        "core/publicacion.html",
        {
            "objeto": animal,
            "publicacion": texto_animal(animal, url),
            "fotos": fotos,
            "seccion": "Gestión de animales",
            "seccion_url": "animals:manage_list",
            "volver": reverse("animals:manage_detail", args=[animal.pk]),
        },
    )


@staff_required
def manage_delete(request, pk):
    animal = get_object_or_404(Animal, pk=pk)
    if request.method == "POST":
        nombre = animal.nombre
        animal.delete()
        messages.success(request, f"Animal «{nombre}» eliminado.")
        return redirect("animals:manage_list")
    return render(request, "animals/manage_confirm_delete.html", {"animal": animal})


@staff_required
def add_photo(request, pk):
    animal = get_object_or_404(Animal, pk=pk)
    if request.method != "POST":
        return redirect("animals:manage_detail", pk=pk)

    form = AnimalPhotoForm(request.POST, request.FILES)
    if form.is_valid():
        photo = form.save(commit=False)
        photo.animal = animal
        photo.save()
        messages.success(request, "Foto agregada.")
        return redirect("animals:manage_detail", pk=animal.pk)

    messages.error(request, "No se pudo agregar la foto.")
    return render_manage_detail(
        request,
        animal,
        photo_form=form,
        invalid_card_id="add-photo",
    )


@staff_required
def add_medical_record(request, pk):
    animal = get_object_or_404(Animal, pk=pk)
    form = MedicalRecordForm(request.POST)
    if form.is_valid():
        record = form.save(commit=False)
        record.animal = animal
        record.save()
        messages.success(request, "Registro médico agregado.")
    else:
        messages.error(request, "No se pudo agregar el registro médico.")
    return redirect("animals:manage_detail", pk=animal.pk)
