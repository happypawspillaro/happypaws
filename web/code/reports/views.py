from accounts.decorators import staff_required
from constants import DIAS_CONTACTO_VISIBLE, MAX_FOTOS
from core.notifications import avisar_fundacion
from core.publicacion import texto_reporte
from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from happypaws.utils import obtener_paginador

from .coincidencias import buscar_coincidencias
from .forms import CommentForm, ReportForm, ReportPhotoForm, SightingForm
from .models import (
    EstadoReporte,
    Report,
    ReportComment,
    ReportSighting,
    TipoReporte,
)
from .notifications import notify_report_activity


def report_list(request):
    """Tablero público de reportes (solo los aprobados por el staff)."""
    lista_reportes = (
        Report.objects.filter(aprobado=True).order_by("-fecha_avistamiento", "-creado").prefetch_related("fotos")
    )
    tipo = request.GET.get("tipo", "")
    if tipo:
        lista_reportes = lista_reportes.filter(tipo=tipo)
    reportes = obtener_paginador(request, lista_reportes)
    return render(
        request,
        "reports/list.html",
        {"reportes": reportes, "tipos": TipoReporte.choices, "tipo_sel": tipo},
    )


def _detail_context(request, reporte, comment_form=None, sighting_form=None, invalid_card_id=None):
    """Contexto del detalle. El staff ve también lo oculto por moderación."""
    es_staff = request.user.is_authenticated and request.user.is_staff
    comentarios = reporte.comentarios.all()
    avistamientos = reporte.avistamientos.all()
    if not es_staff:
        comentarios = comentarios.filter(oculto=False)
        avistamientos = avistamientos.filter(oculto=False)
    return {
        "reporte": reporte,
        "comentarios": comentarios,
        "avistamientos": avistamientos,
        "coincidencias": buscar_coincidencias(reporte, incluir_sin_aprobar=es_staff),
        "comment_form": comment_form if comment_form is not None else CommentForm(),
        "sighting_form": (
            sighting_form
            if sighting_form is not None
            else SightingForm(parroquia_base=reporte.parroquia, canton_base=reporte.canton)
        ),
        "invalid_card_id": invalid_card_id,
        "dias_contacto_visible": DIAS_CONTACTO_VISIBLE,
    }


def detail(request, pk):
    reporte = get_object_or_404(Report, pk=pk)
    es_staff = request.user.is_authenticated and request.user.is_staff
    # Un reporte sin aprobar solo es visible para el staff (anti-spam).
    if not reporte.aprobado and not es_staff:
        raise Http404("Este reporte aún no está disponible.")
    return render(request, "reports/detail.html", _detail_context(request, reporte))


def create(request):
    """Formulario público para crear un reporte, con carga de fotos."""
    # El menú "Reportar un caso" enlaza con ?tipo= para dejarlo preseleccionado.
    tipo = request.GET.get("tipo")
    inicial = {"tipo": tipo} if tipo in TipoReporte.values else None
    form = ReportForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        fotos = request.FILES.getlist("fotos")
        if len(fotos) > MAX_FOTOS:
            messages.error(request, f"Sólo puedes subir hasta {MAX_FOTOS} fotos.")
            return render(request, "reports/create.html", {"form": form})
        # Validación inicial de las fotos
        foto_forms = [ReportPhotoForm(files={"imagen": foto}) for foto in fotos]
        if all(foto_form.is_valid() for foto_form in foto_forms):
            # Agrupa las operaciones dentro del `with` como una sola operación en la DB
            with transaction.atomic():
                reporte = form.save()
                for foto_form in foto_forms:
                    foto = foto_form.save(commit=False)
                    foto.reporte = reporte
                    foto.save()
            avisar_fundacion(
                request,
                f"Nuevo reporte por revisar: «{reporte.titulo}»",
                f"Entró un reporte de {reporte.get_tipo_display().lower()} y espera tu aprobación para publicarse.",
                "reports:detail",
                reporte.pk,
            )
            messages.success(
                request,
                "¡Gracias por ayudar a la comunidad! Tu reporte está en proceso de "
                "verificación antes de publicarse.",
            )
            return redirect("reports:list")
        # Muestra los errores individuales de las formas de las fotos
        for foto_form in foto_forms:
            for error_list in foto_form.errors.values():
                for error in error_list:
                    messages.error(request, error)
    return render(request, "reports/create.html", {"form": form})


# --- Interacción pública ---


def add_comment(request, pk):
    """Cualquier persona puede dejar un comentario o pista en un reporte."""
    reporte = get_object_or_404(Report, pk=pk)
    if request.method != "POST":
        return redirect(reporte.get_absolute_url())

    form = CommentForm(request.POST)
    if form.is_valid():
        comentario = form.save(commit=False)
        comentario.reporte = reporte
        comentario.save()
        notify_report_activity(reporte, "comentario", comentario, request)
        messages.success(request, "¡Gracias! Tu comentario fue publicado.")
        return redirect(f"{reporte.get_absolute_url()}#comentarios")
    else:
        messages.error(request, "Revisa el formulario: no pudimos publicar tu comentario.")
        return render(request, "reports/detail.html", _detail_context(request, reporte, comment_form=form))


def add_sighting(request, pk):
    """Reportar un avistamiento (solo para mascotas perdidas/encontradas)."""
    reporte = get_object_or_404(Report, pk=pk)
    if not reporte.permite_avistamientos:
        messages.warning(request, "Este reporte no admite avistamientos.")
        return redirect(reporte.get_absolute_url())
    if request.method != "POST":
        return redirect(reporte.get_absolute_url())

    form = SightingForm(request.POST, request.FILES)
    if form.is_valid():
        avistamiento = form.save(commit=False)
        avistamiento.reporte = reporte
        avistamiento.save()
        notify_report_activity(reporte, "avistamiento", avistamiento, request)
        messages.success(request, "¡Gracias! Tu avistamiento fue registrado y ayuda a la búsqueda.")
        return redirect(f"{reporte.get_absolute_url()}#avistamientos")
    else:
        messages.error(request, "Revisa el formulario: no pudimos registrar el avistamiento.")
        return render(
            request,
            "reports/detail.html",
            _detail_context(
                request,
                reporte,
                sighting_form=form,
                invalid_card_id="add-sighting",
            ),
        )


# --- Panel administrativo (staff) ---


@staff_required
def manage_list(request):
    lista_reportes = Report.objects.all()
    estado = request.GET.get("estado", "")
    if estado:
        lista_reportes = lista_reportes.filter(estado=estado)
    aprobacion = request.GET.get("aprobacion", "")
    if aprobacion == "pendiente":
        lista_reportes = lista_reportes.filter(aprobado=False)
    elif aprobacion == "aprobado":
        lista_reportes = lista_reportes.filter(aprobado=True)
    reportes = obtener_paginador(request, lista_reportes)
    return render(
        request,
        "reports/manage_list.html",
        {
            "reportes": reportes,
            "estados": EstadoReporte.choices,
            "estado_sel": estado,
            "aprobacion_sel": aprobacion,
            "pendientes": Report.objects.filter(aprobado=False).count(),
        },
    )


@staff_required
def publicacion(request, pk):
    """Texto listo para copiar y publicar en redes (#39)."""
    reporte = get_object_or_404(Report.objects.prefetch_related("fotos"), pk=pk)
    url = request.build_absolute_uri(reporte.get_absolute_url())
    return render(
        request,
        "core/publicacion.html",
        {
            "objeto": reporte,
            "publicacion": texto_reporte(reporte, url),
            "fotos": [foto.imagen for foto in reporte.fotos.all()],
            "seccion": "Gestión de reportes",
            "seccion_url": "reports:manage_list",
            "volver": reporte.get_absolute_url(),
        },
    )


@staff_required
def toggle_approval(request, pk):
    """Aprueba o retira de publicación un reporte (moderación anti-spam)."""
    reporte = get_object_or_404(Report, pk=pk)
    if request.method == "POST":
        reporte.aprobado = not reporte.aprobado
        reporte.save(update_fields=["aprobado"])
        estado = "aprobado y publicado" if reporte.aprobado else "retirado de publicación"
        messages.success(request, f"Reporte {estado}.")
    destino = request.POST.get("next") or "reports:manage_list"
    if destino == "detail":
        return redirect("reports:detail", pk=pk)
    return redirect("reports:manage_list")


@staff_required
def toggle_status(request, pk):
    reporte = get_object_or_404(Report, pk=pk)
    if request.method == "POST":
        reporte.estado = EstadoReporte.RESUELTO if reporte.estado == EstadoReporte.ABIERTO else EstadoReporte.ABIERTO
        reporte.save(update_fields=["estado"])
        messages.success(request, f"Reporte marcado como {reporte.get_estado_display()}.")
    return redirect("reports:detail", pk=pk)


# --- Moderación de la interacción (staff) ---


@staff_required
def toggle_comment(request, pk):
    """Oculta o muestra un comentario."""
    comentario = get_object_or_404(ReportComment, pk=pk)
    if request.method == "POST":
        comentario.oculto = not comentario.oculto
        comentario.save(update_fields=["oculto"])
        estado = "ocultado" if comentario.oculto else "visible de nuevo"
        messages.success(request, f"Comentario {estado}.")
    return redirect(f"{comentario.reporte.get_absolute_url()}#comentarios")


@staff_required
def delete_comment(request, pk):
    comentario = get_object_or_404(ReportComment, pk=pk)
    url = comentario.reporte.get_absolute_url()
    if request.method == "POST":
        comentario.delete()
        messages.success(request, "Comentario eliminado.")
    return redirect(f"{url}#comentarios")


@staff_required
def toggle_sighting(request, pk):
    """Oculta o muestra un avistamiento."""
    avistamiento = get_object_or_404(ReportSighting, pk=pk)
    if request.method == "POST":
        avistamiento.oculto = not avistamiento.oculto
        avistamiento.save(update_fields=["oculto"])
        estado = "ocultado" if avistamiento.oculto else "visible de nuevo"
        messages.success(request, f"Avistamiento {estado}.")
    return redirect(f"{avistamiento.reporte.get_absolute_url()}#avistamientos")


@staff_required
def confirm_sighting(request, pk):
    """Confirma (o desmarca) un avistamiento como verificado por la fundación."""
    avistamiento = get_object_or_404(ReportSighting, pk=pk)
    if request.method == "POST":
        avistamiento.confirmado = not avistamiento.confirmado
        avistamiento.save(update_fields=["confirmado"])
        estado = "confirmado" if avistamiento.confirmado else "sin confirmar"
        messages.success(request, f"Avistamiento marcado como {estado}.")
    return redirect(f"{avistamiento.reporte.get_absolute_url()}#avistamientos")


@staff_required
def delete_sighting(request, pk):
    avistamiento = get_object_or_404(ReportSighting, pk=pk)
    url = avistamiento.reporte.get_absolute_url()
    if request.method == "POST":
        avistamiento.delete()
        messages.success(request, "Avistamiento eliminado.")
    return redirect(f"{url}#avistamientos")
