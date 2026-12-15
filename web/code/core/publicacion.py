"""Arma el texto de una publicación para redes (#39).

Facebook e Instagram no aceptan negrillas con formato, así que se usan las
letras en negrita de Unicode (𝗮𝘀𝗶). Solo van en el encabezado: los lectores de
pantalla las leen mal y no conviene usarlas en párrafos enteros.

TikTok y YouTube ponen el título en negrilla por su cuenta, así que el título
se entrega aparte y sin negrillas.
"""

import re
import unicodedata
from dataclasses import dataclass

from core.templatetags.whatsapp_filters import whatsapp_link
from django.utils.dateformat import format as formatear_fecha

# Los hashtags van sin tildes: Facebook y TikTok los cortan en la letra con tilde.
HASHTAG_FUNDACION = "#happypawspillaro"
HASHTAGS_REGION = ("#Tungurahua", "#Ecuador")
# TikTok acepta hasta 5 hashtags; si sobran, se quitan los del final.
MAX_HASHTAGS = 5

EMOJI_ESPECIE = {"perro": "🐕", "gato": "🐈"}

_DESPLAZAMIENTOS = (
    ("A", "Z", 0x1D5D4),  # 𝗔
    ("a", "z", 0x1D5EE),  # 𝗮
    ("0", "9", 0x1D7EC),  # 𝟬
)


@dataclass(frozen=True)
class Publicacion:
    titulo: str
    texto: str
    # True cuando el texto trae partes [entre corchetes] que hay que completar.
    borrador: bool = False


def _letra_negrita(letra: str) -> str:
    for inicio, fin, base in _DESPLAZAMIENTOS:
        if inicio <= letra <= fin:
            return chr(base + ord(letra) - ord(inicio))
    return letra


def _quitar_tildes(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def negrita(texto: str, tildes: bool = False) -> str:
    """Pasa el texto a negrita de Unicode.

    Por defecto quita las tildes: en negrita van como marcas combinadas y en
    los celulares Facebook las muestra separadas de la letra. Con
    `tildes=True` se conservan, por si algún día se ven bien.
    """
    texto = unicodedata.normalize("NFD", texto) if tildes else _quitar_tildes(texto)
    return "".join(_letra_negrita(c) for c in texto)


def _hashtag(texto: str) -> str:
    """'San Miguelito' -> '#SanMiguelito'; '' -> ''."""
    palabras = re.findall(r"[A-Za-z0-9]+", _quitar_tildes(texto or ""))
    return "#" + "".join(p[:1].upper() + p[1:] for p in palabras) if palabras else ""


def _hashtags(objeto, *propios: str) -> str:
    todos = (
        *propios,
        HASHTAG_FUNDACION,
        _hashtag(objeto.get_canton_display()),
        _hashtag(objeto.get_parroquia_display()),
        *HASHTAGS_REGION,
    )
    unicos = list(dict.fromkeys(h for h in todos if h))
    return " ".join(unicos[:MAX_HASHTAGS])


def _fecha(valor) -> str:
    return formatear_fecha(valor, r"j \d\e F \d\e Y")


def _dato(emoji: str, valor: str) -> str | None:
    valor = (valor or "").strip()
    return f"{emoji}: {valor}" if valor else None


def _unir(*bloques) -> str:
    """Une bloques con una línea en blanco; cada bloque puede ser texto o lista de líneas."""
    partes = []
    for bloque in bloques:
        if isinstance(bloque, (list, tuple)):
            bloque = "\n".join(linea for linea in bloque if linea)
        bloque = (bloque or "").strip()
        if bloque:
            partes.append(bloque)
    return "\n\n".join(partes)


def _emojis(principal: str, especie: str) -> str:
    """Como máximo dos emojis a la izquierda del encabezado."""
    return principal + EMOJI_ESPECIE.get(especie, "")


def texto_reporte(reporte, url: str) -> Publicacion:
    from reports.models import TipoReporte

    encabezados = {
        TipoReporte.PERDIDO: ("🚨", "MASCOTA PERDIDA", "Si la has visto, avísanos. ¡Compartir también ayuda! 🙏"),
        TipoReporte.ENCONTRADO: ("⚠️", "MASCOTA ENCONTRADA", "¿Es tu mascota o sabes de quién es? Escríbenos 🙏"),
        TipoReporte.MALTRATO: ("📢", "MALTRATO O ABANDONO", "Si tienes información, escríbenos."),
    }
    hashtags = {
        TipoReporte.PERDIDO: "#perdido",
        TipoReporte.ENCONTRADO: "#encontrado",
        TipoReporte.MALTRATO: "#noalmaltratoanimal",
    }
    emoji, titulo, llamado = encabezados.get(reporte.tipo, ("🐾", reporte.get_tipo_display().upper(), ""))
    emojis = _emojis(emoji, reporte.especie)

    # El contacto se publica solo mientras también se ve en la página del reporte,
    # y nunca en maltrato, para no exponer a quien denuncia.
    publicar_contacto = reporte.permite_avistamientos and reporte.contacto_visible
    whatsapp = whatsapp_link(reporte.contacto_reportante) if publicar_contacto else None

    fecha = _fecha(reporte.fecha_avistamiento)
    if reporte.hora_aproximada:
        fecha += f", {reporte.hora_aproximada:%H:%M} aprox."
    animal = " · ".join(
        valor
        for valor in (reporte.get_especie_display(), reporte.get_sexo_display())
        if valor and valor != "Desconocido"
    )

    texto = _unir(
        [f"{emojis} {negrita(titulo)}", whatsapp and f"📲 {whatsapp}"],
        reporte.titulo,
        [
            _dato("📍", reporte.ubicacion_completa),
            _dato("📅", fecha),
            _dato("🐾", animal),
            _dato("🔎", reporte.senales_distinguibles),
        ],
        reporte.descripcion,
        llamado,
        f"🔗 Más información: {url}",
        _hashtags(reporte, hashtags.get(reporte.tipo, "")),
    )
    return Publicacion(titulo=f"{emojis} {titulo}: {reporte.titulo}", texto=texto)


def texto_animal(animal, url: str) -> Publicacion:
    from animals.models import EstadoAnimal

    hembra = animal.sexo == "hembra"
    nombre = animal.nombre
    especie = animal.especie
    descripcion = animal.descripcion
    borrador = False
    if animal.en_adopcion:
        emojis, titulo = _emojis("🏡", especie), "EN ADOPCIÓN"
        presentacion = f"{negrita(nombre)} busca un hogar que {'la' if hembra else 'lo'} quiera para siempre 🧡"
        llamado = f"📝 Llena la solicitud de adopción aquí: {url}"
        propios = ("#AdoptaNoCompres",)
    elif animal.estado == EstadoAnimal.ADOPTADO:
        # Ya no hace falta difundirlo: queda como borrador para contar su historia.
        emojis, titulo = _emojis("🧡", especie), f"{nombre.upper()} YA TIENE HOGAR"
        presentacion = f"[Cuenta cómo le va a {nombre} con su nueva familia]"
        descripcion = "[Agradece a quienes ayudaron en su rescate y adopción]"
        llamado = f"🔗 Conoce su historia: {url}"
        propios = ("#AdoptaNoCompres",)
        borrador = True
    else:
        emojis, titulo = _emojis("🐾", especie), f"CONOCE A {nombre.upper()}"
        presentacion = f"Estado: {animal.get_estado_display().lower()}."
        llamado = f"🔗 Conoce su historia: {url}"
        propios = ()

    perfil = " · ".join(
        valor
        for valor in (
            animal.get_especie_display(),
            animal.get_sexo_display() if animal.sexo != "desconocido" else "",
            animal.get_tamano_display(),
            animal.edad_aprox,
        )
        if valor
    )
    esterilizado = ("Esterilizada" if hembra else "Esterilizado") + " ✅" if animal.esterilizado else ""
    texto = _unir(
        f"{emojis} {negrita(titulo)}",
        presentacion,
        [
            _dato("🐾", perfil),
            _dato("💉", esterilizado),
            _dato("📍", animal.ubicacion_completa),
        ],
        descripcion,
        llamado,
        _hashtags(animal, *propios),
    )
    # En los otros casos el nombre ya va en el encabezado.
    titulo_plano = f"{emojis} {titulo}: {nombre}" if animal.en_adopcion else f"{emojis} {titulo}"
    return Publicacion(titulo=titulo_plano, texto=texto, borrador=borrador)
