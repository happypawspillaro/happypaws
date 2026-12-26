from core.forms import (
    BootstrapFormMixin,
    ConsentimientoPrivacidadMixin,
    FechaInput,
    PhotoFormMixin,
)
from django import forms

from .models import CasePhoto, CaseUpdate, Donation, Expense, MedicalCase


class MedicalCaseForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = MedicalCase
        fields = ["animal", "titulo", "descripcion", "meta_monto", "estado"]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 4})}


class PublicDonationForm(ConsentimientoPrivacidadMixin, BootstrapFormMixin, PhotoFormMixin, forms.ModelForm):
    """Formulario público: la donación queda pendiente de verificación."""

    class Meta:
        model = Donation
        fields = ["nombre_donante", "email", "monto", "fecha", "comprobante"]
        widgets = {"fecha": FechaInput()}
        help_texts = {
            "nombre_donante": "Opcional. Si lo dejas en blanco aparecerás como anónimo.",
        }


class StaffDonationForm(BootstrapFormMixin, PhotoFormMixin, forms.ModelForm):
    class Meta:
        model = Donation
        fields = ["nombre_donante", "email", "monto", "fecha", "comprobante", "verificado"]
        widgets = {"fecha": FechaInput()}


class CaseUpdateForm(BootstrapFormMixin, PhotoFormMixin, forms.ModelForm):
    class Meta:
        model = CaseUpdate
        fields = ["fecha", "texto", "foto"]
        widgets = {
            "fecha": FechaInput(),
            "texto": forms.Textarea(attrs={"rows": 3}),
        }


class CasePhotoForm(BootstrapFormMixin, PhotoFormMixin, forms.ModelForm):
    class Meta:
        model = CasePhoto
        fields = ["imagen", "descripcion"]


class ExpenseForm(BootstrapFormMixin, PhotoFormMixin, forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["categoria", "descripcion", "monto", "fecha", "comprobante"]
        widgets = {"fecha": FechaInput()}
