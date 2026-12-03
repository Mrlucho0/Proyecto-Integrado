"""Capa de negocio de calificaciones: toda escritura pasa por aquí (validación + versión + auditoría)."""
from django.db import transaction

from auditoria.servicio import registrar

from .models import Calificacion, ValorTributario, VersionCalificacion


def _guardar_valores(calificacion, resultado):
    calificacion.valores.all().delete()
    ValorTributario.objects.bulk_create([
        ValorTributario(calificacion=calificacion, columna=c, factor=f, monto=resultado.montos.get(c))
        for c, f in resultado.factores.items() if f or resultado.montos.get(c)
    ])


def _nueva_version(calificacion):
    ultima = calificacion.versiones.order_by("-numero").first()
    calificacion.versiones.update(vigente=False)
    VersionCalificacion.objects.create(calificacion=calificacion, numero=(ultima.numero + 1) if ultima else 1,
                                       anio_tributario=calificacion.anio, vigente=True,
                                       datos=calificacion.instantanea())


@transaction.atomic
def crear(datos: dict, resultado, usuario, origen="MANUAL", carga=None, request=None, auditar=True):
    calificacion = Calificacion.objects.create(**datos, corredor=usuario.corredor, origen=origen, carga=carga)
    _guardar_valores(calificacion, resultado)
    _nueva_version(calificacion)
    if auditar:
        registrar("CREAR", request, usuario=usuario, calificacion_id=calificacion.pk,
                  ingreso=origen, valor_nuevo=calificacion.instantanea())
    return calificacion


@transaction.atomic
def modificar(calificacion, datos: dict, resultado, usuario, origen="MANUAL", carga=None, request=None):
    if calificacion.es_bolsa:
        raise PermissionError("La calificación de la Bolsa es de solo lectura (RN-01)")
    anterior = calificacion.instantanea()
    for campo, valor in datos.items():
        setattr(calificacion, campo, valor)
    calificacion.origen = origen
    if carga is not None:
        calificacion.carga = carga
    calificacion.save()
    _guardar_valores(calificacion, resultado)
    calificacion.refresh_from_db()
    _nueva_version(calificacion)
    registrar("MODIFICAR", request, usuario=usuario, calificacion_id=calificacion.pk, ingreso=origen,
              valor_anterior=anterior, valor_nuevo=calificacion.instantanea())
    return calificacion


@transaction.atomic
def eliminar(calificacion, usuario, request=None):
    """Eliminación lógica: el registro no se borra, deja de mostrarse y queda en el log."""
    if calificacion.es_bolsa:
        raise PermissionError("La calificación de la Bolsa es de solo lectura (RN-01)")
    calificacion.eliminada = True
    calificacion.save(update_fields=["eliminada", "fecha_ultima_modificacion"])
    registrar("ELIMINAR", request, usuario=usuario, calificacion_id=calificacion.pk,
              valor_anterior=calificacion.instantanea())
