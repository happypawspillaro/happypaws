import shutil
import tempfile
from datetime import date, timedelta

from accounts.models import User
from constants import (
    MAX_FOTOS,
    MAX_IMAGEN_BYTES,
    N_MAXIMO_OBJETOS_POR_PAGINA,
    MAX_IMAGEN_MiB,
)
from core.tests_common.mixins import (
    BotonCompartirTestMixin,
    PaginacionTestMixin,
    TamanoMaximoImagenesMixin,
    UbicacionCompletaTestMixin,
)
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .forms import ReportForm, ReportPhotoForm, SightingForm
from .models import (
    EstadoReporte,
    Report,
    ReportComment,
    ReportSighting,
    TipoReporte,
)


def _datos_reporte_validos(**kwargs):
    datos = dict(
        tipo=TipoReporte.PERDIDO,
        titulo="Se perdió Toby",
        descripcion="Perro café, collar rojo.",
        barrio="Centro",
        parroquia="LM",
        canton="PI",
        fecha_avistamiento=date.today().isoformat(),
        nombre_reportante="Ana",
        contacto_reportante="ana@example.com",
        acepta_privacidad=True,
    )
    datos.update(kwargs)
    return datos


def _datos_avistamiento_validos(**kwargs):
    datos = {
        "nombre": "Pedro",
        "contacto": "0991112233",
        "barrio": "Av. Bolívar",
        "parroquia": "LM",
        "canton": "PI",
        "fecha": date.today().isoformat(),
        "descripcion": "Iba hacia el sur.",
        "website": "",
        "acepta_privacidad": True,
    }
    datos.update(kwargs)
    return datos


def crear_reporte(**kwargs):
    defaults = dict(
        tipo=TipoReporte.PERDIDO,
        titulo="Se perdió Toby",
        descripcion="Perro café, collar rojo.",
        barrio="Centro",
        parroquia="ME",
        canton="PI",
        fecha_avistamiento=date.today(),
        nombre_reportante="Ana",
        contacto_reportante="ana@example.com",
        aprobado=True,
    )
    defaults.update(kwargs)
    return Report.objects.create(**defaults)


class ReportTests(
    UbicacionCompletaTestMixin,
    BotonCompartirTestMixin,
    TestCase,
):
    DETAIL_VIEW = "reports:detail"
    model = Report

    def setUp(self):
        crear_reporte()

    def crear_instancia(self, canton, parroquia, barrio) -> Report:
        return crear_reporte(tipo=TipoReporte.PERDIDO, barrio=barrio, parroquia=parroquia, canton=canton)


class ReportPhotoSizeTests(TamanoMaximoImagenesMixin, TestCase):
    FORM_CASES = (
        (ReportPhotoForm, "imagen", {}),
        (SightingForm, "foto", _datos_avistamiento_validos()),
    )

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        media_settings = override_settings(MEDIA_ROOT=self.media)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

    def test_permite_hasta_el_maximo_de_fotos(self):
        fotos = [self.crear_imagen_simulada(1024) for _ in range(MAX_FOTOS)]
        datos = _datos_reporte_validos()
        datos["fotos"] = fotos
        respuesta = self.client.post(
            reverse("reports:create"),
            datos,
        )

        self.assertEqual(respuesta.status_code, 302)
        reporte = Report.objects.get(titulo="Se perdió Toby")
        self.assertEqual(reporte.fotos.count(), MAX_FOTOS)

    def test_exceder_maximo_muestra_alerta_y_no_guarda_reporte(self):
        fotos = [self.crear_imagen_simulada(1024) for _ in range(MAX_FOTOS + 1)]
        datos = _datos_reporte_validos()
        datos["fotos"] = fotos
        respuesta = self.client.post(
            reverse("reports:create"),
            datos,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, f"Sólo puedes subir hasta {MAX_FOTOS} fotos.")
        self.assertContains(respuesta, 'role="alert"')
        self.assertFalse(Report.objects.exists())

    def test_foto_superior_al_limite_muestra_error_y_no_guarda_reporte(self):
        datos = _datos_reporte_validos()
        datos["fotos"] = [self.crear_imagen_simulada(MAX_IMAGEN_BYTES + 1)]

        respuesta = self.client.post(reverse("reports:create"), datos)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta,
            f"El tamaño de la imagen a subir no debe exceder de {MAX_IMAGEN_MiB} MiB.",
        )
        self.assertContains(respuesta, 'role="alert"')
        self.assertFalse(Report.objects.exists())


class CommentTests(TestCase):
    def setUp(self):
        self.reporte = crear_reporte()
        self.url = reverse("reports:add_comment", args=[self.reporte.pk])

    def test_cualquiera_puede_comentar(self):
        resp = self.client.post(
            self.url,
            {
                "nombre": "Luis",
                "contacto": "",
                "mensaje": "Lo vi cerca del parque.",
                "website": "",
                "acepta_privacidad": True,
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.reporte.comentarios.count(), 1)

    def test_get_redirige_al_detalle_sin_crear_comentario(self):
        response = self.client.get(self.url)

        self.assertRedirects(response, self.reporte.get_absolute_url())
        self.assertFalse(self.reporte.comentarios.exists())

    def test_honeypot_bloquea_spam(self):
        resp = self.client.post(
            self.url,
            {"nombre": "Bot", "mensaje": "spam", "website": "http://spam.com"},
        )
        self.assertEqual(resp.status_code, 200)  # re-render con error
        self.assertEqual(self.reporte.comentarios.count(), 0)

    def test_comentario_oculto_no_se_muestra_al_publico(self):
        ReportComment.objects.create(reporte=self.reporte, nombre="X", mensaje="visible")
        ReportComment.objects.create(reporte=self.reporte, nombre="Y", mensaje="escondido", oculto=True)
        resp = self.client.get(self.reporte.get_absolute_url())
        self.assertContains(resp, "visible")
        self.assertNotContains(resp, "escondido")

    def test_staff_ve_comentarios_ocultos(self):
        ReportComment.objects.create(reporte=self.reporte, nombre="Y", mensaje="escondido", oculto=True)
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        resp = self.client.get(self.reporte.get_absolute_url())
        self.assertContains(resp, "escondido")


class SightingTests(TestCase):
    def test_avistamiento_en_reporte_perdido(self):
        reporte = crear_reporte(tipo=TipoReporte.PERDIDO)
        resp = self.client.post(
            reverse("reports:add_sighting", args=[reporte.pk]),
            _datos_avistamiento_validos(),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(reporte.avistamientos.count(), 1)

    def test_get_redirige_al_detalle_y_post_invalido_muestra_errores(self):
        reporte = crear_reporte(tipo=TipoReporte.PERDIDO)
        url = reverse("reports:add_sighting", args=[reporte.pk])

        respuesta_get = self.client.get(url)
        self.assertRedirects(respuesta_get, reporte.get_absolute_url())

        respuesta_post = self.client.post(url, {})
        self.assertEqual(respuesta_post.status_code, 200)
        sighting_form = respuesta_post.context["sighting_form"]
        self.assertIn("nombre", sighting_form.errors)
        self.assertEqual(respuesta_post.context["invalid_card_id"], "add-sighting")
        self.assertContains(respuesta_post, "Revisa el formulario: no pudimos registrar el avistamiento.")
        self.assertContains(respuesta_post, str(sighting_form.errors["nombre"][0]))
        self.assertContains(respuesta_post, 'id="add-sighting" tabindex="-1"')
        self.assertContains(respuesta_post, "getElementById")
        self.assertContains(respuesta_post, "scrollIntoView")
        self.assertFalse(reporte.avistamientos.exists())

    def test_maltrato_no_admite_avistamientos(self):
        reporte = crear_reporte(tipo=TipoReporte.MALTRATO)
        self.assertFalse(reporte.permite_avistamientos)
        resp = self.client.post(
            reverse("reports:add_sighting", args=[reporte.pk]),
            {"nombre": "X", "barrio": "y", "fecha": date.today().isoformat(), "website": ""},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(reporte.avistamientos.count(), 0)


def test_sugiere_avistamiento_en_area(self):
    """Verificar que los valores iniciales de cantón y parroquia coincidan con el reporte o estén vacíos."""

    # Casos de prueba con reporte asociado
    casos_con_reporte = [
        ("PI", "SM", "Yacupamba"),
        ("PA", "LA", None),
    ]

    for canton, parroquia, barrio in casos_con_reporte:
        with self.subTest(canton=canton, parroquia=parroquia, barrio=barrio):
            reporte = crear_reporte(tipo=TipoReporte.PERDIDO, barrio=barrio, parroquia=parroquia, canton=canton)
            forma_avistamiento = SightingForm(parroquia_base=reporte.parroquia, canton_base=reporte.canton)

            self.assertEqual(forma_avistamiento.initial.get("canton"), canton)
            self.assertEqual(forma_avistamiento.initial.get("parroquia"), parroquia)

    # Caso de un formulario vacío (sin datos base del reporte)
    forma_vacia = SightingForm()

    self.assertIsNone(forma_vacia.initial.get("canton"))
    self.assertIsNone(forma_vacia.initial.get("parroquia"))


class ModerationTests(TestCase):
    def setUp(self):
        self.reporte = crear_reporte()
        self.sighting = ReportSighting.objects.create(
            reporte=self.reporte, nombre="P", barrio="x", parroquia="BM", canton="PI", fecha=date.today()
        )
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")

    def test_confirmar_avistamiento(self):
        url = reverse("reports:confirm_sighting", args=[self.sighting.pk])
        self.assertRedirects(self.client.get(url), f"{self.reporte.get_absolute_url()}#avistamientos")
        self.sighting.refresh_from_db()
        self.assertFalse(self.sighting.confirmado)

        self.client.post(url)
        self.sighting.refresh_from_db()
        self.assertTrue(self.sighting.confirmado)
        self.client.post(url)
        self.sighting.refresh_from_db()
        self.assertFalse(self.sighting.confirmado)

    def test_ocultar_avistamiento(self):
        url = reverse("reports:toggle_sighting", args=[self.sighting.pk])
        self.assertRedirects(self.client.get(url), f"{self.reporte.get_absolute_url()}#avistamientos")
        self.sighting.refresh_from_db()
        self.assertFalse(self.sighting.oculto)

        self.client.post(url)
        self.sighting.refresh_from_db()
        self.assertTrue(self.sighting.oculto)
        self.client.post(url)
        self.sighting.refresh_from_db()
        self.assertFalse(self.sighting.oculto)

    def test_comentario_se_oculta_y_se_elimina_solo_en_post(self):
        comentario = ReportComment.objects.create(reporte=self.reporte, nombre="Luis", mensaje="Pista")
        url_toggle = reverse("reports:toggle_comment", args=[comentario.pk])
        url_delete = reverse("reports:delete_comment", args=[comentario.pk])
        destino = f"{self.reporte.get_absolute_url()}#comentarios"

        self.assertRedirects(self.client.get(url_toggle), destino)
        self.assertRedirects(self.client.get(url_delete), destino)
        comentario.refresh_from_db()
        self.assertFalse(comentario.oculto)
        self.assertTrue(ReportComment.objects.filter(pk=comentario.pk).exists())

        self.client.post(url_toggle)
        comentario.refresh_from_db()
        self.assertTrue(comentario.oculto)
        self.client.post(url_toggle)
        comentario.refresh_from_db()
        self.assertFalse(comentario.oculto)

        self.assertRedirects(self.client.post(url_delete), destino)
        self.assertFalse(ReportComment.objects.filter(pk=comentario.pk).exists())

    def test_avistamiento_se_elimina_solo_en_post(self):
        url = reverse("reports:delete_sighting", args=[self.sighting.pk])
        destino = f"{self.reporte.get_absolute_url()}#avistamientos"

        self.assertRedirects(self.client.get(url), destino)
        self.assertTrue(ReportSighting.objects.filter(pk=self.sighting.pk).exists())
        self.assertRedirects(self.client.post(url), destino)
        self.assertFalse(ReportSighting.objects.filter(pk=self.sighting.pk).exists())

    def test_moderacion_requiere_staff(self):
        self.client.logout()
        resp = self.client.post(reverse("reports:confirm_sighting", args=[self.sighting.pk]))
        self.assertEqual(resp.status_code, 302)  # redirige al login
        self.sighting.refresh_from_db()
        self.assertFalse(self.sighting.confirmado)


class ApprovalTests(TestCase):
    """Moderación anti-spam: solo los reportes aprobados son públicos."""

    def setUp(self):
        self.pendiente = crear_reporte(titulo="Pendiente de revisión", aprobado=False)
        self.publicado = crear_reporte(titulo="Ya publicado", aprobado=True)
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")

    def test_lista_publica_solo_muestra_aprobados(self):
        resp = self.client.get(reverse("reports:list"))
        self.assertContains(resp, "Ya publicado")
        self.assertNotContains(resp, "Pendiente de revisión")

    def test_detalle_pendiente_da_404_al_publico(self):
        self.client.logout()
        resp = self.client.get(self.pendiente.get_absolute_url())
        self.assertEqual(resp.status_code, 404)

    def test_staff_ve_detalle_pendiente(self):
        resp = self.client.get(self.pendiente.get_absolute_url())
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "Compartir este reporte")
        self.assertNotContains(resp, "social-share-buttons")

    def test_aprobar_requiere_staff(self):
        self.client.logout()
        resp = self.client.post(reverse("reports:toggle_approval", args=[self.pendiente.pk]))
        self.assertEqual(resp.status_code, 302)  # redirige al login
        self.pendiente.refresh_from_db()
        self.assertFalse(self.pendiente.aprobado)

    def test_staff_aprueba_y_se_vuelve_publico(self):
        self.client.post(reverse("reports:toggle_approval", args=[self.pendiente.pk]))
        self.pendiente.refresh_from_db()
        self.assertTrue(self.pendiente.aprobado)
        self.client.logout()
        self.assertContains(self.client.get(reverse("reports:list")), "Pendiente de revisión")

    def test_lista_staff_filtra_reportes_pendientes(self):
        respuesta = self.client.get(reverse("reports:manage_list"), {"aprobacion": "pendiente"})

        self.assertEqual(respuesta.context["aprobacion_sel"], "pendiente")
        self.assertEqual(list(respuesta.context["reportes"]), [self.pendiente])
        self.assertEqual(respuesta.context["pendientes"], 1)

    def test_toggle_approval_admite_volver_al_detalle(self):
        url = reverse("reports:toggle_approval", args=[self.publicado.pk])
        detalle = reverse("reports:detail", args=[self.publicado.pk])

        self.assertRedirects(self.client.get(url), reverse("reports:manage_list"))
        self.publicado.refresh_from_db()
        self.assertTrue(self.publicado.aprobado)

        self.assertRedirects(self.client.post(url, {"next": "detail"}), detalle)
        self.publicado.refresh_from_db()
        self.assertFalse(self.publicado.aprobado)

    def test_toggle_status_cambia_el_estado_en_ambos_sentidos(self):
        url = reverse("reports:toggle_status", args=[self.publicado.pk])
        detalle = reverse("reports:detail", args=[self.publicado.pk])

        self.assertRedirects(self.client.get(url), detalle)
        self.publicado.refresh_from_db()
        self.assertEqual(self.publicado.estado, EstadoReporte.ABIERTO)

        self.client.post(url)
        self.publicado.refresh_from_db()
        self.assertEqual(self.publicado.estado, EstadoReporte.RESUELTO)
        self.client.post(url)
        self.publicado.refresh_from_db()
        self.assertEqual(self.publicado.estado, EstadoReporte.ABIERTO)

    def test_reporte_creado_queda_pendiente(self):
        resp = self.client.post(reverse("reports:create"), _datos_reporte_validos())
        self.assertEqual(resp.status_code, 302)
        nuevo = Report.objects.get(titulo="Se perdió Toby")
        self.assertFalse(nuevo.aprobado)

    def test_reportante_publico_anonimo(self):
        anon = crear_reporte(nombre_reportante="")
        self.assertEqual(anon.reportante_publico, "Anónimo")


class CrearReporteTests(TestCase):
    """El menú "Reportar un caso" abre el formulario con el tipo elegido (#57)."""

    def test_tipo_preseleccionado_desde_el_menu(self):
        resp = self.client.get(reverse("reports:create"), {"tipo": TipoReporte.MALTRATO})
        self.assertEqual(resp.context["form"]["tipo"].value(), TipoReporte.MALTRATO)

    def test_tipo_invalido_se_ignora(self):
        resp = self.client.get(reverse("reports:create"), {"tipo": "inventado"})
        self.assertIsNone(resp.context["form"]["tipo"].value())


class ContactoVisibleTests(TestCase):
    """El contacto del reportante se oculta al público tras 30 días (issue #34)."""

    def _envejecer(self, reporte, dias):
        # `creado` usa auto_now_add, que ignora el valor al crear: por eso se cambia con update().
        Report.objects.filter(pk=reporte.pk).update(creado=timezone.now() - timedelta(days=dias))
        reporte.refresh_from_db()

    def test_contacto_visible_property_reciente(self):
        reporte = crear_reporte()
        self.assertTrue(reporte.contacto_visible)

    def test_contacto_visible_property_vencido(self):
        reporte = crear_reporte()
        self._envejecer(reporte, dias=31)
        self.assertFalse(reporte.contacto_visible)

    def test_publico_ve_contacto_reciente(self):
        reporte = crear_reporte()
        resp = self.client.get(reporte.get_absolute_url())
        self.assertContains(resp, "ana@example.com")

    def test_publico_no_ve_contacto_vencido(self):
        reporte = crear_reporte()
        self._envejecer(reporte, dias=31)
        resp = self.client.get(reporte.get_absolute_url())
        self.assertNotContains(resp, "ana@example.com")
        self.assertContains(resp, "Contacto oculto")

    def test_publico_no_ve_whatsapp_de_contacto_vencido(self):
        reporte = crear_reporte(contacto_reportante="0991234567")
        self.assertContains(self.client.get(reporte.get_absolute_url()), "wa.me/593991234567")
        self._envejecer(reporte, dias=31)
        resp = self.client.get(reporte.get_absolute_url())
        self.assertNotContains(resp, "991234567")
        self.assertContains(resp, "Contacto oculto")

    def test_publico_no_ve_contacto_de_reporte_resuelto(self):
        reporte = crear_reporte(contacto_reportante="0991234567", estado=EstadoReporte.RESUELTO)
        resp = self.client.get(reporte.get_absolute_url())
        self.assertNotContains(resp, "991234567")
        self.assertContains(resp, "Contacto oculto (reporte resuelto)")

    def test_staff_ve_contacto_de_reporte_resuelto(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        reporte = crear_reporte(contacto_reportante="0991234567", estado=EstadoReporte.RESUELTO)
        self.assertContains(self.client.get(reporte.get_absolute_url()), "wa.me/593991234567")

    def test_publico_no_ve_nombre_ni_contacto_en_maltrato(self):
        reporte = crear_reporte(
            tipo=TipoReporte.MALTRATO, nombre_reportante="Denunciante Pérez", contacto_reportante="0991234567"
        )
        resp = self.client.get(reporte.get_absolute_url())
        self.assertNotContains(resp, "Denunciante Pérez")
        self.assertNotContains(resp, "991234567")
        self.assertContains(resp, "Anónimo")

    def test_staff_ve_nombre_y_contacto_en_maltrato(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        reporte = crear_reporte(
            tipo=TipoReporte.MALTRATO, nombre_reportante="Denunciante Pérez", contacto_reportante="0991234567"
        )
        resp = self.client.get(reporte.get_absolute_url())
        self.assertContains(resp, "Denunciante Pérez")
        self.assertContains(resp, "wa.me/593991234567")

    def test_staff_sigue_viendo_contacto_vencido(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        reporte = crear_reporte()
        self._envejecer(reporte, dias=31)
        resp = self.client.get(reporte.get_absolute_url())
        self.assertContains(resp, "ana@example.com")


class ReportFormValidationTests(TestCase):
    """Valida ubicación y contacto (teléfono o correo) si se proveen."""

    def test_correo_valido_es_aceptado(self):
        form = ReportForm(data=_datos_reporte_validos(contacto_reportante="x@y.com"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_telefono_valido_es_aceptado(self):
        form = ReportForm(data=_datos_reporte_validos(contacto_reportante="099 123 4567"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_contacto_invalido_es_rechazado(self):
        form = ReportForm(data=_datos_reporte_validos(contacto_reportante="no-es-contacto"))
        self.assertFalse(form.is_valid())
        self.assertIn("contacto_reportante", form.errors)

    def test_contacto_vacio_es_valido_anonimo(self):
        form = ReportForm(data=_datos_reporte_validos(nombre_reportante="", contacto_reportante=""))
        self.assertTrue(form.is_valid(), form.errors)

    def test_ubicacion_muy_corta_es_rechazada(self):
        form = ReportForm(data=_datos_reporte_validos(barrio="ab"))
        self.assertFalse(form.is_valid())
        self.assertIn("barrio", form.errors)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    FOUNDATION_EMAIL="fundacion@example.com",
)
class NotificationTests(TestCase):
    def test_comentario_envia_correo_al_reportante_y_fundacion(self):
        reporte = crear_reporte(contacto_reportante="ana@example.com")
        self.client.post(
            reverse("reports:add_comment", args=[reporte.pk]),
            {"nombre": "Luis", "mensaje": "Pista", "website": "", "acepta_privacidad": True},
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("ana@example.com", mail.outbox[0].to)
        self.assertIn("fundacion@example.com", mail.outbox[0].to)

    def test_no_correo_al_reportante_si_dejo_telefono(self):
        reporte = crear_reporte(contacto_reportante="0991234567")
        self.client.post(
            reverse("reports:add_comment", args=[reporte.pk]),
            {"nombre": "Luis", "mensaje": "Pista", "website": "", "acepta_privacidad": True},
        )
        # Solo va a la fundación, no a un "correo" que en realidad es un teléfono.
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["fundacion@example.com"])


# web/code/reports/tests.py
class TestReportesView(PaginacionTestMixin, TestCase):
    """Prueba la paginación y los filtros combinados en las vistas de reportes."""

    N_MAX_PAGINAS = 3
    VIEWS = ["reports:list", "reports:manage_list"]
    model = Report
    context_name = "reportes"
    atributo_busqueda = "titulo"

    def crear_objeto(self, **kwargs):
        """Método puente para usar la función de fábrica con valores por defecto."""
        return crear_reporte(**kwargs)

    def setUp(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        for i in range(N_MAXIMO_OBJETOS_POR_PAGINA * self.N_MAX_PAGINAS):
            crear_reporte(titulo=f"Se perdió animal {i+1}")

    def test_paginacion_con_filtro_tipo(self):
        """Prueba que la paginación funcione correctamente filtrando por tipo."""
        self.assert_paginacion_con_filtro(
            view_name="reports:list",
            param_query=f"tipo={TipoReporte.ENCONTRADO}",
            kwargs_creacion_match={"tipo": TipoReporte.ENCONTRADO},
            kwargs_creacion_no_match={"tipo": TipoReporte.PERDIDO},
            prefijo_nombre="RepTipo",
        )

    def test_paginacion_con_filtro_estado(self):
        """Prueba que la paginación funcione correctamente filtrando por estado."""
        self.assert_paginacion_con_filtro(
            view_name="reports:manage_list",
            param_query="estado=cerrado",
            kwargs_creacion_match={"estado": "cerrado"},
            kwargs_creacion_no_match={"estado": "activo"},
            prefijo_nombre="RepEst",
        )

    def test_paginacion_con_filtro_aprobacion(self):
        """Prueba que la paginación funcione correctamente filtrando por aprobación."""
        self.assert_paginacion_con_filtro(
            view_name="reports:manage_list",
            param_query="aprobacion=aprobado",
            kwargs_creacion_match={"aprobado": True},
            kwargs_creacion_no_match={"aprobado": False},
            prefijo_nombre="RepAprob",
        )
