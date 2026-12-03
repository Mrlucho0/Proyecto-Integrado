from django.conf import settings
from django.db import models


class CargaMasiva(models.Model):
    TIPOS = [("FACTORES", "Factores"), ("MONTOS", "Montos")]
    ESTADOS = [("PREVISUALIZADA", "Previsualizada"), ("CONFIRMADA", "Confirmada"), ("RECHAZADA", "Rechazada")]
    tipo = models.CharField(max_length=10, choices=TIPOS)
    nombre_archivo = models.CharField(max_length=200)
    fecha = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=15, choices=ESTADOS, default="PREVISUALIZADA")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    registros_validos = models.JSONField(default=list, help_text="Filas válidas a la espera de confirmación")
    total_registros = models.PositiveIntegerField(default=0)
    creadas = models.PositiveIntegerField(default=0)
    actualizadas = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "carga_masiva"
        ordering = ["-fecha"]


class ErrorCarga(models.Model):
    carga = models.ForeignKey(CargaMasiva, on_delete=models.CASCADE, related_name="errores")
    fila = models.PositiveIntegerField()
    instrumento = models.CharField(max_length=60, blank=True)
    motivo = models.CharField(max_length=300)

    class Meta:
        db_table = "error_carga"
        ordering = ["fila"]
