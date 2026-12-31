from datetime import timedelta

from constants import (
    CANTONES,
    DIAS_CONTACTO_VISIBLE,
    MAX_LONG_BARRIOS,
    MAX_LONG_CANTONES,
    MAX_LONG_PARROQUIAS,
    PARROQUIAS,
    Especie,
    Sexo,
)
from core.seo import ubicacion_seo
from django.db import models
from django.urls import reverse
from django.utils import timezone
from happypaws.utils import componer_ubicacion_display


class TipoReporte(models.TextChoices):
    PERDIDO = "perdido", "Mascota perdida"
    ENCONTRADO = "encontrado", "Mascota encontrada"
    MALTRATO = "maltrato", "Maltrato o abandono"


class EstadoReporte(models.TextChoices):
    ABIERTO = "abierto", "Abierto"
    RESUELTO = "resuelto", "Resuelto"


class Report(models.Model):
    tipo = models.CharField(max_length=12, choices=TipoReporte.choices)
    titulo = models.CharField("título", max_length=200)
    descripcion = models.TextField("descripción")
    canton = models.CharField(
        choices=CANTONES, max_length=MAX_LONG_CANTONES, help_text="Cantón del reporte", default="PI"
    )
    parroquia = models.CharField(
        choices=PARROQUIAS, max_length=MAX_LONG_PARROQUIAS, help_text="Parroquia del reporte", default="LM"
    )
    barrio = models.CharField(
        "barrio / sector",
        max_length=MAX_LONG_BARRIOS,
        help_text="Barrio o dirección del reporte",
        null=True,
        blank=True,
    )
    fecha_avistamiento = models.DateField("fecha del avistamiento o hecho")
    hora_aproximada = models.TimeField(
        "hora aproximada del suceso",
        blank=True,
        null=True,
        help_text="Opcional. Si recuerdas más o menos a qué hora ocurrió.",
    )
    # Datos de la mascota (similares a la ficha de Animales)
    especie = models.CharField("especie", max_length=10, choices=Especie.choices, blank=True)
    sexo = models.CharField("sexo", max_length=12, choices=Sexo.choices, blank=True)
    callejero = models.BooleanField(
        "¿parece callejero / sin dueño?",
        default=False,
        help_text="Marca si el animal parece no tener dueño (vive en la calle).",
    )
    senales_distinguibles = models.TextField(
        "señales distinguibles",
        blank=True,
        help_text="Collar, tratamiento veterinario, cicatrices, manchas, etc.",
    )
    # Datos del reportante (opcionales: el reporte puede ser anónimo)
    nombre_reportante = models.CharField("tu nombre", max_length=200, blank=True)
    contacto_reportante = models.CharField(
        "tu contacto (teléfono o correo)",
        max_length=200,
        blank=True,
        help_text="Opcional. Déjalo si quieres que te contacten para dar seguimiento.",
    )
    estado = models.CharField(max_length=10, choices=EstadoReporte.choices, default=EstadoReporte.ABIERTO)
    aprobado = models.BooleanField(
        "aprobado por el staff",
        default=False,
        help_text="Solo los reportes aprobados se muestran al público (evita spam).",
    )
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name = "reporte"
        verbose_name_plural = "reportes"

    def __str__(self):
        return f"{self.get_tipo_display()}: {self.titulo}"

    def get_absolute_url(self):
        return reverse("reports:detail", args=[self.pk])

    @property
    def titulo_seo(self):
        """'Mascota perdida en Píllaro/Parroquia: Perrito café cerca del parque' (#66)."""
        str_ubicacion_seo = ubicacion_seo(canton=self.get_canton_display(), parroquia=self.get_parroquia_display())
        return f"{self.get_tipo_display()} en {str_ubicacion_seo}: {self.titulo}"

    @property
    def permite_avistamientos(self):
        """Los avistamientos solo aplican a mascotas perdidas o encontradas."""
        return self.tipo in (TipoReporte.PERDIDO, TipoReporte.ENCONTRADO)

    @property
    def contacto_visible(self):
        """False cuando pasaron más de DIAS_CONTACTO_VISIBLE desde publicado."""
        return self.creado + timedelta(days=DIAS_CONTACTO_VISIBLE) >= timezone.now()

    @property
    def contacto_publico(self):
        """El contacto se publica solo mientras ayuda a encontrar a la mascota.

        Nunca en maltrato, para no exponer a quien denuncia, ni cuando el
        reporte ya está resuelto.
        """
        return self.permite_avistamientos and self.estado == EstadoReporte.ABIERTO and self.contacto_visible

    @property
    def reportante_publico(self):
        """Nombre que ve el público. Quien denuncia un maltrato es siempre anónimo."""
        if not self.permite_avistamientos:
            return "Anónimo"
        return self.nombre_reportante.strip() or "Anónimo"

    @property
    def ubicacion_completa(self) -> str:
        return componer_ubicacion_display(self)


class ReportPhoto(models.Model):
    reporte = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="fotos")
    imagen = models.ImageField(upload_to="reportes/")

    def __str__(self):
        return f"Foto de {self.reporte}"


class ReportComment(models.Model):
    """Comentario o pista que cualquier persona puede dejar en un aviso."""

    reporte = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="comentarios")
    nombre = models.CharField("tu nombre", max_length=120)
    contacto = models.CharField(
        "contacto (opcional)",
        max_length=200,
        blank=True,
        help_text="Teléfono o correo, por si quieren responderte.",
    )
    mensaje = models.TextField("mensaje")
    oculto = models.BooleanField("oculto por moderación", default=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creado"]
        verbose_name = "comentario"
        verbose_name_plural = "comentarios"

    def __str__(self):
        return f"Comentario de {self.nombre} en {self.reporte}"


class ReportSighting(models.Model):
    """Avistamiento reportado por la comunidad sobre una mascota perdida/encontrada."""

    reporte = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="avistamientos")
    nombre = models.CharField("tu nombre", max_length=120)
    contacto = models.CharField(
        "contacto (opcional)",
        max_length=200,
        blank=True,
        help_text="Teléfono o correo, por si el dueño necesita más detalles.",
    )
    canton = models.CharField(
        choices=CANTONES, max_length=MAX_LONG_CANTONES, help_text="Cantón del reporte", default="PI"
    )
    parroquia = models.CharField(
        choices=PARROQUIAS, max_length=MAX_LONG_PARROQUIAS, help_text="Parroquia del reporte", default="LM"
    )
    barrio = models.CharField(
        "barrio / sector",
        max_length=MAX_LONG_BARRIOS,
        help_text="Barrio o dirección del reporte",
        null=True,
        blank=True,
    )
    fecha = models.DateField("¿cuándo lo viste?")
    descripcion = models.TextField("detalles", blank=True)
    foto = models.ImageField("foto (opcional)", upload_to="reportes/avistamientos/", blank=True)
    confirmado = models.BooleanField("confirmado por la fundación", default=False)
    oculto = models.BooleanField("oculto por moderación", default=False)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name = "avistamiento"
        verbose_name_plural = "avistamientos"

    def __str__(self):
        return f"Avistamiento en {self.canton}/{self.parroquia}/{self.barrio} | ({self.fecha})"

    @property
    def ubicacion_completa(self) -> str:
        return componer_ubicacion_display(self)
