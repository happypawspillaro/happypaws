import tempfile
from datetime import date, timedelta
from io import BytesIO

from accounts.models import User
from constants import N_MAXIMO_OBJETOS_POR_PAGINA
from core.tests_common.mixins import (
    BotonCompartirTestMixin,
    PaginacionTestMixin,
    TamanoMaximoImagenesMixin,
    UbicacionCompletaTestMixin,
)
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .forms import AnimalForm, AnimalPhotoForm
from .models import Animal, Especie, EstadoAnimal, Sexo, Tamano


def crear_animal(**kwargs):
    defaults = dict(
        nombre="Firulais",
        especie=Especie.PERRO,
        sexo=Sexo.MACHO,
        tamano=Tamano.MEDIANO,
        descripcion="Perro de prueba",
        estado=EstadoAnimal.EN_ADOPCION,
        fecha_ingreso=date.today(),
    )
    defaults.update(kwargs)
    return Animal.objects.create(**defaults)


class AnimalTests(UbicacionCompletaTestMixin, BotonCompartirTestMixin, TestCase):
    DETAIL_VIEW = "animals:detail"
    model = Animal

    def setUp(self):
        self.animal = crear_animal()

    def crear_instancia(self, canton, parroquia, barrio) -> Animal:
        return crear_animal(barrio=barrio, parroquia=parroquia, canton=canton)


class AnimalImageSizeTests(TamanoMaximoImagenesMixin, TestCase):
    FORM_CASES = (
        (
            AnimalForm,
            "foto_principal",
            {
                "nombre": "Firulais",
                "especie": Especie.PERRO,
                "sexo": Sexo.MACHO,
                "tamano": Tamano.MEDIANO,
                "descripcion": "Perro de prueba",
                "estado": EstadoAnimal.EN_ADOPCION,
                "origen": "rescatado",
                "canton": "PI",
                "parroquia": "LM",
                "fecha_ingreso": date.today().isoformat(),
            },
        ),
        (AnimalPhotoForm, "imagen", {"descripcion": "Foto de prueba"}),
    )


class AnimalModelTests(TestCase):
    def test_en_adopcion_property(self):
        a = crear_animal(estado=EstadoAnimal.EN_ADOPCION)
        b = crear_animal(nombre="Otro", estado=EstadoAnimal.ADOPTADO)
        self.assertTrue(a.en_adopcion)
        self.assertFalse(b.en_adopcion)

    def test_tiene_tutor(self):
        con = crear_animal(tutor_nombre="María")
        sin = crear_animal(nombre="Sin tutor", tutor_nombre="")
        self.assertTrue(con.tiene_tutor)
        self.assertFalse(sin.tiene_tutor)

    def test_ubicacion_completa_omite_vacios(self):
        self.assertEqual(
            crear_animal(barrio="San Luis", parroquia="LM", canton="PI").ubicacion_completa,
            "Píllaro / La Matriz / San Luis",
        )
        self.assertEqual(
            crear_animal(nombre="x", barrio=None, parroquia="SA", canton="PI").ubicacion_completa,
            "Píllaro / San Andrés",
        )


class CatalogViewTests(TestCase):
    def test_catalogo_solo_muestra_en_adopcion(self):
        crear_animal(nombre="Disponible", estado=EstadoAnimal.EN_ADOPCION)
        crear_animal(nombre="Adoptado", estado=EstadoAnimal.ADOPTADO)
        resp = self.client.get(reverse("animals:catalog"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Disponible")
        self.assertNotContains(resp, "Adoptado")

    def test_filtro_por_especie(self):
        crear_animal(nombre="Perrito", especie=Especie.PERRO)
        crear_animal(nombre="Gatito", especie=Especie.GATO)
        resp = self.client.get(reverse("animals:catalog"), {"especie": Especie.GATO})
        self.assertContains(resp, "Gatito")
        self.assertNotContains(resp, "Perrito")

    def test_muestra_hace_cuando_esta_en_adopcion(self):
        crear_animal(nombre="Firulais", fecha_ingreso=date.today() - timedelta(days=70))
        resp = self.client.get(reverse("animals:catalog"))
        self.assertContains(resp, "En adopción hace")
        self.assertContains(resp, "meses")


class StaffAccessTests(TestCase):
    def test_gestion_requiere_staff(self):
        resp = self.client.get(reverse("animals:manage_list"))
        self.assertEqual(resp.status_code, 302)

    def test_staff_accede_a_gestion(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        resp = self.client.get(reverse("animals:manage_list"))
        self.assertEqual(resp.status_code, 200)

    def test_muestra_whatsapp_de_tutor_sin_nombre(self):
        """Un contacto sin nombre de tutor igual debe mostrar el botón (issue #46)."""
        animal = crear_animal(tutor_nombre="", tutor_contacto="0991234567")
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        resp = self.client.get(reverse("animals:manage_detail", args=[animal.pk]))
        self.assertContains(resp, "https://wa.me/593991234567")

    def test_editar_conserva_fecha_ingreso(self):
        """El formulario de edición muestra la fecha guardada en formato ISO (issue #90)."""
        animal = crear_animal(fecha_ingreso=date(2026, 3, 5), fecha_esterilizacion=date(2026, 4, 1))
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        resp = self.client.get(reverse("animals:manage_update", args=[animal.pk]))
        self.assertContains(resp, 'value="2026-03-05"')
        self.assertContains(resp, 'value="2026-04-01"')


class AnimalPhotoUploadTests(TestCase):
    def setUp(self):
        self.animal = crear_animal()
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")

    def test_subida_invalida_muestra_errores_y_enfoca_formulario(self):
        response = self.client.post(reverse("animals:add_photo", args=[self.animal.pk]), {})

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "animals/manage_detail.html")
        photo_form = response.context["photo_form"]
        self.assertIn("imagen", photo_form.errors)
        self.assertEqual(response.context["invalid_card_id"], "add-photo")
        self.assertContains(response, str(photo_form.errors["imagen"][0]))
        self.assertContains(response, 'id="add-photo" tabindex="-1"')
        self.assertContains(response, "getElementById")
        self.assertContains(response, "scrollIntoView")
        self.assertFalse(self.animal.fotos.exists())

    def test_get_redirige_al_detalle_sin_subir_foto(self):
        destination = reverse("animals:manage_detail", args=[self.animal.pk])

        response = self.client.get(reverse("animals:add_photo", args=[self.animal.pk]))

        self.assertRedirects(response, destination)
        self.assertFalse(self.animal.fotos.exists())

    def test_subida_valida_guarda_foto_y_muestra_mensaje(self):
        buffer = BytesIO()
        Image.new("RGB", (1, 1)).save(buffer, format="JPEG")
        image = SimpleUploadedFile("foto.jpg", buffer.getvalue(), content_type="image/jpeg")
        destination = reverse("animals:manage_detail", args=[self.animal.pk])

        with tempfile.TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse("animals:add_photo", args=[self.animal.pk]),
                {"imagen": image},
            )
            self.assertRedirects(response, destination, fetch_redirect_response=False)

            self.assertEqual(self.animal.fotos.count(), 1)
            detail_response = self.client.get(destination)

        self.assertContains(detail_response, "Foto agregada.")


# web/code/animals/tests.py
class TestAnimalesView(PaginacionTestMixin, TestCase):
    """Prueba la paginación y los filtros combinados en las vistas de animales."""

    N_MAX_PAGINAS = 3
    VIEWS = ["animals:catalog", "animals:manage_list"]
    model = Animal
    context_name = "animales"
    atributo_busqueda = "nombre"

    def crear_objeto(self, **kwargs):
        """Método puente para usar la función de fábrica con valores por defecto."""
        return crear_animal(**kwargs)

    def setUp(self):
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        for i in range(N_MAXIMO_OBJETOS_POR_PAGINA * self.N_MAX_PAGINAS):
            crear_animal(nombre=f"Animal {i+1}")

    def test_paginacion_con_filtro_sexo(self):
        """Prueba que la paginación funcione correctamente filtrando por sexo."""
        self.assert_paginacion_con_filtro(
            view_name="animals:manage_list",
            param_query=f"sexo={Sexo.MACHO}",
            kwargs_creacion_match={"sexo": Sexo.MACHO},
            kwargs_creacion_no_match={"sexo": Sexo.HEMBRA},
            prefijo_nombre="AnimSexo",
        )

    def test_paginacion_con_filtro_tamano(self):
        """Prueba que la paginación funcione correctamente filtrando por tamaño."""
        self.assert_paginacion_con_filtro(
            view_name="animals:manage_list",
            param_query=f"tamano={Tamano.GRANDE}",
            kwargs_creacion_match={"tamano": Tamano.GRANDE},
            kwargs_creacion_no_match={"tamano": Tamano.PEQUENO},
            prefijo_nombre="AnimTam",
        )

    def test_paginacion_con_filtro_estado(self):
        """Prueba que la paginación funcione correctamente filtrando por estado."""
        self.assert_paginacion_con_filtro(
            view_name="animals:manage_list",
            param_query=f"estado={EstadoAnimal.ADOPTADO}",
            kwargs_creacion_match={"estado": EstadoAnimal.ADOPTADO},
            kwargs_creacion_no_match={"estado": EstadoAnimal.EN_ADOPCION},
            prefijo_nombre="AnimEst",
        )
