from accounts.models import User
from animals.models import EstadoAnimal
from animals.tests import crear_animal
from core.templatetags.badges import COLORES, color_badge
from django.apps import apps
from django.test import TestCase
from django.urls import reverse
from reports.models import TipoReporte
from reports.tests import crear_reporte


class ColorBadgeTests(TestCase):
    def test_estados_del_animal_tienen_colores_distintos(self):
        clases = {color_badge(crear_animal(estado=estado)) for estado in EstadoAnimal.values}
        self.assertEqual(len(clases), len(EstadoAnimal.values))

    def test_cubre_todos_los_valores_de_cada_modelo(self):
        for etiqueta, (campo, colores) in COLORES.items():
            with self.subTest(etiqueta):
                valores = {valor for valor, _ in apps.get_model(etiqueta)._meta.get_field(campo).choices}
                self.assertEqual(set(colores), valores)

    def test_tipo_de_reporte(self):
        self.assertEqual(color_badge(crear_reporte(tipo=TipoReporte.MALTRATO)), "text-bg-danger")

    def test_otro_objeto_queda_en_gris(self):
        self.assertEqual(color_badge(User(username="x")), "text-bg-secondary")

    def test_se_usa_en_las_plantillas(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        crear_animal(estado=EstadoAnimal.ADOPTADO)
        self.assertContains(self.client.get(reverse("animals:manage_list")), "badge text-bg-success")
