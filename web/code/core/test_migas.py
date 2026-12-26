from accounts.models import User
from adoptions.models import AdoptionApplication
from animals.tests import crear_animal
from django.template import Context, Template, TemplateSyntaxError
from django.test import TestCase
from django.urls import reverse
from medical_cases.models import MedicalCase
from reports.tests import crear_reporte

MIGA_PANEL = f'<a href="{reverse("core:dashboard")}"><i class="bi bi-speedometer2"'


class MigasTests(TestCase):
    def render(self, argumentos, etiqueta="migas_panel"):
        plantilla = Template("{% load migas %}{% " + etiqueta + " " + argumentos + " %}")
        return plantilla.render(Context({"url": "/x/"}))

    def test_panel_seccion_y_pagina_actual(self):
        html = self.render('"Gestión de animales" "animals:manage_list" "Firulais"')
        self.assertInHTML(f'<a href="{reverse("animals:manage_list")}">Gestión de animales</a>', html)
        self.assertInHTML('<li class="breadcrumb-item active" aria-current="page">Firulais</li>', html)
        self.assertIn(MIGA_PANEL, html)

    def test_acepta_rutas_ya_armadas(self):
        self.assertInHTML('<a href="/x/">Firulais</a>', self.render('"Firulais" url "Eliminar"'))

    def test_migas_sin_panel(self):
        html = self.render('"Animales" "animals:catalog" "Firulais"', etiqueta="migas")
        self.assertInHTML(f'<a href="{reverse("animals:catalog")}">Animales</a>', html)
        self.assertNotIn(reverse("core:dashboard"), html)
        self.assertNotIn("bi-speedometer2", html)

    def test_paso_sin_enlace_es_error(self):
        with self.assertRaises(TemplateSyntaxError):
            self.render('"Gestión de animales" "Firulais"')


class MigasEnGestionTests(TestCase):
    def test_todas_las_paginas_de_gestion_vuelven_al_panel(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        animal = crear_animal()
        caso = MedicalCase.objects.create(titulo="Cirugía", descripcion="...", meta_monto=100, animal=animal)
        solicitud = AdoptionApplication.objects.create(
            animal=animal, nombre_solicitante="Ana", cedula="1700000000", telefono="0990000000"
        )
        urls = [
            reverse("animals:manage_list"),
            reverse("animals:manage_detail", args=[animal.pk]),
            reverse("animals:manage_create"),
            reverse("animals:manage_update", args=[animal.pk]),
            reverse("animals:manage_delete", args=[animal.pk]),
            reverse("medical_cases:manage_list"),
            reverse("medical_cases:manage_create"),
            reverse("medical_cases:manage_update", args=[caso.pk]),
            reverse("medical_cases:manage_detail", args=[caso.pk]),
            reverse("adoptions:manage_list"),
            reverse("adoptions:manage_detail", args=[solicitud.pk]),
            reverse("reports:manage_list"),
            reverse("animals:publicacion", args=[animal.pk]),
            reverse("reports:publicacion", args=[crear_reporte().pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), MIGA_PANEL)

    def test_publicacion_vuelve_a_la_ficha_del_animal(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        animal = crear_animal()
        respuesta = self.client.get(reverse("animals:publicacion", args=[animal.pk]))
        self.assertContains(
            respuesta, f'<a href="{reverse("animals:manage_detail", args=[animal.pk])}">{animal.nombre}</a>', html=True
        )
        self.assertContains(
            respuesta, '<li class="breadcrumb-item active" aria-current="page">Publicación</li>', html=True
        )
