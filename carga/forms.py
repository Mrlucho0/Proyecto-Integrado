from django import forms

from config.formularios import estilo_bootstrap

from .models import CargaMasiva


class SubirForm(forms.Form):
    tipo = forms.ChoiceField(label="Tipo de archivo", choices=CargaMasiva.TIPOS)
    archivo = forms.FileField(label="Archivo CSV (máx. 5 MB)",
                              widget=forms.ClearableFileInput(attrs={"accept": ".csv"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilo_bootstrap(self)
