from datetime import date

from accounts.models import User
from animals.models import Animal, Especie, EstadoAnimal, Sexo, Tamano
from animals.tests import crear_animal
from core.tests_common.mixins import (
    TamanoMaximoImagenesMixin,
    UbicacionCompletaTestMixin,
)
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import FollowUpForm
from .models import (
    AdoptionApplication,
    EstadoSolicitud,
    PropositoTenencia,
    TipoVivienda,
)


class AdoptionImageSizeTests(TamanoMaximoImagenesMixin, TestCase):
    FORM_CASES = (
        (
            FollowUpForm,
            "foto",
            {"fecha": date.today().isoformat(), "notas": "Seguimiento de prueba"},
        ),
    )


class AdoptionFlowTests(UbicacionCompletaTestMixin, TestCase):
    def setUp(self):
        self.animal = Animal.objects.create(
            nombre="Canela",
            especie=Especie.PERRO,
            sexo=Sexo.HEMBRA,
            tamano=Tamano.MEDIANO,
            descripcion="x",
            estado=EstadoAnimal.EN_ADOPCION,
            fecha_ingreso=date.today(),
        )

    def _datos_solicitud(self):
        return {
            "nombre_solicitante": "María Pérez",
            "cedula": "1804567890",
            "telefono": "0991234567",
            "email": "maria@example.com",
            "barrio": "Av. Siempre Viva 123",
            "parroquia": "HCH",
            "canton": "AM",
            "tipo_vivienda": TipoVivienda.CASA,
            "tiene_patio": True,
            "experiencia": "He tenido perros.",
            "proposito": PropositoTenencia.COMPANIA,
        }

    def test_solicitud_publica_crea_registro(self):
        resp = self.client.post(
            reverse("adoptions:apply", args=[self.animal.pk]), {**self._datos_solicitud(), "acepta_privacidad": True}
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(AdoptionApplication.objects.count(), 1)

    @override_settings(FOUNDATION_EMAIL="fundacion@example.com")
    def test_solicitud_publica_avisa_a_la_fundacion_sin_datos_personales(self):
        self.client.post(
            reverse("adoptions:apply", args=[self.animal.pk]), {**self._datos_solicitud(), "acepta_privacidad": True}
        )
        solicitud = AdoptionApplication.objects.get()
        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(correo.to, ["fundacion@example.com"])
        self.assertIn("Canela", correo.subject)
        self.assertIn(reverse("adoptions:manage_detail", args=[solicitud.pk]), correo.body)
        for dato in ("María Pérez", "1804567890", "0991234567", "maria@example.com"):
            self.assertNotIn(dato, correo.body)

    def test_aprobar_solicitud_marca_animal_adoptado(self):
        solicitud = AdoptionApplication.objects.create(animal=self.animal, **self._datos_solicitud())
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        self.client.post(
            reverse("adoptions:update_status", args=[solicitud.pk]),
            {"estado": EstadoSolicitud.APROBADA, "notas_internas": ""},
        )
        self.animal.refresh_from_db()
        self.assertEqual(self.animal.estado, EstadoAnimal.ADOPTADO)

    def test_seguimiento_invalido_muestra_errores_y_enfoca_formulario(self):
        solicitud = self._crear_solicitud_con_staff()

        response = self.client.post(reverse("adoptions:add_followup", args=[solicitud.pk]), {})

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "adoptions/manage_detail.html")
        followup_form = response.context["followup_form"]
        self.assertIn("fecha", followup_form.errors)
        self.assertIn("notas", followup_form.errors)
        self.assertEqual(response.context["invalid_card_id"], "add-followup")
        self.assertContains(response, "No se pudo registrar el seguimiento.")
        self.assertContains(response, str(followup_form.errors["fecha"][0]))
        self.assertContains(response, 'id="add-followup" tabindex="-1"')
        self.assertContains(response, "getElementById")
        self.assertContains(response, "scrollIntoView")
        self.assertFalse(solicitud.seguimientos.exists())

    def test_get_add_followup_redirige_al_detalle(self):
        solicitud = self._crear_solicitud_con_staff()
        destination = reverse("adoptions:manage_detail", args=[solicitud.pk])

        response = self.client.get(reverse("adoptions:add_followup", args=[solicitud.pk]))

        self.assertRedirects(response, destination)
        self.assertFalse(solicitud.seguimientos.exists())

    def test_seguimiento_valido_se_guarda_y_muestra_mensaje(self):
        solicitud = self._crear_solicitud_con_staff()
        destination = reverse("adoptions:manage_detail", args=[solicitud.pk])

        response = self.client.post(
            reverse("adoptions:add_followup", args=[solicitud.pk]),
            {"fecha": date.today().isoformat(), "notas": "Visita de seguimiento"},
        )

        self.assertRedirects(response, destination, fetch_redirect_response=False)
        seguimiento = solicitud.seguimientos.get()
        self.assertEqual(seguimiento.notas, "Visita de seguimiento")
        detail_response = self.client.get(destination)
        self.assertContains(detail_response, "Seguimiento registrado.")

    def _crear_solicitud_con_staff(self):
        solicitud = AdoptionApplication.objects.create(animal=self.animal, **self._datos_solicitud())
        User.objects.create_user(username="staff", password="x", is_staff=True)
        self.client.login(username="staff", password="x")
        return solicitud

    def crear_instancia(self, canton, parroquia, barrio) -> AdoptionApplication:
        animal = crear_animal(barrio=barrio, parroquia=parroquia, canton=canton)
        data_solicitud = self._datos_solicitud()
        data_solicitud.update({"barrio": barrio, "parroquia": parroquia, "canton": canton})
        return AdoptionApplication.objects.create(animal=animal, **data_solicitud)
