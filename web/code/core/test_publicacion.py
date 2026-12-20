from datetime import date, time, timedelta

from accounts.models import User
from animals.models import EstadoAnimal
from animals.tests import crear_animal
from constants import DIAS_CONTACTO_VISIBLE
from core.publicacion import (
    HASHTAG_FUNDACION,
    MAX_HASHTAGS,
    negrita,
    texto_animal,
    texto_reporte,
)
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from reports.models import TipoReporte
from reports.tests import crear_reporte

URL = "https://happypawspillaro.org/x/"


class NegritaTests(TestCase):
    def test_letras_y_numeros(self):
        self.assertEqual(negrita("Ab 9"), "𝗔𝗯 𝟵")

    def test_quita_tildes_por_defecto(self):
        # Facebook muestra mal las tildes en negrita en los celulares.
        self.assertEqual(negrita("Ubicación"), negrita("Ubicacion"))

    def test_conserva_tildes_y_enie(self):
        # Se ve con tilde y, al quitar las marcas, queda la misma palabra.
        resultado = negrita("Señales: Ubicación", tildes=True)
        self.assertIn("̃", resultado)
        self.assertIn("́", resultado)
        self.assertNotIn("n", resultado)


class TextoReporteTests(TestCase):
    def test_perdido_lleva_encabezado_datos_y_hashtags(self):
        reporte = crear_reporte(
            fecha_avistamiento=date(2026, 10, 12),
            hora_aproximada=time(18, 30),
            especie="perro",
            sexo="macho",
            senales_distinguibles="Collar rojo",
        )
        texto = texto_reporte(reporte, URL).texto
        self.assertTrue(texto.startswith("🚨🐕 " + negrita("MASCOTA PERDIDA") + "\n"))
        self.assertIn("Se perdió Toby", texto)
        self.assertIn("12 de octubre de 2026, 18:30 aprox.", texto)
        self.assertIn("🐾: Perro · Macho", texto)
        self.assertIn("🔎: Collar rojo", texto)
        self.assertIn(URL, texto)
        self.assertTrue(texto.endswith("#perdido #happypawspillaro #Pillaro #MarcosEspinel #Tungurahua"))

    def test_titulo_sin_negrillas_para_tiktok(self):
        publicacion = texto_reporte(crear_reporte(tipo=TipoReporte.ENCONTRADO, especie="gato"), URL)
        self.assertEqual(publicacion.titulo, "⚠️🐈 MASCOTA ENCONTRADA: Se perdió Toby")

    def test_hashtags_sin_tildes_y_maximo_cinco(self):
        for tipo in TipoReporte.values:
            with self.subTest(tipo=tipo):
                hashtags = texto_reporte(crear_reporte(tipo=tipo), URL).texto.split("\n")[-1].split()
                self.assertLessEqual(len(hashtags), MAX_HASHTAGS)
                self.assertIn(HASHTAG_FUNDACION, hashtags)
                self.assertTrue(all(h.isascii() and h.startswith("#") for h in hashtags))

    def test_whatsapp_del_reportante(self):
        texto = texto_reporte(crear_reporte(contacto_reportante="099 123 4567"), URL).texto
        self.assertEqual(texto.split("\n")[1], "📲 https://wa.me/593991234567")

    def test_sin_whatsapp_en_maltrato(self):
        reporte = crear_reporte(tipo=TipoReporte.MALTRATO, contacto_reportante="0991234567")
        self.assertNotIn("wa.me", texto_reporte(reporte, URL).texto)

    def test_sin_whatsapp_si_el_contacto_ya_no_es_visible(self):
        reporte = crear_reporte(contacto_reportante="0991234567")
        reporte.creado = timezone.now() - timedelta(days=DIAS_CONTACTO_VISIBLE + 1)
        self.assertNotIn("wa.me", texto_reporte(reporte, URL).texto)

    def test_no_incluye_datos_del_reportante(self):
        texto = texto_reporte(crear_reporte(), URL).texto
        self.assertNotIn("ana@example.com", texto)
        self.assertNotIn("Ana", texto)

    def test_omite_datos_vacios(self):
        texto = texto_reporte(crear_reporte(senales_distinguibles="", sexo="desconocido"), URL).texto
        self.assertNotIn("🔎", texto)
        self.assertNotIn("Desconocido", texto)
        self.assertNotIn("\n\n\n", texto)

    def test_cada_tipo_tiene_encabezado_propio(self):
        encabezados = {texto_reporte(crear_reporte(tipo=tipo), URL).texto.split("\n")[0] for tipo in TipoReporte.values}
        self.assertEqual(len(encabezados), len(TipoReporte.values))


class TextoAnimalTests(TestCase):
    def test_en_adopcion(self):
        animal = crear_animal(nombre="Luna", esterilizado=True, edad_aprox="2 años")
        publicacion = texto_animal(animal, URL)
        texto = publicacion.texto
        self.assertTrue(texto.startswith("🏡🐕 " + negrita("EN ADOPCION")))
        self.assertIn(negrita("Luna") + " busca un hogar", texto)
        self.assertIn("🐾: Perro · Macho · Mediano · 2 años", texto)
        self.assertIn("💉: Esterilizado ✅", texto)
        self.assertIn("#AdoptaNoCompres", texto)
        self.assertNotIn("#Adopcion", texto)
        self.assertEqual(publicacion.titulo, "🏡🐕 EN ADOPCIÓN: Luna")
        self.assertFalse(publicacion.borrador)

    def test_concuerda_con_hembras(self):
        texto = texto_animal(crear_animal(nombre="Luna", sexo="hembra", esterilizado=True), URL).texto
        self.assertIn("que la quiera", texto)
        self.assertIn("💉: Esterilizada ✅", texto)

    def test_sin_esterilizar_no_muestra_la_linea(self):
        texto = texto_animal(crear_animal(esterilizado=False), URL).texto
        self.assertNotIn("💉", texto)

    def test_no_en_adopcion(self):
        texto = texto_animal(crear_animal(nombre="Bruce", estado=EstadoAnimal.EN_TRATAMIENTO), URL).texto
        self.assertIn(negrita("CONOCE A BRUCE"), texto)
        self.assertIn("Estado: en tratamiento.", texto)
        self.assertNotIn("#AdoptaNoCompres", texto)

    def test_adoptado_es_un_borrador_sin_estado_ni_descripcion(self):
        animal = crear_animal(nombre="Bruce", estado=EstadoAnimal.ADOPTADO, descripcion="Llegó con una pata herida")
        publicacion = texto_animal(animal, URL)
        self.assertTrue(publicacion.borrador)
        self.assertIn(negrita("BRUCE YA TIENE HOGAR"), publicacion.texto)
        self.assertIn("[Cuenta cómo le va a Bruce", publicacion.texto)
        self.assertNotIn("Estado:", publicacion.texto)
        self.assertNotIn("pata herida", publicacion.texto)
        self.assertEqual(publicacion.titulo, "🧡🐕 BRUCE YA TIENE HOGAR")

    def test_no_incluye_datos_del_tutor(self):
        texto = texto_animal(crear_animal(tutor_nombre="Pedro", tutor_contacto="0991234567"), URL).texto
        self.assertNotIn("Pedro", texto)
        self.assertNotIn("0991234567", texto)


class PublicacionVistasTests(TestCase):
    def setUp(self):
        self.reporte = crear_reporte()
        self.animal = crear_animal()
        self.urls = [
            reverse("reports:publicacion", args=[self.reporte.pk]),
            reverse("animals:publicacion", args=[self.animal.pk]),
        ]

    def test_solo_staff(self):
        User.objects.create_user(username="user", password="x")
        self.client.login(username="user", password="x")
        for url in self.urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)

    def test_staff_ve_el_texto(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        resp = self.client.get(self.urls[0])
        self.assertContains(resp, "http://testserver" + self.reporte.get_absolute_url())
        self.assertContains(resp, 'name="robots" content="noindex')
        resp = self.client.get(self.urls[1])
        self.assertContains(resp, "http://testserver" + reverse("adoptions:apply", args=[self.animal.pk]))

    def test_boton_en_paginas_de_staff(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        self.assertContains(self.client.get(self.reporte.get_absolute_url()), self.urls[0])
        self.assertContains(self.client.get(reverse("animals:manage_detail", args=[self.animal.pk])), self.urls[1])
        self.assertContains(self.client.get(self.animal.get_absolute_url()), self.urls[1])

    def test_boton_oculto_al_publico(self):
        self.assertNotContains(self.client.get(self.reporte.get_absolute_url()), self.urls[0])
        self.assertNotContains(self.client.get(self.animal.get_absolute_url()), self.urls[1])
