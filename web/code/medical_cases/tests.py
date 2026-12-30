import shutil
import tempfile
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from accounts.models import User
from core.tests_common.mixins import BotonCompartirTestMixin, TamanoMaximoImagenesMixin
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import (
    CasePhotoForm,
    CaseUpdateForm,
    ExpenseForm,
    PublicDonationForm,
    StaffDonationForm,
)
from .models import (
    CasePhoto,
    CaseUpdate,
    CategoriaEgreso,
    Donation,
    EstadoCaso,
    Expense,
    MedicalCase,
)


class MedicalImageSizeTests(TamanoMaximoImagenesMixin, TestCase):
    FORM_CASES = (
        (
            PublicDonationForm,
            "comprobante",
            {"monto": "10.00", "fecha": date.today().isoformat(), "acepta_privacidad": True},
        ),
        (StaffDonationForm, "comprobante", {"monto": "10.00", "fecha": date.today().isoformat()}),
        (CaseUpdateForm, "foto", {"fecha": date.today().isoformat(), "texto": "Avance de prueba"}),
        (CasePhotoForm, "imagen", {"descripcion": "Foto de prueba"}),
        (
            ExpenseForm,
            "comprobante",
            {
                "categoria": CategoriaEgreso.MEDICINA,
                "descripcion": "Comprobante de prueba",
                "monto": "10.00",
                "fecha": date.today().isoformat(),
            },
        ),
    )


class MedicalCaseTests(BotonCompartirTestMixin, TestCase):
    DETAIL_VIEW = "medical_cases:detail"
    model = MedicalCase

    def setUp(self):
        self.caso = MedicalCase.objects.create(
            titulo="Caso de prueba",
            descripcion="Descripción",
            meta_monto=Decimal("100.00"),
        )

    def test_monto_recaudado_solo_cuenta_verificadas(self):
        Donation.objects.create(
            caso=self.caso,
            nombre_donante="A",
            monto=Decimal("40"),
            fecha=date.today(),
            verificado=True,
        )
        Donation.objects.create(
            caso=self.caso,
            nombre_donante="B",
            monto=Decimal("30"),
            fecha=date.today(),
            verificado=False,
        )
        self.assertEqual(self.caso.monto_recaudado, Decimal("40"))

    def test_progreso_se_acota_a_100(self):
        Donation.objects.create(
            caso=self.caso,
            nombre_donante="C",
            monto=Decimal("250"),
            fecha=date.today(),
            verificado=True,
        )
        self.assertEqual(self.caso.progreso, 100)
        self.assertTrue(self.caso.meta_alcanzada)

    def test_donacion_sin_nombre_es_anonima(self):
        d = Donation.objects.create(
            caso=self.caso,
            nombre_donante="",
            monto=Decimal("10"),
            fecha=date.today(),
            verificado=True,
        )
        self.assertEqual(d.nombre_publico, "Anónimo")

    def test_donantes_verificados_excluye_pendientes(self):
        Donation.objects.create(
            caso=self.caso,
            nombre_donante="Visible",
            monto=Decimal("10"),
            fecha=date.today(),
            verificado=True,
        )
        Donation.objects.create(
            caso=self.caso,
            nombre_donante="Oculta",
            monto=Decimal("10"),
            fecha=date.today(),
            verificado=False,
        )
        nombres = [d.nombre_donante for d in self.caso.donantes_verificados]
        self.assertEqual(nombres, ["Visible"])


class MiniaturaListaTests(TestCase):
    """La lista de casos usa la miniatura cuadrada, no la foto original (#71)."""

    def setUp(self):
        self.miniatura_px = 320
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

        buffer = BytesIO()
        Image.new("RGB", (900, 1200), "orange").save(buffer, format="JPEG")
        self.caso = MedicalCase.objects.create(
            titulo="Caso con foto",
            descripcion="Descripción",
            meta_monto=Decimal("100.00"),
        )
        self.foto = CasePhoto.objects.create(
            caso=self.caso,
            imagen=SimpleUploadedFile("vertical.jpg", buffer.getvalue(), content_type="image/jpeg"),
        )

    def test_lista_usa_miniatura_cuadrada(self):
        resp = self.client.get(reverse("medical_cases:list"))
        self.assertContains(resp, f"{self.miniatura_px}x{self.miniatura_px}")
        self.assertNotContains(resp, f'src="{self.foto.imagen.url}"')

    def test_carrusel_del_detalle_muestra_una_foto_a_la_vez(self):
        CasePhoto.objects.create(caso=self.caso, imagen=self.foto.imagen.name)
        CasePhoto.objects.create(caso=self.caso, imagen=self.foto.imagen.name)
        resp = self.client.get(self.caso.get_absolute_url())
        self.assertContains(resp, 'class="carousel-item active"', count=1)
        self.assertContains(resp, 'class="carousel-control-next"', count=1)


class ExpenseTests(TestCase):
    def setUp(self):
        self.caso = MedicalCase.objects.create(
            titulo="Caso con egresos",
            descripcion="x",
            meta_monto=Decimal("100"),
        )

    def test_total_egresos_suma_todo(self):
        Expense.objects.create(
            caso=self.caso,
            categoria=CategoriaEgreso.MEDICINA,
            descripcion="Antibiótico",
            monto=Decimal("12"),
            fecha=date.today(),
        )
        Expense.objects.create(
            caso=self.caso,
            categoria=CategoriaEgreso.RAYOS_X,
            descripcion="Placa",
            monto=Decimal("30"),
            fecha=date.today(),
        )
        self.assertEqual(self.caso.total_egresos, Decimal("42"))

    def test_egresos_agrupados_por_categoria(self):
        Expense.objects.create(
            caso=self.caso,
            categoria=CategoriaEgreso.MEDICINA,
            descripcion="A",
            monto=Decimal("5"),
            fecha=date.today(),
        )
        Expense.objects.create(
            caso=self.caso,
            categoria=CategoriaEgreso.MEDICINA,
            descripcion="B",
            monto=Decimal("7"),
            fecha=date.today(),
        )
        grupos = self.caso.egresos_por_categoria
        self.assertEqual(len(grupos), 1)
        self.assertEqual(grupos[0]["valor"], CategoriaEgreso.MEDICINA)
        self.assertEqual(grupos[0]["total"], Decimal("12"))
        self.assertEqual(len(grupos[0]["egresos"]), 2)


class StaffManagementTests(TestCase):
    def setUp(self):
        self.caso = MedicalCase.objects.create(
            titulo="Caso staff",
            descripcion="x",
            meta_monto=Decimal("100"),
        )
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")

    def test_staff_registra_egreso(self):
        self.client.post(
            reverse("medical_cases:add_expense", args=[self.caso.pk]),
            {
                "categoria": CategoriaEgreso.MEDICINA,
                "descripcion": "Vacuna",
                "monto": "15",
                "fecha": date.today().isoformat(),
            },
        )
        self.assertEqual(self.caso.egresos.count(), 1)

    def test_egreso_requiere_staff(self):
        self.client.logout()
        resp = self.client.post(
            reverse("medical_cases:add_expense", args=[self.caso.pk]),
            {
                "categoria": CategoriaEgreso.MEDICINA,
                "descripcion": "Vacuna",
                "monto": "15",
                "fecha": date.today().isoformat(),
            },
        )
        self.assertEqual(resp.status_code, 302)  # redirige al login
        self.assertEqual(self.caso.egresos.count(), 0)


class MedicalCaseViewsTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        media_settings = override_settings(MEDIA_ROOT=self.media)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        self.caso = MedicalCase.objects.create(
            titulo="Caso de Firulais",
            descripcion="Firulais es un perrito que necesita ayuda.",
            meta_monto=Decimal("100.00"),
        )
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")

    def crear_imagen(self):
        buffer = BytesIO()
        Image.new("RGB", (1, 1), "orange").save(buffer, format="JPEG")
        return SimpleUploadedFile("foto.jpg", buffer.getvalue(), content_type="image/jpeg")

    def test_case_list_separa_activos_y_agrupa_casos_cerrados_por_anio(self):
        cerrado_2024_reciente = MedicalCase.objects.create(
            titulo="Cerrado 2024 reciente",
            descripcion="Descripción",
            meta_monto=Decimal("100"),
            estado=EstadoCaso.CERRADO,
        )
        cerrado_2024_antiguo = MedicalCase.objects.create(
            titulo="Cerrado 2024 antiguo",
            descripcion="Descripción",
            meta_monto=Decimal("100"),
            estado=EstadoCaso.CERRADO,
        )
        cerrado_2023 = MedicalCase.objects.create(
            titulo="Cerrado 2023",
            descripcion="Descripción",
            meta_monto=Decimal("100"),
            estado=EstadoCaso.CERRADO,
        )
        fechas = (
            (cerrado_2024_reciente, datetime(2024, 12, 1, tzinfo=timezone.get_current_timezone())),
            (cerrado_2024_antiguo, datetime(2024, 1, 1, tzinfo=timezone.get_current_timezone())),
            (cerrado_2023, datetime(2023, 12, 1, tzinfo=timezone.get_current_timezone())),
        )
        for caso, fecha in fechas:
            MedicalCase.objects.filter(pk=caso.pk).update(creado=fecha)

        respuesta = self.client.get(reverse("medical_cases:list"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([caso.pk for caso in respuesta.context["activos"]], [self.caso.pk])
        grupos = respuesta.context["cerrados_por_anio"]
        self.assertEqual(
            [(anio, [caso.pk for caso in casos]) for anio, casos in grupos],
            [
                (2024, [cerrado_2024_reciente.pk, cerrado_2024_antiguo.pk]),
                (2023, [cerrado_2023.pk]),
            ],
        )

    def test_detail_muestra_formulario_publico_y_registra_donacion_pendiente(self):
        url = self.caso.get_absolute_url()
        respuesta_get = self.client.get(url)
        self.assertEqual(respuesta_get.status_code, 200)
        self.assertIsInstance(respuesta_get.context["form"], PublicDonationForm)

        respuesta_post = self.client.post(
            url,
            {"monto": "25.00", "fecha": date.today().isoformat(), "acepta_privacidad": True},
        )

        self.assertRedirects(respuesta_post, url)
        donacion = Donation.objects.get(caso=self.caso)
        self.assertEqual(donacion.monto, Decimal("25.00"))
        self.assertFalse(donacion.verificado)

    @override_settings(FOUNDATION_EMAIL="fundacion@example.com")
    def test_donacion_publica_avisa_a_la_fundacion(self):
        self.client.post(
            self.caso.get_absolute_url(),
            {"monto": "25.00", "fecha": date.today().isoformat(), "acepta_privacidad": True},
        )
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ["fundacion@example.com"])
        self.assertIn("Caso de Firulais", correo.subject)
        self.assertIn(reverse("medical_cases:manage_detail", args=[self.caso.pk]), correo.body)

    def test_detail_representa_donacion_invalida_sin_guardarla(self):
        respuesta = self.client.post(self.caso.get_absolute_url(), {"monto": "no-es-monto"})

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Donation.objects.exists())
        self.assertIn("monto", respuesta.context["form"].errors)

    def test_manage_create_renderiza_formulario_y_guarda_caso_valido(self):
        url = reverse("medical_cases:manage_create")
        self.assertEqual(self.client.get(url).status_code, 200)

        respuesta = self.client.post(
            url,
            {
                "titulo": "Caso nuevo",
                "descripcion": "Descripción nueva",
                "meta_monto": "200.00",
                "estado": EstadoCaso.ACTIVO,
            },
        )

        nuevo_caso = MedicalCase.objects.get(titulo="Caso nuevo")
        self.assertRedirects(respuesta, reverse("medical_cases:manage_detail", args=[nuevo_caso.pk]))

    def test_manage_create_muestra_errores_de_validacion(self):
        respuesta = self.client.post(reverse("medical_cases:manage_create"), {"titulo": ""})

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(MedicalCase.objects.filter(titulo="").exists())
        self.assertIn("titulo", respuesta.context["form"].errors)

    def test_manage_update_actualiza_el_caso_y_representa_formulario_invalido(self):
        url = reverse("medical_cases:manage_update", args=[self.caso.pk])
        self.assertEqual(self.client.get(url).context["titulo"], "Editar: Caso de Firulais")

        respuesta_invalida = self.client.post(url, {"titulo": "", "descripcion": "", "meta_monto": ""})
        self.assertEqual(respuesta_invalida.status_code, 200)
        self.assertEqual(respuesta_invalida.context["form"].instance.titulo, "Caso de Firulais")

        respuesta_valida = self.client.post(
            url,
            {
                "titulo": "Caso editado",
                "descripcion": "Descripción editada",
                "meta_monto": "150.00",
                "estado": EstadoCaso.ACTIVO,
            },
        )
        self.caso.refresh_from_db()
        self.assertRedirects(respuesta_valida, reverse("medical_cases:manage_detail", args=[self.caso.pk]))
        self.assertEqual(self.caso.titulo, "Caso editado")

    def test_manage_list_y_detail_entregan_contexto_del_caso(self):
        respuesta_lista = self.client.get(reverse("medical_cases:manage_list"))
        respuesta_detalle = self.client.get(reverse("medical_cases:manage_detail", args=[self.caso.pk]))

        self.assertIn(self.caso, respuesta_lista.context["casos"])
        self.assertEqual(respuesta_detalle.context["caso"], self.caso)
        for nombre in ("donation_form", "update_form", "photo_form", "expense_form"):
            with self.subTest(formulario=nombre):
                self.assertIsNotNone(respuesta_detalle.context[nombre])

    def test_add_donation_redirige_en_get_y_guarda_donacion_valida(self):
        url = reverse("medical_cases:add_donation", args=[self.caso.pk])
        self.assertRedirects(self.client.get(url), reverse("medical_cases:manage_detail", args=[self.caso.pk]))

        respuesta = self.client.post(url, {"monto": "12.00", "fecha": date.today().isoformat()})

        self.assertRedirects(respuesta, reverse("medical_cases:manage_detail", args=[self.caso.pk]))
        donacion = Donation.objects.get(caso=self.caso)
        self.assertEqual(donacion.monto, Decimal("12.00"))
        self.assertFalse(donacion.verificado)

    def test_add_donation_invalida_renderiza_la_tarjeta_y_el_formulario(self):
        respuesta = self.client.post(reverse("medical_cases:add_donation", args=[self.caso.pk]), {})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["invalid_card_id"], "add-donation")
        self.assertIn("monto", respuesta.context["donation_form"].errors)

    def test_verify_donation_alterna_el_estado_solo_en_post(self):
        donacion = Donation.objects.create(caso=self.caso, monto=Decimal("10"), fecha=date.today())
        url = reverse("medical_cases:verify_donation", args=[self.caso.pk, donacion.pk])
        destination = reverse("medical_cases:manage_detail", args=[self.caso.pk])

        self.assertRedirects(self.client.get(url), destination)
        donacion.refresh_from_db()
        self.assertFalse(donacion.verificado)

        self.client.post(url)
        donacion.refresh_from_db()
        self.assertTrue(donacion.verificado)

        self.client.post(url)
        donacion.refresh_from_db()
        self.assertFalse(donacion.verificado)

    def test_add_update_redirige_en_get_y_guarda_avance_valido(self):
        url = reverse("medical_cases:add_update", args=[self.caso.pk])
        destination = reverse("medical_cases:manage_detail", args=[self.caso.pk])
        self.assertRedirects(self.client.get(url), destination)

        respuesta = self.client.post(url, {"fecha": date.today().isoformat(), "texto": "Avance"})

        self.assertRedirects(respuesta, destination)
        avance = CaseUpdate.objects.get(caso=self.caso)
        self.assertEqual(avance.texto, "Avance")

    def test_add_update_invalido_renderiza_tarjeta_y_formulario(self):
        respuesta = self.client.post(reverse("medical_cases:add_update", args=[self.caso.pk]), {})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["invalid_card_id"], "add-update")
        self.assertIn("texto", respuesta.context["update_form"].errors)

    def test_add_photo_redirige_en_get_y_guarda_foto_valida(self):
        url = reverse("medical_cases:add_photo", args=[self.caso.pk])
        destination = reverse("medical_cases:manage_detail", args=[self.caso.pk])
        self.assertRedirects(self.client.get(url), destination)

        respuesta = self.client.post(url, {"imagen": self.crear_imagen(), "descripcion": "Foto"})

        self.assertRedirects(respuesta, destination)
        self.assertEqual(self.caso.fotos.count(), 1)

    def test_add_photo_invalida_renderiza_tarjeta_y_formulario(self):
        respuesta = self.client.post(reverse("medical_cases:add_photo", args=[self.caso.pk]), {})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["invalid_card_id"], "add-photo")
        self.assertIn("imagen", respuesta.context["photo_form"].errors)
        self.assertContains(respuesta, 'id="add-photo" tabindex="-1"')

    def test_delete_photo_solo_elimina_en_post(self):
        foto = CasePhoto.objects.create(caso=self.caso, imagen=self.crear_imagen())
        url = reverse("medical_cases:delete_photo", args=[self.caso.pk, foto.pk])
        destination = reverse("medical_cases:manage_detail", args=[self.caso.pk])

        self.assertRedirects(self.client.get(url), destination)
        self.assertTrue(CasePhoto.objects.filter(pk=foto.pk).exists())
        self.assertRedirects(self.client.post(url), destination)
        self.assertFalse(CasePhoto.objects.filter(pk=foto.pk).exists())

    def test_add_expense_redirige_en_get_y_muestra_errores_de_validacion(self):
        url = reverse("medical_cases:add_expense", args=[self.caso.pk])
        destination = reverse("medical_cases:manage_detail", args=[self.caso.pk])
        self.assertRedirects(self.client.get(url), destination)

        respuesta = self.client.post(url, {})

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["invalid_card_id"], "add-expense")
        self.assertIn("descripcion", respuesta.context["expense_form"].errors)
        self.assertFalse(Expense.objects.filter(caso=self.caso).exists())

    def test_delete_expense_solo_elimina_en_post(self):
        egreso = Expense.objects.create(
            caso=self.caso,
            categoria=CategoriaEgreso.MEDICINA,
            descripcion="Medicamento",
            monto=Decimal("10"),
            fecha=date.today(),
        )
        url = reverse("medical_cases:delete_expense", args=[self.caso.pk, egreso.pk])
        destination = reverse("medical_cases:manage_detail", args=[self.caso.pk])

        self.assertRedirects(self.client.get(url), destination)
        self.assertTrue(Expense.objects.filter(pk=egreso.pk).exists())
        self.assertRedirects(self.client.post(url), destination)
        self.assertFalse(Expense.objects.filter(pk=egreso.pk).exists())

    def test_toggle_status_cambia_el_estado_solo_en_post(self):
        url = reverse("medical_cases:toggle_status", args=[self.caso.pk])
        destination = reverse("medical_cases:manage_detail", args=[self.caso.pk])

        self.assertRedirects(self.client.get(url), destination)
        self.caso.refresh_from_db()
        self.assertEqual(self.caso.estado, EstadoCaso.ACTIVO)

        self.client.post(url)
        self.caso.refresh_from_db()
        self.assertEqual(self.caso.estado, EstadoCaso.CERRADO)

        self.client.post(url)
        self.caso.refresh_from_db()
        self.assertEqual(self.caso.estado, EstadoCaso.ACTIVO)
