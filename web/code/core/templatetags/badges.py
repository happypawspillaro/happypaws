"""Color de los badges según el estado o tipo de cada objeto (#111).

Usa las clases `text-bg-*` de Bootstrap 5.3, que ajustan solas el color del
texto para que se lea sobre el fondo.
"""

from django import template

register = template.Library()

# Modelo -> (campo, {valor: color}). Lo que no está aquí queda en gris.
COLORES = {
    "animals.Animal": (
        "estado",
        {
            "rescatado": "danger",
            "en_tratamiento": "warning",
            "en_adopcion": "primary",
            "hogar_temporal": "info",
            "adoptado": "success",
        },
    ),
    "adoptions.AdoptionApplication": (
        "estado",
        {
            "pendiente": "warning",
            "en_revision": "info",
            "aprobada": "success",
            "rechazada": "danger",
        },
    ),
    "medical_cases.MedicalCase": ("estado", {"activo": "primary", "cerrado": "secondary"}),
    "reports.Report": ("tipo", {"perdido": "warning", "encontrado": "info", "maltrato": "danger"}),
}
COLOR_POR_DEFECTO = "secondary"


@register.filter
def color_badge(objeto) -> str:
    """`{{ animal|color_badge }}` -> "text-bg-primary" si está en adopción."""
    campo, colores = COLORES.get(objeto._meta.label, (None, {}))
    color = colores.get(getattr(objeto, campo, None), COLOR_POR_DEFECTO) if campo else COLOR_POR_DEFECTO
    return f"text-bg-{color}"
