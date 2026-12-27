"""Pruebas de la configuración de correo y de los avisos a la fundación (#126)."""

from unittest import mock

from django.conf import settings
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory, SimpleTestCase, override_settings

from happypaws.correo import ajustes_correo

from .notifications import avisar_fundacion, enviar_aviso


class AjustesCorreoTests(SimpleTestCase):
    def test_consolemail_usa_el_backend_de_consola(self):
        self.assertEqual(
            ajustes_correo("consolemail://"),
            {"EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend"},
        )

    def test_smtp_de_gmail_con_tls(self):
        ajustes = ajustes_correo("smtp://fundacion@gmail.com:abcd%20efgh@smtp.gmail.com:587/?tls=True")
        self.assertEqual(ajustes["EMAIL_BACKEND"], "django.core.mail.backends.smtp.EmailBackend")
        self.assertEqual(ajustes["EMAIL_HOST"], "smtp.gmail.com")
        self.assertEqual(ajustes["EMAIL_PORT"], 587)
        self.assertEqual(ajustes["EMAIL_HOST_USER"], "fundacion@gmail.com")
        self.assertEqual(ajustes["EMAIL_HOST_PASSWORD"], "abcd efgh")
        self.assertTrue(ajustes["EMAIL_USE_TLS"])
        self.assertFalse(ajustes["EMAIL_USE_SSL"])

    def test_smtp_con_ssl(self):
        ajustes = ajustes_correo("smtp://u:c@smtp.example.com:465/?ssl=True")
        self.assertTrue(ajustes["EMAIL_USE_SSL"])
        self.assertFalse(ajustes["EMAIL_USE_TLS"])

    def test_url_desconocida_falla_al_arrancar(self):
        for url in ("", "smtp://", "gmail://usuario:clave@smtp.gmail.com"):
            with self.subTest(url=url), self.assertRaises(ImproperlyConfigured):
                ajustes_correo(url)

    def test_los_errores_500_van_a_los_admins(self):
        self.assertIn("mail_admins", settings.LOGGING["loggers"]["django"]["handlers"])


@override_settings(FOUNDATION_EMAIL="fundacion@example.com")
class AvisosTests(SimpleTestCase):
    def setUp(self):
        self.request = RequestFactory().get("/")

    def test_aviso_a_la_fundacion_enlaza_al_panel(self):
        avisar_fundacion(self.request, "Nuevo reporte", "Entró un reporte.", "reports:detail", 7)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["fundacion@example.com"])
        self.assertIn("http://testserver/reportes/7/", mail.outbox[0].body)

    @override_settings(FOUNDATION_EMAIL="")
    def test_sin_correo_de_fundacion_no_envia(self):
        avisar_fundacion(self.request, "Nuevo reporte", "Entró un reporte.", "reports:detail", 7)
        self.assertEqual(mail.outbox, [])

    def test_asunto_con_salto_de_linea_se_envia_en_una_linea(self):
        enviar_aviso("Nuevo reporte:\n«Toby»", "cuerpo", ["fundacion@example.com"])
        self.assertEqual(mail.outbox[0].subject, "Nuevo reporte: «Toby»")

    def test_fallo_de_correo_no_rompe_y_queda_en_el_log(self):
        with mock.patch("core.notifications.send_mail", side_effect=OSError("sin conexión")):
            with self.assertLogs("core.notifications", level="ERROR") as registro:
                enviar_aviso("Asunto", "cuerpo", ["fundacion@example.com"])
        self.assertIn("No se pudo enviar el aviso", registro.output[0])
