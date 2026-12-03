from django import forms
from django.contrib.auth.password_validation import validate_password

from config.formularios import estilo_bootstrap

from .models import Corredor, Rol, Usuario


class LoginForm(forms.Form):
    correo = forms.EmailField(label="Correo", max_length=120)
    clave = forms.CharField(label="Contraseña", widget=forms.PasswordInput, max_length=128)


class CodigoForm(forms.Form):
    codigo = forms.RegexField(label="Código de 6 dígitos", regex=r"^\d{6}$", max_length=6,
                              error_messages={"invalid": "El código tiene 6 números."},
                              widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}))


class UsuarioForm(forms.ModelForm):
    clave = forms.CharField(label="Contraseña inicial (mínimo 12 caracteres)", widget=forms.PasswordInput)

    class Meta:
        model = Usuario
        fields = ["nombre", "correo", "rol", "corredor"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        estilo_bootstrap(self)

    def clean(self):
        datos = super().clean()
        rol, corredor = datos.get("rol"), datos.get("corredor")
        if rol and rol.nombre in (Rol.CORREDOR, Rol.ANALISTA) and corredor is None:
            self.add_error("corredor", "Corredores y analistas deben pertenecer a una corredora.")
        if rol and rol.nombre in (Rol.AUDITOR, Rol.ADMINISTRADOR) and corredor is not None:
            self.add_error("corredor", "Auditores y administradores son de nuam: no llevan corredora.")
        if datos.get("clave"):
            validate_password(datos["clave"], Usuario(nombre=datos.get("nombre", ""), correo=datos.get("correo", "")))
        return datos

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.set_password(self.cleaned_data["clave"])
        if commit:
            usuario.save()
        return usuario


class CorredorForm(forms.ModelForm):
    class Meta:
        model = Corredor
        fields = ["razon_social"]
