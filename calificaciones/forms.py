from datetime import date

from django import forms

from config.formularios import estilo_bootstrap

from . import motor_calculo
from .models import Calificacion, Instrumento, ReglaTributaria


class CalificacionForm(forms.Form):
    instrumento = forms.ModelChoiceField(queryset=Instrumento.objects.filter(inscrito=True))
    secuencia_evento = forms.IntegerField(label="Secuencia del evento", min_value=10001, max_value=2_000_000_000,
                                          error_messages={"min_value": "La secuencia debe ser mayor a 10.000."})
    anio = forms.IntegerField(label="Año tributario", min_value=2000, max_value=2100, initial=date.today().year)
    fecha_pago = forms.DateField(label="Fecha de pago", widget=forms.DateInput(attrs={"type": "date"}))
    dividendo = forms.DecimalField(label="Dividendo", max_digits=20, decimal_places=4, min_value=0, required=False)
    descripcion = forms.CharField(label="Descripción", max_length=200, required=False)
    metodo = forms.ChoiceField(label="Ingreso", choices=Calificacion.METODOS, initial="FACTOR",
                               widget=forms.RadioSelect)

    def __init__(self, *args, usuario=None, instancia=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario, self.instancia, self.resultado = usuario, instancia, None
        self.columnas = list(motor_calculo.columnas())
        for c in self.columnas:
            self.fields[f"col_{c}"] = forms.CharField(label=f"Columna {c}", required=False, max_length=30)
        estilo_bootstrap(self)

    def valores(self):
        return {c: self.cleaned_data.get(f"col_{c}", "") for c in self.columnas}

    def campos_columna(self):
        return [self[f"col_{c}"] for c in self.columnas]

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        try:
            self.resultado = motor_calculo.calcular(datos["metodo"], self.valores(), datos.get("dividendo"),
                                                    datos["fecha_pago"])
        except motor_calculo.ErrorCalculo as e:
            raise forms.ValidationError(str(e)) from e
        # Llave del negocio (instrumento, año, secuencia, corredor): mensaje claro antes de llegar a la base.
        duplicada = Calificacion.objects.filter(
            instrumento=datos["instrumento"], anio=datos["anio"], secuencia_evento=datos["secuencia_evento"],
            corredor_id=self.usuario.corredor_id)
        if self.instancia:
            duplicada = duplicada.exclude(pk=self.instancia.pk)
        if duplicada.exists():
            raise forms.ValidationError("Tu corredora ya tiene una calificación para ese instrumento, año y secuencia.")
        return datos

    def datos_modelo(self):
        d = self.cleaned_data
        return {k: d[k] for k in ("instrumento", "secuencia_evento", "anio", "fecha_pago", "dividendo",
                                  "descripcion", "metodo")}


class FiltroForm(forms.Form):
    mercado = forms.ChoiceField(choices=[("", "Todos")] + Instrumento.MERCADOS, required=False)
    origen = forms.ChoiceField(choices=[("", "Todos")] + Calificacion.ORIGENES, required=False)
    anio = forms.IntegerField(label="Año", required=False, min_value=2000, max_value=2100)
    instrumento = forms.CharField(max_length=40, required=False)
    rn01 = forms.BooleanField(label="Aplicar RN-01", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilo_bootstrap(self)


class ReglaForm(forms.ModelForm):
    class Meta:
        model = ReglaTributaria
        fields = ["clave", "valor", "vigente_desde", "descripcion"]
        widgets = {"vigente_desde": forms.DateInput(attrs={"type": "date"}),
                   "clave": forms.Select(choices=[(k, k) for k in motor_calculo.DEFECTOS])}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilo_bootstrap(self)
