"""Interpreta ``EMAIL_URL`` para los ajustes de correo de Django (#126)."""

from urllib.parse import parse_qs, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

_VERDADERO = {"1", "true", "yes", "on"}


def ajustes_correo(url: str) -> dict:
    """Convierte una URL de correo en los ajustes ``EMAIL_*`` de Django.

    Admite ``consolemail://`` (imprime los correos, para desarrollo) y
    ``smtp://usuario:clave@servidor:puerto/?tls=True`` (o ``?ssl=True``).
    """
    partes = urlsplit(url)
    if partes.scheme == "consolemail":
        return {"EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend"}
    if partes.scheme != "smtp" or not partes.hostname:
        # Fallar al arrancar es mejor que perder correos en silencio.
        raise ImproperlyConfigured("EMAIL_URL debe ser consolemail:// o smtp://usuario:clave@servidor:puerto/?tls=True")
    opciones = {clave: valores[-1].lower() in _VERDADERO for clave, valores in parse_qs(partes.query).items()}
    return {
        "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "EMAIL_HOST": partes.hostname,
        "EMAIL_PORT": partes.port or 25,
        "EMAIL_HOST_USER": unquote(partes.username or ""),
        "EMAIL_HOST_PASSWORD": unquote(partes.password or ""),
        "EMAIL_USE_TLS": opciones.get("tls", False),
        "EMAIL_USE_SSL": opciones.get("ssl", False),
    }
