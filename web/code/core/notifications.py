"""Avisos por correo compartidos entre las apps."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

logger = logging.getLogger(__name__)


def enviar_aviso(asunto, cuerpo, destinatarios):
    """Envía un aviso por correo.

    Un problema de correo nunca debe romper el envío del usuario, pero queda
    registrado en el log para que no se pierda en silencio (#126).
    """
    if not destinatarios:
        return
    # Una sola línea: un salto de línea en el asunto haría fallar el envío.
    asunto = " ".join(asunto.split())
    try:
        send_mail(asunto, cuerpo, settings.DEFAULT_FROM_EMAIL, destinatarios)
    except OSError:  # incluye smtplib.SMTPException y los fallos de conexión
        logger.exception("No se pudo enviar el aviso «%s»", asunto)


def avisar_fundacion(request, asunto, detalle, nombre_url, pk):
    """Avisa a la fundación de que entró algo que debe revisar en el panel.

    El correo solo enlaza al panel: no copia datos personales de quien envía.
    """
    if not settings.FOUNDATION_EMAIL:
        return
    url = request.build_absolute_uri(reverse(nombre_url, args=[pk]))
    cuerpo = f"Hola,\n\n{detalle}\n\nRevísalo aquí: {url}\n\n— Happy Paws Píllaro"
    enviar_aviso(asunto, cuerpo, [settings.FOUNDATION_EMAIL])
