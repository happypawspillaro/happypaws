"""Migas de pan del panel de gestión (#107).

Uso: {% migas "Gestión de animales" "animals:manage_list" animal.nombre %}
muestra Panel › Gestión de animales › Firulais.

Los pasos van de a pares (texto, enlace) y el último texto, sin enlace, es la
página actual. El enlace puede ser el nombre de una URL sin argumentos
("animals:manage_list") o una ruta ya armada con {% url ... as variable %}.
"""

from django import template
from django.urls import reverse

register = template.Library()


def _enlace(destino: str) -> str:
    return destino if destino.startswith("/") else reverse(destino)


@register.inclusion_tag("includes/migas.html")
def migas(*pasos):
    *anteriores, actual = pasos
    if len(anteriores) % 2:
        raise template.TemplateSyntaxError("migas: cada paso anterior necesita su texto y su enlace.")
    enlaces = [("Panel", reverse("core:dashboard"))]
    enlaces += [(texto, _enlace(destino)) for texto, destino in zip(anteriores[::2], anteriores[1::2])]
    return {"enlaces": enlaces, "actual": actual}
