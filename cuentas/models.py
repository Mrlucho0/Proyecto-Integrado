from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class Rol(models.Model):
    CORREDOR, ANALISTA, AUDITOR, ADMINISTRADOR = "CORREDOR", "ANALISTA", "AUDITOR", "ADMINISTRADOR"
    OPCIONES = [(CORREDOR, "Corredor de bolsa"), (ANALISTA, "Analista tributario"),
                (AUDITOR, "Auditor"), (ADMINISTRADOR, "Administrador")]
    nombre = models.CharField(max_length=20, unique=True, choices=OPCIONES)
    permisos = models.TextField(help_text="Descripción de lo que puede hacer el rol")

    class Meta:
        db_table = "rol"

    def __str__(self):
        return self.get_nombre_display()


class Corredor(models.Model):
    razon_social = models.CharField(max_length=120, unique=True)

    class Meta:
        db_table = "corredor"
        ordering = ["razon_social"]

    def __str__(self):
        return self.razon_social


class UsuarioManager(BaseUserManager):
    def create_user(self, correo, nombre, rol, password, corredor=None):
        usuario = self.model(correo=self.normalize_email(correo), nombre=nombre, rol=rol, corredor=corredor)
        usuario.set_password(password)          # Argon2id (PASSWORD_HASHERS)
        usuario.save(using=self._db)
        return usuario


class Usuario(AbstractBaseUser, PermissionsMixin):
    nombre = models.CharField(max_length=100)
    correo = models.EmailField(max_length=120, unique=True)
    rol = models.ForeignKey(Rol, on_delete=models.PROTECT)
    corredor = models.ForeignKey(Corredor, null=True, blank=True, on_delete=models.PROTECT,
                                 help_text="Vacío para auditores y administradores de nuam")
    secreto_totp = models.CharField(max_length=255, blank=True, help_text="Cifrado con Fernet")
    totp_confirmado = models.BooleanField(default=False)
    intentos_fallidos = models.PositiveSmallIntegerField(default=0)
    bloqueado = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    USERNAME_FIELD = "correo"
    REQUIRED_FIELDS = ["nombre"]
    objects = UsuarioManager()

    class Meta:
        db_table = "usuario"
        constraints = [
            models.CheckConstraint(condition=models.Q(intentos_fallidos__lte=5), name="ck_intentos_max_5"),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.correo})"

    def tiene_rol(self, *roles):
        return self.rol.nombre in roles

    @property
    def es_corredor(self):
        return self.rol.nombre == Rol.CORREDOR

    @property
    def es_analista(self):
        return self.rol.nombre == Rol.ANALISTA

    @property
    def es_auditor(self):
        return self.rol.nombre == Rol.AUDITOR

    @property
    def es_admin(self):
        return self.rol.nombre == Rol.ADMINISTRADOR
